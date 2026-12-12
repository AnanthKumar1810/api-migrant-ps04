"""Reproducible labeled synthetic comparison; never executes fixture source.

Run: python benchmark_architecture.py --output evidence/architecture-benchmark.json
The baseline ZIP and current engine are imported in separate child processes.
"""
from __future__ import annotations
import argparse
import copy
import difflib
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from benchmarks.architecture_cases import cases


def changed_segments(old, new):
    return [(a, b) for tag, a, b, _, _ in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes() if tag != "equal"]


def measure(case, outcome):
    originals = {f["path"]: f["content"] for f in case["input"]["files"]}
    expected = {f["path"]: f["content"] for f in case["expected_files"]}
    actual = {f["path"]: f["content"] for f in outcome.get("files", case["input"]["files"])}
    unrelated = 0
    for path in set(originals) | set(actual):
        if path not in originals:
            unrelated += 1
            continue
        allowed = changed_segments(originals[path], expected.get(path, originals[path]))
        for start, end in changed_segments(originals[path], actual.get(path, "")):
            if not any(a <= start and end <= b for a, b in allowed):
                unrelated += 1
    proposed = bool(outcome.get("proposed"))
    return {"case": case["id"], "category": case["category"], "expected_decision": case["expected_decision"],
            "proposed": proposed, "exact_expected_files": actual == expected,
            "auto_exact_match": case["expected_decision"] == "auto" and proposed and actual == expected,
            "manual_safe_no_edit": case["expected_decision"] == "manual" and not proposed,
            "manual_review_signaled": case["expected_decision"] == "manual" and bool(outcome.get("review_signaled")),
            "unrelated_edit_segments": unrelated, "unrelated_edit_definition": "Actual changed source intervals outside the oracle's permitted original-source intervals.",
            "finding_kinds": outcome.get("finding_kinds", []), "error": outcome.get("error"), "reason": case["reason"]}


def naive(case):
    files = copy.deepcopy(case["input"]["files"])
    for file in files:
        for old, new in case["naive_replacements"]:
            file["content"] = file["content"].replace(old, new)
    return {"files": files, "proposed": files != case["input"]["files"], "review_signaled": False, "finding_kinds": []}


def worker(engine_root):
    # Each process loads only one engine; fixture Python is parsed but never run.
    sys.path.insert(0, str(engine_root))
    spec = importlib.util.spec_from_file_location("benchmark_engine", Path(engine_root) / "engine.py")
    engine = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(engine)
    outcomes = []
    for case in json.load(sys.stdin):
        try:
            analysis = engine.analyze(case["input"])
            supported = [f for f in analysis["findings"] if f.get("repair_supported")]
            if supported:
                candidate = engine.build_candidate(case["input"], supported[0]["id"])
                files = candidate["files"]
            else:
                files = case["input"]["files"]
            outcomes.append({"files": files, "proposed": bool(supported), "review_signaled": bool(analysis["findings"] or analysis.get("coverage", {}).get("unresolved")),
                             "finding_kinds": [f["kind"] for f in analysis["findings"]], "candidate_choices": len(supported)})
        except Exception as error:
            outcomes.append({"files": case["input"]["files"], "proposed": False, "review_signaled": True, "error": type(error).__name__ + ": " + str(error)[:300]})
    print(json.dumps(outcomes, ensure_ascii=False))


def engine_outcomes(engine_root, suite):
    completed = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), "--worker", str(engine_root)],
                               input=json.dumps(suite, ensure_ascii=False), text=True, capture_output=True, timeout=90)
    if completed.returncode:
        raise RuntimeError("Engine worker failed: " + completed.stderr[-2000:])
    results = json.loads(completed.stdout)
    if len(results) != len(suite):
        raise RuntimeError("Engine worker returned wrong result count.")
    return results


def summarize(records):
    automatic = [r for r in records if r["expected_decision"] == "auto"]
    manual = [r for r in records if r["expected_decision"] == "manual"]
    return {"auto_cases": len(automatic), "auto_exact_matches": sum(r["auto_exact_match"] for r in automatic),
            "manual_cases": len(manual), "manual_safe_no_edit": sum(r["manual_safe_no_edit"] for r in manual),
            "manual_review_signaled": sum(r["manual_review_signaled"] for r in manual),
            "cases_with_unrelated_edits": sum(r["unrelated_edit_segments"] > 0 for r in records),
            "unrelated_edit_segments": sum(r["unrelated_edit_segments"] for r in records),
            "error_cases": sum(bool(r["error"]) for r in records)}


def extract_baseline(archive, destination):
    with zipfile.ZipFile(archive) as zipped:
        for info in zipped.infolist():
            target = (destination / info.filename).resolve()
            if not target.is_relative_to(destination.resolve()):
                raise ValueError("Baseline archive contains an escaping path.")
        zipped.extractall(destination)
    engines = sorted(destination.rglob("engine.py"))
    if len(engines) != 1:
        raise ValueError("Expected one engine.py in the source baseline archive.")
    return engines[0].parent


def compare(baseline, output):
    suite = cases()
    with tempfile.TemporaryDirectory(prefix="migration-architecture-baseline-") as temporary:
        old_root = extract_baseline(baseline, Path(temporary))
        old = engine_outcomes(old_root, suite)
        current_engine_hash = hashlib.sha256((ROOT / "engine.py").read_bytes()).hexdigest()
        improved = engine_outcomes(ROOT, suite)
        if hashlib.sha256((ROOT / "engine.py").read_bytes()).hexdigest() != current_engine_hash:
            raise RuntimeError("Improved engine changed during the benchmark. Rerun after edits finish.")
        strategies = {"v1_1_baseline": old, "improved_engine": improved, "informed_global_text_replacement": [naive(c) for c in suite]}
        result = {"format": "migration-architecture-benchmark/1", "synthetic": True,
                  "baseline_archive": baseline.name, "baseline_sha256": hashlib.sha256(baseline.read_bytes()).hexdigest(),
                  "baseline_engine_sha256": hashlib.sha256((old_root / "engine.py").read_bytes()).hexdigest(),
                  "improved_engine_sha256": current_engine_hash,
                  "improved_components_sha256": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in
                      ('engine.py', 'alias_analysis.py', 'shared_payloads.py', 'candidate_validation.py', 'transport_migration.py', 'response_mappings.py', 'response_verification.py')},
                  "fixture_sha256": hashlib.sha256(json.dumps(suite, sort_keys=True).encode()).hexdigest(),
                  "python": sys.version.split()[0], "source_execution": False,
                  "method": "Identical labeled synthetic inputs; each engine imported in a separate subprocess. The naive comparator receives per-case known literal replacement pairs, including the simple transport move. No credentials or model calls are used.",
                  "limitations": ["Hand-authored synthetic cases are not representative production samples; these counts are not generalized accuracy or productivity estimates.",
                      "Auto and manual outcomes are reported separately. No-edit without a review signal is not evidence the tool understood the unsupported change.",
                      "Unrelated-edit segments count changed original-source intervals outside the oracle allowance; this is not a count of semantic bugs.",
                      "Only the first supported finding is patched per case; cases are designed around one intended repair.",
                      "The research architecture is a design proposal, not an executable benchmark contender."], "strategies": {}}
        for name, outcomes in strategies.items():
            records = [measure(case, outcome) for case, outcome in zip(suite, outcomes)]
            result["strategies"][name] = {"summary": summarize(records), "cases": records}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({name: data["summary"] for name, data in result["strategies"].items()}, indent=2))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", type=Path)
    parser.add_argument("--baseline", type=Path, default=ROOT / "benchmarks" / "baseline-1.1.zip")
    parser.add_argument("--output", type=Path, default=ROOT / "evidence" / "architecture-benchmark.json")
    args = parser.parse_args()
    if args.worker:
        worker(args.worker)
    else:
        compare(args.baseline.resolve(), args.output.resolve())


if __name__ == "__main__":
    main()
