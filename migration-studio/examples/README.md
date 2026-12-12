# Review examples

Start with **Load registered sample** in the application for the executable
walkthrough. The old-api.json, new-api.json and client.py files in this directory
are the same sample inputs split into files.

Two additional synthetic scenarios use reserved .test URLs:

- query-client/: import old-api.json and new-api.json into their contract fields,
  then import billing/client.py as source. This demonstrates a Requests query-key
  mapping for review and patch export.
- request-wrapper-review/: import the contracts and Python source from this
  directory. Its payload mutation blocks automatic preparation
  for the affected operation and requires manual review.

The corresponding .json files contain complete API input objects, equivalent to
the format returned by GET /api/sample. Programmatic clients submit these to
POST /api/analyze as {"input": <input object>}, using the request token returned
by GET /api/status. There is no whole-workspace JSON import button.

These are authored examples, not customer repositories or measured pilots.
Custom inputs never qualify for host execution. Review the exported patch in
your normal workflow; customer-code verification needs a qualified environment.
Only the exact registered sample and its reconstructed candidate can execute.
The runner uses real HTTPX under vendor/; dependency versions, wheel hashes and
licenses are included there. No HTTPX shim is used.

Version 1.2 adds four examples through the UI example picker and matching
directories/files here: local-json-alias; unique-endpoint-method-transport;
nested-response-and-unit-change; new-required-field-without-value. The first
two support constrained patch review/export. The latter two require manual
semantic decisions. None of these custom examples qualifies for host execution.
