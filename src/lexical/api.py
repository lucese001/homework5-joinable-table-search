"""Local HTTP interface for the lexical Explorer."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict
from functools import lru_cache
from itertools import islice
import json
import logging
import os
from pathlib import Path
import sqlite3
from threading import BoundedSemaphore, RLock
import time

from elasticsearch import ApiError, TransportError
import httpx
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse
from starlette.routing import Route

from src.clustering.artifact import (IncompatibleClusters, PAGE_SIZE as CLUSTER_PAGE_SIZE, StaleClusters,
                                     VIEWS as CLUSTER_VIEWS, locate_table, open_map, read_coverage, read_detail, read_overview,
                                     read_table)
from src.data.preprocessing import normalize_value
from src.data.pipeline import sha256_file
from src.index.identity import assert_identity, client_for
from src.index.postings import require_complete
from src.lexical.generation import generation_path, read_manifest
from src.lexical.indexes import INDEX_FILE, load_indexes, TEXT_FIELDS, VerifiedBackend, verify_role
from src.lexical.metadata_graph import article_tables, IncompatibleGraph, identity as graph_identity, neighborhood, open_graph, rerank
from src.lexical.store import IncompatibleStore, join_preview, Store
from src.lexical.table_matches import rank_tables
from src.search.mergelist import search
from src.semantic.embedding_batches import load_json
from src.semantic.openai_embeddings import OpenAI, api_key
from src.semantic import vector_index

LOG = logging.getLogger(__name__)
API_VERSION = 2
SERVICE_VERSION = 12
MAX_MATCH_COLUMNS = 32
FEATURED_TABLES = ("5a70d850c868a712fd79bb18", "5a708aebc868a712fd72aed5", "5a708b2cc868a712fd72b2de")
RECOVERY = {
    "browse": ("Generazione locale e artefatti del catalogo", "Attiva una generazione verificata.",
               "Verifica il manifest e gli artefatti della generazione.", "Verifica l’accesso agli artefatti locali e riprova."),
    "lexical": ("Indice Elasticsearch del catalogo", "Prepara o ripristina l’indice testuale della generazione.",
                "Verifica identità e mapping dell’indice testuale.", "Verifica la connessione a Elasticsearch e riprova."),
    "exact": ("Indice Elasticsearch delle colonne", "Prepara o ripristina l’indice esatto della generazione.",
              "Verifica identità e mapping dell’indice esatto.", "Verifica la connessione a Elasticsearch e riprova."),
    "preview": ("Celle e metadati dello snapshot", "Ripristina gli artefatti del catalogo attivo.",
                "Verifica manifest, celle e metadati della generazione.", "Verifica l’accesso alle celle locali e riprova."),
    "kg": ("Grafo dei metadati dello snapshot", "Esegui python -m src.lexical build-kg <GENERAZIONE>.",
           "Rigenera il grafo per lo snapshot attivo.", "Verifica l’accesso al grafo locale e riprova."),
    "hybrid": ("Indice testuale, indice semantico delle tabelle e chiave OpenAI",
               "Verifica gli indici della generazione attiva.", "Verifica manifest e identità degli indici.",
               "Verifica Elasticsearch e OPENAI_API_KEY."),
    "semantic_text": ("Indice semantico delle tabelle e chiave OpenAI",
                      "Verifica la pubblicazione degli embedding delle tabelle.",
                      "Verifica manifest e identità dell’indice delle tabelle.", "Verifica Elasticsearch e OPENAI_API_KEY."),
    "semantic": ("Indici semantici dello snapshot", "Genera gli embedding della generazione attiva.",
                 "Verifica manifest e identità degli indici semantici.", "Verifica la connessione a Elasticsearch."),
}


class Problem(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code = status, code


class Snapshot:
    def __init__(self, path, _manifest_stamp):
        self.path = path
        self.manifest = read_manifest(path)
        self.manifest_sha256 = sha256_file(path / "manifest.json")
        self.graph_identity = graph_identity(path, self.manifest)
        self.store = Store(path)
        self.lock = RLock()
        self.checked = {}
        self.indexes_stamp = None
        self.identities = {}

    def index_state(self, client, role):
        with self.lock:
            try:
                info = (self.path / INDEX_FILE).stat()
                stamp = (info.st_mtime_ns, info.st_size)
                if stamp != self.indexes_stamp:
                    self.identities = load_indexes(self.path, self.manifest)
                    self.indexes_stamp = stamp
                    self.checked.clear()
            except FileNotFoundError:
                self.indexes_stamp = None
                return "missing", None
            except (ValueError, KeyError, TypeError):
                return "incompatible", None
            except OSError:
                return "unavailable", None
            identity = self.identities[role]
            if role in self.checked and time.monotonic() - self.checked[role][0] < 5:
                return self.checked[role][1], identity
            try:
                verify_role(client.options(request_timeout=2, max_retries=0), self.manifest, role, identity)
            except (ValueError, KeyError):
                state = "incompatible"
            except ApiError as error:
                state = "missing" if error.status_code == 404 else "unavailable"
            except (TransportError, OSError):
                state = "unavailable"
            else:
                state = "ready"
            self.checked[role] = (time.monotonic(), state)
            return state, identity

    def graph(self):
        return open_graph(self.path, self.graph_identity)

    def graph_state(self):
        try:
            with self.graph():
                return "ready"
        except (FileNotFoundError, IncompatibleGraph, OSError, sqlite3.Error) as error:
            return graph_error_state(error)


def graph_error_state(error):
    if isinstance(error, FileNotFoundError):
        return "missing"
    if isinstance(error, IncompatibleGraph):
        return "incompatible"
    return "unavailable"


class Explorer:
    def __init__(self, root, client, page_size, timeout, batch_size, *, match_batch_size=None):
        self.root, self.client, self.page_size, self.timeout = root, client, page_size, timeout
        self.batch_size = batch_size
        self.match_batch_size = batch_size if match_batch_size is None else match_batch_size
        self.exact_slots = BoundedSemaphore(2)
        self.semantic_slots = BoundedSemaphore(4)
        self.open_snapshot = lru_cache(maxsize=2)(Snapshot)

    def active_generation(self):
        try:
            name = json.loads((self.root / "active.json").read_text(encoding="utf-8"))["generation"]
            return generation_path(self.root, name)
        except FileNotFoundError as error:
            raise Problem(503, "missing", "Attivare una generazione del catalogo.") from error
        except (ValueError, KeyError, TypeError) as error:
            raise Problem(503, "incompatible", "Verificare il manifest della generazione attiva.") from error
        except OSError as error:
            raise Problem(503, "unavailable", "Verificare l’accesso alla generazione attiva.") from error

    def snapshot(self):
        path = self.active_generation()
        try:
            info = (path / "manifest.json").stat()
            return self.open_snapshot(path, (info.st_mtime_ns, info.st_size))
        except FileNotFoundError as error:
            raise Problem(503, "missing", "Ripristinare il manifest o gli artefatti del catalogo.") from error
        except (ValueError, KeyError, TypeError) as error:
            raise Problem(503, "incompatible", "Verificare il manifest e gli artefatti della generazione attiva.") from error
        except OSError as error:
            raise Problem(503, "unavailable", "Verificare l’accesso agli artefatti del catalogo.") from error

    def status(self):
        snapshot = None
        action = None
        try:
            snapshot = self.snapshot()
            read_manifest(snapshot.path)
            snapshot.store.sql("SELECT table_id FROM catalog LIMIT 1")
            snapshot.store.sql("SELECT row_group FROM cell_groups LIMIT 1")
        except Problem as error:
            state, action = error.code, str(error)
        except FileNotFoundError:
            state = "missing"
        except (ValueError, KeyError, TypeError, sqlite3.DatabaseError):
            state = "incompatible"
        except OSError:
            state = "unavailable"
        else:
            state = "ready"
        capabilities = dict.fromkeys(RECOVERY, state)
        semantic = {}
        clustering = {view: {"state": state} for view in CLUSTER_VIEWS}
        if state == "ready":
            capabilities.update(lexical=snapshot.index_state(self.client, "catalog")[0],
                                exact=snapshot.index_state(self.client, "exact")[0], kg=snapshot.graph_state())
            semantic_state, publication = self.semantic_state(snapshot)
            table_state = semantic_state
            if semantic_state != "ready":
                table_state, publication = self.semantic_state(snapshot, roles=("tables",))
            if table_state == "ready" and not api_key():
                table_state = "unavailable"
            capabilities.update(semantic=semantic_state, semantic_text=table_state,
                                hybrid=capabilities["lexical"] if table_state == "ready" else table_state)
            semantic = self.embedding_status(snapshot, publication)
            clustering = {view: self.clustering_status(snapshot, view) for view in CLUSTER_VIEWS}
        payload = {"api_version": API_VERSION, "snapshot": None, "capabilities": capabilities,
                   "embeddings": semantic, "clustering": clustering, "capability_details": {
                role: {"prerequisite": RECOVERY[role][0], "action": recovery(role, value)}
                for role, value in capabilities.items()}}
        if state != "ready":
            return payload | {"action": action or recovery("browse", state)}
        return payload | {"snapshot": snapshot.manifest["generation"], "scope": snapshot.manifest["input"]["scope"]}

    def clustering_status(self, snapshot, view):
        try:
            with open_map(snapshot.path, snapshot.manifest_sha256, view) as (db, _):
                coverage = read_coverage(db)
        except FileNotFoundError:
            return {"state": "missing"}
        except (ValueError, KeyError, TypeError, sqlite3.DatabaseError):
            return {"state": "incompatible"}
        except OSError:
            return {"state": "unavailable"}
        return {"state": "ready", "coverage": coverage | {
            "catalog_tables": snapshot.manifest["totals"]["accepted_tables"]}}

    def semantic_directory(self, snapshot):
        return vector_index.directory(self.root, snapshot.manifest["generation"])

    def semantic_state(self, snapshot, *, roles=vector_index.ROLES):
        try:
            publication = vector_index.load_publication(self.semantic_directory(snapshot), snapshot.manifest["generation"],
                                                        snapshot.manifest_sha256)
            vector_index.verify(self.client.options(request_timeout=3, max_retries=0),
                                publication["identity"], publication["indexes"], roles=roles)
        except FileNotFoundError:
            return "missing", None
        except (ValueError, KeyError, TypeError):
            return "incompatible", None
        except ApiError as error:
            return ("missing" if error.status_code == 404 else "unavailable"), None
        except (TransportError, OSError):
            return "unavailable", None
        return "ready", publication

    def embedding_status(self, snapshot, publication):
        path = self.semantic_directory(snapshot)
        summaries = {}
        if publication:
            summaries["coverage"] = publication["coverage"]
            summaries["counts"] = publication["counts"]
        try:
            progress = load_json(path / vector_index.PROGRESS)
            if progress["snapshot_sha256"] == snapshot.manifest_sha256:
                summaries["progress"] = progress
                summaries.setdefault("coverage", progress["coverage"])
        except (OSError, KeyError, ValueError, TypeError):
            pass
        if "coverage" not in summaries:
            try:
                report = load_json(path / "report.json")
                if report["identity"]["snapshot"] == snapshot.manifest_sha256:
                    summaries["coverage"] = {"catalog_tables": report["corpus_tables"], "profiled_tables": report["valid"],
                                             "skipped_tables": report["skipped"], "pending_tables": len(report["missing_ids"])}
            except (OSError, KeyError, ValueError, TypeError):
                pass
        return summaries

    def text_candidates(self, snapshot, query, window):
        state, publication = self.semantic_state(snapshot, roles=("tables",))
        if state != "ready":
            raise Problem(503, state, recovery("semantic_text", state))
        key = api_key()
        if not key:
            raise Problem(503, "unavailable", "Configura OPENAI_API_KEY per cercare per significato.")
        try:
            with OpenAI(key, timeout=12) as provider:
                vector = provider.embed(query)
        except (httpx.HTTPError, RuntimeError, ValueError) as error:
            raise Problem(503, "unavailable", "OpenAI non ha restituito l’embedding della ricerca.") from error
        index = publication["indexes"]["tables"]
        try:
            hits = vector_index.vector_hits(self.client, index, vector, window)
            self.assert_current(index)
        except (ApiError, TransportError, TimeoutError, OSError, RuntimeError) as error:
            raise Problem(503, "unavailable", "Elasticsearch non ha completato la ricerca per significato.") from error
        if any(hit["_id"] != hit["_source"].get("table_id") for hit in hits):
            raise Problem(503, "incompatible", "L’indice semantico contiene riferimenti a tabelle incompatibili.")
        return hits, publication["coverage"]

    def text_discovery(self, snapshot, query, limit, *, mode, stats):
        started = time.perf_counter()
        window = vector_index.candidate_window(limit)
        try:
            with self.semantic_slot():
                vector, coverage = self.text_candidates(snapshot, query, window)
        except Problem as error:
            if mode != "hybrid" or error.status != 503:
                raise
            return self.home(snapshot, query, limit, kg=False, stats=stats) | {
                "effective_mode": "catalog", "fallback": {"code": error.code, "message": str(error)},
                "elapsed_ms": (time.perf_counter() - started) * 1000,
            }

        catalog = {}
        if mode == "hybrid":
            result = self.catalog_hits(snapshot, query, window, article_boost=stats, count=False)
            catalog = {hit["_id"]: hit for hit in result["hits"]["hits"]}
        lexical = [hit | {"_source": {"table_id": oid}} for oid, hit in catalog.items()]
        ranking = vector_index.rrf(lexical, vector)
        items = []
        for rank, item in enumerate(ranking[:limit], 1):
            document = item.pop("document")
            oid = document["table_id"]
            items.append(summary(snapshot.store, snapshot.store.table(oid)) | {
                "profile": semantic_profile(document), "signals": item, "rank": rank,
                "evidence": catalog.get(oid, {}).get("highlight", {}),
            })
        return {"items": items, "source": None, "coverage": coverage, "ranked_window": len(ranking),
                "effective_mode": mode, "elapsed_ms": (time.perf_counter() - started) * 1000}

    def semantic_search(self, snapshot, fields, action):
        started = time.perf_counter()
        limit = integer(fields.get("limit", 12), 1, 25)
        state, publication = self.semantic_state(snapshot)
        if state != "ready":
            raise Problem(503, state, recovery("semantic", state))
        indexes = publication["indexes"]
        store = snapshot.store
        joinable = action == "semantic/join"
        has_column = "column_id" in fields
        if has_column == ("table_id" in fields) or (joinable and not has_column):
            raise ValueError("Indica una sola sorgente. Per il join serve una colonna.")
        if has_column:
            identifier = string(fields["column_id"], "column_id")
            column = store.column(identifier)
            source_table, role = column["table_id"], "columns"
            if joinable and not column["distinct_count"]:
                raise Problem(422, "empty_column", "Seleziona una colonna con valori validi per il join.")
            reference = {"column": public_column(column)}
        else:
            identifier = string(fields["table_id"], "table_id")
            source_table, role = identifier, "tables"
            reference = {}
        reference["table"] = summary(store, store.table(source_table))
        source = vector_index.source_vector(self.client, indexes[role]["index"], identifier)
        if source is None:
            raise Problem(422, "unprofiled", "La sorgente non ha un profilo indicizzato per questa generazione.")
        document, vector = source
        if document["table_id"] != source_table:
            raise IncompatibleStore("Il vettore sorgente appartiene a un’altra tabella.")
        reference["profile"] = semantic_profile(document)
        searchable = ("header", "label") if has_column else ("title", "description")
        text = " ".join(dict.fromkeys(document[key] for key in searchable if document.get(key)))[:500]
        ranking = vector_index.retrieve(self.client, indexes[role], role, text, vector, limit,
                                        source_table=source_table, joinable=joinable)
        self.assert_current(indexes[role])
        items = []
        seen = set()
        candidates = store.columns_by_id(item["document"]["column_id"] for item in ranking) if role == "columns" else {}
        for item in ranking:
            document = item.pop("document")
            oid = document["table_id"]
            if not joinable and oid in seen:
                continue
            seen.add(oid)
            record = summary(store, store.table(oid)) | {"profile": semantic_profile(document),
                                                         "signals": item, "rank": len(items) + 1}
            if role == "columns":
                column = candidates[document["column_id"]]
                if column["table_id"] != oid:
                    raise IncompatibleStore("La colonna semantica appartiene a un’altra tabella.")
                record["column"] = public_column(column)
            items.append(record)
            if len(items) == limit:
                break
        return {"items": items, "source": reference, "coverage": publication["coverage"], "ranked_window": len(ranking),
                "elapsed_ms": (time.perf_counter() - started) * 1000}

    def identity(self, snapshot, role):
        state, identity = snapshot.index_state(self.client, role)
        if state != "ready":
            raise Problem(503, state, recovery("lexical" if role == "catalog" else role, state))
        self.assert_current(identity)
        return identity

    def assert_current(self, identity):
        try:
            assert_identity(self.client, identity)
        except ValueError as error:
            raise Problem(503, "incompatible", "L’identità dell’indice è cambiata.") from error

    def home(self, snapshot, query, limit, *, kg=True, stats=False):
        started = time.perf_counter()
        store = snapshot.store
        if not query:
            if not stats:
                return {"items": [summary(store, table) for table in store.shortcuts(limit)]}
            pool = []
            for oid in FEATURED_TABLES:
                try:
                    pool.append(store.table(oid))
                except KeyError:
                    continue
            shortcuts = store.shortcuts(max(200, limit))
            seen = set()
            for table in shortcuts:
                label = table["reference_context"] or table["source"] or table["table_id"]
                if label not in seen and 2 <= table["column_count"] <= 16 and table["row_count"] >= 4:
                    pool.append(table)
                    seen.add(label)
            pool.extend(shortcuts)
            featured = list({table["table_id"]: table for table in pool}.values())[:limit]
            return {"items": [summary(store, table) for table in featured]}
        graph_state = snapshot.graph_state() if kg else "disabled"
        size = vector_index.candidate_window(limit) if graph_state == "ready" else limit
        result = self.catalog_hits(snapshot, query, size, article_boost=stats, count=stats)
        hits = {hit["_id"]: hit for hit in result["hits"]["hits"]}
        ranking = [(oid, None) for oid in hits]
        if graph_state == "ready":
            try:
                with snapshot.graph() as graph:
                    ranking = rerank(graph, [(oid, hit["_score"]) for oid, hit in hits.items()])
            except (FileNotFoundError, IncompatibleGraph, OSError, sqlite3.Error) as error:
                graph_state = graph_error_state(error)
        items = []
        for oid, explanation in ranking[:limit]:
            item = summary(store, store.table(oid)) | {"evidence": hits[oid].get("highlight", {})}
            if explanation is not None:
                item["kg"] = explanation
            items.append(item)
        payload = {"items": items, "kg": graph_state}
        if stats:
            total = result["hits"]["total"]
            if total["relation"] != "eq":
                raise RuntimeError("Incomplete catalog hit count")
            payload.update(total=total["value"], elapsed_ms=(time.perf_counter() - started) * 1000)
        return payload

    def catalog_hits(self, snapshot, query, size, *, article_boost, count):
        identity = self.identity(snapshot, "catalog")
        text_query = {"multi_match": {"query": query, "fields": ["title^3", "headers^2", "context", "source"]}}
        # Mentor's reference context often stores the article name as one underscore-delimited token.
        article_name = "_".join(query.replace("_", " ").split())
        if article_boost and article_name != query:
            text_query = {"bool": {"should": [text_query, {"match_phrase": {
                "context": {"query": article_name, "boost": 5}}}], "minimum_should_match": 1}}
        result = self.client.search(
            index=identity["index"], allow_partial_search_results=False, size=size, track_total_hits=count,
            source=False, sort=[{"_score": "desc"}, {"table_id": "asc"}],
            query=text_query,
            highlight={"encoder": "html", "fields": {
                field: {"number_of_fragments": 1, "fragment_size": 160} for field in TEXT_FIELDS}},
        )
        require_complete(result)
        self.assert_current(identity)
        return result

    def matches(self, snapshot, body):
        started = time.perf_counter()
        store = snapshot.store
        limit = integer(body.get("limit", 12), 1, 50)
        selection = body.get("selections")
        if not isinstance(selection, list) or not 1 <= len(selection) <= MAX_MATCH_COLUMNS:
            raise ValueError("Specificare le tabelle e le colonne della query.")
        sources = {}
        query_columns = []
        skipped = 0
        for group in selection:
            if not isinstance(group, dict):
                raise ValueError("Selezione di tabella non valida.")
            oid = string(group.get("table_id"), "table_id")
            if oid in sources:
                raise ValueError("Raggruppare le colonne per tabella sorgente.")
            table = store.table(oid)
            if group.get("all") is True and "columns" not in group:
                eligible = store.searchable_count(oid)
                excluded = group.get("exclude", [])
                if not isinstance(excluded, list) or len(excluded) > eligible:
                    raise ValueError("Elenco delle colonne escluse non valido.")
                excluded = {string(value, "column_id") for value in excluded}
                removed = store.columns_by_id(excluded) if excluded else {}
                if (len(removed) != len(excluded) or any(row["table_id"] != oid or not row["distinct_count"]
                                                         for row in removed.values())):
                    raise ValueError("Una colonna esclusa non appartiene alla selezione.")
                if len(query_columns) + eligible - len(excluded) > MAX_MATCH_COLUMNS:
                    raise Problem(422, "selection_limit", "Seleziona al massimo 32 colonne con dati.")
                columns = [row for row in store.searchable(oid, MAX_MATCH_COLUMNS + len(excluded))
                           if row["column_id"] not in excluded]
                skipped += table["column_count"] - eligible
            else:
                ids = group.get("columns")
                if not isinstance(ids, list) or not 1 <= len(ids) <= MAX_MATCH_COLUMNS:
                    raise ValueError("Specificare da 1 a 32 colonne per tabella.")
                ids = list(dict.fromkeys(string(value, "column_id") for value in ids))
                found = store.columns_by_id(ids)
                columns = [found[column_id] for column_id in ids]
                if any(column["table_id"] != oid for column in columns):
                    raise ValueError("Una colonna non appartiene alla tabella selezionata.")
                valid = [col for col in columns if col["distinct_count"] > 0]
                skipped += len(columns) - len(valid)
                columns = valid
            sources[oid] = {"table": summary(store, table), "columns": [public_column(col) for col in columns]}
            query_columns.extend(columns)
            if len(query_columns) > MAX_MATCH_COLUMNS:
                raise Problem(422, "selection_limit", "Seleziona al massimo 32 colonne con dati.")
        if not query_columns:
            raise Problem(422, "empty_column", "Seleziona almeno una colonna con valori validi.")

        identity = self.identity(snapshot, "exact")
        backend = VerifiedBackend(self.client, identity, store, page_size=self.page_size,
                                  timeout=self.timeout, batch_size=self.match_batch_size)
        values = [store.distinct(column) for column in query_columns]
        total, winners = rank_tables(backend, values, sources, limit)
        self.assert_current(identity)
        items = []
        target_columns = store.columns_by_id(column_id for _, _, best in winners for column_id, _ in best.values())
        source_headers = sorted({header for col in query_columns if (header := normalize_value(col["header"]))})
        for rank, (oid, coverage, best) in enumerate(winners, 1):
            matches = []
            for index, (column_id, overlap) in best.items():
                source = query_columns[index]
                target = target_columns[column_id]
                if target["table_id"] != oid:
                    raise RuntimeError("Column identity and catalog disagree")
                matches.append({"source_table_id": source["table_id"], "source": public_column(source),
                                "target": public_column(target), "overlap": overlap,
                                "query_distinct": len(values[index])})
            header_hints = []
            if source_headers:
                marks = ",".join("?" for _ in source_headers)
                hints = store.sql(f"""SELECT column_index, header FROM columns WHERE table_id = ?
                                     AND trim(header) IN ({marks}) ORDER BY column_index LIMIT 32""", (oid, *source_headers))
                header_hints = [hint | {"header": excerpt(hint["header"], 240)} for hint in hints]
            items.append(summary(store, store.table(oid)) | {"rank": rank, "coverage": coverage,
                         "matches": matches, "header_hints": header_hints})
        return {"items": items, "query": [source for source in sources.values() if source["columns"]],
                "query_columns": len(query_columns), "skipped_columns": skipped, "total": total,
                "elapsed_ms": (time.perf_counter() - started) * 1000}

    def graph(self, snapshot, action, fields):
        store = snapshot.store
        try:
            with snapshot.graph() as graph:
                if action == "graph":
                    oid = string(fields.get("table_id"), "table_id")
                    table = store.table(oid)
                    payload = neighborhood(graph, oid, include_headers=fields.get("headers") == "true")
                    payload["table"] = summary(store, table)
                    payload["peers"] = [summary(store, store.table(peer)) for peer in payload["peers"]]
                else:
                    article = string(fields.get("article"), "article")
                    offset = integer(fields.get("offset", "0"), 0, 100000)
                    payload = article_tables(graph, article, offset, 12)
                    payload["items"] = [summary(store, store.table(peer)) for peer in payload["items"]]
        except (FileNotFoundError, IncompatibleGraph, OSError, sqlite3.Error) as error:
            raise Problem(503, graph_error_state(error), "Grafo indisponibile per questa generazione.") from error
        return payload

    def exact(self, snapshot, body):
        started = time.perf_counter()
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
            items.append(asdict(hit) | {"table_label": title(table), "table": summary(store, table),
                                       "column_index": metadata["column_index"],
                                       "header": excerpt(hit.header, 240), "source": excerpt(hit.source, 240),
                                       "shared": [excerpt(value, 240) for value in shared[:5]],
                                       "missing": [excerpt(value, 240) for value in islice(missing, 5)]})
        source = store.table(column["table_id"])
        return {"items": items, "query_distinct": len(values), "metrics": result.metrics.to_dict(),
                "query": [{"table": summary(store, source), "columns": [public_column(column)]}],
                "query_columns": 1, "skipped_columns": 0, "total": result.metrics.candidate_count,
                "elapsed_ms": (time.perf_counter() - started) * 1000}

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
            kg = fields.get("kg", "true")
            if kg not in ("true", "false"):
                raise ValueError("Il parametro kg accetta true o false.")
            mode = fields.get("mode", "catalog")
            if mode not in ("catalog", "hybrid", "semantic"):
                raise ValueError("Modalità di ricerca sconosciuta.")
            q = q.strip()
            limit = integer(fields.get("limit", 12), 1, 25)
            stats = fields.get("stats") == "true"
            if q and mode != "catalog":
                payload = self.text_discovery(snapshot, q, limit, mode=mode, stats=stats)
            else:
                payload = self.home(snapshot, q, limit, kg=kg == "true", stats=stats)
        elif action in {"semantic/similar", "semantic/join"}:
            with self.semantic_slot():
                payload = self.semantic_search(snapshot, fields, action)
        elif action in {"table", "viewport"}:
            table = store.table(string(fields.get("table_id"), "table_id"))
            start = integer(fields.get("column_offset", "0"), 0, table["column_count"])
            size = integer(fields.get("column_limit", "12"), 1, 50)
            if "column_indexes" in fields:
                indexes = fields["column_indexes"].split(",")
                if len(indexes) > 50:
                    raise ValueError("Una finestra accetta fino a 50 colonne.")
                indexes = list(dict.fromkeys(integer(index, 0, table["column_count"] - 1) for index in indexes))
                headers = [public_column(row) for row in store.projected_headers(table["table_id"], indexes)]
            else:
                headers = display_headers(store, table["table_id"], start, size)
            payload = {"table": table | {"label": title(table),
                                         "source": excerpt(table["source"], 500),
                                         "reference_context": excerpt(table["reference_context"], 500)},
                       "columns": headers}
            if action == "table":
                payload["table"].update(searchable_count=store.searchable_count(table["table_id"]),
                                        data_row_count=store.data_row_count(table))
            else:
                row = integer(fields.get("row_offset", "0"), 0, table["row_count"])
                rows = integer(fields.get("row_limit", "25"), 1, 100)
                columns = [col["column_index"] for col in headers]
                if fields.get("data_rows") == "true":
                    row, count, indexes, cells = store.data_window(table, row, rows, columns)
                    stop = row + len(indexes)
                    payload["table"]["data_row_count"] = count
                    payload["row_indexes"] = indexes
                else:
                    stop = min(table["row_count"], row + rows)
                    cells = store.cells(table["table_id"], row, stop, columns)
                if fields.get("full_text") != "true":
                    for cell in cells:
                        cell["text"] = excerpt(cell["text"], 500)
                payload.update(row_offset=row, row_stop=stop, cells=cells)
        elif action in {"graph", "graph/article"}:
            payload = self.graph(snapshot, action, fields)
        elif action in {"clusters", "clusters/detail", "clusters/table", "clusters/locate"}:
            payload = self.clusters(snapshot, action, fields)
        elif action == "matches/evidence":
            source = store.column(string(fields.get("source_column_id"), "source_column_id"))
            target = store.column(string(fields.get("target_column_id"), "target_column_id"))
            if not self.exact_slots.acquire(blocking=False):
                raise Problem(503, "busy", "Verifica dei valori occupata. Riprovare.")
            try:
                values, candidate = store.distinct(source), set(store.distinct(target))
                payload = {"shared": [excerpt(value, 240) for value in islice((v for v in values if v in candidate), 5)],
                           "missing": [excerpt(value, 240) for value in islice((v for v in values if v not in candidate), 5)]}
                if fields.get("counts") == "true":
                    payload.update(overlap=sum(value in candidate for value in values),
                                   source_distinct=len(values), target_distinct=len(candidate))
            finally:
                self.exact_slots.release()
        elif action in {"exact", "matches"}:
            if not self.exact_slots.acquire(blocking=False):
                raise Problem(503, "busy", "Ricerca esatta occupata. Riprovare.")
            try:
                payload = self.exact(snapshot, fields) if action == "exact" else self.matches(snapshot, fields)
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
        try:
            active = self.active_generation()
        except Problem:
            active = None
        if active != snapshot.path:
            raise Problem(409, "stale_snapshot", "Il catalogo è cambiato. Ricaricare e riconfermare la selezione.")
        return payload | {"snapshot": generation}

    def clusters(self, snapshot, action, fields):
        view = fields.get("view")
        if view not in CLUSTER_VIEWS or (action in {"clusters/table", "clusters/locate"} and view != "embedding"):
            raise ValueError("Vista Cluster non valida.")
        offset = integer(fields.get("offset", 0), 0, 2_147_483_647)
        build = string(fields.get("build"), "build") if action != "clusters" or offset or "build" in fields else None
        limit = (integer(fields.get("limit", CLUSTER_PAGE_SIZE), 1, CLUSTER_PAGE_SIZE)
                 if action == "clusters" else CLUSTER_PAGE_SIZE)
        try:
            with open_map(snapshot.path, snapshot.manifest_sha256, view, build) as (db, current):
                if action == "clusters":
                    payload = read_overview(db, offset, limit)
                elif action == "clusters/locate":
                    from src.clustering.hierarchy import locate_child, open_hierarchy

                    table = string(fields.get("table_id"), "table_id")
                    payload = locate_table(db, table)
                    if payload["cluster"] is not None:
                        with open_hierarchy(snapshot.path, current) as (hierarchy, version):
                            payload |= {"child": locate_child(hierarchy, payload["cluster"]["id"], table),
                                        "hierarchy": version}
                else:
                    cluster = string(fields.get("cluster"), "cluster")
                    if action == "clusters/detail" and view == "embedding":
                        from src.clustering.hierarchy import child_detail, children, open_hierarchy

                        child = string(fields["child"], "child") if "child" in fields else None
                        revision = string(fields["hierarchy"], "hierarchy") if "hierarchy" in fields else None
                        if child and not revision:
                            raise ValueError("Specificare la revisione dei sottocluster.")
                        with open_hierarchy(snapshot.path, current, revision) as (hierarchy, version):
                            if child:
                                payload = child_detail(hierarchy, cluster, child, offset) | {"hierarchy": version}
                            else:
                                payload = read_detail(db, cluster, offset)
                                if hierarchy is not None:
                                    payload |= {"children": children(hierarchy, cluster), "hierarchy": version}
                    elif action == "clusters/detail":
                        payload = read_detail(db, cluster, offset)
                    else:
                        payload = read_table(db, cluster, string(fields.get("table_id"), "table_id"), offset)
        except KeyError as error:
            raise Problem(404, "not_found", "Elemento assente dalla mappa Cluster.") from error
        except FileNotFoundError as error:
            raise Problem(503, "missing", "La vista non è ancora disponibile. Genera una mappa Cluster.") from error
        except IncompatibleClusters as error:
            raise Problem(503, "incompatible", str(error)) from error
        except StaleClusters as error:
            raise Problem(409, "stale_clusters", str(error)) from error
        return payload | {"build": current, "view": view, "offset": offset, "page_size": limit}

    @contextmanager
    def semantic_slot(self):
        if not self.semantic_slots.acquire(blocking=False):
            raise Problem(503, "busy", "Ricerca semantica occupata. Riprovare.")
        try:
            yield
        finally:
            self.semantic_slots.release()


def recovery(role, state):
    return None if state == "ready" else RECOVERY[role][("missing", "incompatible", "unavailable").index(state) + 1]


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


def public_column(column):
    return {key: column[key] for key in ("column_id", "column_index", "distinct_count")} | {
        "header": excerpt(column["header"], 240)}


def semantic_profile(document):
    return {key: excerpt(document[key], 500) for key in ("description", "label", "type", "origin")
            if document.get(key)}


def summary(store, table):
    return {"table_id": table["table_id"], "label": title(table), "row_count": table["row_count"],
            "data_row_count": store.data_row_count(table),
            "column_count": table["column_count"], "columns": display_headers(store, table["table_id"], 0, 6)}


def create_app(root, url="http://127.0.0.1:9200", *, client=None, page_size=4000, timeout=30, batch_size=1,
               match_batch_size=None):
    explorer = Explorer(root, client if client is not None else client_for(url, timeout),
                        page_size, timeout, batch_size, match_batch_size=match_batch_size)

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
        except IncompatibleStore as error:
            LOG.warning("Explorer artifact mismatch: %s", error)
            return JSONResponse({"code": "incompatible", "message": "Verifica gli artefatti della generazione."},
                                status_code=503)
        except ValueError as error:
            return JSONResponse({"code": "invalid_request", "message": str(error)}, status_code=422)
        except (ApiError, TransportError, TimeoutError, OSError, RuntimeError, sqlite3.Error) as error:
            LOG.warning("Explorer request failed: %s", error)
            return JSONResponse({"code": "interrupted", "message": "Operazione interrotta. Riprovare."},
                                status_code=503)

    get = [Route(f"/{action}", dispatch, methods=["GET"]) for action in
           ("status", "home", "table", "viewport", "graph", "graph/article", "matches/evidence",
            "semantic/similar", "semantic/join", "clusters", "clusters/detail", "clusters/table", "clusters/locate")]
    post = [Route(f"/{action}", dispatch, methods=["POST"]) for action in ("exact", "preview", "matches")]
    async def health(request):
        return JSONResponse({"service_version": SERVICE_VERSION, "api_version": API_VERSION,
                             "root": str(root.resolve()), "elastic_url": url.rstrip("/")})

    return Starlette(routes=get + post + [Route("/health", health)])


def app():
    return create_app(Path(os.environ.get("MENTOR_LEXICAL_ROOT", "data/processed/lexical")),
                      os.environ.get("MENTOR_ELASTIC_URL", "http://127.0.0.1:9200"),
                      page_size=int(os.environ.get("MENTOR_POSTING_PAGE_SIZE", "1000")),
                      batch_size=int(os.environ.get("MENTOR_POSTING_BATCH_SIZE", "1")),
                      match_batch_size=int(os.environ.get("MENTOR_MATCH_BATCH_SIZE", "8")))

