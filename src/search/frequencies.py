"""Snapshot-bound query document frequencies for informative overlap ranking."""
from dataclasses import dataclass
from pathlib import Path
import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
from src.data.pipeline import sha256_file

@dataclass(frozen=True)
class Frequencies:
    documents: int
    values: dict[str, int]

    def validate(self, terms: tuple[str, ...]) -> None:
        if type(self.documents) is not int or self.documents < 0 or set(self.values) != set(terms):
            raise ValueError('Frequenze incomplete o numero documenti non valido.')
        if any(type(df) is not int or not 0 <= df <= self.documents for df in self.values.values()):
            raise ValueError('Document frequency fuori intervallo.')



class SnapshotFrequencies:
    """Query df from the current lexical Parquet, bound to its generation manifest.

    The generation's manifest identifies the complete frequency population.
    Only query terms are retained in memory.
    """
    def __init__(self, directory: Path):
        from src.lexical.generation import read_manifest
        self.directory = Path(directory).resolve()
        self.path = self.directory/'frequencies.parquet'
        self.summary = self.directory/'manifest.json'
        self._identity = self._stats()
        manifest = read_manifest(self.directory)
        schema = pa.schema([('value', pa.string()), ('df', pa.int64())])
        if (sha256_file(self.path) != manifest['artifacts']['frequencies.parquet']['sha256']
                or not pq.read_schema(self.path).equals(schema)):
            raise ValueError('Snapshot frequency Parquet changed or has an incompatible schema')
        self.documents = manifest['totals']['nonempty_columns']
        self._guard()

    def _stats(self):
        return tuple((p.stat().st_size, p.stat().st_mtime_ns) for p in (self.path, self.summary))

    def _guard(self):
        if self._stats() != self._identity:
            raise ValueError('Frequency snapshot changed: reopen the verified generation')

    def lookup(self, terms: tuple[str, ...]) -> Frequencies:
        self._guard()
        values = dict.fromkeys(terms, 0)
        if terms:
            with duckdb.connect(config={'memory_limit': '128MB', 'threads': '1'}) as db:
                db.register('query_terms', pa.table({'value': list(terms)},
                            schema=pa.schema([('value', pa.string())])))
                rows = db.execute('SELECT f.value, f.df FROM read_parquet(?) f '
                                  'JOIN query_terms q USING(value)', [str(self.path)]).fetchall()
            if len({v for v, _ in rows}) != len(rows):
                raise ValueError('Duplicate query values in snapshot frequencies')
            values.update(rows)
        result = Frequencies(self.documents, values)
        result.validate(terms)
        self._guard()
        return result

