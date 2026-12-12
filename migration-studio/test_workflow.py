"""Independent HTTP workflow checks. Starts an isolated application state directory.

These checks exercise the same server actions as the UI. They do not qualify
browser rendering or arbitrary consumer execution.
"""
import copy
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent


class WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="migration-studio-qa-")
        cls.start_server()

    @classmethod
    def start_server(cls):
        cls.proc = subprocess.Popen(
            [sys.executable, "-u", str(ROOT / "server.py"), "--port", "0", "--state-dir", cls.temp.name],
            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        output = queue.Queue()
        def read_output():
            for line in cls.proc.stdout:
                output.put(line)
        threading.Thread(target=read_output, daemon=True).start()
        deadline = time.monotonic() + 20
        lines = []
        while time.monotonic() < deadline:
            try:
                line = output.get(timeout=.2)
            except queue.Empty:
                if cls.proc.poll() is not None:
                    raise RuntimeError("Server exited: " + cls.proc.stderr.read())
                continue
            lines.append(line)
            match = re.search(r"http://127\.0\.0\.1:\d+", line)
            if match:
                cls.base = match.group(0)
                break
        else:
            cls.proc.terminate()
            raise RuntimeError("No startup URL: " + "".join(lines))
        with urlopen(cls.base + "/api/status", timeout=10) as response:
            status = json.load(response)
        cls.csrf = status["csrf_token"]

    @classmethod
    def stop_server(cls):
        cls.proc.terminate()
        try:
            cls.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            cls.proc.kill()
            cls.proc.wait(timeout=5)
        cls.proc.stdout.close()
        cls.proc.stderr.close()

    @classmethod
    def tearDownClass(cls):
        cls.stop_server()
        cls.temp.cleanup()

    def call(self, path, data=None, *, csrf=True, headers=None):
        request_headers = {"Accept": "application/json"}
        if data is not None:
            request_headers["Content-Type"] = "application/json"
            if csrf:
                request_headers["X-CSRF-Token"] = self.csrf
        request_headers.update(headers or {})
        req = Request(self.base + path,
                      data=None if data is None else json.dumps(data).encode(),
                      headers=request_headers)
        try:
            # The real runner has three separately bounded 15-second stages.
            # Allow their combined bound and teardown on a busy Windows host.
            response = urlopen(req, timeout=65)
        except HTTPError as error:
            response = error
        with response:
            body = response.read().decode("utf-8")
            return response.status, json.loads(body) if "json" in response.headers.get("Content-Type", "") else body

    def ok(self, path, data=None):
        code, value = self.call(path, data)
        self.assertGreaterEqual(code, 200, value)
        self.assertLess(code, 300, value)
        return value

    def sample(self):
        return self.ok("/api/sample")

    def analyzed(self, input_value=None):
        return self.ok("/api/analyze", {"input": input_value or self.sample()})

    def candidate(self, run):
        finding = next(f for f in run["analysis"]["findings"] if f.get("repair_supported"))
        return self.ok(f"/api/runs/{run['id']}/candidate", {
            "revision": run["revision"], "finding_id": finding["id"], "mapping_confirmed": True,
        })

    def approved(self, run):
        return self.ok(f"/api/runs/{run['id']}/approve", {
            "revision": run["revision"], "candidate_hash": run["candidate"]["candidate_hash"], "reviewed": True,
        })

    def rejected(self, path, payload):
        code, value = self.call(path, payload)
        self.assertGreaterEqual(code, 400, value)
        self.assertIsInstance(value, dict)
        self.assertTrue(value.get("error") or value.get("detail"), value)
        return value

    def test_01_initial_export_cannot_claim_verification(self):
        run = self.analyzed()
        self.assertFalse(run["approved"])
        self.assertIsNone(run.get("verification"))
        exported = self.ok(f"/api/runs/{run['id']}/export")
        self.assertNotIn('"status": "verified"', json.dumps(exported).lower())
        self.assertNotIn('"outcome": "verified_patch"', json.dumps(exported).lower())

    def test_02_mapping_confirmation_is_required(self):
        run = self.analyzed()
        finding = next(f for f in run["analysis"]["findings"] if f.get("repair_supported"))
        self.rejected(f"/api/runs/{run['id']}/candidate", {
            "revision": run["revision"], "finding_id": finding["id"], "mapping_confirmed": False,
        })
        after = self.ok(f"/api/runs/{run['id']}")
        self.assertIsNone(after.get("candidate"))

    def test_03_exact_candidate_review_is_required(self):
        run = self.candidate(self.analyzed())
        route = f"/api/runs/{run['id']}/approve"
        self.rejected(route, {"revision": run["revision"], "candidate_hash": "0" * 64, "reviewed": True})
        self.rejected(route, {"revision": run["revision"], "candidate_hash": run["candidate"]["candidate_hash"], "reviewed": False})
        after = self.ok(f"/api/runs/{run['id']}")
        self.assertFalse(after["approved"])

    def test_04_execution_requires_approval_and_explicit_intent(self):
        run = self.candidate(self.analyzed())
        self.rejected(f"/api/runs/{run['id']}/verify", {"revision": run["revision"], "execute_confirmed": True})
        run = self.approved(run)
        self.rejected(f"/api/runs/{run['id']}/verify", {"revision": run["revision"], "execute_confirmed": False})
        after = self.ok(f"/api/runs/{run['id']}")
        self.assertIsNone(after.get("verification"))

    def test_05_stale_screen_cannot_approve(self):
        initial = self.analyzed()
        run = self.candidate(initial)
        self.rejected(f"/api/runs/{run['id']}/approve", {
            "revision": initial["revision"], "candidate_hash": run["candidate"]["candidate_hash"], "reviewed": True,
        })
        self.assertFalse(self.ok(f"/api/runs/{run['id']}")["approved"])

    def test_06_fixture_runs_real_red_to_green_checks(self):
        original_input = self.sample()
        run = self.approved(self.candidate(self.analyzed(original_input)))
        final = self.ok(f"/api/runs/{run['id']}/verify", {"revision": run["revision"], "execute_confirmed": True})
        self.assertIsInstance(final.get("verification"), dict)
        verification = final["verification"]
        self.assertTrue(verification.get("executed"), verification)
        self.assertEqual(verification.get("status"), "passed", verification)
        rows = verification["matrix"]
        self.assertEqual([row["label"] for row in rows], ["Original / old API", "Original / new API", "Candidate / new API"])
        self.assertEqual([(row["passed"], row["failed"], row["total"]) for row in rows], [(4, 0, 4), (0, 4, 4), (4, 0, 4)])
        for row in rows:
            self.assertEqual(len(row["cases"]), 4)
            self.assertIsInstance(row["exit_code"], int)
        self.assertEqual(final["input"], original_input, "Candidate or verification changed the original input")
        exported = self.ok(f"/api/runs/{run['id']}/export")
        self.assertIsInstance(exported, dict)
        code, patch = self.call(f"/api/runs/{run['id']}/patch")
        self.assertEqual(code, 200)
        self.assertIn("customer_id", patch)

    def test_07_custom_source_is_never_executed_as_registered_sample(self):
        custom = copy.deepcopy(self.sample())
        custom["files"][0]["content"] += "\n# This is an unregistered customer source snapshot.\n"
        run = self.approved(self.candidate(self.analyzed(custom)))
        code, final = self.call(f"/api/runs/{run['id']}/verify", {"revision": run["revision"], "execute_confirmed": True})
        if code >= 400:
            self.assertTrue(final.get("error") or final.get("detail"), final)
        else:
            verification = final.get("verification", {})
            self.assertFalse(verification.get("executed"), verification)
            self.assertEqual(verification.get("matrix"), [], verification)
            serialized = json.dumps(verification).lower()
            self.assertTrue("unsupported" in serialized or "not_run" in serialized, serialized)
            self.assertNotIn('"outcome": "verified_patch"', serialized)

    def test_08_source_paths_cannot_escape_workspace(self):
        bad = copy.deepcopy(self.sample())
        bad["files"][0]["path"] = "../outside.py"
        self.rejected("/api/analyze", {"input": bad})

    def test_09_mutation_requires_csrf(self):
        code, value = self.call("/api/analyze", {"input": self.sample()}, csrf=False)
        self.assertGreaterEqual(code, 400, value)

    def test_10_invalid_contract_has_actionable_error(self):
        bad = copy.deepcopy(self.sample())
        bad["new_spec"] = {"openapi": "2.0", "paths": {}}
        value = self.rejected("/api/analyze", {"input": bad})
        self.assertGreater(len(str(value.get("detail", value.get("error", "")))), 5)

    def test_11_rejected_finding_id_does_not_mutate_run(self):
        run = self.analyzed()
        self.rejected(f"/api/runs/{run['id']}/candidate", {
            "revision": run["revision"], "finding_id": "invented-finding", "mapping_confirmed": True,
        })
        after = self.ok(f"/api/runs/{run['id']}")
        self.assertEqual(after["revision"], run["revision"])
        self.assertIsNone(after.get("candidate"))

    def test_12_history_and_review_survive_server_restart(self):
        run = self.approved(self.candidate(self.analyzed()))
        self.__class__.stop_server()
        self.__class__.start_server()
        after = self.ok(f"/api/runs/{run['id']}")
        self.assertEqual(after["id"], run["id"])
        self.assertEqual(after["revision"], run["revision"])
        self.assertEqual(after["candidate"]["candidate_hash"], run["candidate"]["candidate_hash"])
        self.assertTrue(after["approved"])
        status = self.ok("/api/status")
        self.assertIn(run["id"], [r["id"] for r in status["runs"]])

    def test_13_reject_requires_a_candidate_and_clears_approval(self):
        run = self.analyzed()
        self.rejected(f"/api/runs/{run['id']}/reject", {"revision": run["revision"]})
        after = self.ok(f"/api/runs/{run['id']}")
        self.assertEqual(after["revision"], run["revision"])
        self.assertEqual(after["stage"], run["stage"])
        approved = self.approved(self.candidate(after))
        rejected = self.ok(f"/api/runs/{run['id']}/reject", {"revision": approved["revision"]})
        self.assertFalse(rejected["approved"])
        self.assertIsNone(rejected.get("candidate"))
        self.assertIsNone(rejected.get("verification"))
        self.rejected(f"/api/runs/{run['id']}/approve", {
            "revision": rejected["revision"], "candidate_hash": approved["candidate"]["candidate_hash"], "reviewed": True,
        })
        self.rejected(f"/api/runs/{run['id']}/verify", {"revision": rejected["revision"], "execute_confirmed": True})

    def edit_persisted_run(self, run, change):
        self.__class__.stop_server()
        path = Path(self.temp.name) / (run["id"] + ".json")
        stored = json.loads(path.read_text(encoding="utf-8"))
        change(stored)
        path.write_text(json.dumps(stored), encoding="utf-8")
        self.__class__.start_server()

    def test_14_changed_candidate_cannot_be_approved_executed_or_exported(self):
        mutations = {
            "source": lambda r: r["candidate"]["files"][0].update(content=r["candidate"]["files"][0]["content"] + "\n# changed after review\n"),
            "diff": lambda r: r["candidate"].update(diff=r["candidate"]["diff"] + "\n# misleading displayed patch\n"),
            "hash": lambda r: r["candidate"].update(candidate_hash="0" * 64),
        }
        for label, change in mutations.items():
            with self.subTest(label=label):
                run = self.approved(self.candidate(self.analyzed()))
                self.edit_persisted_run(run, change)
                code, value = self.call(f"/api/runs/{run['id']}/export")
                self.assertGreaterEqual(code, 400, value)
                self.rejected(f"/api/runs/{run['id']}/approve", {
                    "revision": run["revision"], "candidate_hash": run["candidate"]["candidate_hash"], "reviewed": True,
                })
                self.rejected(f"/api/runs/{run['id']}/verify", {
                    "revision": run["revision"], "execute_confirmed": True,
                })

    def test_15_inconsistent_persisted_pass_is_not_exported_as_evidence(self):
        run = self.approved(self.candidate(self.analyzed()))
        def invent_pass(stored):
            stored["verification"] = {"status": "passed", "executed": False, "matrix": []}
            stored["stage"] = "results"
        self.edit_persisted_run(run, invent_pass)
        code, value = self.call(f"/api/runs/{run['id']}/export")
        self.assertGreaterEqual(code, 400, value)

    def test_16_model_generation_requires_separate_data_consent(self):
        run = self.analyzed()
        finding = next(f for f in run["analysis"]["findings"] if f.get("repair_supported"))
        value = self.rejected(f"/api/runs/{run['id']}/candidate", {
            "revision": run["revision"], "finding_id": finding["id"],
            "mapping_confirmed": True, "use_model": True,
        })
        self.assertIn("confirm", value["detail"].lower())
        after = self.ok(f"/api/runs/{run['id']}")
        self.assertEqual(after["input"], run["input"])
        self.assertEqual(after["revision"], run["revision"])
        self.assertIsNone(after.get("candidate"))

    def test_17_malformed_contract_shapes_are_actionable_input_errors(self):
        mutations = {
            "invalid version": lambda s: s.update(openapi="3.0garbage"),
            "operation list": lambda s: s["paths"]["/customers"].update(post=[]),
            "properties list": lambda s: s["paths"]["/customers"]["post"]["requestBody"]["content"]["application/json"]["schema"].update(properties=[]),
            "parameters object": lambda s: s["paths"]["/customers"]["post"].update(parameters={}),
            "responses list": lambda s: s["paths"]["/customers"]["post"].update(responses=[]),
        }
        for label, change in mutations.items():
            with self.subTest(label=label):
                bad = copy.deepcopy(self.sample())
                change(bad["new_spec"])
                before = len(self.ok("/api/status")["runs"])
                code, value = self.call("/api/analyze", {"input": bad})
                self.assertEqual(code, 400, value)
                self.assertTrue(value.get("detail"), value)
                self.assertEqual(len(self.ok("/api/status")["runs"]), before)

    def test_18_source_bounds_and_duplicate_names_are_rejected(self):
        cases = []
        large = copy.deepcopy(self.sample())
        large["files"][0]["content"] = "#" + "a" * 256_001
        cases.append(large)
        many = copy.deepcopy(self.sample())
        many["files"] = [{"path": f"file_{i}.py", "content": "pass\n"} for i in range(31)]
        cases.append(many)
        duplicate = copy.deepcopy(self.sample())
        duplicate["files"].append({"path": "CLIENT.py", "content": "pass\n"})
        cases.append(duplicate)
        for bad in cases:
            with self.subTest(file_count=len(bad["files"])):
                code, value = self.call("/api/analyze", {"input": bad})
                self.assertEqual(code, 400, value)

    def test_19_input_identity_is_checked_when_loading_and_exporting(self):
        run = self.analyzed()
        def modify_input(stored):
            stored["input"]["files"][0]["content"] += "\n# changed after analysis\n"
        self.edit_persisted_run(run, modify_input)
        for route in (f"/api/runs/{run['id']}", f"/api/runs/{run['id']}/export"):
            code, value = self.call(route)
            self.assertEqual(code, 409, value)

    def test_20_regeneration_clears_prior_approval_and_verification(self):
        run = self.approved(self.candidate(self.analyzed()))
        finished = self.ok(f"/api/runs/{run['id']}/verify", {"revision": run["revision"], "execute_confirmed": True})
        regenerated = self.candidate(finished)
        self.assertFalse(regenerated["approved"])
        self.assertIsNone(regenerated.get("approval"))
        self.assertIsNone(regenerated.get("verification"))
        self.rejected(f"/api/runs/{run['id']}/verify", {"revision": regenerated["revision"], "execute_confirmed": True})

    def test_21_unapproved_patch_export_remains_explicitly_unverified(self):
        run = self.candidate(self.analyzed())
        exported = self.ok(f"/api/runs/{run['id']}/export")
        self.assertEqual(exported["verification_status"], "not_verified")
        self.assertFalse(exported["source_repository_modified"])
        self.assertIsNone(exported["run"]["verification"])

    def test_22_display_name_does_not_change_registered_execution_identity(self):
        inputs = copy.deepcopy(self.sample())
        inputs["name"] = "My review title"
        run = self.analyzed(inputs)
        self.assertTrue(run["verification_supported"])
        inputs["files"][0]["path"] = "other_client.py"
        other = self.analyzed(inputs)
        self.assertFalse(other["verification_supported"])

    def test_23_shadowed_module_is_not_an_automatic_repair(self):
        inputs = copy.deepcopy(self.sample())
        inputs["files"][0]["content"] = inputs["files"][0]["content"].replace(
            "def create_customer(user_id):", "def create_customer(user_id, httpx):")
        run = self.analyzed(inputs)
        self.assertFalse(any(f.get("repair_supported") for f in run["analysis"]["findings"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
