"""Catalog pagination, literal searches, immutable lookups and bounded UI previews."""

from pathlib import Path

import pytest

from src.tables.full_tables import BuildOptions, build_tables
from src.data.pipeline import process_dataset
from src.tables.table_catalog import TableCatalog, preview_rows

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def catalog(tmp_path):
    source = ROOT / "data/synthetic/v2_tables.jsonl"
    process_dataset(source, tmp_path / "m2", scope="synthetic")
    build_tables(source, tmp_path / "m2", tmp_path / "out", options=BuildOptions(batch_size=1))
    return TableCatalog(tmp_path / "out")


def test_literal_case_insensitive_search_grouping_and_pagination(catalog):
    page = catalog.search_tables("wIKipedia", limit=1)
    assert page.total == 2 and page.items[0]["table_id"] == "v2-a"
    assert page.groups == ("Wikipedia cities",)
    second = catalog.search_tables("wIKipedia", limit=1, offset=1)
    assert second.items[0]["table_id"] == "v2-b"
    assert catalog.search_tables("rePEATED city").total == 1
    assert catalog.search_tables("%_").items[0]["table_id"] == "v2-b"
    assert catalog.search_tables("' OR true --").total == 0
    assert catalog.search_tables("urn:synthetic:v2-a").total == 1
    assert catalog.search_tables("").total == 3
    assert "Senza contesto" in catalog.search_tables("").groups
    assert catalog.search_tables("", offset=100).items == []


@pytest.mark.parametrize("kwargs", [{"limit": 0}, {"offset": -1}, {"limit": True}, {"offset": 0.5}])
def test_invalid_page_arguments(catalog, kwargs):
    with pytest.raises(ValueError):
        catalog.search_tables("", **kwargs)


def test_lookup_uses_stable_id_and_preview_keeps_original_coordinates(catalog):
    table = catalog.get_table("v2-a")
    summary = catalog.search_tables("urn:synthetic:v2-a").items[0]
    rows, count = preview_rows(table, summary["columns"], row_offset=1, row_limit=2, column_limit=1)
    assert count == 2 and len(rows) == 2
    assert rows == [{"column_0": " Roma "}, {"column_0": "Roma"}]
    rows, count = preview_rows(table, summary["columns"], column_offset=2, show_empty=True)
    assert count == 3 and rows[0]["column_2"] == "[cella assente]"
    assert catalog.get_table("not-present") is None
    assert catalog.last_read_ms >= 0


def test_mutated_artifacts_fail_closed(catalog):
    with (catalog.output / "catalog.parquet").open("ab") as stream:
        stream.write(b"tampered")
    with pytest.raises(ValueError, match="changed"):
        catalog.get_table("v2-a")
    with pytest.raises(ValueError, match="Changed V2 artifact"):
        TableCatalog(catalog.output)


def test_invalid_catalog_locator_is_rejected_even_with_new_digest(catalog):
    import json
    import pyarrow as pa
    import pyarrow.parquet as pq
    from src.data.pipeline import sha256_file
    path = catalog.output / "catalog.parquet"
    table = pq.read_table(path)
    rows = table.to_pylist()
    rows[0]["row_group"] = 99999
    pq.write_table(pa.Table.from_pylist(rows, schema=table.schema), path)
    manifest_path = catalog.output / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["artifact_sha256"]["catalog.parquet"] = sha256_file(path)
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    fresh = TableCatalog(catalog.output)
    with pytest.raises(ValueError, match="locator"):
        fresh.get_table("v2-a")


def test_candidate_metadata_is_scalar_and_bounded(catalog):
    info = catalog.describe_tables(['v2-b', 'v2-a'])
    assert set(info) == {'v2-a', 'v2-b'}
    assert info['v2-a']['row_count'] == catalog.get_table('v2-a')['row_count']
    assert 'columns' not in info['v2-a']
    assert catalog.describe_tables([]) == {}
    with pytest.raises(ValueError, match='limited'):
        catalog.describe_tables(['v2-a'] * 26)
    with pytest.raises(ValueError, match='missing'):
        catalog.describe_tables(['unknown'])


def test_compact_metadata_cache_is_lossless_and_detects_changes(monkeypatch, catalog):
    import pyarrow.parquet as pq
    import src.tables.table_catalog as module
    monkeypatch.setattr(module, 'COMPACT_GROUP_THRESHOLD', 0)
    original = pq.read_table(catalog.output / 'catalog.parquet')
    compact = module.TableCatalog(catalog.output)
    cache_path = compact._catalog_path
    try:
        assert compact.cache_info['compacted']
        assert pq.read_table(cache_path).equals(original)
        assert pq.read_table(catalog.output / 'catalog.parquet').equals(original)
        assert compact.search_tables('wIKipedia', limit=1, offset=1) == catalog.search_tables('wIKipedia', limit=1, offset=1)
        assert compact.get_table('v2-a') == catalog.get_table('v2-a')
        assert compact.get_table('v2-a') == catalog.get_table('v2-a')
        with cache_path.open('ab') as stream:
            stream.write(b'changed')
        with pytest.raises(ValueError, match='Temporary catalog changed'):
            compact.search_tables('')
    finally:
        compact.close()
    assert not cache_path.exists()
