"""Exercise the original browser parser's regression cases at the raw JSON boundary."""
import json
import unittest

from server import analysis_input


class ContractImportTests(unittest.TestCase):
    def decode(self, side, text):
        raw = {side + '_spec_json': text}
        result = analysis_input(raw)
        self.assertEqual(raw, {side + '_spec_json': text})
        return result[side + '_spec']

    def test_duplicates_including_encoded_names_and_array_items(self):
        for side in ('old', 'new'):
            for text in ('{"a":0,"a":2}', r'{"a":0,"\u0061":1}',
                         '{"x":[{"a":0,"a":1}]}', '{"x" : 1, "x" : 2}'):
                with self.subTest(side=side, text=text), self.assertRaisesRegex(
                        ValueError, side + '_spec: Duplicate JSON'):
                    self.decode(side, text)

    def test_keys_in_distinct_scopes_and_quoted_braces(self):
        for side in ('old', 'new'):
            for text in ('{"a":{"a":2}}', '[{"a":0},{"a":1}]',
                         r'{"a":"} { \"x\":","x":0}', '{"name":"వాయిస్"}'):
                with self.subTest(side=side, text=text):
                    self.assertEqual(self.decode(side, text), json.loads(text))

    def test_incomplete_json_identifies_the_affected_editor(self):
        for side in ('old', 'new'):
            with self.subTest(side=side), self.assertRaisesRegex(ValueError, side + '_spec: invalid JSON'):
                self.decode(side, '{"a":')
