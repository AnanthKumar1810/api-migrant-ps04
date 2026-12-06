"""Cross-platform schema-case bridge used by the original Node conformance suite."""
import json
import sys
from jsonschema import Draft202012Validator
rows = json.load(open(sys.argv[1]))
results = []
for row in rows:
    schema = json.load(open(row['schema']))
    Draft202012Validator.check_schema(schema)
    results.append({'name': row['name'], 'valid': Draft202012Validator(schema).is_valid(row['instance']), 'expected': row['expected']})
print(json.dumps(results))
