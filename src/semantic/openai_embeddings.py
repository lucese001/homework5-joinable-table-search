"""OpenAI transport shared by the Batch runner and online query encoding."""

import base64
import binascii
import math
import os
from pathlib import Path
import struct
import time

import httpx

from src.semantic.embedding_inputs import DIMENSIONS, MODEL


ENDPOINT = "/v1/embeddings"


def api_key():
    if "OPENAI_API_KEY" in os.environ:
        return os.environ["OPENAI_API_KEY"].strip()
    try:
        lines = Path(".env").read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        return ""
    for line in lines:
        name, _, value = line.strip().removeprefix("export ").partition("=")
        if name.strip() == "OPENAI_API_KEY":
            return value.split(" #", 1)[0].strip().strip("\042'")
    return ""


def embedding_body(inputs):
    return {"input": inputs, "model": MODEL, "dimensions": DIMENSIONS, "encoding_format": "base64"}


def unpack_vectors(body, count):
    if body.get("model") != MODEL or len(body.get("data", [])) != count:
        raise ValueError("Il modello o il numero di embedding nella risposta è incompatibile.")
    vectors = {}
    for item in body["data"]:
        index = item.get("index")
        if type(index) is not int or not 0 <= index < count or index in vectors:
            raise ValueError("Posizione di embedding non valida nella risposta.")
        try:
            vector = struct.unpack(f"<{DIMENSIONS}f", base64.b64decode(item["embedding"], validate=True))
        except (binascii.Error, struct.error, TypeError, KeyError) as error:
            raise ValueError("Vettore OpenAI non valido.") from error
        if not all(map(math.isfinite, vector)) or not any(vector):
            raise ValueError("Vettore OpenAI nullo o non finito.")
        vectors[index] = vector
    return [vectors[index] for index in range(count)]


class APIError(RuntimeError):
    def __init__(self, status, code="", request_id=""):
        super().__init__(f"OpenAI HTTP {status} {code} {request_id}".strip())
        self.status = status
        self.code = code


class OpenAI:
    def __init__(self, key, *, timeout=60, transport=None):
        self.client = httpx.Client(base_url="https://api.openai.com", timeout=timeout, transport=transport,
                                   headers={"Authorization": f"Bearer {key}"})

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.client.close()

    @staticmethod
    def check(response):
        if response.is_success:
            return
        try:
            code = response.json().get("error", {}).get("code") or ""
        except (ValueError, AttributeError):
            code = ""
        # Provider messages can contain input data. Report only a code and request ID.
        raise APIError(response.status_code, code, response.headers.get("x-request-id", ""))

    def get(self, path, **params):
        for attempt in range(3):
            try:
                response = self.client.get(path, params=params)
                self.check(response)
                return response.json()
            except (APIError, httpx.TransportError) as error:
                if attempt == 2 or (isinstance(error, APIError) and error.status not in {429, 500, 502, 503, 504}):
                    raise
                time.sleep(2 ** attempt)

    def embed(self, text):
        response = self.client.post(ENDPOINT, json=embedding_body(text))
        self.check(response)
        return unpack_vectors(response.json(), 1)[0]

    def upload(self, path):
        with path.open("rb") as stream:
            response = self.client.post("/v1/files", data={"purpose": "batch"},
                                        files={"file": (path.name, stream, "application/jsonl")})
        self.check(response)
        return response.json()["id"]

    def create(self, file_id, run, attempt):
        response = self.client.post("/v1/batches", json={
            "input_file_id": file_id, "endpoint": ENDPOINT, "completion_window": "24h",
            "metadata": {"mentor_run": run, "mentor_attempt": attempt},
            "output_expires_after": {"anchor": "created_at", "seconds": 2_592_000},
        })
        self.check(response)
        return response.json()["id"]

    def find_batch(self, file_id, run, attempt):
        cursor = {}
        found = []
        while True:
            page = self.get("/v1/batches", limit=100, **cursor)
            for batch in page["data"]:
                metadata = batch.get("metadata") or {}
                if (batch["input_file_id"] == file_id and metadata.get("mentor_run") == run
                        and metadata.get("mentor_attempt") == attempt):
                    found.append(batch["id"])
            if not page["has_more"]:
                break
            cursor = {"after": page["last_id"]}
        if len(found) > 1:
            raise RuntimeError("Più batch OpenAI corrispondono allo stesso tentativo. Verifica gli ID prima di riprendere.")
        return found[0] if found else None

    def batch(self, batch_id):
        return self.get(f"/v1/batches/{batch_id}")

    def output(self, file_id):
        with self.client.stream("GET", f"/v1/files/{file_id}/content") as response:
            if not response.is_success:
                response.read()
                self.check(response)
            yield from response.iter_lines()
