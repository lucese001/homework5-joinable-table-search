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
ATTACHMENT_NAMES = (
    "finale/forest-originale.json",
    "finale/importazione-forest.json",
    "finale/audit-preparazione.json",
    "finale/top10-preparazione.json",
    "pilot/sviluppo-originale.json",
    "pilot/sviluppo-quattro-esempi.json",
)
MANIFESTS = (
    "m7-audit-twenty-20261219/audit_manifest.parquet",
    "top10-completion-20261220/census_manifest.parquet",
)
README = """# Valutazioni umane · pilot e finale

L'archivio ha soltanto due cartelle, senza ulteriori sottocartelle:

- `pilot/valutazioni.json` (anche CSV): 50 coppie del pilot ripetuto a due rubriche.
- `finale/valutazioni.json` (anche CSV): 690 coppie test, 420 audit e 270 top-10.

Ogni riga affianca `joinability_label` e `semantic_label`, entrambe binarie.
Le 690 coppie finali hanno 1.380 etichette; tutte le 481 coppie dell'unione
top-10 sono censite. `campaign` distingue audit e completamento top-10 senza
separarli in cartelle. ID delle colonne e della query, annotatore, ricevuta,
timestamp e ultima revisione conservano la provenienza del voto finale.

In ciascuna cartella `storico.json` conserva le tabelle e gli schemi originali
dei database pertinenti, incluse tutte le revisioni: tre snapshot nel pilot
e sei nel finale. Il pilot comprende anche i 50 giudizi di sviluppo iniziali,
che avevano soltanto la joinabilità e non vengono completati artificialmente
con etichette semantiche di un'altra sessione. Gli snapshot, le copie di
consegna e le versioni prima delle correzioni non sono ulteriori coppie test.

L'export Forest, il report d'importazione, gli input umani M5 e le attestazioni
di preparazione sono conservati byte per byte nelle due cartelle. Le ultime
descrivono la preparazione, non lo stato finale. `finale/assegnazioni.json`
conserva tutte le righe dei manifest audit e top-10, schema Arrow e hash.
`manifest.json` registra hash, conteggi, fonti e destinazione di ogni snapshot.
I percorsi locali nei metadati sono informazioni di provenienza; i database
operativi e il corpus restano locali. Le proiezioni finali non sono nuovi voti.

Il codice applicativo coincide con l'ultimo checkpoint `analisi-dataset`
(`4e97c50`). Il consolidamento dei branch non aveva modificato quel codice;
Streamlit era già presente in quel checkpoint.

Per riprodurre da fonti locali originali in una directory nuova:

```powershell
.\\.venv\\Scripts\\python.exe scripts/evaluation/export_human_archive.py --output results/validation/human-evaluations-nuovo
```

Transazioni di sola lettura e controlli d'integrità preservano le fonti.
Output esistenti e fonti modificate durante la lettura sono rifiutati.
Nessun nuovo Parquet, database SQLite, chiave API o risposta LLM è pubblicato.
Nessuna nuova annotazione, variazione del metodo o verifica live Elasticsearch.
"""


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8", newline="\n")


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


def paired_rows(state, campaign):
    """Keep the two labels from the same final annotation event on one row."""
    data = state["tables_and_views"]
    originals = {r["task_id"]: r for r in data["judgments"]}
    latest = dict(originals)
    for row in sorted(data.get("revisions", []), key=lambda r: r["id"]):
        latest[row["task_id"]] = row
    result = []
    for row in final_rows(state, campaign):
        event = latest[row["task_id"]]
        if any(type(event.get(k)) is not int or event[k] not in (0, 1)
               or row.get(k) != event[k] for k in ("label", "semantic_label")):
            raise ValueError("Both labels must come from the same final annotation event")
        result.append(dict(
            campaign=campaign, task_id=row["task_id"], query_id=row["query_id"],
            source_column_id=row["source_id"], candidate_column_id=row["candidate_id"],
            annotator=row["annotator"], joinability_label=event["label"],
            semantic_label=event["semantic_label"], revision=event.get("id", 0),
            saved_at_utc=event["saved_at_utc"], evidence_sha256=event["evidence_sha256"]))
    return sorted(result, key=lambda r: (r["query_id"], r["candidate_column_id"]))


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
        histories = dict(pilot={}, finale={})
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
            group = "pilot" if relative.startswith(("m4u-", "pilot-dual-")) else "finale"
            destination = Path(group) / "storico.json"
            histories[group][relative] = state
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
        groups = dict(
            pilot=paired_rows(states[PRIMARY["pilot_repeat"]], "pilot_repeat"),
            finale=paired_rows(states[PRIMARY["audit"]], "audit")
                   + paired_rows(states[PRIMARY["top10"]], "top10"))
        for group, rows in groups.items():
            rows.sort(key=lambda r: (r["query_id"], r["candidate_column_id"]))
            write_json(target / group / "valutazioni.json", rows)
            write_json(target / group / "storico.json", histories[group])
            with (target / group / "valutazioni.csv").open(
                    "w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
        sources = {}
        for relative, name in zip(ATTACHMENTS, ATTACHMENT_NAMES):
            source, destination = root / relative, target / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
            sources[relative] = dict(sha256=digest(source), export=name)
        assignments = {}
        for relative in MANIFESTS:
            source = root / relative
            table = pq.read_table(source)
            assignments[relative] = {
                "source_sha256": digest(source), "arrow_schema": str(table.schema),
                "rows": table.to_pylist(),
            }
            sources[relative] = dict(sha256=digest(source), export="finale/assegnazioni.json")
        write_json(target / "finale/assegnazioni.json", assignments)
        (target / "README.md").write_text(README, encoding="utf-8", newline="\n")
        manifest = dict(format_version=2, source_root="results/validation/local/evaluation",
                        code_reference="4e97c50e6623e68fbad460d0cb4837652071e20f",
                        campaigns=counts, pilot_pairs=50, test_pairs=690, test_labels=1380,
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
