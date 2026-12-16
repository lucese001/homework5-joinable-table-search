"""Versioned representation of validated Mentor table and column profiles."""

from contextlib import closing
import hashlib
import json
import re

import pyarrow as pa
import pyarrow.parquet as pq

from src.lexical.generation import read_manifest
from src.lexical.indexes import sqlite_lookup
from src.semantic.descriptions import PROFILE_VERSION, SCHEMA, digest, file_digest


MODEL = "text-embedding-3-large"
DIMENSIONS = 256
REPRESENTATION = "mentor-embedding-input-v1"
TABLE_TOKENS = 160
COLUMN_TOKENS = 80
DOCUMENT = pa.schema([
    ("id", pa.string()), ("role", pa.string()), ("table_id", pa.string()),
    ("column_id", pa.string()), ("column_index", pa.int32()), ("distinct_count", pa.int64()),
    ("title", pa.string()), ("source", pa.string()), ("description", pa.string()),
    ("headers", pa.list_(pa.string())), ("header", pa.string()), ("label", pa.string()),
    ("type", pa.string()), ("is_key_column", pa.bool_()), ("date_min", pa.string()), ("date_max", pa.string()),
    ("origin", pa.string()), ("profile_sha256", pa.string()), ("profile_input_sha256", pa.string()),
    ("input_sha256", pa.string()),
])
INPUT = DOCUMENT.append(pa.field("tokens", pa.list_(pa.int32())))
VECTOR = DOCUMENT.append(pa.field("vector", pa.list_(pa.float32(), DIMENSIONS)))


def clean(value):
    return " ".join((value or "").replace("_", " ").split())


class Corpus:
    def __init__(self, snapshot, profiles, report_path):
        report_bytes = report_path.read_bytes()
        report = json.loads(report_bytes)
        manifest = read_manifest(snapshot)
        snapshot_hash = file_digest(snapshot / "manifest.json")
        lookup = snapshot / "lookup.sqlite"
        count = manifest["totals"]["accepted_tables"]
        skipped = set(report["skipped_tables"])
        pending = set(report["missing_ids"])
        if (report["identity"]["snapshot"] != snapshot_hash
                or report["identity"]["profile_version"] != PROFILE_VERSION
                or report["profiles_sha256"] != file_digest(profiles)
                or report["scope"] != manifest["input"]["scope"]
                or report["status"] != ("incomplete" if pending else "complete")
                or report["candidates"] != count or report["corpus_tables"] != count
                or len(pending) != len(report["missing_ids"]) or report["skipped"] != len(skipped)
                or skipped & pending or report["valid"] + len(skipped) + len(pending) != count):
            raise ValueError("Il report dei profili non corrisponde allo snapshot selezionato.")
        if file_digest(lookup) != manifest["artifacts"]["lookup.sqlite"]["sha256"]:
            raise ValueError("Hash del catalogo SQLite diverso dal manifest.")
        self.identity = {
            "generation": manifest["generation"], "scope": report["scope"], "snapshot_sha256": snapshot_hash,
            "profiles_sha256": report["profiles_sha256"], "report_sha256": hashlib.sha256(report_bytes).hexdigest(),
            "representation": REPRESENTATION, "model": MODEL, "dimensions": DIMENSIONS,
        }
        self.coverage = {"catalog_tables": count, "catalog_columns": manifest["totals"]["columns"],
                         "profiled_tables": report["valid"], "skipped_tables": len(skipped),
                         "pending_tables": len(pending)}
        self.excluded = skipped | pending
        self.lookup = lookup
        self.profiles = profiles

    def documents(self, tokenizer):
        with closing(sqlite_lookup(self.lookup)) as db, pq.ParquetFile(self.profiles) as profiles:
            if (not profiles.schema_arrow.equals(SCHEMA, check_metadata=False)
                    or (profiles.schema_arrow.metadata or {}).get(b"profile_version") != PROFILE_VERSION.encode()
                    or profiles.metadata.num_rows != self.coverage["profiled_tables"]):
                raise ValueError("Schema o conteggio del Parquet dei profili incompatibile.")
            if any(db.execute("SELECT 1 FROM catalog WHERE table_id = ?", (oid,)).fetchone() is None
                   for oid in self.excluded):
                raise ValueError("Il report contiene ID esclusi o pendenti assenti dal catalogo.")
            seen = set()
            for batch in profiles.iter_batches(batch_size=1024):
                for profile in batch.to_pylist():
                    oid = profile["table_id"]
                    if oid in seen or oid in self.excluded:
                        raise ValueError(f"Profilo duplicato o escluso: {oid}")
                    seen.add(oid)
                    yield from table_documents(db, tokenizer, profile)
        if file_digest(self.profiles) != self.identity["profiles_sha256"]:
            raise ValueError("Il Parquet dei profili è cambiato durante la preparazione.")


def with_tokens(document, parts, limit, tokenizer):
    text = "\n".join(dict.fromkeys(part for part in parts if part))
    tokens = tokenizer.encode_ordinary(text)[:limit]
    if not tokens:
        raise ValueError(f"Input vuoto per {document['id']}.")
    return document | {"tokens": tokens, "input_sha256": digest(tokens)}


def table_documents(db, tokenizer, profile):
    oid = profile["table_id"]
    table = db.execute("SELECT * FROM catalog WHERE table_id = ?", (oid,)).fetchone()
    columns = list(db.execute("SELECT column_id, column_index, header, distinct_count FROM columns "
                              "WHERE table_id = ? ORDER BY column_index", (oid,)))
    annotations = profile["columns"]
    description = clean(profile["description"])
    if (table is None or annotations is None or not description or profile["origin"] != "ollama"
            or not re.fullmatch(r"[a-f0-9]{64}", profile["input_sha256"] or "")
            or len(columns) != table["column_count"]
            or [row["column_id"] for row in columns] != [col["column_id"] for col in annotations]
            or any(not clean(col["label"]) for col in annotations)):
        raise ValueError(f"Profilo incoerente con il catalogo: {oid}")
    title = clean(table["reference_context"])
    headers = [clean(row["header"]) or clean(col["label"]) for row, col in zip(columns, annotations)]
    base = {"table_id": oid, "title": title, "source": table["source"], "description": description,
            "origin": profile["origin"], "profile_sha256": digest(profile),
            "profile_input_sha256": profile["input_sha256"]}
    table_doc = base | {"id": oid, "role": "tables", "headers": headers}
    yield with_tokens(table_doc, (description, title, ", ".join(headers)), TABLE_TOKENS, tokenizer)
    for row, annotation, header in zip(columns, annotations, headers):
        label = clean(annotation["label"])
        kind = clean(annotation["type"])
        column_doc = base | dict(row) | {k: annotation[k] for k in ("is_key_column", "date_min", "date_max")}
        column_doc |= {"id": row["column_id"], "role": "columns", "label": label, "type": kind}
        yield with_tokens(column_doc, (header, label, kind, title, description), COLUMN_TOKENS, tokenizer)
