# Migration Studio 1.3.0 — explicit semantic response mappings

A local API migration review workspace for OpenAPI 3.0 JSON and Python source.
Compare contracts, prepare constrained edits, review their meaning, approve exact
candidate hashes, and export the patch and evidence. Original repositories are
never overwritten by the application.

## Start

Windows x64: extract the portable ZIP and double-click **Start.cmd**. It uses the
bundled Python 3.12.10 runtime, selects a free local port and opens the correct
app in your browser. Keep the server window open; Ctrl+C stops it. This avoids
opening an older app already listening on a fixed port.

From a source checkout with Python 3.12 or newer:

```sh
python server.py --open --port 0
```

Real HTTPX 0.28.1 and dependencies are bundled under vendor/ with licenses and
wheel hashes. No npm, Docker or dependency installation is needed. Source ZIPs
omit the Windows Python runtime. Do not open static/index.html directly.

## New response workflow

1. **Load response migration sample** → **Analyze inputs**.
2. Choose `/total` → `/billing/amount_cents`, explicitly select integer minor
   units divided by 100, explain the legacy meaning and confirm it.
3. **Validate and save mapping** → **Prepare response patch**.
4. Inspect the exact diff and mapping identity; approve the exact candidate.
5. Separately confirm registered execution → **Run verification**.
6. Expect original/old **6/6**, original/new **0/6**, candidate/new **6/6**.
7. Download patch, review JSON, activity JSONL and comparison JUnit XML.

Read [the phase report and complete guide](SEMANTIC_MAPPINGS.html).

The registered fixture is a fixed two-file first-party client/service. A wrong
identity conversion demonstrably fails its behavior checks. Changing the saved
mapping clears candidate, approval and current checks. Comments/rejection and
prior results remain in the activity history; a new candidate needs approval.
Approval binds both code and semantic mapping hashes. No units, defaults or
rounding policy are inferred from names or descriptions.

## Custom source: safely check paired JSON examples

Custom projects can analyze, save supported mappings, review and export patches.
An approved response candidate can evaluate 1–20 paired old/new JSON responses
with explicit expected legacy values (64 KB total). This path never executes
uploaded Python or test commands. The UI says **Mapping examples passed;
application code was not executed**. Exports use
`passed_mapping_examples_only` and `application_code_verified: false`.

Passing examples is not whole-application verification. Expected values are
operator supplied. The most recent check determines the handoff claim; earlier
checks remain in history. Data-only checks do not produce application-test JUnit.

## Supported edits and limits

- Compatible top-level request/query key renames at direct requests/httpx calls.
- Sole-use local dictionary aliases through at most two straight-line assignments.
- A bounded unique-operationId GET/query to POST/JSON move when origins and
  primitive field contracts are compatible; this case remains review/export-only.
- One explicit required primitive response path in a declared 200 JSON response:
  compatible identity, or integer minor units divided by 100 into a legacy
  number/float. Path depth is limited to eight. One semantic mapping per candidate.
- Matching declared absolute origins, lexical HTTP binding and local response
  provenance are checked. Rebinding, mutation, escape/capture and unsupported
  control flow are refused. Undeclared-origin request matches require provider review.
- AST/symbol/signature/compile-only, nonempty, meaningful edit, protected-test
  and exact spec-linked span gates preserve unrelated source. Tests are not weakened.

Arrays, optional missing-value policies, arbitrary formulas, general SDK/auth
migrations, combined endpoint/response changes, YAML and complete cross-function
data flow are not automated. Division uses Python binary floating point to
preserve the sample's declared legacy contract; other numeric policies need
their own reviewed rules and tests.

Only exact registered first-party profiles execute in temporary copies against
loopback fixtures. This is bounded trusted-code execution, not an OS sandbox.
Arbitrary customer-code execution and unrestricted pytest remain unsupported.
Six controlled cases do not establish general production correctness.

## Existing request sample and optional AI

**Load registered sample** retains the request-key walkthrough and its real
HTTPX **4/4 → 0/4 → 4/4** checks. Optional Gemini/OpenAI request/operation proposals
require explicit source-sharing consent. Credentials stay in server environment
variables: MIGRATION_PROVIDER (`gemini` or `openai`), GEMINI_API_KEY or
OPENAI_API_KEY, and optional MIGRATION_MODEL. Defaults remain gemini-flash-latest
and gpt-4.1-mini. Provider access is optional and can change.

Only selected changed source, finding context, edit targets and bounded review/
validator feedback are sent after consent. One model call is the default; users
may choose up to three invalid-output attempts. Provider failures stop. Returned
files must exactly match the independently computed edit; there is no silent
fallback. Temperature zero does not guarantee identical output. Semantic rules
in the new UI are chosen explicitly and generated deterministically.

Never put keys into source, specifications, browser fields or evidence exports.
No credentials or local run histories are included in the downloads.

## Validation

125 automated tests passed. Run all suites from this folder:

```sh
python tests_engine.py
python test_workflow.py
python tests_model.py
python tests_feedback.py
python tests_guards.py
python tests_benchmark.py
python tests_semantics.py
python tests_response_workflow.py
python benchmark_architecture.py
```

Portable Windows: replace python with runtime\python.exe. Evidence uses the
v1-3- prefix; older v1-1-/v1-2- files in Git are historical. Model unit tests use
mocks. The new semantic browser journey and registered checks do not require a
provider. The benchmark bundles the exact original 1.1 source as its baseline;
its 18 labeled synthetic cases are not generalized accuracy measurements.

## Persistence and operating boundary

Local single operator, loopback binding, Host/Origin checks, request tokens,
exclusive process ownership, stale revisions, atomic JSON writes and saved
input/candidate/mapping/check identities. State is stored in .state/ by default;
choose another directory with --state-dir. Existing legacy records retain their
original integrity format. Source and examples in history/exports may be private.
Hashes detect corruption; they are not authenticated signatures or proof against
a local owner rewriting records. No public shared-hosting qualification is claimed.

The app does not apply patches to the original repository, create a pull request,
merge or deploy. Review the downloaded patch and run your own application checks
before following your normal release process. Source has no project-wide open
source license selected; Python and vendored dependencies carry included licenses.
