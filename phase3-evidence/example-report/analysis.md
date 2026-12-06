# API migration impact analysis

Analysis: `analysis-b131f2779187cf031b26`

5 structural changes; 4 source usages; 0 source coverage gaps.

This is read-only static analysis. Verification has not been performed.

## Changes

- `change-5c1ac44958775837bc39`: endpoint_path_changed in POST /invoices (operation).
- `change-d6df9bb5d46dc6ad7ad3`: request_field_removed in POST /invoices (request).
- `change-1ab44f9323a4a5a88353`: request_field_added in POST /invoices (request).
- `change-1fdfd9f9d752d0d8f581`: response_field_removed in POST /invoices (response:201).
- `change-2b270e8798ace902467d`: response_field_added in POST /invoices (response:201).

## Source evidence

- confirmed: src/client.py:6 — endpoint → change-5c1ac44958775837bc39
- candidate: src/client.py:6 — request_shape → change-1ab44f9323a4a5a88353
- confirmed: src/payloads.py:2 — request_field → change-d6df9bb5d46dc6ad7ad3
- confirmed: src/service.py:5 — response_field → change-1fdfd9f9d752d0d8f581

## Coverage gaps


## Limits

- Static evidence does not prove runtime reachability or integration correctness.
- Unreported usages are not proven absent; only configured Python roots are inspected.
- Schema roots, media-type/status changes, callbacks, links and webhooks require manual review.
- Only JSON object fields, basic parameters, endpoints, servers and security are compared.
- Response accesses are not conditioned on an observed HTTP status.
- Matching removed and added fields produces proposals, never an approved semantic rename.
