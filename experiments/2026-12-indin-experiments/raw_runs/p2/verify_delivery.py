"""Extend the frozen first-batch manifest and verify P2 paths and staged bytes."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
RAW = HERE.parent
DELIVERY = RAW.parent
ROOT = DELIVERY.parents[1]
FIRST = "58f42991fc6aec21de47a611054629bb767c9046"
PREFIX = DELIVERY.relative_to(ROOT).as_posix()
sys.path.insert(0, str(RAW))
from check_staged import issue, known_values


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], stderr=subprocess.PIPE)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def reference(path):
    return {"path": path.relative_to(ROOT).as_posix(), "sha256": digest(path.read_bytes()), "bytes": path.stat().st_size}


def verify_refs(refs):
    for entry in refs:
        path = (ROOT / entry["path"]).resolve()
        assert path.is_relative_to(ROOT), entry["path"]
        assert path.is_file() and digest(path.read_bytes()) == entry["sha256"], entry["path"]
        assert entry.get("bytes", path.stat().st_size) == path.stat().st_size


def s6_summary():
    report = read(HERE / "B-G1-S6.json")
    for kind in ("step", "config", "mapping"):
        assert digest((ROOT / report[kind + "_path"]).read_bytes()) == report[kind + "_sha256"].lower()
    samples = report["samples"]
    settings = report["sampling"]
    threshold = settings["threshold_mm3"]
    assert threshold == 1e-6
    assert len(samples) == report["sample_count"] == 31
    assert [value["offset_mm"] for value in samples] == list(range(30, -1, -1))
    positives = [sample for sample in samples if sample["total_interference_volume_mm3"] > threshold]
    assert positives and report["status"] == "Rejected"
    assert positives[0]["offset_mm"] == report["first_interference_offset_mm"]
    assert report["max_interference_volume_mm3"] == max(sample["total_interference_volume_mm3"] for sample in samples)
    assert set(report["static_part_ids"]) == {f"node-{i}" for i in range(3, 21)} and report["moving_part_ids"] == ["node-21"]
    assert set(map(tuple, positives[0]["interfering_pairs"])) == {(f"node-{i}", "node-21") for i in range(3, 14)}
    return {**{key: value for key, value in report.items() if key != "samples"},
            "first_collision": {**positives[0], "translation_from_nominal_mm":
                                [value * positives[0]["offset_mm"] for value in settings["start_offset_axis"]]},
            "report": reference(HERE / "B-G1-S6.json")}


def model_summary():
    trials = []
    results = {"text": "OK", "structured": '{"result": 7}', "vision": "red"}
    for folder in ("smoke", "smoke_retry", "."):
        paths = [HERE / "native_roundtrip.json"] if folder == "." else list((HERE / folder).glob("*.json"))
        for path in sorted(paths):
            run = read(path)
            if "attempts" not in run:
                continue
            reply = run.get("reply") or {}
            message = reply.get("message") or {}
            tokens = {"prompt": reply.get("prompt_eval_count"), "completion": reply.get("eval_count")}
            if path.stem == "tool":
                matched = any(call["function"]["name"] == "lookup_marker"
                              and call["function"]["arguments"] == {"code": "ZX-17"}
                              for call in message.get("tool_calls") or [])
            elif folder == ".":
                matched = run["answer_match"]
            else:
                matched = message.get("content", "").strip() == results[path.stem]
            trials.append({"test": path.stem, "file": reference(path), "matched_expected": matched,
                           "parameters": run["parameters"], "wall_s": run["wall_s"], "tokens": tokens,
                           "token_missing_reason": "Provider did not return usage" if None in tokens.values() else None,
                           "done_reason": reply.get("done_reason"), "attempts": run["attempts"],
                           "returned_thinking": bool(message.get("thinking"))})
    return {"cloud": read(HERE / "cloud_probe.json"), "anonymous_route": read(HERE / "cloud_routes.json"),
            "local_inventory": read(HERE / "smoke/inventory.json"), "local_model_details": read(HERE / "model_details.json"),
            "local_trials": trials, "local_trial_wall_s_sum": sum(trial["wall_s"] for trial in trials)}


def build():
    previous = json.loads(git("show", f"{FIRST}:{PREFIX}/metrics_summary.json"))
    preserve = [*previous["inputs"], *previous["artifacts"]]
    verify_refs(preserve)
    contribution_path = HERE / "source_contribution.json"
    contribution = read(contribution_path)
    verify_refs(contribution["input_files"])
    p2_artifacts = [reference(path) for path in sorted(HERE.rglob("*")) if path.is_file()
                    and "__pycache__" not in path.parts]
    existing = {entry["path"] for entry in previous["inputs"]}
    previous["inputs"].extend(entry for entry in contribution["input_files"]
                              if entry["path"] not in existing and not entry["path"].startswith(PREFIX + "/raw_runs/"))
    previous["artifacts"].extend(p2_artifacts)
    previous["geometry"]["B-G1-S6"] = s6_summary()
    reasons = "No reachable verified strong cloud model. Owner limited available 2B model to diagnostics."
    previous["p2"] = {"status": "deterministic_supplements_completed_online_groups_not_run", "first_delivery": FIRST,
                      "online_groups": {case: {name: {"attempts": 0, "valid_runs": 0, "status": "NotRun",
                      "reason": reasons} for name in ("single_llm_raw", "without_geo_gate", "full")}
                      for case in ("vise", "battery")}, "model_diagnostics": model_summary(),
                      "source_contribution": {"report": reference(contribution_path), "counts": contribution["counts"],
                                             "raw_contact_audit": contribution["raw_contact_audit"],
                                             "unresolved_or_conflict": contribution["unresolved_or_conflict"]}}
    paths = set(entry["path"] for entry in previous["artifacts"])
    actual = {reference(path)["path"] for path in RAW.rglob("*") if path.is_file() and "__pycache__" not in path.parts}
    assert paths == actual and len(paths) == len(previous["artifacts"]), "raw artifact inventory mismatch"
    return previous


def check_staged(document, local_config):
    staged = [path.decode("utf-8") for path in git("diff", "--cached", "--name-only", "-z").split(b"\0") if path]
    assert staged
    values = known_values(local_config)
    for file in staged:
        assert file.startswith(PREFIX + "/"), file
        parts = Path(file).parts
        assert all(not part.lower().startswith(".env") and part not in {"node_modules", "__pycache__"} for part in parts), file
        assert file in {PREFIX + "/SUMMARY.md", PREFIX + "/metrics_summary.json"} or file.startswith(PREFIX + "/raw_runs/p2/"), file
        data = git("show", ":" + file)
        assert 0 <= len(data) <= 5_000_000 and b"\x00" not in data, file
        reason = issue(data, values)
        if reason:
            raise SystemExit(f"Suspicious staged text in {file}: {reason}")
    for artifact in document["artifacts"]:
        assert digest(git("show", ":" + artifact["path"])) == artifact["sha256"], artifact["path"]
    diff = git("diff", "--cached", "--no-ext-diff", "--binary")
    added = b"\n".join(line[1:] for line in diff.splitlines() if line.startswith(b"+") and not line.startswith(b"+++"))
    if issue(added, values):
        raise SystemExit("Suspicious added text in cached diff")
    assert json.loads(git("show", f":{PREFIX}/metrics_summary.json")) == document
    print(f"Checked cached diff, {len(staged)} staged paths and {len(document['artifacts'])} indexed artifacts")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--staged", action="store_true")
    parser.add_argument("--local-config", type=Path)
    args = parser.parse_args()
    document = build()
    path = DELIVERY / "metrics_summary.json"
    if args.check or args.staged:
        assert read(path) == document, "compiled metric summary mismatch"
        verify_refs(document["inputs"] + document["artifacts"])
        print(f"Verified {len(document['inputs'])} inputs and {len(document['artifacts'])} raw artifacts")
    else:
        path.write_text(json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    if args.staged:
        check_staged(document, args.local_config)


if __name__ == "__main__":
    main()
