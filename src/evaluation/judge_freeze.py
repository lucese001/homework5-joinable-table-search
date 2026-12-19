"""Freeze a completed pilot only after the group explicitly chooses an arm."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from src.data.pipeline import sha256_file
from src.evaluation.build_pools import write_new
from src.evaluation.judge_batches import collect, load, projection, save
from src.evaluation.pilot import summarize


def freeze(root, run, arm, authority):
    if arm not in (0, 4, 10) or not authority.strip():
        raise ValueError("Explicit group choice required")
    destination = run / "frozen.json"
    if destination.exists():
        raise FileExistsError(destination)
    report, manifest = load(run / "pilot-report.json"), load(run / "manifest.json")
    if arm not in manifest.get("arms", (0, 10)):
        raise ValueError("Chosen arm was not evaluated in this run")
    if report["status"] != "awaiting_group_choice" or any(a["unresolved"] for a in report["arms"].values()):
        raise ValueError("Pilot is not complete")
    if report["usage"]["billing_upper_estimate_usd"] + manifest.get("prior_reserved_billing_usd", 0) > float(manifest["config"]["budget_usd"]):
        raise ValueError("Pilot budget exceeded")
    for name, digest in manifest["artifacts"].items():
        if sha256_file(run / name) != digest:
            raise ValueError("Frozen pilot input changed")
    predictions, usage = collect(run, load(run / "batch-state.json"), manifest)
    recomputed = summarize(run, predictions, usage)
    recomputed["projection_2000_pairs"] = projection(usage)
    if report != recomputed:
        raise ValueError("Pilot report does not match preserved raw responses")
    config_path = root / "config/evaluation.json"
    config = load(config_path)
    if config["judge"]["model"] != manifest["model"] or config["judge"]["reasoning"] != "low":
        raise ValueError("Model configuration changed")
    config["judge"]["final_fewshot_count"] = arm
    if arm == 4:
        config["judge"]["final_examples_config"] = "config/evaluation_pilot.json"
        config["judge"]["final_examples_key"] = "fourshot_pairs"
        pilot = config["judge"].setdefault("pilot", {})
        pilot.update(arms=[0, 10, 4], initial_comparison_arms=[0, 10],
            fewshot_positive=2, fewshot_negative=2, reserved_original_examples=10,
            unused_reserved_examples=6)
    save(config_path, config)
    result = {"status": "frozen", "stage": "M5", "chosen_arm": arm, "authority": authority,
        "saved_at_utc": datetime.now(timezone.utc).isoformat(), "model": manifest["model"], "reasoning": "low",
        "manifest_sha256": sha256_file(run / "manifest.json"), "report_sha256": sha256_file(run / "pilot-report.json"),
        "final_config_sha256": sha256_file(config_path), "no_join_explanations": True,
        "prompt_sha256": manifest["artifacts"]["prompt.txt"],
        "human_acts_used": manifest["human_acts_used"], "remaining_human_budget": manifest["remaining_human_budget"],
        "total_pilot_base_usd": manifest.get("prior_spend_usd", 0) + report["usage"]["base_usd"]}
    if arm == 4:
        result["final_examples_config_sha256"] = sha256_file(root / "config/evaluation_pilot.json")
    write_new(destination, result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--arm", type=int, choices=(0, 4, 10), required=True)
    parser.add_argument("--authority", required=True)
    args = parser.parse_args()
    print(json.dumps(freeze(args.root.resolve(), args.run.resolve(), args.arm, args.authority)))
