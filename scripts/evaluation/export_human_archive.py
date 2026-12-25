"""Export human annotation originals and history without publishing SQLite or Parquet."""

import argparse
from collections import Counter
from contextlib import closing
import csv
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile

import pyarrow.parquet as pq


PRIMARY = {
    "development": "m4u-development-20261219.sqlite",
    "pilot_repeat": "pilot-dual-repeat-20261220/queue.sqlite",
    "audit": "m7-audit-twenty-20261219/queue.sqlite",
    "top10": "top10-completion-20261220/queue.sqlite",
}
ATTACHMENTS = (
    "m7-audit-twenty-20261219/imports/forest-20261220/source/M7-Forest-valutazioni.json",
    "m7-audit-twenty-20261219/imports/forest-20261220/applied/import-report.json",
    "m7-audit-twenty-20261219/ready.json",
    "top10-completion-20261220/ready.json",
    "m5-terra-20261219/human-labels.json",
    "m5-terra-20261219-fourshot/human-labels.json",
)
MANIFESTS = (
    "m7-audit-twenty-20261219/audit_manifest.parquet",
    "top10-completion-20261220/census_manifest.parquet",
)
README = """# Archivio delle valutazioni umane · 25 dicembre 2026

Export autorizzato per l'integrazione dei branch in main. I database locali
non sono modificati. Nessun Parquet, indice, chiave API o risposta di modelli
è incluso. Non si tratta di nuove annotazioni né di un ricalcolo delle metriche.

`final_judgments.json` e `final_judgments.csv` contengono le proiezioni finali:
420 coppie audit e 270 top-10, disgiunte, per 690 coppie test e 1.380 etichette;
50 giudizi di sviluppo e 50 del pilot ripetuto restano campagne separate.
Il pilot ripete le coppie di sviluppo: non sommare queste righe come nuove
coppie test. I nomi degli annotatori sono gli identificativi della campagna.

`queues/` conserva nove snapshot JSON delle tabelle, degli schemi e delle
viste SQLite: originali, revisioni, ricevute, assegnazioni, timestamp e metadati
di provenienza. Include lo sviluppo prima delle rettifiche, l'audit prima del
riavvio a due rubriche, prima dell'import Forest e le copie di consegna.
Questi snapshot storici non sono ulteriori giudizi finali e non vanno sommati.
I percorsi locali nei metadati documentano la provenienza e non rendono il
corpus disponibile su un altro PC. Le proiezioni finali non sostituiscono gli
originali e non vanno importate come nuovi voti.

`originals/` conserva byte per byte l'export Forest, il report d'importazione,
gli input umani dei pilot e le attestazioni di preparazione. Queste ultime
descrivono la preparazione, non lo stato finale della raccolta.
`manifests/` conserva in JSON tutte le righe dei due manifest Parquet di
assegnazione, con schema Arrow e hash dei file sorgenti; i Parquet restano locali.
`manifest.json` registra hash SHA-256, conteggi e percorsi relativi delle fonti.
Gli hash dei database sorgenti sono accompagnati da quello del WAL, se presente.

Riproduzione dalla root della repository, con le fonti locali originali e una
cartella di output nuova:

```powershell
.\\.venv\\Scripts\\python.exe scripts/evaluation/export_human_archive.py --output results/validation/human-evaluations-nuovo
```

L'export usa transazioni di sola lettura, verifica integrità e riferimenti,
rifiuta fonti modificate durante la lettura e output già esistenti. Browser,
fixture e store di evidenze del corpus sono esclusi. La disponibilità degli
indici Elasticsearch non è verificata da questo archivio.
"""


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def snapshot(path):
    """Read one consistent transaction, including committed WAL data, without writes."""
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        if [tuple(r) for r in db.execute("PRAGMA integrity_check")] != [("ok",)]:
            raise ValueError(f"Invalid SQLite database: {path}")
        if db.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError(f"Invalid foreign keys: {path}")
        schema = [dict(r) for r in db.execute(
            "SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name")]
        names = {r["name"] for r in schema if r["type"] == "table"}
        if not {"tasks", "judgments", "metadata"} <= names:
            return None
        data = {}
        for obj in schema:
            if obj["type"] not in ("table", "view"):
                continue
            name = '"' + obj["name"].replace('"', '""') + '"'
            rows = [dict(r) for r in db.execute(f"SELECT * FROM {name}")]
            data[obj["name"]] = sorted(rows, key=lambda r: json.dumps(r, sort_keys=True))
        return {"schema": schema, "tables_and_views": data}


def final_rows(state, campaign):
    data = state["tables_and_views"]
    tasks = {r["task_id"]: r for r in data["tasks"]}
    rows = data.get("final_judgments", data.get("effective_judgments", data["judgments"]))
    return [dict(campaign=campaign, **tasks[r["task_id"]], **{
        k: v for k, v in r.items() if k != "task_id" and k not in tasks[r["task_id"]]
    }) for r in rows]


def export(root, output):
    root, output = root.resolve(), output.resolve()
    if output.exists():
        raise FileExistsError(output)
    if not root.is_dir():
        raise FileNotFoundError(root)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        target = Path(temp) / "archive"
        target.mkdir()
        snapshots, states = {}, {}
        for path in sorted(root.rglob("*.sqlite")):
            if any("browser" in part for part in path.relative_to(root).parts):
                continue
            # Evidence stores and working frames are corpus/model data, not human queues.
            if path.name in ("evidence.sqlite", "working-frames.sqlite"):
                continue
            wal = path.with_name(path.name + "-wal")
            before = (digest(path), digest(wal) if wal.exists() else None)
            state = snapshot(path)
            after = (digest(path), digest(wal) if wal.exists() else None)
            if before != after:
                raise ValueError(f"Queue changed during export: {path}")
            if state is None:
                continue
            relative = path.relative_to(root).as_posix()
            destination = Path("queues") / (relative + ".json")
            write_json(target / destination, state)
            states[relative] = state
            snapshots[relative] = {
                "export": destination.as_posix(), "source_sha256": before[0],
                "source_wal_sha256": before[1],
                "rows": {k: len(v) for k, v in state["tables_and_views"].items()},
            }
        final = [r for campaign, relative in PRIMARY.items()
                 for r in final_rows(states[relative], campaign)]
        counts = dict(Counter(r["campaign"] for r in final))
        if counts != dict(development=50, pilot_repeat=50, audit=420, top10=270):
            raise ValueError(f"Unexpected primary campaign counts: {counts}")
        test = [r for r in final if r["campaign"] in ("audit", "top10")]
        if len({(r["query_id"], r["candidate_id"]) for r in test}) != 690:
            raise ValueError("Duplicate test pairs")
        if any(r.get(k) not in (0, 1) for r in test for k in ("label", "semantic_label")):
            raise ValueError("Incomplete dual labels")
        write_json(target / "final_judgments.json", final)
        fields = sorted({k for r in final for k in r})
        with (target / "final_judgments.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(final)
        sources = {}
        for relative in ATTACHMENTS:
            source, destination = root / relative, target / "originals" / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
            sources[relative] = digest(source)
        for relative in MANIFESTS:
            source = root / relative
            table = pq.read_table(source)
            write_json(target / "manifests" / (relative + ".json"), {
                "source_sha256": digest(source), "arrow_schema": str(table.schema),
                "rows": table.to_pylist(),
            })
            sources[relative] = digest(source)
        (target / "README.md").write_text(README, encoding="utf-8")
        manifest = dict(format_version=1, source_root="results/validation/local/evaluation",
                        campaigns=counts, test_pairs=690, test_labels=1380,
                        snapshots=snapshots, source_artifacts=sources,
                        artifacts={p.relative_to(target).as_posix(): digest(p)
                                   for p in sorted(target.rglob("*")) if p.is_file()})
        write_json(target / "manifest.json", manifest)
        target.rename(output)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("results/validation/local/evaluation"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = export(args.root, args.output)
    print(json.dumps({"campaigns": result["campaigns"], "queues": len(result["snapshots"])}))
