# Migration Studio 1.2.0 — evidence-driven migration review

A local Python API migration workspace: compare contracts, locate direct client calls, confirm a mapping, review an exact patch, approve it, execute the registered example and export evidence. This implementation was authored fresh during the hackathon window; it does not include the older release 0.8 code.

## Improvements in 1.2

Read [the architecture review and measured comparison](ARCHITECTURE_REVIEW.html).

- Bounded payload aliases and explicit declared-origin checks.
- A unique-operationId GET-to-POST / query-to-JSON proposal with fixed absolute
  origins, equivalent primitive field constraints and requiredness, and no
  authentication or response changes. Only direct module calls with a literal
  URL are supported. This case is review/export-only.
- Independent nonempty, meaningful-AST, symbol/signature, compile-only,
  protected-test and contract-linked-span validation gates. Ruff is not bundled
  or claimed as a current check. Generated edits never alter test paths.
- Per-edit source/spec evidence and changed file/call-site/edit counts.
- Review comments, retained rejected diffs, bounded model proposal attempts,
  per-file state display, a sequenced activity view and JSONL trace download.
- Comments/regeneration revoke approval and current verification. Revisions
  remain explicit, with no automatic replay. Failed model actions are retained
  and request a reload before another decision. Failed behavior checks remain
  failed; no model loop runs customer tests or weakens checks.
- Four new synthetic examples are available under **Explore additional migration
  cases**. The nested response/unit and required-business-value cases must stay
  manual; their values are not inferred from prose.

Reproduce the 18-case synthetic comparison with:

```sh
python benchmark_architecture.py
```

The exact 1.1 source baseline is bundled as `benchmarks/baseline-1.1.zip`.
The benchmark parses example source without running it. Its labeled corpus
is not a representative production accuracy or productivity evaluation.

Atomic candidate approval is used across files: partial per-file approval could
break coupled changes. Per-file states describe the candidate, not application
to the original repository. The trace and mutable review-state hashes provide
corruption detection, not authenticated identities or tamper-proof records.

## Start on Windows

Double-click **Start.cmd** in this folder. The portable Windows x64 Python runtime is included in the downloadable package. Keep the server window open while using the app, and stop it with Ctrl+C. The default URL is **http://127.0.0.1:8765**. If a copy is already running there, use that copy or stop it first.

The app must be served through its local server. Opening `static/index.html` as a file will not run the workflow.

On another operating system, use Python 3.12 or newer:

```sh
python server.py --open
```

No dependency installation, npm or Docker setup is required for the Windows package. The release bundles pinned HTTPX 0.28.1 and its dependencies for actual client verification, with their licenses and a hash manifest under vendor/. To choose another port or a different private history directory:

```sh
python server.py --port 8766 --state-dir /path/to/private-history
```

## Walk through the product

1. Choose **Load registered sample**, inspect its old/new contracts and Python source, then **Analyze inputs**.
2. Open the evidence for the removed `user_id` and added `customer_id` fields. Confirm the replacement meaning; the specification diff alone does not prove a rename.
3. Choose deterministic generation, or explicitly select and consent to the optional AI proposal. Then prepare the candidate.
4. Review the unified diff and rationale. Approve the exact candidate, or reject it to return to impact. Approving the patch does not execute it.
5. Confirm **Run the registered fixture checks** and run verification. Expect original/old 4/4, original/new 0/4, candidate/new 4/4. Inspect actual per-case logs.
6. Download the patch and review evidence JSON. This does not apply changes to your source repository, create a PR, merge or deploy.
7. Reload the page and open **Recent migrations** to resume a saved run. This section can be expanded on narrow screens.

## Custom inputs and support boundary

The input screen accepts pasted JSON contracts, `.json` file imports, and up to 30 Python source files with a combined 256 KB source limit (1 MB total HTTP request limit). Paths are relative `.py` paths. Analysis and candidate generation never execute uploaded source. Inputs and evidence are stored locally in the selected state directory and may contain private source; exported evidence also includes source.

Supported analysis is a subset of **OpenAPI 3.0.x JSON**, with bounded schema shape/size/operation checks, local `#/` references, and direct `requests`/`httpx` calls using literal top-level `json` or `params` dictionaries, plus sole-use straight-line local dictionary aliases through at most two assignments. Globals, mutation, reuse, capture, escape and uncertain control flow remain unsupported. A single removal/addition with matching primitive constraints and requiredness can become an inferred mapping for developer confirmation. Import shadowing, rebinding and ambiguous calls block automatic repair. Declared absolute API server origins are checked. Without declared servers, candidate matches remain method/path associations and require provider review. The patcher changes only the matched key token and preserves surrounding source. Source validation parses the candidate and checks the constrained edit. Analysis also reports unsupported added fields, authentication changes and some response/operation changes, but it is **not a comprehensive OpenAPI breaking-change detector**. Nested schema transformations, authentication changes, SDK migrations, arbitrary wrappers, full data flow, YAML and general dependency migration are outside the supported profile. Header/path/cookie requirement changes and referenced response-schema changes are reported for manual review; recursive response expansion is bounded.

The executable path is restricted to the exact registered sample contracts and source, plus its independently reconstructed candidate. Customer source can be analyzed, reviewed and exported, but **custom-code execution is unsupported**. Verification refusal is an explicit limitation, not a passing result.

The sample runs first-party code in subprocesses using the real bundled HTTPX library against a loopback HTTP contract fixture. The older adapter was removed. HTTPX version is recorded in the result; a missing dependency is an explicit failure. This is controlled sample execution on the host, **not a sandbox for arbitrary or hostile repositories**. Four declared behavior cases do not establish production correctness. Webhooks, rollout, real provider behavior and production data require separate validation.

## Optional AI assistance

The browser never receives an API key. Configure credentials in the server's environment before launch. Do not put secrets into source files or the downloadable evidence. Configuration variables:

| Variable | Meaning |
| --- | --- |
| `MIGRATION_PROVIDER` | `gemini` or `openai` |
| `GEMINI_API_KEY` | Server-side Google credential for Gemini |
| `OPENAI_API_KEY` | Server-side OpenAI credential |
| `MIGRATION_MODEL` | Optional model identifier override |

When no provider is selected, Gemini is selected if its credential exists; otherwise OpenAI is selected. The default Gemini alias is `gemini-flash-latest`; OpenAI defaults to `gpt-4.1-mini`. Aliases and provider access can change. The UI displays the selected provider and model before consent. Provider setup is optional: the deterministic workflow runs without credentials or external API access.

Selected changed Python files, the selected contract finding, spec-linked edit targets, recent review comments and bounded prior validation feedback are sent for AI generation after explicit consent. The default is one call; the user may opt into up to three calls (two invalid-output retries). Authentication/network/provider failures stop immediately. The budget is a product cost/latency limit, not a measured optimal strategy. The model must return an explanation and the complete changed-file contents. Every returned file must exactly match the constrained supported edit. Broader edits, formatting changes, invalid JSON and missing files are rejected; there is **no silent fallback** to deterministic success. The resulting artifact records generation mode, returned model identifier, usage and response digest. A model explanation is displayed as model output; it is not correctness proof. Temperature zero does not guarantee identical responses. This is process-inspired feedback prompting, not DIDACT training or general pytest-based repair.

Live testing on December 12, 2026 found the configured OpenAI request returned HTTP 401, and a fixed Gemini model identifier returned HTTP 404. Those failures were visible without saving a candidate. A discovery-returned Gemini alias succeeded; see the qualification report for the final live workflow result. No credentials are included in this package.

## Tests

With ordinary Python:

```sh
python tests_engine.py
python test_workflow.py
python tests_model.py
```

On the portable Windows runtime, replace `python` with `runtime\python.exe`. Engine tests include real HTTP/subprocess checks. HTTP tests exercise the workflow through its actual server, approvals, stale revisions, unsupported custom execution, persistence and altered evidence. Model unit tests use fake provider responses, independent from the recorded live call. See `QUALIFICATION.html`, `QA_RESULTS.txt` and evidence/v1-1-*.txt for actual results and remaining limitations. The current suite contains 20 engine, 23 HTTP workflow, 9 model-contract, 13 feedback/lifecycle, 19 guard and 6 benchmark-measurement tests (90 total). Run tests_feedback.py, tests_guards.py and tests_benchmark.py in addition to the commands above. Current evidence uses the v1-2- prefix; v1-1- files are historical.

## Operating boundary

This is a local, single-operator app. It binds to `127.0.0.1`, checks Host/Origin, requires a request token for mutations, uses a single workspace lock, commits run JSON atomically and reconstructs candidates when checking saved evidence. These controls do not authenticate the human operator or qualify shared public hosting. Integrity hashes detect accidental alteration; a local user with control over application and evidence can forge records. State includes private source and has no automatic retention/deletion policy. Run history is saved locally; no telemetry is sent by the application. AI requests occur only for the selected proposal action.

Changes to inputs create a new run. Approval binds to one candidate. Regeneration clears approval and verification, rejection clears the active candidate, and verification logs bind to that candidate. The source repository is never overwritten by this version.

## Beyond this MVP

Independent customer usability sessions; broader real-repository evaluation; an independently qualified customer-code runner; broader migration coverage; shared hosting; and additional provider configuration are future work. Public repository publication and hackathon submission are handled by the user. No real-user productivity claims are made.

The included runtime is redistributed with its Python license in `runtime/LICENSE.txt`. Product source has no declared open-source license yet; choose one before public repository publication.
