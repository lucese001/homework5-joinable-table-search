"""Controlli di bootstrap; non verificano il motore di ricerca."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_required_documents_and_directories():
    for name in ("README.md", "docs/README.md", "docs/ROADMAP.md", "docs/PRD.md", "AGENTS.md"):
        assert (ROOT / name).is_file(), name
    for name in ("raw", "processed", "synthetic"):
        assert (ROOT / "data" / name).is_dir(), name


def test_mapping_uses_exact_values():
    mapping = json.loads((ROOT / "config/mapping.json").read_text(encoding="utf-8"))
    field = mapping["mappings"]["properties"]["values"]
    assert field["type"] == "keyword"
    assert "normalizer" not in field
    assert "ignore_above" not in field
