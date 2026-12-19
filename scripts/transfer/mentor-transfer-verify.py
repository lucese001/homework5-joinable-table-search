"""Verify recovered indexes and bind this installation to their UUIDs."""

import argparse
import json
import os
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from src.clustering.activate import verify as verify_cluster
from src.clustering.full import stamp
from src.data.pipeline import sha256_file
from src.index.identity import client_for
from src.lexical.generation import read_manifest, write_json
from src.lexical.indexes import checked_count, verify_role
from src.semantic.vector_index import verify as verify_semantic


def load(path):
    return json.loads(path.read_bytes())


def run(root, url, bind):
    for name, value in load(root / "data/processed/transfer/mentor-transfer-mtime.json").items():
        path = root / name
        os.utime(path, ns=(path.stat().st_atime_ns, value))
        if path.stat().st_mtime_ns != value:
            raise ValueError(f"Il filesystem non conserva il timestamp richiesto: {path}")

    processed = root / "data/processed"
    generation = "mentor-full-02"
    snapshot = processed / "lexical" / generation
    lexical_file = snapshot / "indexes.json"
    semantic_file = processed / "semantic" / generation / "embeddings.json"
    selection_file = processed / "clusters" / generation / "active.json"
    lexical, semantic, active = map(load, (lexical_file, semantic_file, selection_file))
    manifest = read_manifest(snapshot)
    snapshot_hash = sha256_file(snapshot / "manifest.json")
    old_hash = sha256_file(semantic_file)
    old_lexical = {role: entry.copy() for role, entry in lexical["indexes"].items()}
    old_semantic = {role: entry.copy() for role, entry in semantic["indexes"].items()}

    if lexical["manifest_sha256"] != snapshot_hash or semantic["identity"]["snapshot_sha256"] != snapshot_hash:
        raise ValueError("Manifest degli indici incompatibili con lo snapshot locale.")

    with client_for(url, timeout=60) as client:
        for index_group in (lexical["indexes"], semantic["indexes"]):
            if bind:
                for entry in index_group.values():
                    name = entry["index"]
                    entry["uuid"] = client.indices.get_settings(index=name)[name]["settings"]["index"]["uuid"]
        for role, entry in lexical["indexes"].items():
            verify_role(client, manifest, role, entry)
            if checked_count(client, entry["index"], {"match_all": {}}) != entry["documents"]:
                raise ValueError(f"Conteggio ripristinato incompatibile: {role}")
        verify_semantic(client, semantic["identity"], semantic["indexes"])
        for role, entry in semantic["indexes"].items():
            if checked_count(client, entry["index"], {"match_all": {}}) != semantic["counts"][role]:
                raise ValueError(f"Conteggio ripristinato incompatibile: {role}")

    parent = active["views"]["embedding"]
    hierarchy = active["hierarchy"]
    candidate = selection_file.parent / "full" / f"embedding-{parent['build']}.json"
    candidate_identity = load(candidate)
    if any(entry["embeddings_sha256"] != old_hash for entry in (parent, hierarchy, candidate_identity)):
        raise ValueError("La gerarchia e la pubblicazione degli embedding non coincidono.")
    if sha256_file(candidate.with_suffix(".sqlite")) != parent["build"]:
        raise ValueError("Database Embedding incompatibile con la build.")
    hierarchy_db = candidate.with_name(f"hierarchy-{hierarchy['build']}.sqlite")
    if sha256_file(hierarchy_db) != hierarchy["build"] or hierarchy["parent_build"] != parent["build"]:
        raise ValueError("Database gerarchia incompatibile con la build.")

    if lexical["indexes"] != old_lexical:
        write_json(lexical_file, lexical)
    if semantic["indexes"] != old_semantic:
        write_json(semantic_file, semantic)
        new_hash = sha256_file(semantic_file)
        for entry in (parent, candidate_identity, hierarchy):
            entry["embeddings_sha256"] = new_hash
        for entry in (parent, candidate_identity):
            entry["source_stamp"] = stamp(semantic_file)
        write_json(candidate, candidate_identity)
        write_json(selection_file, active)

    for view, identity in active["views"].items():
        verify_cluster(snapshot, manifest["totals"]["accepted_tables"], snapshot_hash, view, identity["build"])
    print("Indici, mappe full e gerarchia verificati.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--url", default="http://127.0.0.1:9220")
    parser.add_argument("--bind-restored", action="store_true")
    args = parser.parse_args()
    run(args.root, args.url, args.bind_restored)
