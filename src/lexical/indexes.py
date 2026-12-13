"""Build and validate the generation's separate Elasticsearch indexes."""
from __future__ import annotations

from contextlib import contextmanager, closing
import hashlib
from itertools import chain, groupby
import json
from pathlib import Path
import sqlite3
import time

import pyarrow.parquet as pq

from src.index.indexing import send_bulk
from src.index.postings import ElasticBackend, require_complete
from src.lexical.generation import read_manifest, write_json

ENCODING = "direct-or-sha256-v1"
TERM_BYTES = 32766
INDEX_FILE = "indexes.json"
TEXT_FIELDS = ("title", "headers", "context", "source")


def encode(value: str) -> tuple[str, bool]:
    raw = value.encode("utf-8")
    if len(raw) + 3 <= TERM_BYTES:
        return "v1:" + value, False
    return "sha256:" + hashlib.sha256(raw).hexdigest(), True


def sqlite_lookup(path):
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def parquet_rows(path, columns=None):
    with pq.ParquetFile(path) as file:
        for batch in file.iter_batches(batch_size=1024, columns=columns):
            yield from batch.to_pylist()


def exact_documents(path):
    fields = ["column_id", "table_id", "column_index", "values"]
    for row in parquet_rows(path / "columns.parquet", fields):
        if row["values"]:
            row["values"] = sorted({encode(value)[0] for value in row["values"]})
            yield row["column_id"], row


def catalog_documents(path):
    with closing(sqlite_lookup(path / "lookup.sqlite")) as db:
        statement = """SELECT c.table_id, c.source, c.reference_context, q.header
                       FROM catalog c LEFT JOIN columns q ON q.table_id = c.table_id AND q.header IS NOT NULL
                       ORDER BY c.table_id, q.column_index"""
        for table_id, rows in groupby(db.execute(statement), key=lambda row: row["table_id"]):
            first = next(rows)
            context = first["reference_context"]
            yield table_id, {
                "table_id": table_id, "context": context, "source": first["source"],
                "headers": list(dict.fromkeys(row["header"] for row in chain((first,), rows) if row["header"])),
                # Mentor stores reference context and source, without a dedicated title field.
                "title": None,
            }


def mapping(role, generation, raw_sha):
    keyword = {"type": "keyword", "doc_values": False}
    if role == "exact":
        properties = {
            "column_id": keyword, "table_id": keyword, "column_index": {"type": "integer", "index": False,
                                                                       "doc_values": False},
            "values": keyword | {"norms": False, "index_options": "docs"},
        }
    else:
        properties = {"table_id": {"type": "keyword"}}
        properties.update({field: {"type": "text", "analyzer": "standard"} for field in TEXT_FIELDS})
    return {"dynamic": "strict", "properties": properties,
            "_meta": {"generation": generation, "raw_sha256": raw_sha, "role": role,
                      "encoding": ENCODING if role == "exact" else "bm25-standard-v1"}}


def chunks(documents, max_docs, max_bytes):
    batch, size = [], 0
    for oid, row in documents:
        if len(oid.encode("utf-8")) > 512:
            raise ValueError(f"Oversized Elasticsearch identity: {oid!r}")
        payload = (json.dumps({"index": {"_id": oid}}, ensure_ascii=False) + "\n" +
                   json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        if len(payload) > max_bytes:
            raise ValueError(f"Document exceeds configured bulk limit: {oid!r}")
        if batch and (len(batch) == max_docs or size + len(payload) > max_bytes):
            yield batch
            batch, size = [], 0
        batch.append((oid, row, payload))
        size += len(payload)
    if batch:
        yield batch


def checked_count(client, index, query):
    response = client.count(index=index, query=query)
    require_complete(response)
    return response["count"]


def verify_role(client, manifest, role, identity):
    name = identity["index"]
    response = client.indices.get_settings(index=name)
    if set(response) != {name}:
        raise ValueError("A single physical index is required")
    settings = response[name]["settings"]["index"]
    if settings["uuid"] != identity["uuid"] or settings.get("blocks", {}).get("write") != "true":
        raise ValueError("Physical index identity or write block has changed")
    actual = client.indices.get_mapping(index=name)[name]["mappings"]
    expected = mapping(role, manifest["generation"], manifest["raw_sha256"])
    if actual.get("_meta") != expected["_meta"] or actual.get("dynamic") != "strict":
        raise ValueError(f"Incompatible {role} index provenance or mapping")
    if role == "exact":
        field = actual.get("properties", {}).get("values", {})
        if (field.get("type") != "keyword" or field.get("normalizer") or
                int(field.get("ignore_above", TERM_BYTES)) < TERM_BYTES or
                int(settings.get("mapping", {}).get("ignore_above", TERM_BYTES)) < TERM_BYTES):
            raise ValueError("Exact mapping does not preserve encoded terms")


def probe_postings(client, identity, path, page_size):
    from src.lexical.store import Store
    from src.search.contracts import Metrics

    with closing(sqlite_lookup(path / "lookup.sqlite")) as db:
        probes = {}
        # Deterministic representatives from the tail, middle, and maximum df.
        for where in ("df = 1", "df BETWEEN 2 AND 10", "df BETWEEN 11 AND 100", "df > 100"):
            probes.update(db.execute(f"SELECT value, df FROM frequencies WHERE {where} ORDER BY df DESC, value LIMIT 2"))
    backend = ElasticBackend(client, identity["index"], page_size=page_size)
    result = []
    with closing(Store(path)) as store, backend.snapshot(Metrics()) as session:
        verified = VerifiedSession(session, store, float("inf"))
        for value, expected in probes.items():
            observed = sum(len(page) for page in verified.posting_pages(value))
            if observed != expected:
                raise ValueError(f"Index posting differs from frequency for {value!r}")
            result.append({"value_excerpt": value[:240], "encoded_as_digest": encode(value)[1], "df": expected})
    return result


def build_indexes(client, path: Path, *, max_docs=1000, max_bytes=5 * 1024**2, page_size=1000,
                  progress=None):
    if min(max_docs, max_bytes) < 1:
        raise ValueError("Bulk limits must be positive")
    if not 1 <= page_size <= 10000:
        raise ValueError("Posting probe page size must be 1..10000")
    if progress:
        progress("3/3 Elasticsearch", 0, None, "Verifica degli hash Parquet")
    manifest = read_manifest(path, hashes=True)
    name = manifest["generation"]
    saved_path = path / INDEX_FILE
    if saved_path.exists():
        identities = load_indexes(path, manifest)
        for role, identity in identities.items():
            verify_role(client, manifest, role, identity)
        if progress:
            progress("3/3 Elasticsearch", 1, 1, "Indici esistenti verificati")
        return identities
    if not client.info()["version"]["number"].startswith("8.19."):
        raise ValueError("Lexical indexes require Elasticsearch 8.19")
    roles = {"exact": (exact_documents, manifest["totals"]["nonempty_columns"]),
             "catalog": (catalog_documents, manifest["totals"]["accepted_tables"])}
    names = {role: f"mentor-lexical-{name}-{role}" for role in roles}
    if any(client.indices.exists(index=index) for index in names.values()):
        raise FileExistsError("An index from an incomplete build exists; use a fresh generation name")
    identities = {}
    for role, (documents, expected) in roles.items():
        started = time.perf_counter()
        index = names[role]
        upload = f"3/3 Elasticsearch {role} - caricamento documenti"
        verify = f"3/3 Elasticsearch {role} - verifica documenti"
        if progress:
            progress(upload, 0, expected)
        client.indices.create(index=index, mappings=mapping(role, name, manifest["raw_sha256"]), settings={
            "number_of_shards": 1, "number_of_replicas": 0, "refresh_interval": "-1",
        })
        counters = {"bulk_calls": 0, "retries": 0, "documents": 0}
        with (path / f"{role}.errors.jsonl").open("x", encoding="utf-8") as errors:
            for batch in chunks(documents(path), max_docs, max_bytes):
                stats = send_bulk(client, index, [(oid, payload) for oid, _, payload in batch], errors)
                for key, amount in stats.items():
                    counters[key] += amount
                counters["documents"] += len(batch)
                if progress:
                    progress(upload, counters["documents"], expected)
        client.indices.put_settings(index=index, settings={"refresh_interval": None})
        require_complete(client.indices.refresh(index=index))
        client.indices.add_block(index=index, block="write")
        settings = client.indices.get_settings(index=index)[index]["settings"]["index"]
        identity = {"index": index, "uuid": settings["uuid"]}
        verify_role(client, manifest, role, identity)
        if (counters["documents"] != expected or checked_count(client, index, {"match_all": {}}) != expected
                or checked_count(client, index, {"exists": {"field": "_ignored"}})):
            raise ValueError(f"{role} index document count or ignored fields do not reconcile")
        # Compare every persisted document to the deterministic Parquet projection.
        verified = 0
        if progress:
            progress(verify, verified, expected)
        for batch in chunks(documents(path), min(256, max_docs), max_bytes):
            response = client.mget(index=index, ids=[oid for oid, _, _ in batch])
            actual = response.get("docs", [])
            if len(actual) != len(batch) or any(
                not hit.get("found") or hit["_id"] != oid or hit["_source"] != row
                for hit, (oid, row, _) in zip(actual, batch, strict=True)
            ):
                raise ValueError(f"{role} index payload reconciliation failed")
            verified += len(batch)
            if progress:
                progress(verify, verified, expected)
        if progress:
            progress("3/3 Elasticsearch", 0, None, f"Controlli finali: {role}")
        if role == "exact":
            identity["posting_probes"] = probe_postings(client, identity, path, page_size)
        stats = client.indices.stats(index=index, metric="store")
        require_complete(stats)
        identities[role] = identity | counters | {
            "store_bytes": stats["indices"][index]["primaries"]["store"]["size_in_bytes"],
            "seconds": time.perf_counter() - started,
        }
    write_json(saved_path, {"generation": name, "manifest_sha256": manifest_hash(path), "indexes": identities,
                           "build_options": {"max_docs": max_docs, "max_bytes": max_bytes,
                                             "probe_page_size": page_size}})
    if progress:
        progress("3/3 Elasticsearch", 1, 1, "Indici verificati")
    return identities


def manifest_hash(path):
    from src.data.pipeline import sha256_file
    return sha256_file(path / "manifest.json")


def load_indexes(path, manifest):
    saved = json.loads((path / INDEX_FILE).read_text(encoding="utf-8"))
    identities = saved["indexes"]
    if (saved["generation"] != manifest["generation"] or saved["manifest_sha256"] != manifest_hash(path)
            or set(identities) != {"exact", "catalog"}):
        raise ValueError("Index manifest is incompatible with the selected generation")
    for role, identity in identities.items():
        if identity["index"] != f"mentor-lexical-{path.name}-{role}":
            raise ValueError("Index name does not match the physical generation")
    return identities


class VerifiedSession:
    def __init__(self, session, store, deadline, batch_size=1):
        self.session = session
        self.store = store
        self.deadline = deadline
        self.batch_size = batch_size

    def matching_pages(self, values):
        yield from self._matching_pages(values)

    def weighted_matching_pages(self, values, weights):
        """Preserve which term contributed each hit, including batched probes."""
        yield from self._matching_pages(values, weights)

    def _matching_pages(self, values, weights=None):
        direct = []
        for value in values:
            if self.batch_size == 1 or encode(value)[1]:
                if direct:
                    yield from self.direct_pages(direct, weights)
                    direct.clear()
                for page in self.posting_pages(value):
                    yield page if weights is None else [(oid, weights[value]) for oid in page]
            else:
                direct.append(value)
                if len(direct) == self.batch_size:
                    yield from self.direct_pages(direct, weights)
                    direct.clear()
        if direct:
            yield from self.direct_pages(direct, weights)

    def direct_pages(self, values, weights=None):
        terms = [encode(value)[0] for value in values]
        expected = [self.store.frequency(value) for value in values]
        observed = [0 for _ in terms]
        for page in self.session.named_posting_pages(terms):
            self.check_deadline()
            contributions = []
            for oid, indexes in page:
                if not indexes or len(set(indexes)) != len(indexes) or any(
                    not 0 <= index < len(terms) for index in indexes
                ):
                    raise RuntimeError("Invalid exact matches in batched posting")
                for index in sorted(indexes):
                    observed[index] += 1
                    contributions.append(oid if weights is None else (oid, weights[values[index]]))
            yield contributions
        self.check_deadline()
        if observed != expected:
            raise RuntimeError("Batched posting counts and snapshot frequencies disagree")

    def posting_pages(self, value):
        term, digest = encode(value)
        expected = self.store.frequency(value)
        observed = 0
        for page in self.session.posting_pages(term):
            self.check_deadline()
            if digest:
                page = self.store.filter_value(page, value)
            observed += len(page)
            if page:
                yield page
        self.check_deadline()
        if observed != expected:
            raise RuntimeError("Posting count and snapshot frequency disagree")

    def check_deadline(self):
        if time.monotonic() >= self.deadline:
            raise TimeoutError("Exact search deadline exceeded")

    def metadata(self, column_ids):
        self.check_deadline()
        return {oid: self.store.column(oid) for oid in column_ids}


class VerifiedBackend:
    def __init__(self, client, identity, store, *, page_size=4000, timeout=30, batch_size=1):
        if type(batch_size) is not int or not 1 <= batch_size <= 16:
            raise ValueError("Exact batch size must be 1..16")
        self.backend = ElasticBackend(client, identity["index"], page_size=page_size)
        self.store = store
        self.timeout = timeout
        self.batch_size = batch_size

    def frequencies(self, terms):
        return self.store.query_frequencies(terms)

    @contextmanager
    def snapshot(self, metrics):
        deadline = time.monotonic() + self.timeout
        with self.backend.snapshot(metrics) as session:
            session.deadline = deadline
            yield VerifiedSession(session, self.store, deadline, self.batch_size)
