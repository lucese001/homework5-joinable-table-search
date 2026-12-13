"""Local HTTP interface for the lexical Explorer."""
from __future__ import annotations

from dataclasses import asdict
from functools import lru_cache
from itertools import islice
import json
import logging
import os
from pathlib import Path
from threading import BoundedSemaphore, RLock
import time

from elasticsearch import ApiError, TransportError
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse
from starlette.routing import Route

from src.index.identity import assert_identity, client_for
from src.index.postings import require_complete
from src.lexical.generation import generation_path, read_manifest
from src.lexical.indexes import load_indexes, TEXT_FIELDS, VerifiedBackend, verify_role
from src.lexical.store import join_preview, Store
from src.search.mergelist import search

LOG = logging.getLogger(__name__)


class Problem(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code = status, code


class Snapshot:
    def __init__(self, path):
        self.manifest = read_manifest(path)
        self.store = Store(path)
        self.lock = RLock()
        self.checked = {}
        try:
            self.identities = load_indexes(path, self.manifest)
        except FileNotFoundError:
            self.identities = None
            self.index_problem = "missing"
        except (ValueError, KeyError, TypeError):
            self.identities = None
            self.index_problem = "incompatible"

    def state(self, client, role):
        if self.identities is None:
            return self.index_problem
        with self.lock:
            if role in self.checked and time.monotonic() - self.checked[role][0] < 5:
                return self.checked[role][1]
            try:
                verify_role(client.options(request_timeout=2), self.manifest, role, self.identities[role])
            except (ValueError, KeyError):
                state = "incompatible"
            except ApiError as error:
                state = "missing" if error.status_code == 404 else "unavailable"
            except (TransportError, OSError):
                state = "unavailable"
            else:
                state = "ready"
            self.checked[role] = (time.monotonic(), state)
            return state


class Explorer:
    def __init__(self, root, client, page_size, timeout, batch_size):
        self.root, self.client, self.page_size, self.timeout = root, client, page_size, timeout
        self.batch_size = batch_size
        self.exact_slots = BoundedSemaphore(2)
        self.open_snapshot = lru_cache(maxsize=2)(Snapshot)

    def snapshot(self):
        try:
            name = json.loads((self.root / "active.json").read_text(encoding="utf-8"))["generation"]
            path = generation_path(self.root, name)
            return self.open_snapshot(path)
        except FileNotFoundError as error:
            raise Problem(503, "missing", "Attivare una generazione del catalogo.") from error
        except (ValueError, KeyError, TypeError) as error:
            raise Problem(503, "incompatible", "Verificare il manifest della generazione attiva.") from error

    def status(self):
        try:
            snapshot = self.snapshot()
        except Problem as error:
            state = error.code
            return {"snapshot": None, "capabilities": {
                role: state for role in ("browse", "lexical", "exact", "preview", "hybrid", "semantic")
            }, "action": str(error)}
        return {"snapshot": snapshot.manifest["generation"], "scope": snapshot.manifest["input"]["scope"],
                "capabilities": {"browse": "ready", "preview": "ready",
                                 "lexical": snapshot.state(self.client, "catalog"),
                                 "exact": snapshot.state(self.client, "exact"),
                                 "hybrid": "missing", "semantic": "missing"}}

    def identity(self, snapshot, role):
        state = snapshot.state(self.client, role)
        if state != "ready":
            message = {"missing": "Preparare l’indice della generazione.",
                       "incompatible": "Verificare la compatibilità dell’indice e del manifest.",
                       "unavailable": "Verificare la connessione a Elasticsearch e riprovare."}[state]
            raise Problem(503, state, message)
        identity = snapshot.identities[role]
        self.assert_current(identity)
        return identity

    def assert_current(self, identity):
        try:
            assert_identity(self.client, identity)
        except ValueError as error:
            raise Problem(503, "incompatible", "L’identità dell’indice è cambiata.") from error

    def home(self, snapshot, query, limit):
        store = snapshot.store
        if not query:
            return {"items": [summary(store, table) for table in store.shortcuts(limit)]}
        identity = self.identity(snapshot, "catalog")
        result = self.client.search(
            index=identity["index"], allow_partial_search_results=False, size=limit, track_total_hits=False,
            source=False, sort=[{"_score": "desc"}, {"table_id": "asc"}],
            query={"multi_match": {"query": query, "fields": ["title^3", "headers^2", "context", "source"]}},
            highlight={"encoder": "html", "fields": {
                field: {"number_of_fragments": 1, "fragment_size": 160} for field in TEXT_FIELDS}},
        )
        require_complete(result)
        self.assert_current(identity)
        return {"items": [summary(store, store.table(hit["_id"])) | {
            "evidence": hit.get("highlight", {}),
        } for hit in result["hits"]["hits"]]}

    def exact(self, snapshot, body):
        store = snapshot.store
        oid = string(body.get("column_id"), "column_id")
        k = integer(body.get("k", 10), 1, 50)
        column = store.column(oid)
        values = store.distinct(column)
        if not values:
            raise Problem(422, "empty_column", "La colonna non contiene valori dati validi.")
        identity = self.identity(snapshot, "exact")
        result = search(VerifiedBackend(self.client, identity, store, page_size=self.page_size,
                                        timeout=self.timeout, batch_size=self.batch_size),
                        values, k, excluded_ids=(oid,))
        self.assert_current(identity)
        items = []
        for hit in result.hits:
            metadata = store.column(hit.column_id)
            candidate = set(store.distinct(metadata))
            shared = [value for value in values if value in candidate]
            missing = (value for value in values if value not in candidate)
            if len(shared) != hit.overlap:
                raise Problem(503, "incompatible", "Il ranking diverge dai distinti del catalogo.")
            table = store.table(hit.table_id)
            items.append(asdict(hit) | {"table_label": title(table), "column_index": metadata["column_index"],
                                       "header": excerpt(hit.header, 240), "source": excerpt(hit.source, 240),
                                       "shared": [excerpt(value, 240) for value in shared[:5]],
                                       "missing": [excerpt(value, 240) for value in islice(missing, 5)]})
        return {"items": items, "query_distinct": len(values), "metrics": result.metrics.to_dict(),
                "ranking": result.ranking}

    def execute(self, action, fields):
        if action == "status":
            return self.status()
        snapshot = self.snapshot()
        generation = snapshot.manifest["generation"]
        if action != "home" or "snapshot" in fields:
            if fields.get("snapshot") != generation:
                raise Problem(409, "stale_snapshot", "Il catalogo è cambiato. Ricaricare e riconfermare la selezione.")
        store = snapshot.store
        if action == "home":
            q = fields.get("q", "")
            if not isinstance(q, str) or len(q) > 500:
                raise ValueError("La ricerca accetta fino a 500 caratteri.")
            payload = self.home(snapshot, q.strip(), integer(fields.get("limit", "12"), 1, 25))
        elif action in {"table", "viewport"}:
            table = store.table(string(fields.get("table_id"), "table_id"))
            start = integer(fields.get("column_offset", "0"), 0, table["column_count"])
            size = integer(fields.get("column_limit", "12"), 1, 50)
            headers = display_headers(store, table["table_id"], start, size)
            payload = {"table": table | {"label": title(table),
                                         "source": excerpt(table["source"], 500),
                                         "reference_context": excerpt(table["reference_context"], 500)},
                       "columns": headers}
            if action == "viewport":
                row = integer(fields.get("row_offset", "0"), 0, table["row_count"])
                stop = min(table["row_count"], row + integer(fields.get("row_limit", "25"), 1, 100))
                cells = store.cells(table["table_id"], row, stop, [col["column_index"] for col in headers])
                for cell in cells:
                    cell["text"] = excerpt(cell["text"], 500)
                payload.update(row_offset=row, row_stop=stop, cells=cells)
        elif action == "exact":
            if not self.exact_slots.acquire(blocking=False):
                raise Problem(503, "busy", "Ricerca esatta occupata. Riprovare.")
            try:
                payload = self.exact(snapshot, fields)
            finally:
                self.exact_slots.release()
        else:
            source = store.table(string(fields.get("source_id"), "source_id"))
            target = store.table(string(fields.get("target_id"), "target_id"))
            pairs = fields.get("pairs")
            attributes = fields.get("attributes")
            if (not isinstance(pairs, list) or not 1 <= len(pairs) <= 16
                    or any(not isinstance(pair, list) or len(pair) != 2 for pair in pairs)
                    or not isinstance(attributes, list) or not 1 <= len(attributes) <= 50):
                raise ValueError("Confermare da 1 a 16 coppie e da 1 a 50 attributi.")
            pairs = [(integer(left, 0, source["column_count"] - 1),
                      integer(right, 0, target["column_count"] - 1)) for left, right in pairs]
            attributes = [integer(i, 0, target["column_count"] - 1) for i in attributes]
            payload = join_preview(store, source, target, pairs, attributes)
            for column in payload["schema"]:
                column["header"] = excerpt(column["header"], 240)
            for examples in payload["examples"].values():
                for example in examples:
                    example["values"] = [excerpt(value, 500) for value in example["values"]]
        return payload | {"snapshot": generation}


def integer(value, low, high):
    if isinstance(value, str) and value.isascii() and value.isdigit() and len(value) < 12:
        value = int(value)
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"Intero richiesto fra {low} e {high}.")
    return value


def string(value, label):
    if not isinstance(value, str) or not value or len(value) > 1024:
        raise ValueError(f"Identificatore non valido ({label}).")
    return value


def title(table):
    value = table["reference_context"] or table["source"] or table["table_id"]
    return excerpt(value, 240)


def excerpt(value, length):
    return value[:length] + "…" if value is not None and len(value) > length else value


def display_headers(store, oid, start, limit):
    return [column | {"header": excerpt(column["header"], 240)}
            for column in store.headers(oid, start, limit)]


def summary(store, table):
    return {"table_id": table["table_id"], "label": title(table), "row_count": table["row_count"],
            "column_count": table["column_count"], "columns": display_headers(store, table["table_id"], 0, 6)}


def create_app(root, url="http://127.0.0.1:9200", *, client=None, page_size=4000, timeout=30, batch_size=1):
    explorer = Explorer(root, client if client is not None else client_for(url, timeout),
                        page_size, timeout, batch_size)

    async def dispatch(request):
        try:
            action = request.url.path.strip("/")
            if request.method == "POST":
                fields = await request.json()
                if not isinstance(fields, dict):
                    raise ValueError("La richiesta deve contenere un oggetto JSON.")
            else:
                fields = dict(request.query_params)
            payload = await run_in_threadpool(explorer.execute, action, fields)
            return JSONResponse(payload)
        except Problem as error:
            return JSONResponse({"code": error.code, "message": str(error)}, status_code=error.status)
        except KeyError:
            return JSONResponse({"code": "not_found", "message": "Tabella o colonna assente."}, status_code=404)
        except ValueError as error:
            return JSONResponse({"code": "invalid_request", "message": str(error)}, status_code=422)
        except (ApiError, TransportError, TimeoutError, OSError, RuntimeError) as error:
            LOG.warning("Explorer request failed: %s", error)
            return JSONResponse({"code": "interrupted", "message": "Operazione interrotta. Riprovare."},
                                status_code=503)

    get = [Route(f"/{action}", dispatch, methods=["GET"]) for action in ("status", "home", "table", "viewport")]
    post = [Route(f"/{action}", dispatch, methods=["POST"]) for action in ("exact", "preview")]
    return Starlette(routes=get + post)


def app():
    return create_app(Path(os.environ.get("MENTOR_LEXICAL_ROOT", "data/processed/lexical")),
                      os.environ.get("MENTOR_ELASTIC_URL", "http://127.0.0.1:9220"),
                      page_size=int(os.environ.get("MENTOR_POSTING_PAGE_SIZE", "1000")),
                      batch_size=int(os.environ.get("MENTOR_POSTING_BATCH_SIZE", "1")))

