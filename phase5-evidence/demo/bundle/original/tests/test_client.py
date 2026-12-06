import unittest
from payloads import build_payload

class PayloadTests(unittest.TestCase):
    def test_values(self):
        payload = build_payload("Ada", 42)
        self.assertEqual(payload["amount"], 42)
        self.assertIn("Ada", payload.values())
        self.assertEqual(len(payload), 2)
