# API migration impact analysis

Analysis: `analysis-c983d6153ad748b325a8`

2 structural changes; 2 source usages; 0 source coverage gaps.

This is read-only static analysis. Verification has not been performed.

## Changes

- `change-d0a57fcedac167393b30`: request_field_removed in POST /invoices (request).
- `change-d0321fa0a9b40dae5b42`: request_field_added in POST /invoices (request).

## Source evidence

- candidate: src/client.py:6 — request_shape → change-d0321fa0a9b40dae5b42
- confirmed: src/payloads.py:2 — request_field → change-d0a57fcedac167393b30

## Coverage gaps


## Limits

- Static evidence does not prove runtime reachability or integration correctness.
- Unreported usages are not proven absent; only configured Python roots are inspected.
- Schema roots, media-type/status changes, callbacks, links and webhooks require manual review.
- Only JSON object fields, basic parameters, endpoints, servers and security are compared.
- Response accesses are not conditioned on an observed HTTP status.
- Matching removed and added fields produces proposals, never an approved semantic rename.
