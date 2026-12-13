import unittest
import project_goal
import engine


class GoalTests(unittest.TestCase):
    def test_custom(self):
        import json
        value = json.loads(json.dumps(engine.sample_input()).replace("user_id","member_code").replace("customer_id","buyer_code").replace("/customers","/accounts"))
        findings = engine.analyze(value)["findings"]
        self.assertTrue(project_goal.choose("Rename member_code to buyer_code on /accounts",findings)[0])
        for phrase in ("Rename buyer_code to member_code", "Use another_id on /accounts", "publish changes", "rename member_code to buyer_code on /cart"):
            self.assertIsNone(project_goal.choose(phrase, findings)[0])
        self.assertIsNone(project_goal.choose("inspect member_code",findings+findings)[0])
