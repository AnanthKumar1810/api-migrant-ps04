# Current app: Migration Studio 1.4

Custom Python migration verification now runs supplied offline unittest files in qualified Linux isolation. Review the patch and test plan before execution; no custom code runs on the Windows host. [Run guide and limits](migration-studio/README.md) · [Qualification](migration-studio/QUALIFICATION.html).

Download [Windows 1.4](downloads/API_Migration_Agent_1_4_Windows.zip) or [Source 1.4](downloads/API_Migration_Agent_1_4_Source.zip). The Windows app bundles Python; custom execution additionally requires WSL2 Ubuntu with Python and bubblewrap. Registered demos, review and JSON-only checks remain available without WSL.

---

Historical release information follows.

# Migration Studio 1.3.0 — explicit response semantics

The latest application adds reviewed nested response mappings and two clearly
separated verification paths. [Portable Windows download](downloads/API_Migration_Agent_1_3_Windows.zip)
→ extract → run `migration-studio/Start.cmd`. The launcher picks a free local
port and opens the correct app. [Source ZIP](downloads/API_Migration_Agent_1_3_Source.zip).

From Git with Python 3.12+: `cd migration-studio`, then `python server.py --open --port 0`.

- Explicit old/new response paths, fixed conversion rule, business rationale and
  confirmation; source/contract/mapping/candidate hash binding.
- Example: `data["total"]` → `(data["billing"]["amount_cents"] / 100)`.
- Real two-file first-party verification: **6/6 → 0/6 → 6/6**. A deliberately
  wrong conversion fails **6/6 → 0/6 → 0/6** and remains unverified.
- Custom source can check paired JSON examples without executing uploaded
  Python. Passing examples explicitly does not claim code verification.
- Mapping changes clear patch, approval and current checks; review history,
  HTTP logs, JSON evidence, JSONL trace and registered JUnit comparisons remain reviewable.
- **125 automated tests passed**, plus the actual browser success/failure paths.

[Phase report and complete guide](migration-studio/SEMANTIC_MAPPINGS.html) ·
[App README](migration-studio/README.md) ·
[Test summary](migration-studio/evidence/v1-3-tests-summary.json).

Only required primitive fields in 200 JSON object responses are mapped; identity
or the declared integer-minor-units divide-by-100 rule are supported. Arrays,
optional defaults, arbitrary conversions and customer-code execution remain
manual/separately qualified. Earlier app versions and the separate 0.8 CLI below
are historical, with their own capabilities and qualification boundaries.

---

# Migration Studio 1.2.0 — architecture improvements

The current application is in [migration-studio/](migration-studio/).
Download [the portable Windows 1.2 ZIP](downloads/API_Migration_Agent_1_2_Windows.zip),
extract it, and run `migration-studio/Start.cmd`. From Git with Python 3.12+:

```sh
cd migration-studio
python server.py --open
```

Version 1.2 adds guarded local payload aliases; a reviewed stable-operationId
GET/query to POST/JSON move; declared API origin checks; protected tests;
compile/symbol/evidence gates; developer comments; retained rejected diffs;
opt-in model-validator retries; per-file state and downloadable activity traces.
Only the registered sample executes. Custom candidates remain review/export-only;
response-unit conversions and required business values remain manual.

Validation: **90 automated tests passed**, plus an actual Gemini browser journey
with real HTTPX verification **4/4 → 0/4 → 4/4**. In the 18-case labeled synthetic
comparison, exact intended automatic edits improved from 3/8 to 8/8; manual
no-edit outcomes improved from 8/10 to 10/10; cases with unrelated edits fell
from 3 to 0. These are corpus-specific results, not generalized accuracy claims.

- [Architecture review and comparison HTML](migration-studio/ARCHITECTURE_REVIEW.html)
- [Research verification](docs/architecture-review/RESEARCH_VERIFICATION.md)
- [Application instructions](migration-studio/README.md)
- [Comparison data](migration-studio/evidence/architecture-benchmark.json)
- [Regression summary](migration-studio/evidence/v1-2-tests-summary.json)
- [Source 1.2 ZIP](downloads/API_Migration_Agent_1_2_Source.zip)

To reproduce: run `tests_engine.py`, `test_workflow.py`, `tests_model.py`,
`tests_feedback.py`, `tests_guards.py`, `tests_benchmark.py`, then
`benchmark_architecture.py` from migration-studio/. The exact 1.1 comparison
baseline is bundled in benchmarks/. Provider unit tests use mocks; live evidence
is labeled separately. No keys or private run history are included.

Earlier 1.1 instructions and the separate 0.8 CLI are preserved below as history.

---

# API Migration Agent — Migration Studio 1.1.0

The current browser application is in [migration-studio/](migration-studio/).
It compares supported OpenAPI 3.0 JSON contracts, finds direct Python client
usages, prepares a constrained request/query key rename, asks for mapping and
patch approval, verifies the registered sample, and exports patch/evidence files.
Optional Gemini/OpenAI assistance requires explicit source-sharing consent and
is checked against the same allowed edit. Deterministic mode needs no provider.

## Run the current application

**Windows x64:** download [the portable Windows ZIP](downloads/API_Migration_Agent_1_1_Windows.zip)
(use GitHub's **Download raw file** button), extract it, and double-click
`migration-studio/Start.cmd`. Python and real HTTPX dependencies are included.
Keep the server window open and visit **http://127.0.0.1:8765**.

**From this Git checkout:** use Python 3.12 or newer:

```sh
cd migration-studio
python server.py --open
```

The Git source directory includes the vendored HTTPX dependencies; it omits the
portable Python runtime. The downloadable Windows ZIP includes that runtime.
Do not open static/index.html directly. No npm or Docker setup is required.

## Test the complete sample workflow

1. **Load registered sample** → **Analyze inputs**.
2. Review `user_id` → `customer_id`; confirm the mapping.
3. **Prepare candidate patch**; inspect the exact diff.
4. Confirm review → **Approve exact patch**.
5. Separately consent to fixture execution → **Run verification**.
6. Expect original/old **4/4**, original/new **0/4**, candidate/new **4/4**.
   The middle comparison reproduces the expected API break.
7. **Prepare handoff** → download the candidate patch and review evidence JSON.
8. Reload and reopen the task under **Recent migrations** to inspect saved work.

Run the automated suites from migration-studio/:

```sh
python tests_engine.py
python test_workflow.py
python tests_model.py
```

Recorded validation: **52 tests passed** (20 engine, 23 HTTP workflow, 9 mocked
model-contract checks), plus a separate actual Gemini browser run using real
HTTPX 0.28.1. Freshly extracted Windows startup and the full deterministic
workflow passed without provider credentials. These are recorded results from
December 12, 2026, not a claim that all environments are qualified.

- [App instructions and supported scope](migration-studio/README.md)
- [Completion report source](migration-studio/RELEASE_1_1.html)
- [QA results](migration-studio/QA_RESULTS.txt)
- [Actual live AI review record](migration-studio/evidence/v1-1-live-ai-review.json)
- [Package check](downloads/API_Migration_Agent_1_1_Package_Check.json)
- [Download source ZIP](downloads/API_Migration_Agent_1_1_Source.zip)

![Actual completed sample workflow](migration-studio/evidence/v1-1-handoff.jpg)

## Scope and repository layout

This version supports bounded top-level request/query key renames. Custom
source supports analysis, candidate review and export; **custom-code execution
is unsupported**. Automatic execution is limited to the registered first-party
sample and its reconstructed candidate. It is controlled host execution against
local fixtures, not a sandbox. Four cases do not establish production correctness.
The app is local and single-user. It does not modify the source repository,
create pull requests, merge or deploy.

Migration Studio is a separately authored application, not a version upgrade or
replacement of the earlier 0.8 CLI. The earlier `src/`, tests, schemas and
qualified Linux verification implementation are preserved below and retain
their own capabilities and instructions. Do not transfer their isolation,
SARIF or signed-receipt claims to Migration Studio.

Private `.state/` histories, credentials and API keys are excluded from Git and
the downloads. Runtime and third-party dependencies carry their included
licenses; no project-wide open-source license has been selected.

---

# API Migration Agent - local release 0.8.0

Start with [RELEASE_START_HERE.md](RELEASE_START_HERE.md). The local review workflow now includes a semantic CI gate, trusted shared-key export receipts, SARIF and Git handoff, backup/restore, security qualification and a measured reliability harness. Read [the implementation walkthrough](docs/PHASE_7_8_WALKTHROUGH.md) and [operations guide](docs/RELEASE_OPERATIONS.md).

The remaining **human pilot is NOT_STARTED**, and native Windows UI qualification is pending. This is a local single-user deterministic request-key rename tool, not a universal or public multi-tenant repair service. Actual consumer execution requires qualified Linux. Full current results are in `release-evidence/`. The release sections below are historical.

# API Migration Agent - Phase 6

Start with [PHASE_6_START_HERE.md](PHASE_6_START_HERE.md). The local review workbench connects analysis, two explicit approvals, isolated verification, durable history and checked evidence export. Read [the Phase 6 walkthrough](docs/PHASE_6_WALKTHROUGH.md) for the code and decisions. Runtime version: 0.6.0.

The supported profile remains one reviewed top-level request-key rename. This is a local single-user tool; actual consumer execution requires qualified Linux x86-64. Windows supports analysis and candidate review; native Windows UI qualification is pending. Current evidence is in `phase6-evidence/`; the older releases below are historical.

# API Migration Agent — Phase 5

The registered request-key rename workflow is implemented and Linux-qualified. Start with [PHASE_5_START_HERE.md](PHASE_5_START_HERE.md), then read [the walkthrough](docs/PHASE_4_5_WALKTHROUGH.md). Actual qualification and demonstration evidence is in `phase5-evidence/`.

Passed: 129 Python tests, 37 Node regressions, 20 schema cases and all nine isolation probes. The actual demonstration returned VERIFIED_PATCH for its declared registered cases. This is deterministic local tooling, not a model-driven or public multi-tenant product.

The sections below are historical Phase 2/3 release notes; current qualification supersedes their old Windows-only limitations.

> **Approval fixes:** Start with [START_HERE.md](START_HERE.md). Run `py -3.12 setup_and_test.py` for offline Windows setup and approval tests. This is the first Phase 4 milestone; Phase 4 is not complete.

# API Migration Agent — Phase 3 source release

Version 0.3.0 adds read-only OpenAPI comparison and Python consumer impact analysis. It identifies structural API changes, traces request/response field use through bounded local wrappers, and emits source evidence, proposed mappings and unresolved coverage. It does not generate or verify a patch.

## Run Phase 3

Python 3.12; `jsonschema==4.26.0` or, for a Windows source-only setup, PowerShell 7.4+.

```powershell
$env:PYTHONPATH = "$PWD\src"
python -B -m api_migration analyze --repo examples/analysis-invoice-repo --output ../invoice-analysis
python -B tests_py/test_phase3.py
```

Output: `analysis.json`, `analysis.md` and `manifest.json`. Exit 2 is the expected review-required result. The supplied example has 5 changes, 4 source evidence entries and 2 proposed mappings. No consumer code is executed. Read [the implementation and its limits](docs/PHASE_3.md) and [the decisions](docs/PHASE_3_DECISIONS.md).

This is a source release. The current validation includes 36 Phase 3 tests, 37 existing Node regressions and 20 schema cases. `phase3-evidence/` contains the actual outputs and example report. The Linux-only Phase 2 suite was not rerun on this Windows host. The sections below describe the existing Phase 2 execution profile and its historical validation.

## Run the actual Phase 2 example

Requirements: Linux x86-64, Python 3.12 with pip and `jsonschema==4.26.0`, bubblewrap and util-linux unshare, and enabled unprivileged user/network/mount/PID namespaces. The installed OS security policy must permit the doctor probe. No model account or Docker daemon is needed. On unsupported machines the CLI refuses execution; it never falls back to host execution.

From this source directory:

```bash
export PYTHONPATH="$PWD/src"
python3 -m api_migration doctor
python3 -m api_migration baseline --repo examples/invoice-repo --store .runs
```

The intended example outcome is `NEEDS_REVIEW` (exit 2): old behavior passes 3/3, new behavior passes 1/3 and fails 2/3, while the unit check passes in both versions. This is the successfully reproduced regression, not a CLI crash or completed repair. The JSON result gives the run ID and artifact directory. Use `status RUN_ID --store .runs`, `cancel RUN_ID --store .runs`, `recover --store .runs`, `verify-export DIRECTORY`, or `export RUN_ID --store .runs --output /absolute/path/run.zip` after `python3 -m api_migration`.

The store must be outside the input repository. Treat repository configuration as reviewed code. Only the registered invoice/unittest adapters and offline preparation profile are implemented. The fixture uses standard-library HTTP as an execution bootstrap; requests/httpx source-analysis support still belongs to Phase 3. See [Phase 2 implementation and limits](docs/PHASE_2.md).

The historical Phase 2 release supplied an installable Python wheel; this Phase 3 ZIP supplies source only. For source development the commands above require no package build. A wheel installation requires its declared controller dependency; no network fallback occurs inside repository preparation. Use a preapproved wheelhouse or a separately provisioned controller environment.

## Test Phase 2

```bash
PYTHONPATH=src python3 -m unittest discover -s tests_py -v
node --test tests/contracts.test.cjs
node tools/check-contracts.cjs
```

The Python suite includes actual namespace execution, failure reproduction, memory/output limits, live cancellation and killed-controller recovery. A missing sandbox fails the suite rather than skipping it. Node tests preserve Phase 1 behavior; the Python port is checked against 29 reference vectors. Linux schema checks use Python jsonschema; Windows retains the original PowerShell checker. See PHASE_2_VALIDATION.txt for the recorded release run.

## Read in this order

| Read | Purpose |
| --- | --- |
| [Learning guide](docs/LEARNING_GUIDE.md) | The story of the design: problem, alternatives and reasons. |
| [Product contract](docs/PRODUCT.md) | User workflow, product requirements and guarantees. |
| [Support matrix](docs/SUPPORT.md) | Target compatibility and current implementation status. |
| [Architecture](docs/ARCHITECTURE.md) | Component boundaries and responsibilities. |
| [Configuration](docs/CONFIGURATION.md) | Settings, validation and safe initial values. |
| [Data contracts](docs/DATA_CONTRACTS.md) | Identity, lifecycle, evidence and outcome rules. |
| [Security](docs/SECURITY.md) | Trust boundaries, threats and planned controls. |
| [Decisions](docs/DECISIONS.md) | Alternatives considered and when to revisit. |
| [Acceptance](docs/ACCEPTANCE.md) | Traceable Phase 1 checks and later release gates. |
| [Phase 2 handoff](docs/PHASE_2_HANDOFF.md) | The exact next implementation work. |
| [Phase 1 review](docs/PHASE_1_REVIEW.md) | Delivered evidence and remaining limits. |

## Historical Phase 1 checks

Prerequisites: Node.js 22 or newer and PowerShell 7.4 or newer (`pwsh` on PATH). No npm dependency installation is required. The Node tools use PowerShell's installed JSON Schema validator. This is development tooling, not a decision to implement the product in JavaScript or PowerShell.

```text
node tools/check-contracts.cjs
node --test tests/contracts.test.cjs
```

If PowerShell is installed outside PATH, set `PHASE1_PWSH` to its executable path. Run checks from this package directory. A missing validator is a failed check, not a skip. JSON Schemas can also be consumed by other Draft 2020-12 validators; that interoperability is not yet tested here.

The generator `node tools/build-contracts.cjs` regenerates published schemas and examples. Its output is deterministic. Schemas are the external contract; the generator is the authoring source. Changes must regenerate committed/distributed JSON and pass conformance tests. Runtime Pydantic models will later conform to these schemas and the reference policy vectors; they must not define a divergent contract.

## What the examples mean

[project.json](examples/project.json) is structurally valid but deliberately has repair and model access disabled. It is not runnable: the target source, contracts, lockfile and fixture do not exist yet. [evidence-bundle.json](examples/evidence-bundle.json) is illustrative, uses placeholder hashes and correctly reports `VERIFICATION_INCOMPLETE`. No example claims a live migration result.

The original reference policy performs consistency checks over declared records. Phase 2 now performs real Python execution separately and protects artifact custody within its local profile. Neither reference-policy unit tests nor project test output alone proves arbitrary application correctness. Unit vectors remain labelled fabricated; actual baseline evidence lives in its own export.

## Repository organization

`schemas/` contains the published contracts; `examples/` contains non-executable examples; `tools/` contains schema checks and reference semantics; `tests/` contains conformance cases; `docs/` explains the product and handoff. Do not run tests or commands from an unreviewed repository configuration on the host.

This package has no configured GitHub connection, model account, customer repository or public deployment. The supplied local CLI implements the execution foundation only.
