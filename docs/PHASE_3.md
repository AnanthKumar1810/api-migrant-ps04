# Phase 3 — contract differences and source impact

Release 0.3.0 adds a read-only analysis command. It answers: **which declared API changes have evidence of use in this Python consumer, and where does static analysis stop?** It does not generate, approve or verify a patch.

## Run it

Use Python 3.12. From the source directory in PowerShell:

```powershell
$env:PYTHONPATH = "$PWD\src"
python -B -m api_migration analyze --repo examples/analysis-invoice-repo --output ../invoice-analysis
```

On Linux, set `PYTHONPATH="$PWD/src"` and run the same module command. Install the controller's pinned `jsonschema==4.26.0` dependency. A source-only Windows environment may instead use PowerShell 7.4+ `Test-Json`; it validates the same Draft 2020-12 schemas. Missing validators fail closed. Consumer dependencies such as requests/httpx are not needed for analysis because consumer imports are never executed.

The output directory must be new and outside the consumer repository. Exit **2** means a report requiring review was produced; it is also the error exit, distinguished by the JSON error object and absence of a completed report. This release always requires review because its bounded profile cannot establish complete absence of impact. Exit 0 is reserved for a later qualified review policy. Do not make a CI success gate from the existence of a report.

## The implementation, in order

| Module | Responsibility and reason |
| --- | --- |
| `analysis.py` | Validate configuration; read bounded configured inputs; reject path escapes/reparse points; hash exact bytes; run comparison and tracing; check inputs again; publish JSON, Markdown and their manifest. |
| `contract_diff.py` | Pair operations by method/path, then unique operationId with unchanged method. Resolve local component references with cycle handling. Compare fields and produce structural rename proposals. |
| `source_analysis.py` | Parse Python into ASTs, bind symbolic imports and follow bounded local calls. Track dictionary keys into requests/synchronous-httpx calls and response JSON keys back to those calls. |
| `schema_validation.py` | Use an installed standards validator when the Python dependency is unavailable on Windows. Input is passed in files to a fixed PowerShell program, never interpolated as executable code. |
| `cli.py` | Keep analysis portable through lazy execution imports. Refuse Linux execution/store commands on Windows with an explicit error. |
| `analysis.schema.json` | Separate static findings from the execution/verification evidence contract. A static report cannot claim that execution happened. |

The reader hashes configuration, both specifications, migration notes if configured, and every selected Python file. The analysis ID also includes engine version and profile. Repeating the same analysis produces identical JSON bytes. Repository bytes are checked again before publication; this detects ordinary checkout changes and additions/removals. This is a local single-user reader, not a race-proof filesystem snapshot against a hostile process. Phase 2's Linux snapshot and isolation remain necessary before executing untrusted code. Publication creates a new directory exclusively; a crash can leave a partial directory, which must not be treated as a complete report without its manifest.

## What the comparator supports

OpenAPI 3.0/3.1 JSON documents with explicit operations, JSON object fields, nested object properties, local component references, basic parameter definitions, servers and security. It emits removed/added fields, required-field changes, field-schema changes, endpoint changes and operation additions/removals. Nullable normalization equates a 3.0 nullable string with a 3.1 string/null union. Pointer segments escape `/` and `~` and referenced fields point into the actual component definition.

Changed operation metadata also receives a review finding. This catches changes such as a request-body requirement or response status/media definition without pretending to classify their compatibility. `potentially_breaking` is a conservative signal, not a complete OpenAPI compatibility verdict. Constraints and required lists are compared structurally; they are not proven wider or narrower. Arrays, compositions, recursive references and unsupported schema forms produce explicit issues where encountered. Schema roots, callbacks, links, webhooks and full JSON Schema compatibility still require review. Invalid local/external references fail visibly; no reference URL is fetched. The bounded parser is not an OpenAPI meta-schema validator.

Removed `customer_name` plus added `customer_display_name` with identical types yields two changes and a **proposed mapping**. Matching shapes cannot establish equivalent business meaning. One-to-many and many-to-one shape matches are marked ambiguous. Migration notes are hashed as guidance, never executed or automatically accepted as approval. This phase has no mapping approval endpoint; explicit mapping review belongs with candidate preparation.

## What the source tracer supports

Literal imports and aliases, local module functions, simple synchronous class wrappers, constants, dictionary construction/assignment/update/unpacking when resolvable, requests functions/Sessions and synchronous httpx functions/Clients. HTTPX base paths are preserved when resolving a relative request path. JSON response indexing and `.get()` can cross local return boundaries. Call-depth and instruction budgets bound the work.

An evidence entry links the exact contract change ID to a call ID and a source range. Columns are Python AST UTF-8 byte offsets; lines start at 1. Snippets are limited to 600 characters. Request-key provenance stays at dictionary construction, even when that dictionary is passed through a wrapper. Response provenance stays with the originating HTTP call. Different known API origins do not match solely because their paths or field names agree.

`confirmed` means the supported static flow and operation identity were resolved; it does **not** mean execution, reachability, business equivalence, or verified breakage. An unknown API origin, ambiguous endpoint, unknown payload, dynamic key, unsupported async call, recursion/depth limit, unsupported HTTP library or parse error produces candidate evidence or a coverage gap. Response accesses are not conditioned on an observed status. Loops, exception-dependent state, dynamic Python, variadic wrappers, runtime import resolution and monkey-patching cannot be proven by this profile. No finding means no evidence was found within this scope; it never means the repository is unaffected.

## Actual example

The separate analysis fixture has three modules: `payloads.py` builds the request, `client.py` sends it through an HTTPX Client and returns decoded JSON, and `service.py` reads the invoice ID. Another function contains an unrelated `customer_name` dictionary.

The supplied run reports **5 changes, 4 usage entries, 2 proposed mappings, 0 source coverage gaps**. The usages are an endpoint reference, a confirmed request key, a candidate added-request-field requirement, and a confirmed response key. The unrelated dictionary receives no usage finding. Zero source gaps does not remove the declared profile limits. The resulting status remains `NOT_PERFORMED` for verification and requires review.

The Phase 2 invoice fixture uses urllib as its execution bootstrap. This release deliberately keeps it unchanged and uses a separate requests/httpx analysis fixture. It does not claim end-to-end analysis coverage for that urllib fixture, and does not update its executed evidence or clear its coverage flags.

## Validation and boundaries

Run `python -B tests_py/test_phase3.py`, `node --test tests/contracts.test.cjs`, and `node tools/check-contracts.cjs`. Phase 3 includes 36 tests, including parity against 29 existing JavaScript policy vectors; the Node suite preserves 37 regressions and its schema cases. Actual output is included in `phase3-evidence/`.

The current Windows run did not rerun the 40 Linux Phase 2 tests. Their old logs are historical evidence, not validation of this release's Linux execution path. Source changes to shared contract loading/CLI must also pass those tests on a supported Linux host before deploying the combined execution service. No new wheel was built here because the copied interpreter lacks build dependencies. This deliverable is a source release; old 0.2 wheels are excluded from its ZIP.

## Next implementation boundary

Candidate preparation should consume reviewed change IDs, mapping decisions and these input hashes. Reject changed inputs before editing. Restrict edits to approved source roots, preserve tests/contracts, and run original/candidate behavioral checks in Phase 2 isolation. Only that evidence can support a verified-patch result. A model may propose a transformation; it must never supply its own authoritative mapping or verification verdict.
