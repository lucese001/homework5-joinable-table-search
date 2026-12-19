"""M2b full runner with preflight and independent worker resource monitoring."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter, sleep

import psutil

from src.clustering.study import preflight
from src.data.pipeline import sha256_file


def write_new(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write("\n")


def output_bytes(directory):
    return sum(p.stat().st_size for p in directory.rglob("*") if p.is_file()) if directory.exists() else 0


def tree_rss(process):
    total = 0
    for member in [process, *process.children(recursive=True)]:
        try:
            total += member.memory_info().rss
        except psutil.NoSuchProcess:
            pass
    return total


def stop_worker(process):
    """Stop only the spawned worker tree; never touch user services/apps."""
    try:
        members = [*reversed(process.children(recursive=True)), process]
    except psutil.NoSuchProcess:
        return
    for member in members:
        try:
            member.terminate()
        except psutil.NoSuchProcess:
            pass
    _, alive = psutil.wait_procs(members, timeout=5)
    for member in alive:
        try:
            member.kill()
        except psutil.NoSuchProcess:
            pass


def exceeded(rss, seconds, size, resources):
    return [name for name, actual, limit in (
        ("worker_tree_rss_limit", rss, resources["max_rss_bytes"]),
        ("time_limit", seconds, resources["max_seconds"]),
        ("output_limit", size, resources["max_output_bytes"])) if actual > limit]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--config", type=Path, default=Path("config/clustering_study_full.json"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--preflight-output", type=Path)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    root = args.root.resolve()
    config = args.config.resolve()
    output = args.output.resolve()
    plan = json.loads(config.read_text(encoding="utf-8"))
    if not plan["full_run_authorized"] or plan["sample_size"] is not None:
        parser.error("Expected the frozen full-study configuration")
    if args.worker:
        from analysis.clustering_study import run
        run(root, config, output, full=True)
        return 0
    if args.preflight_output is None:
        parser.error("Provide a new --preflight-output checkpoint")
    preflight_output = args.preflight_output.resolve()
    monitor_path = preflight_output.with_name(preflight_output.stem + "-monitor.json")
    if output.exists() or preflight_output.exists() or monitor_path.exists():
        parser.error("Use new paths; previous checkpoints are immutable")
    gate = preflight(plan["resources"], minimum_ram=plan["minimum_available_ram_bytes"],
        minimum_disk=plan["minimum_available_disk_bytes"], path=root)
    gate.update(stage="M2b-preflight", generation=plan["generation"],
        config_sha256=sha256_file(config), controller_sha256=sha256_file(Path(__file__)),
        driver_sha256=sha256_file(root / "analysis/clustering_study.py"),
        study_source_sha256=sha256_file(root / "src/clustering/study.py"),
        m2_complete=False, code_commit=subprocess.run(["git", "rev-parse", "HEAD"], cwd=root,
            capture_output=True, text=True, check=True).stdout.strip())
    write_new(preflight_output, gate)
    print(json.dumps(gate), flush=True)
    if gate["status"] != "ready":
        return 2
    started = perf_counter()
    child = subprocess.Popen([sys.executable, "-m", "analysis.clustering_full_study", "--worker",
        "--root", str(root), "--config", str(config), "--output", str(output)], cwd=root)
    process = psutil.Process(child.pid)
    peak, reasons = 0, []
    while child.poll() is None:
        try:
            peak = max(peak, tree_rss(process))
        except psutil.NoSuchProcess:
            pass
        reasons = exceeded(peak, perf_counter() - started, output_bytes(output), plan["resources"])
        if reasons:
            stop_worker(process)
            break
        sleep(.2)
    code = child.wait()
    size = output_bytes(output)
    reasons = reasons or exceeded(peak, perf_counter() - started, size, plan["resources"])
    if code and not reasons:
        reasons.append("worker_failed")
    complete = not reasons and code == 0
    if complete:
        result = json.loads((output / "report.json").read_text(encoding="utf-8"))
        complete = result.get("m2_complete") is True and result.get("status") == "full_study_complete"
        if not complete:
            reasons.append("incomplete_worker_report")
    monitor = {"stage": "M2b-monitor", "status": "passed" if complete else "failed", "m2_complete": complete,
        "peak_worker_tree_rss_bytes": peak, "elapsed_seconds": perf_counter() - started,
        "output_bytes": size, "worker_return_code": code, "reasons": reasons,
        "config_sha256": gate["config_sha256"], "monitor_interval_seconds": .2}
    write_new(monitor_path, monitor)
    if not complete and output.exists():
        write_new(output / "RUN_INVALID.json", monitor)
    print(json.dumps(monitor), flush=True)
    return 0 if complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
