"""Publish and query physical Elasticsearch indexes for one verified snapshot."""

import math
import re
from uuid import uuid4

from elasticsearch.helpers import streaming_bulk
import pyarrow.parquet as pq

from src.index.identity import assert_identity
from src.index.postings import require_complete
from src.semantic.descriptions import atomic_json
from src.semantic.embedding_batches import fragments, load_json
from src.semantic.embedding_inputs import DIMENSIONS, MODEL, REPRESENTATION, VECTOR

ROLES = ("tables", "columns")
PUBLICATION = "embeddings.json"
PROGRESS = "embedding-progress.json"
INDEX_VERSION = "mentor-semantic-index-v1"
TABLE_FIELDS = ["title^3", "headers^2", "description", "source"]
COLUMN_FIELDS = ["header^3", "label^3", "type", "title", "description"]


def directory(lexical_root, generation):
    return lexical_root.parent / "semantic" / generation


def mappings(identity, role):
    stored = {"type": "keyword", "index": False, "doc_values": False}
    properties = dict.fromkeys(("role", "column_id", "origin", "profile_sha256", "profile_input_sha256",
                               "input_sha256", "date_min", "date_max"), stored)
    properties.update(id={"type": "keyword", "index": False}, table_id={"type": "keyword", "doc_values": False},
                      column_index={"type": "integer", "index": False, "doc_values": False},
                      distinct_count={"type": "long", "doc_values": False},
                      is_key_column={"type": "boolean", "index": False, "doc_values": False},
                      vector={"type": "dense_vector", "dims": DIMENSIONS,
                      "index": True, "similarity": "cosine", "index_options": {"type": "int8_hnsw"}})
    searchable = {field.split("^")[0] for field in (TABLE_FIELDS if role == "tables" else COLUMN_FIELDS)}
    for field in ("title", "source", "description", "header", "headers", "label", "type"):
        properties[field] = {"type": "text", "index": field in searchable}
    return {"dynamic": "strict", "_source": {"excludes": ["vector"]}, "properties": properties,
            "_meta": identity | {"role": role, "index_version": INDEX_VERSION}}


def verify(client, identity, indexes, *, roles=ROLES):
    if set(indexes) != set(ROLES):
        raise ValueError("Il manifest deve identificare entrambi gli indici semantici.")
    for role in roles:
        index = indexes[role]
        assert_identity(client, index)
        name = index["index"]
        response = client.indices.get_mapping(index=name)
        if set(response) != {name}:
            raise ValueError("La ricerca richiede un indice semantico fisico.")
        mapping = response[name]["mappings"]
        expected = mappings(identity, role)
        vector = mapping.get("properties", {}).get("vector", {})
        if (mapping.get("_meta") != expected["_meta"] or vector.get("dims") != DIMENSIONS
                or vector.get("type") != "dense_vector" or vector.get("similarity") != "cosine"
                or vector.get("index_options", {}).get("type") != "int8_hnsw"
                or vector.get("index") is not True):
            raise ValueError("Mapping o identità semantica incompatibili.")


def load_publication(path, snapshot, snapshot_hash):
    publication = load_json(path / PUBLICATION)
    identity = publication["identity"]
    if (identity["generation"] != snapshot or identity["snapshot_sha256"] != snapshot_hash
            or identity["representation"] != REPRESENTATION or identity["model"] != MODEL
            or identity["dimensions"] != DIMENSIONS):
        raise ValueError("Generazione semantica incompatibile con lo snapshot.")
    return publication


def available_on_nodes(client):
    stats = client.nodes.stats(metric="fs")["nodes"]
    info = client.nodes.info(metric="settings")["nodes"]
    configuration = client.cluster.get_settings(include_defaults=True, flat_settings=True)
    overrides = configuration["persistent"] | configuration["transient"]
    settings = configuration["defaults"] | overrides
    prefix = "cluster.routing.allocation.disk.watermark."
    sizes = []
    for node_id, node in stats.items():
        if not any(role == "data" or role.startswith("data_") for role in info[node_id]["roles"]):
            continue
        for disk in node["fs"]["data"]:
            capacity = disk["total_in_bytes"]
            free = disk["available_in_bytes"]
            threshold = watermark(settings.get(prefix + "high", "90%"), capacity)
            maximum = settings.get(prefix + "high.max_headroom", "150gb")
            if maximum != "-1" and (prefix + "high" not in overrides or prefix + "high.max_headroom" in overrides):
                threshold = min(threshold, watermark(maximum, capacity))
            sizes.append(free - threshold)
    if not sizes:
        raise ValueError("Elasticsearch non ha restituito lo spazio dei nodi dati.")
    return min(sizes)


def watermark(value, capacity):
    if value.endswith("%"):
        return math.ceil(capacity * (100 - float(value[:-1])) / 100)
    match = re.fullmatch(r"(\d+)([kmgtp]?b)?", value.lower())
    if match:
        number, unit = match.groups()
        return int(number) * 1024 ** ["b", "kb", "mb", "gb", "tb", "pb"].index(unit or "b")
    return math.ceil(capacity * (1 - float(value)))


def preflight(client, remaining_bytes):
    if not client.info()["version"]["number"].startswith("8.19."):
        raise ValueError("Il motore semantico richiede Elasticsearch 8.19.x.")
    available = available_on_nodes(client)
    if available < remaining_bytes:
        raise RuntimeError(f"Spazio Elastic insufficiente sopra la soglia del nodo: "
                           f"{available / 1024**3:.1f} GiB disponibili, {remaining_bytes / 1024**3:.1f} GiB stimati.")


def staging_indexes(client, path, plan):
    if path.exists():
        build = load_json(path)
        if build["run"] != plan["run"]:
            raise ValueError("Staging Elasticsearch associato a una generazione diversa.")
    else:
        short = uuid4().hex[:12]
        build = {"run": plan["run"], "indexes": {
            role: {"index": f"mentor-semantic-{short}-{role}"} for role in ROLES}}
        atomic_json(path, build)
    for role, index in build["indexes"].items():
        name = index["index"]
        if not client.indices.exists(index=name):
            if index.get("uuid"):
                raise RuntimeError("Indice di staging rimosso. Usa --index-only per ricostruire dall’archivio.")
            client.indices.create(index=name, mappings=mappings(plan["identity"], role),
                                  settings={"number_of_shards": 1, "number_of_replicas": 0, "refresh_interval": "-1",
                                            "codec": "best_compression", "translog.flush_threshold_size": "256mb"})
        settings = client.indices.get_settings(index=name)[name]["settings"]["index"]
        uuid = settings["uuid"]
        if (index.get("uuid", uuid) != uuid
                or client.indices.get_mapping(index=name)[name]["mappings"]["_meta"]
                != mappings(plan["identity"], role)["_meta"]):
            raise ValueError("Lo staging Elasticsearch è incompatibile.")
        index["uuid"] = uuid
        atomic_json(path, build)
    return build["indexes"]


def actions(path, count, indexes):
    with pq.ParquetFile(path) as file:
        if file.metadata.num_rows != count or not file.schema_arrow.equals(VECTOR, check_metadata=False):
            raise ValueError(f"Schema o conteggio del frammento incompatibile: {path}")
        for batch in file.iter_batches(batch_size=512):
            for row in batch.to_pylist():
                yield {"_index": indexes[row["role"]]["index"], "_id": row["id"], "_source": row}


def publish(client, work, public, db, plan, progress):
    stage = work / "indexing.json"
    indexes = staging_indexes(client, stage, plan)
    build_id = indexes["tables"]["uuid"]
    db.execute("CREATE TABLE IF NOT EXISTS imported (build TEXT, fragment TEXT, documents INTEGER, "
               "PRIMARY KEY (build, fragment))")
    fragments_done = dict(db.execute("SELECT fragment, documents FROM imported WHERE build = ?", (build_id,)))
    indexed = sum(fragments_done.values())
    progress("indexing", db, indexed=indexed)
    for path, count in fragments(work, db, plan):
        key = path.parent.name
        if key in fragments_done:
            continue
        for ok, result in streaming_bulk(client, actions(path, count, indexes), chunk_size=512,
                                         raise_on_error=False, max_retries=4):
            if not ok:
                status = result["index"]["status"]
                raise RuntimeError(f"Scrittura Elasticsearch interrotta per {key}: HTTP {status}.")
        with db:
            db.execute("INSERT INTO imported VALUES (?, ?, ?)", (build_id, key, count))
        indexed += count
        progress("indexing", db, indexed=indexed)
    for role, spec in indexes.items():
        name = spec["index"]
        client.indices.refresh(index=name)
        result = client.count(index=name, query={"exists": {"field": "vector"}})
        if result["_shards"]["failed"] or result["count"] != plan["counts"][role]:
            raise ValueError(f"Conteggio embedding inatteso per {role}.")
        client.indices.put_settings(index=name, settings={"index.refresh_interval": "1s"})
        client.indices.add_block(index=name, block="write")
    verify(client, plan["identity"], indexes)
    atomic_json(public / PUBLICATION, {key: plan[key] for key in ("run", "identity", "coverage", "counts")}
                | {"indexes": indexes})
    stage.unlink()


def hits(response):
    require_complete(response)
    return response["hits"]["hits"]


def reciprocal_rank(rank):
    return 1 / (60 + rank)


def cosine(score):
    return max(-1.0, min(1.0, 2 * score - 1))


def rrf(text, vector):
    """Return scores and independent rank evidence with a stable ID tie-breaker."""
    ranked = {}
    for label, sequence in (("lexical", text), ("vector", vector)):
        for rank, hit in enumerate(sequence, 1):
            item = ranked.setdefault(hit["_id"], {"document": hit["_source"], "score": 0.0})
            evidence = {"rank": rank, "score": hit["_score"]}
            if label == "vector":
                item["document"] = hit["_source"]
                evidence["cosine"] = cosine(hit["_score"])
            item[label] = evidence
            item["score"] += reciprocal_rank(rank)
    return [item for _, item in sorted(ranked.items(), key=lambda pair: (-pair[1]["score"], pair[0]))]


def source_vector(client, name, oid):
    found = hits(client.search(index=name, size=1, allow_partial_search_results=False, source=True,
                               query={"ids": {"values": [oid]}}, script_fields={
                                   "embedding": {"script": {"source": "doc['vector'].vectorValue"}}}))
    if not found:
        return None
    result = found[0]
    points = result["fields"]["embedding"]
    if len(points) == 1 and isinstance(points[0], list):
        points = points[0]
    if len(points) != DIMENSIONS or not all(map(math.isfinite, points)) or not any(points):
        raise ValueError("Vettore sorgente incompatibile.")
    return result["_source"], points


def candidate_window(limit):
    return max(50, 4 * limit)


def search_options(index, window):
    return {"index": index["index"], "size": window, "allow_partial_search_results": False,
            "track_total_hits": False, "sort": [{"_score": "desc"}, {"id": "asc"}]}


def vector_hits(client, index, vector, window, *, filters=()):
    return hits(client.search(**search_options(index, window), knn={
        "field": "vector", "query_vector": vector, "k": window,
        "num_candidates": 5 * window, "filter": list(filters),
    }))


def retrieve(client, index, role, text, vector, limit, *, source_table=None, joinable=False):
    window = candidate_window(limit)
    filters = []
    if source_table:
        filters.append({"bool": {"must_not": [{"term": {"table_id": source_table}}]}})
    if joinable:
        filters.append({"range": {"distinct_count": {"gt": 0}}})
    query = {"multi_match": {"query": text, "fields": TABLE_FIELDS if role == "tables" else COLUMN_FIELDS}}
    lexical = hits(client.search(**search_options(index, window),
                                 query={"bool": {"must": [query], "filter": filters}})) if text else []
    semantic = vector_hits(client, index, vector, window, filters=filters)
    return rrf(lexical, semantic)
