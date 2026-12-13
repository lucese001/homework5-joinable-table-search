"""Bounded synthetic test data; no corpus reads or service startup at import time."""
from contextlib import contextmanager
import json
from pathlib import Path
import platform
import subprocess
from importlib.metadata import version

import pytest


@pytest.fixture(scope='session', autouse=True)
def validation_environment(record_testsuite_property):
    """Record provenance when Pytest writes JUnit; tests also work without XML."""
    record_testsuite_property('python', platform.python_version())
    record_testsuite_property('platform', platform.platform())
    for package in ('pytest', 'elasticsearch', 'pyarrow'):
        record_testsuite_property(package, version(package))
    record_testsuite_property('base_commit', subprocess.check_output(
        ['git', 'rev-parse', 'HEAD'], text=True).strip())
    record_testsuite_property('working_tree_modified', bool(subprocess.check_output(
        ['git', 'status', '--porcelain'], text=True).strip()))


class MemoryBackend:
    """Independent value-to-ID enumeration for testing the MergeList counter."""

    def __init__(self, columns: list[dict], page_size: int = 2):
        self.columns = columns
        self.page_size = page_size
        self.opened = self.closed = 0

    @contextmanager
    def snapshot(self, metrics):
        self.opened += 1
        try:
            yield self
        finally:
            self.closed += 1

    def posting_pages(self, value):
        page = []
        for row in self.columns:
            if value in row['values']:
                page.append(row['column_id'])
                if len(page) == self.page_size:
                    yield page
                    page = []
        if page:
            yield page

    def metadata(self, ids):
        wanted = set(ids)
        return {r['column_id']: r for r in self.columns if r['column_id'] in wanted}

    def frequencies(self, terms):
        from src.search.frequencies import Frequencies
        return Frequencies(sum(bool(r['values']) for r in self.columns),
                           {v: sum(v in r['values'] for r in self.columns) for v in terms})


@pytest.fixture
def memory_backend():
    return MemoryBackend


@pytest.fixture
def m4_manual():
    path = Path(__file__).resolve().parents[1] / 'tests/fixtures/search_ground_truth.json'
    return json.loads(path.read_text(encoding='utf-8'))


@pytest.fixture
def m4_large_columns():
    """10,020 matching columns: exact multiple of 1,002 and above 10k hits."""
    rows = []
    for i in range(10020):
        values = ['common'] + (['New York'] if i < 2 else [])
        if i == 0:
            values.append('\u20ac' * 10922)  # Exactly 32,766 UTF-8 bytes.
        rows.append({'column_id': f'mentor:m4-large:{i:05}', 'table_id': 'm4-large',
                     'column_index': i, 'header': None, 'source': 'urn:synthetic:m4',
                     'values': values, 'distinct_count': len(values)})
    return rows
