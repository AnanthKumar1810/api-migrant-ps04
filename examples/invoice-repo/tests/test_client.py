import unittest
from invoice_codec import payload


class InvoiceTests(unittest.TestCase):
    def test_payload(self):
        self.assertEqual(payload("Alice", 1500), {"customer_name": "Alice", "amount": 1500})
