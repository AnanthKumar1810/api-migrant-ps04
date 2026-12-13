import copy
import json
import unittest
from unittest.mock import patch
import build_catalog
import intent_planner as ai
import isolated_verification as iv
import draft_pr
import engine


class Acceptance(unittest.TestCase):
    def test_model(self):
        body = dict(request="Move order search",consent=True)
        good = dict(sample="orders",mode="migrate",source="GET /v1/orders",
                    target="POST /v2/orders/search",confidence=.92,tools=ai.TOOLS)
        values = iter([dict(good,target="invented"),good])
        self.assertEqual(ai.plan(body,lambda _:next(values))["attempts"],2)
        for bad in [dict(good,confidence=.4),dict(good,tools=["publish"]),dict(good,sample="customer")]:
            with self.assertRaises(ValueError):
                ai.plan(body,lambda _:bad)
        with self.assertRaises(PermissionError):
            ai.plan({},lambda _:good)

    def test_scope(self):
        value = engine.sample_input()
        c = engine.build_candidate(value,engine.analyze(value)["findings"][0]["id"])
        plan = iv.plan({"files":[{"path":"test_scope.py","content":"import unittest"}],"timeout_seconds":10},value["files"])
        result = dict(status="passed",tests=1,passed=1,skipped=0,failed=0,executed_source_files=["client.py"],executed_lines={"client.py":[1]})
        with patch.object(iv,"invoke",return_value=dict(qualification={},matrix=[dict(status="failed",tests=1),result])):
            self.assertEqual(iv.verify(value,c,plan)["status"],"failed")
            result["executed_lines"]["client.py"]=[c["edits"][0]["call_line"]]
            self.assertEqual(iv.verify(value,c,plan)["status"],"passed")

    def test_registered(self):
        value = engine.sample_input()
        c = engine.build_candidate(value,engine.analyze(value)["findings"][0]["id"])
        verification = engine.verify(value,c)
        self.assertEqual(verification["status"],"passed")
        r = dict(input=value,candidate=c,verification=verification,approved=True,approval={"candidate_hash":c["candidate_hash"]})
        self.assertEqual(draft_pr.checked_patch(dict(run=r,integrity_sha256=engine.digest(r)))[0],c["diff"])
        r["approved"]=False
        with self.assertRaises(ValueError):
            draft_pr.checked_patch(dict(run=r,integrity_sha256=engine.digest(r)))

    def test_catalog(self):
        self.assertEqual(len(build_catalog.build()),4)
