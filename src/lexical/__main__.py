"""Operator entry point for build, index and explicit activation."""
import argparse
import json
from pathlib import Path

from src.index.identity import client_for
from src.lexical.archive import extract_archive
from src.lexical.generation import build, generation_path, Options, read_manifest, write_json
from src.lexical.indexes import build_indexes, load_indexes, verify_role
from src.lexical.progress import TerminalProgress
from src.lexical.sampling import sample


def activate(root, name, client, *, require_full=False):
    path = generation_path(root, name)
    manifest = read_manifest(path, hashes=True)
    if require_full and manifest["input"]["scope"] != "full":
        raise ValueError(f"La generazione {name} non contiene il corpus full")
    for role, identity in load_indexes(path, manifest).items():
        verify_role(client, manifest, role, identity)
    write_json(root / "active.json", {"generation": name})
    return {"active": name}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("data/processed/lexical"))
    parser.add_argument("--url", default="http://127.0.0.1:9220")
    parser.add_argument("--progress", action="store_true", help="show build and index progress on stderr")
    actions = parser.add_subparsers(dest="action", required=True)
    builder = actions.add_parser("build")
    builder.add_argument("generation")
    builder.add_argument("source", type=Path)
    builder.add_argument("--scope", choices=("fixture", "sample", "full"), default="fixture")
    builder.add_argument("--sha256")
    builder.add_argument("--selection", type=Path)
    builder.add_argument("--audit", action="store_true")
    builder.add_argument("--reserve-bytes", type=int, default=0)
    defaults = Options()
    builder.add_argument("--batch-rows", type=int, default=defaults.batch_rows)
    builder.add_argument("--batch-bytes", type=int, default=defaults.batch_bytes)
    builder.add_argument("--memory-limit", default=defaults.memory_limit)
    builder.add_argument("--threads", type=int, default=defaults.threads)
    extractor = actions.add_parser("extract")
    extractor.add_argument("archive", type=Path)
    extractor.add_argument("source", type=Path)
    extractor.add_argument("--archive-sha256", required=True)
    extractor.add_argument("--sha256", required=True)
    extractor.add_argument("--reserve-bytes", type=int, default=0)
    sampler = actions.add_parser("sample")
    sampler.add_argument("source", type=Path)
    sampler.add_argument("output", type=Path)
    sampler.add_argument("--seed", type=int, default=42)
    sampler.add_argument("--size", type=int, default=200)
    sampler.add_argument("--targets", type=Path)
    sampler.add_argument("--sha256")
    indexer = actions.add_parser("index")
    indexer.add_argument("generation")
    indexer.add_argument("--max-docs", type=int, default=1000)
    indexer.add_argument("--max-bytes", type=int, default=5 * 1024**2)
    indexer.add_argument("--page-size", type=int, default=1000)
    actions.add_parser("activate").add_argument("generation")
    args = parser.parse_args()
    progress = TerminalProgress() if args.progress else None
    try:
        result = run(args, progress)
    finally:
        if progress:
            progress.close()
    print(json.dumps(result, ensure_ascii=True, indent=2))


def run(args, progress):
    if args.action == "build":
        selection = json.loads(args.selection.read_text(encoding="utf-8-sig")) if args.selection else None
        options = Options(batch_rows=args.batch_rows, batch_bytes=args.batch_bytes,
                          memory_limit=args.memory_limit, threads=args.threads)
        result = build(args.source, args.root, args.generation, scope=args.scope,
                       expected_sha256=args.sha256, selection=selection, audit=args.audit,
                       options=options, reserve_bytes=args.reserve_bytes, progress=progress)
    elif args.action == "extract":
        raw = extract_archive(args.archive, args.source, args.archive_sha256, args.sha256, args.reserve_bytes)
        result = {"source": str(raw)}
    elif args.action == "sample":
        targets = json.loads(args.targets.read_text(encoding="utf-8-sig")) if args.targets else None
        result = sample(args.source, args.output, size=args.size, seed=args.seed, targets=targets,
                        expected_sha256=args.sha256)
    else:
        with client_for(args.url) as client:
            if args.action == "index":
                result = build_indexes(client, generation_path(args.root, args.generation),
                                       max_docs=args.max_docs, max_bytes=args.max_bytes,
                                       page_size=args.page_size, progress=progress)
            else:
                result = activate(args.root, args.generation, client)
    return result


if __name__ == "__main__":
    main()
