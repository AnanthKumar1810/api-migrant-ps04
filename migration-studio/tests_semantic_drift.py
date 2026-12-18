import copy
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_replay as build
import semantic_drift as drift


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.old = drift.payment_contract("Indian rupees")
        self.new = drift.payment_contract("paise")
        self.key = drift.detect(self.old, self.new)["binding"]

    def test_silent_failure(self):
        out = drift.replay(self.old, self.new, 5000)
        self.assertEqual(out["broken"], dict(http=200, wire=5000, booked="50.00", matches=False))
        self.assertEqual(out["original"]["booked"], "5000.00")
        self.assertIsNone(out["patched"])

    def test_converted(self):
        for n in [1, 99, 101, 5000, drift.MAX_RUPEES]:
            out = drift.replay(self.old, self.new, n, confirmation=self.key)
            self.assertTrue(out["patched"]["matches"])
            self.assertEqual(out["patched"]["wire"], n*100)
            self.assertEqual(out["patched"]["booked"], str(n)+".00")

    def test_invalid_inputs(self):
        for n in [False, 0, -1, 1.01, "10", None, drift.MAX_RUPEES+1]:
            with self.assertRaises(ValueError):
                drift.replay(self.old, self.new, n, confirmation=self.key)

    def test_new_version_requires_new_confirmation(self):
        self.new["info"]["version"] = "2"
        self.assertNotEqual(drift.detect(self.old, self.new)["binding"], self.key)
        with self.assertRaises(ValueError):
            drift.replay(self.old, self.new, 5000, confirmation=self.key)

    def test_no_stale_approval(self):
        for spec in (self.old, self.new):
            spec["info"]["title"] = "Different service"
        with self.assertRaises(ValueError):
            drift.replay(self.old, self.new, 5, confirmation=self.key)

    def test_ambiguous_or_unrelated_drift(self):
        for s in [self.old, drift.payment_contract("cents"), {}, {"paths": {}}, dict(self.new,openapi="3.1.0")]:
            with self.assertRaises(ValueError):
                drift.detect(self.old, s)
        for key, value in [("minimum",10),("type","number"),("maximum",1000)]:
            spec = copy.deepcopy(self.new)
            spec["paths"]["/payments"]["post"]["requestBody"]["content"]["application/json"]["schema"]["properties"]["amount"][key] = value
            with self.assertRaises(ValueError):
                drift.detect(self.old, spec)

    def test_studio_content_and_csp(self):
        html = build.PUBLIC.read_text(encoding="utf-8")
        scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
        self.assertEqual(len(scripts), 2)
        for script in scripts:
            self.assertIn("'"+build.digest(script)+"'", html)
        self.assertEqual(scripts[-1], build.bundle())
        self.assertTrue(build.LOCAL.read_text(encoding="utf-8").rstrip().endswith(scripts[-1]))
