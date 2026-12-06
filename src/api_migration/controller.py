"""Phase 2 execution controller: real baselines, no analysis or patch generation."""
from __future__ import annotations
import copy
import json
import os
import re
import shutil
import signal
import sys
import tempfile
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from .contracts import DATA, validate, load_config, assess
from .jsonio import ContractError, atomic_json, canonical, digest, loads, read_json
from .snapshot import inventory, read_beneath, snapshot, tree_digest, safe_relative
from .sandbox import ASSETS, command, execute, environment_identity
from .storage import Store


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def check_runtime_profile(config):
    if sys.version_info[:2] != (3, 12):
        raise ContractError("The qualified runtime requires Python 3.12")
    if config["repair"]["enabled"] or config["model"]["enabled"]:
        raise ContractError("Phase 2 does not implement model use or repair")
    if config["preparation"]["profile_id"] != "offline-wheels-v1" or config["preparation"]["allow_network"]:
        raise ContractError("Only offline hash-locked wheel preparation is implemented")
    if config['preparation']['dependency_lock'] != 'requirements.lock':
        raise ContractError('The registered preparation profile requires requirements.lock')
    if config["execution"]["profile_id"] != "linux-bwrap-offline-v1":
        raise ContractError("Unsupported execution profile")
    if config["verification"]["fixture_id"] != "invoice-v1-v2":
        raise ContractError("Fixture must be registered by trusted controller code")
    expected = {"project_tests": ["python", "-m", "unittest", "discover", "-s", "tests", "-v"],
                "behavior": ["api-migration-fixture", "invoice-v1-v2"]}
    if len(config["verification"]["checks"]) != 2 or {r["kind"] for r in config["verification"]["checks"]} != set(expected):
        raise ContractError("Profile requires one project check and one behavioral check")
    for check in config["verification"]["checks"]:
        if check["command"] != expected[check["kind"]]:
            raise ContractError("Command has no registered isolated result adapter")


def validate_lock(source: Path):
    data = read_beneath(source, "requirements.lock", 1024 * 1024)
    lock = data.decode("ascii")
    pins = []
    for line in lock.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.fullmatch(r"([A-Za-z0-9_.-]+)==([A-Za-z0-9_.+]+) --hash=sha256:([a-f0-9]{64})", line.strip())
        if not match:
            raise ContractError("Lock entries must be exact pins with SHA-256; URLs/options are forbidden")
        pins.append(match.groups())
    if len(pins) != len({p[0].lower().replace("_", "-") for p in pins}):
        raise ContractError("Duplicate dependency pin")
    wheels = inventory(source / "wheelhouse", max_files=1000)
    used = set()
    for name, version, expected in pins:
        candidates = [(p, b) for p, b in wheels if p == f"{name.replace('-', '_')}-{version}-py3-none-any.whl"]
        if len(candidates) != 1 or digest(candidates[0][1]) != expected:
            raise ContractError("Offline wheel missing or hash mismatch")
        filename, body = candidates[0]
        used.add(filename)
        import io
        with zipfile.ZipFile(io.BytesIO(body)) as wheel:
            names = set()
            total = 0
            for entry in wheel.infolist():
                safe_relative(entry.filename.rstrip("/"))
                if entry.filename in names or (entry.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ContractError("Duplicate or symlink wheel entry")
                names.add(entry.filename)
                total += entry.file_size
                if total > 64 * 1024 * 1024 or entry.file_size > 16 * 1024 * 1024:
                    raise ContractError("Wheel expansion exceeds limit")
                if entry.filename.endswith((".pth", ".so", ".exe")) or ".data/" in entry.filename:
                    raise ContractError("Only pure Python non-startup wheel contents are supported")
    if used != {p for p, _ in wheels}:
        raise ContractError("Unpinned files in offline wheelhouse")
    return data


def job_defaults(config):
    return {"memory_mib": config["execution"]["memory_mib"], "cpu_seconds": 15,
            "cpu_limit": config["execution"]["cpu_limit"],
            "max_log_bytes": config["execution"]["max_log_bytes"], "timeout_seconds": 5,
            "api_version": "old", "mode": "check"}


def doctor(config=None):
    if config is None:
        config = read_json(DATA / 'invoice/default-project.json')
    check_runtime_profile(config)
    with tempfile.TemporaryDirectory(prefix="api-migration-doctor-") as directory:
        base = Path(directory)
        for name in ("source", "prepared"):
            (base / name).mkdir()
        canary = base / "host-secret"
        canary.write_text("not-visible-to-worker")
        job = {**job_defaults(config), "mode": "probe", "host_canary": str(canary),
               'host_pid_namespace': os.readlink('/proc/self/ns/pid'),
               'host_net_namespace': os.readlink('/proc/self/ns/net')}
        atomic_json(base / "job.json", job)
        result = execute(command(base / "source", DATA / "invoice", base / "prepared", None,
                                 "probe", base / "job.json", os.getpid()), timeout=10)
        try:
            observed = loads(result.stdout.decode())
        except (ValueError, UnicodeError):
            observed = {"error": "isolation_probe_failed"}
        ready = result.status == "completed" and result.returncode == 0 and all(observed.get("checks", {}).values()) and len(observed.get("checks", {})) == 9
        return {"ready": ready, "profile": "linux-bwrap-offline-v1", "python": sys.version.split()[0],
                "probe": observed, "sandbox_exit": result.returncode,
                "diagnostic": result.stderr.decode("utf-8", "replace")[:2000],
                "limitations": ["Linux x86-64 only", "No untrusted fork/exec/threads", "Per-process resource limits, not cgroups", "No hostile public multi-tenant qualification"]}


def _redact(data):
    text = data.decode("utf-8", "replace")
    text = re.sub(r'''(?i)(["']?authorization["']?\s*[:=]\s*)[^\r\n]+''', r"\1[REDACTED]", text)
    text = re.sub(r'''(?i)(["']?(?:api[_-]?key|token|password)["']?\s*[:=]\s*)[^\r\n,;}]+''', r"\1[REDACTED]", text)
    return text.encode()


def observe_result(raw, check, fixture):
    """Compare raw behavior to controller-owned expectations; do not trust success text."""
    if raw.get("fixture_ready") is not True:
        raise ContractError("Fixture readiness not observed")
    if check["kind"] == "project_tests":
        if raw.get("kind") != "project_observation":
            raise ContractError("Wrong project result adapter")
        result = loads(raw["stdout"])
        if result.get("kind") != "unittest_results":
            raise ContractError("No structured unittest collection")
        rows = result["cases"]
        if any(set(row) != {"id", "status"} or row["status"] not in ("passed", "failed", "skipped") for row in rows):
            raise ContractError("Malformed unittest cases")
        if raw["returncode"] not in (0, 1) or (raw["returncode"] == 0) != bool(rows and all(r["status"] == "passed" for r in rows)):
            raise ContractError("Unittest exit contradicts structured result")
        identities = fixture['project_test_ids']
        if any(row['id'] not in identities for row in rows):
            raise ContractError('Unregistered unittest case')
        rows = [{'id': identities[row['id']], 'status': row['status']} for row in rows]
    else:
        if raw.get("kind") != "behavior_observation":
            raise ContractError("Wrong behavioral result adapter")
        observed = raw["cases"]
        expected = {c["id"]: c["expected"] for c in fixture['cases']}
        rows = []
        for entry in observed:
            if entry["id"] not in expected:
                raise ContractError("Unexpected behavioral case")
            try:
                value = loads(entry["stdout"])
                passed = entry["returncode"] == 0 and value == expected[entry["id"]]
            except ValueError:
                passed = False
            rows.append({"id": entry["id"], "status": "passed" if passed else "failed"})
    if len({row["id"] for row in rows}) != len(rows):
        raise ContractError("Duplicate observed case")
    return rows


def verify_export(directory):
    directory = Path(directory)
    manifest = read_json(directory / "manifest.json")
    actual = {p: body for p, body in inventory(directory, exclude=False)}
    listed = set()
    for row in manifest["files"]:
        if row["path"] in listed:
            raise ContractError("Duplicate artifact identity")
        listed.add(row["path"])
        body = read_beneath(directory, row["path"])
        if len(body) != row["bytes"] or digest(body) != row["sha256"]:
            raise ContractError("Artifact integrity mismatch")
    if set(actual) != listed | {"manifest.json"}:
        raise ContractError("Export contains unindexed files")
    return {"valid": True, "files_verified": len(listed)}


def _index_export(run_dir):
    files = [{"path": p, "sha256": digest(data), "bytes": len(data)}
             for p, data in inventory(run_dir, exclude=False) if p != "manifest.json"]
    atomic_json(run_dir / "manifest.json", {"format": "api-migration-export-v1", "files": files})


def recover_runs(store):
    recovered = store.recover()
    for run_id in recovered:
        directory = store.root / run_id
        if directory.is_dir() and not directory.is_symlink():
            atomic_json(directory / 'failure.json', {'outcome': 'VERIFICATION_INCOMPLETE',
                        'error_code': 'OWNER_LOST', 'no_verified_claim': True,
                        'detail': 'Controller disappeared. Partial observations retained; no resume claim.'})
            if (directory / 'evidence-bundle.json').is_file():
                bundle = read_json(directory / 'evidence-bundle.json')
                bundle['report'].update(outcome='VERIFICATION_INCOMPLETE', reason_codes=['OWNER_LOST'])
                atomic_json(directory / 'evidence-bundle.json', bundle)
                (directory / 'REPORT.md').write_text(render_report(bundle))
            atomic_json(directory / 'events.json', store.events(run_id))
            _index_export(directory)
    return recovered


def baseline(repository, store_root):
    repository = Path(repository).absolute()
    config = validate(loads(read_beneath(repository, "api-migration.json").decode()), "project")
    from .contracts import config_errors
    if config_errors(config):
        raise ContractError(",".join(config_errors(config)))
    check_runtime_profile(config)
    store = Store(store_root)
    run_id = "run-" + uuid.uuid4().hex
    run_dir = store.root / run_id
    signal_cancel = False
    old_handlers = {}
    def on_signal(number, frame):
        nonlocal signal_cancel
        signal_cancel = True
    for number in (signal.SIGINT, signal.SIGTERM):
        old_handlers[number] = signal.signal(number, on_signal)
    try:
        with store.worker_lease():
            run_dir.mkdir(mode=0o700)
            store.create(run_id)
            events = []
            def event(kind, detail):
                row = store.event(run_id, kind, detail, now())
                events.append(row)
            def cancelled():
                return signal_cancel or store.cancelled(run_id)
            event("run_created", "Phase 2 baseline execution started; no repair")
            try:
                snap = snapshot(repository, run_dir / "original", config)
                source = run_dir / "original"
                old_contract = read_beneath(source, config["integration"]["old_contract"])
                new_contract = read_beneath(source, config["integration"]["new_contract"])
                guidance = read_beneath(source, config["integration"]["migration_notes"]) if config["integration"]["migration_notes"] else b""
                for data in (old_contract, new_contract):
                    contract = loads(data.decode())
                    if not str(contract.get("openapi", "")).startswith(("3.0.", "3.1.")):
                        raise ContractError("Unsupported contract version")
                lock = validate_lock(source)
                profile = environment_identity(config, lock)
                atomic_json(run_dir / "config.json", config)
                atomic_json(run_dir / "environment.json", profile)
                readiness = doctor(config)
                atomic_json(run_dir / "doctor.json", readiness)
                if not readiness["ready"]:
                    raise ContractError("Isolation probe failed; no execution fallback")
                event("inputs_validated", "Snapshot, lock, registered profile and isolation validated")
                prepared = run_dir / "prepared"
                prepared.mkdir()
                job = {**job_defaults(config), "mode": "prepare"}
                atomic_json(run_dir / "job.json", job)
                prep = execute(command(source, DATA / "invoice", prepared, prepared, "prepare", run_dir / "job.json", os.getpid()),
                               timeout=config["preparation"]["timeout_seconds"], log_limit=config["execution"]["max_log_bytes"],
                               cancel=cancelled, started=lambda pid: store.worker(run_id, pid))
                (run_dir / "preparation.log").write_bytes(_redact(prep.stdout + prep.stderr))
                if prep.status == "cancelled":
                    raise InterruptedError("cancelled")
                if prep.status != "completed" or prep.returncode:
                    raise ContractError("Offline preparation failed")
                prepared_files = inventory(prepared)
                profile["prepared_tree_hash"] = tree_digest(prepared_files)
                atomic_json(run_dir / "environment.json", profile)
                cases = read_json(DATA / "invoice/cases.json")
                fixture_hash = digest(canonical(cases) + b"".join(p.read_bytes() for p in sorted(ASSETS.glob("*.py"))))
                context = {"source_hash": snap["source_hash"], "config_hash": digest(canonical(config)),
                           "old_contract_hash": digest(old_contract), "new_contract_hash": digest(new_contract),
                           "environment_hash": digest(canonical(profile)), "fixture_hash": fixture_hash,
                           "guidance_hash": digest(guidance), "policy_version": "0.1"}
                fixture_manifest = {"schema_version": "0.1", "fixture_id": "invoice-v1-v2", "fixture_hash": fixture_hash,
                                    "case_sets": [{"check_id": check["id"], "case_ids": cases["project_case_ids"] if check["kind"] == "project_tests" else [v["id"] for v in cases["cases"]]} for check in config["verification"]["checks"]]}
                validate(fixture_manifest, "fixture-manifest")
                atomic_json(run_dir / "fixture-manifest.json", fixture_manifest)
                bundle = {"schema_version": "0.1", "run": {"id": run_id, "created_at": events[0]["at"], "updated_at": now(),
                          "stage": "baselining", "stop_reason": "none", "revision": 1, "evidence_origin": "executed",
                          "context": context, "coverage": "unresolved_affected_usage", "unresolved_mapping_ids": []},
                          "snapshot": {"id": "snapshot-" + uuid.uuid4().hex, "revision": "repository-" + snap["repository_hash"], "context": context, "files": snap["files"]},
                          "changes": [], "usages": [], "candidate": None, "approval": None,
                          "checks": [], "events": events, "report": {"outcome": "VERIFICATION_INCOMPLETE",
                          "verification_scope": "Phase 2 registered fixture baselines only. Impact analysis and repair have not run.",
                          "limitations": ["No impact analysis or repair performed", "Native Linux namespace profile; not Docker or public multi-tenant qualification", "Fixture uses stdlib transport; requests/httpx analysis adapters remain Phase 3", "Project test results are untrusted execution observations, not a final independent verifier"],
                          "reason_codes": ["BASELINE_EXECUTION_ONLY"], "artifacts": []}}
                (run_dir / "logs").mkdir()
                for phase, api in (("old_baseline", "old"), ("new_original", "new")):
                    for check in config["verification"]["checks"]:
                        job = {**job_defaults(config), "api_version": api, "check_kind": check["kind"],
                               "timeout_seconds": check["timeout_seconds"],
                               "cases": [{"id": c["id"], "input": c["input"]} for c in cases["cases"]]}
                        atomic_json(run_dir / "job.json", job)
                        result = execute(command(source, DATA / "invoice", prepared, None, "check", run_dir / "job.json", os.getpid()),
                                         timeout=min(check["timeout_seconds"], config["execution"]["timeout_seconds"]),
                                         log_limit=config["execution"]["max_log_bytes"], cancel=cancelled,
                                         started=lambda pid: store.worker(run_id, pid))
                        log = _redact(result.stdout + b"\nSTDERR\n" + result.stderr)
                        log_path = f"logs/{phase}-{check['id']}.log"
                        (run_dir / log_path).write_bytes(log)
                        rows, status, ready = [], "infrastructure_error", False
                        try:
                            if result.status != "completed" or result.returncode != 0:
                                raise ContractError("Harness did not finish")
                            raw = loads(result.stdout.decode())
                            rows = observe_result(raw, check, cases)
                            ready = True
                            status = "passed" if rows and all(r["status"] == "passed" for r in rows) else "failed"
                        except (ValueError, KeyError, TypeError, UnicodeError):
                            if result.status == "timed_out":
                                status = "timed_out"
                        expected = next(v["case_ids"] for v in fixture_manifest["case_sets"] if v["check_id"] == check["id"])
                        counts = {"collected": len(rows), **{s: sum(r["status"] == s for r in rows) for s in ("passed", "failed", "skipped")}}
                        bundle["checks"].append({"id": f"check-{len(bundle['checks'])}", "check_id": check["id"], "run_id": run_id,
                            "phase": phase, "source_hash": context["source_hash"], "context": context,
                            "status": status, "counts": counts, "exit_code": 0 if status == "passed" else 1 if status == "failed" else None,
                            "duration_ms": result.duration_ms, "log_sha256": digest(log), "expected_case_ids": expected,
                            "observed_case_ids": [r["id"] for r in rows], "fixture_ready": ready})
                        event("check_completed", f"{phase}/{check['id']}: {status}")
                        atomic_json(run_dir / "progress.json", bundle)
                        if result.status == "cancelled" or cancelled():
                            bundle["run"]["stop_reason"] = "user_cancel"
                            break
                    if bundle["run"]["stop_reason"] == "user_cancel":
                        break
                    event("baseline_completed", f"{phase} completed")
                original_unchanged = tree_digest(inventory(repository)) == snap["repository_hash"]
                snapshot_unchanged = tree_digest(inventory(source)) == snap["repository_hash"]
                if not original_unchanged or not snapshot_unchanged or tree_digest(inventory(prepared)) != profile["prepared_tree_hash"]:
                    raise ContractError("Input or prepared artifacts changed during execution")
                with store.finalization(run_id) as cancellation_accepted:
                    if cancellation_accepted or signal_cancel:
                        bundle['run']['stop_reason'] = 'user_cancel'
                    bundle["run"].update(stage="completed", updated_at=now())
                    computed = assess(bundle, config, fixture_manifest)
                    bundle["report"].update(computed)
                    event("run_completed", computed["outcome"])
                    bundle['events'] = store.events(run_id)
                    atomic_json(run_dir / 'events.json', bundle['events'])
                    for p in ["config.json", "environment.json", "fixture-manifest.json", "doctor.json", "preparation.log"] + [r.relative_to(run_dir).as_posix() for r in (run_dir / 'logs').glob('*')]:
                        if (run_dir / p).is_file():
                            data = (run_dir / p).read_bytes()
                            bundle["report"]["artifacts"].append({"path": p, "sha256": digest(data), "bytes": len(data)})
                    validate(bundle, "evidence-bundle")
                    atomic_json(run_dir / "evidence-bundle.json", bundle)
                    (run_dir / "REPORT.md").write_text(render_report(bundle))
                    atomic_json(run_dir / "integrity.json", {"original_unchanged": original_unchanged, "snapshot_unchanged": snapshot_unchanged})
                    _index_export(run_dir)
                    store.finish(run_id, computed["outcome"])
                return {"run_id": run_id, "directory": str(run_dir), "outcome": computed["outcome"], "checks": [{"phase": c["phase"], "id": c["check_id"], "status": c["status"], "counts": c["counts"]} for c in bundle["checks"]]}
            except BaseException as error:
                outcome = "CANCELLED" if isinstance(error, (InterruptedError, KeyboardInterrupt)) or cancelled() else "VERIFICATION_INCOMPLETE"
                code = "CANCELLED" if outcome == "CANCELLED" else "EXECUTION_SETUP_OR_INTEGRITY_FAILED"
                atomic_json(run_dir / "failure.json", {"outcome": outcome, "error_code": code, "exception_type": type(error).__name__, "detail": str(error)[:1000], "no_verified_claim": True})
                atomic_json(run_dir / 'events.json', store.events(run_id))
                _index_export(run_dir)
                store.finish(run_id, outcome, code)
                return {"run_id": run_id, "directory": str(run_dir), "outcome": outcome, "error_code": code}
    finally:
        store.close()
        for number, handler in old_handlers.items():
            signal.signal(number, handler)


def render_report(bundle):
    lines = ["# Phase 2 baseline execution", "", "Outcome: **" + bundle["report"]["outcome"] + "**", "", bundle["report"]["verification_scope"], "", "| Phase | Check | Result | Passed / Collected |", "| --- | --- | --- | --- |"]
    for r in bundle["checks"]:
        lines.append(f"| {r['phase']} | {r['check_id']} | {r['status']} | {r['counts']['passed']} / {r['counts']['collected']} |")
    lines += ["", "## Limits", ""] + ["- " + x for x in bundle["report"]["limitations"]]
    return "\n".join(lines) + "\n"
