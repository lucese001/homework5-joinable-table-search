"""Short-lived, snapshot-bound search rankings with deferred card hydration."""
from concurrent.futures import ThreadPoolExecutor
from collections.abc import Callable, Iterable
from contextlib import closing
from dataclasses import dataclass
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Lock
import time
from uuid import uuid4


PAGE_SIZE = 12


@dataclass
class Ranking:
    metadata: dict
    rows: Iterable[tuple]
    hydrate: Callable[[list, int], list]


class SearchPages:
    def __init__(self):
        self.lock = Lock()
        self.jobs = {}
        self.directory = None
        self.executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="explorer-search")

    def close(self):
        self.executor.shutdown(cancel_futures=True)
        if self.directory is not None:
            self.directory.cleanup()

    def submit(self, snapshot, build):
        with self.lock:
            now = time.monotonic()
            finished = [key for key, (_, future, _, _) in self.jobs.items() if future.done()]
            if len(self.jobs) - len(finished) >= 2:
                return None
            for key in finished:
                _, _, path, accessed = self.jobs[key]
                if now - accessed > 1800 or len(self.jobs) >= 8:
                    self.jobs.pop(key)
                    path.unlink(missing_ok=True)
            if self.directory is None:
                self.directory = TemporaryDirectory(prefix="mentor-search-")
            key = uuid4().hex
            path = Path(self.directory.name) / f"{key}.sqlite"
            self.jobs[key] = (snapshot, self.executor.submit(self.write, path, build), path, now)
            return key

    @staticmethod
    def write(path, build):
        ranking = build()
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE hits (rank INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
            db.executemany("INSERT INTO hits VALUES (?, ?)",
                           ((rank, json.dumps(row, ensure_ascii=False))
                            for rank, row in enumerate(ranking.rows, 1)))
            total = db.execute("SELECT coalesce(max(rank), 0) FROM hits").fetchone()[0]
        return ranking.metadata, ranking.hydrate, total

    def get(self, key, snapshot, page):
        with self.lock:
            job = self.jobs.get(key)
            if job is None:
                return None
            original, future, path, accessed = job
            if original != snapshot:
                return {"state": "stale"}
            now = time.monotonic()
            if future.done() and now - accessed > 1800:
                del self.jobs[key]
                path.unlink(missing_ok=True)
                return None
            self.jobs[key] = (original, future, path, now)
            if not future.done():
                return {"state": "pending", "id": key}
            metadata, hydrate, total = future.result()
            pages = (total + PAGE_SIZE - 1) // PAGE_SIZE
            if page > max(1, pages):
                raise ValueError("Pagina dei risultati fuori intervallo.")
            offset = (page - 1) * PAGE_SIZE
            with closing(sqlite3.connect(path)) as db:
                rows = [json.loads(payload) for (payload,) in db.execute(
                    "SELECT payload FROM hits WHERE rank BETWEEN ? AND ? ORDER BY rank",
                    (offset + 1, offset + PAGE_SIZE))]
        return metadata | {"id": key, "state": "ready", "page": page, "pages": pages,
                           "page_size": PAGE_SIZE, "total": total, "items": hydrate(rows, offset)}
