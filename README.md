<div align="center">

<img src="docs/img/api-migrant.svg" width="76" height="76" alt="API Migrant logo" />

# API Migrant

**Fix the right API call. See which other calls still work.**

Compare two OpenAPI contracts, trace the affected Python request and review competing fixes side by side.

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](#run-locally)
[![OpenAPI 3.0](https://img.shields.io/badge/OpenAPI-3.0-176B5C?logo=openapiinitiative&logoColor=white)](#supported-scope)
[![MIT License](https://img.shields.io/badge/License-MIT-334155)](LICENSE)
[![Live Winter demo](https://img.shields.io/badge/Live_demo-Winter-087A68)](https://api-migrant-winter.vercel.app/)

[**Open Winter Studio**](https://api-migrant-winter.vercel.app/) · [**Run locally**](#run-locally) · [Try the examples](#try-it-in-two-minutes) · [How it works](#how-it-works) · [Winter changes](https://github.com/AnanthKumar1810/api-migrant-ps04/compare/b1283004ac99eef016b04316c0433ee011d6ff94...feature/winter-verification-engine) · [Documentation](#documentation)

Start with **Payment units**. No sign-up, source files or API key required. The [local Winter build](#run-locally) includes every example below.

<br />

<img src="docs/img/winter-payment.jpg" width="900" alt="Migration Studio payment replay. All three requests return HTTP 200. The old client books ₹50 after the upgrade and the corrected client restores ₹5,000." />

</div>

---

## The problem

**Your payment API returns HTTP 200. You expected ₹5,000. The provider recorded ₹50.**

The request still contains `{"amount": 5000}`. The field is still an integer. Only its meaning changed. The old API counted rupees and the new one counts paise. Both requests succeed, so a test that only checks the status code stays green.

Now imagine the fix lives in a helper shared by two clients. One has migrated. The other still uses the old contract. **Where should the change go?**

API Migrant helps you answer both questions. The payment replay checks the value the recipient would record. The patch tournament shows what each proposed edit does to the caller you meant to fix and the one you meant to leave alone.

## What API Migrant does for you

- **Find the affected request.** Follow a field from the OpenAPI change through a Python helper to the HTTP call that sends it.
- **Compare possible fixes.** Inspect the diff for a shared edit, a change at the call site and a new adapter.
- **See a concrete failure.** Review the exact input, expected payload and observed payload for a caller that breaks.
- **Check what your tests miss.** See whether an existing test catches a renamed key and an incorrect amount.
- **Keep control of the patch.** Review the mapping and approve the diff in Studio. Export a patch and evidence for your pull request. Your original files stay untouched.

> [!TIP]
> **Working on company code?** [Run Studio locally](#run-locally) and leave optional model assistance off. The Winter examples use synthetic data. You can explore them without sharing a repository.

## Try it in two minutes

In **Patch tournament**, switch between **Invoice · httpx** and **Shipping · requests**. Select a patch to update the interactive 2D diagram. Follow the dashed red path from `build_payload` to `create_legacy_quote`, or from `package` to `preview`, to see which caller breaks.

| In Migration Studio | What to try | What you should see |
| --- | --- | --- |
| **Payment units** | Confirm the conversion, open **Inspect the request and verification**, then change the amount. | Sending 500,000 paise restores ₹5,000. Editing the input clears confirmation. |
| **Patch tournament → Invoice** | Switch from **Shared helper** to **Call site**. | The invoice gets the new key while the legacy quote keeps the old one. |
| **Patch tournament → Shipping** | Inspect the preview request. | Shipping needs `destination`. The preview still expects `port`. |
| **Verification ledger** | Download the JSON for either example. | Diffs, checks, policy decisions and remaining uncertainties for the selected example. |
| **Explore 3D Code City** | Search for `models/query_utils.py`. | See 14 direct importers in a read-only Django 5.2 snapshot of 115 files and 437 internal imports. |

The payment replay simulates a provider in your browser. No money moves. The tournament displays [recorded Python results](#reproduce-the-results). Code City shows static import relationships from the earlier PS-04 project.

## Why the smallest edit can break another caller

The invoice API now expects `customer_display_name`. Both `create_invoice` and `create_legacy_quote` use the same helper. Renaming one key there fixes the invoice and silently changes the quote.

For the input `("Ada", 42)`, the quote receives exactly the right values under the wrong key.

```diff
- {"customer_name": "Ada", "amount": 42}
+ {"customer_display_name": "Ada", "amount": 42}
```

**The recommended fix changes only the invoice request.** The quote keeps its original payload. The trade-off is a small amount of duplicated code at the call site.

The invoice client uses `httpx`. The shipping client uses `requests`. Each input pair produces two observations, one for the updated request and one for the caller that must keep its existing behavior.

| Patch | Invoice and quote | Shipping and preview | Decision |
| --- | ---: | ---: | --- |
| Rename the key in the shared helper | 3/6 | 2/4 | Reject. Every tested sibling call broke. |
| Change only the request site | 6/6 | 4/4 | Recommend for developer review. |
| Add an adapter | 6/6 | 4/4 | Block export. This policy forbids adding a function. |

<details>
<summary><strong>See the failing call, mutation audit and patch diff in Studio</strong></summary>

<p align="center">
  <img src="docs/img/winter-tournament.jpg" width="790" alt="Invoice tournament with the broken quote path, test results for both mutations, failing input and shared helper diff" />
</p>

</details>

### Why a passing test missed the bug

The existing invoice test, `PayloadTests.test_values`, checked the values in the payload. The mutation audit ran that same test after two deliberate changes.

| Change | Test response | Meaning |
| --- | --- | --- |
| Rename the helper key | Missed | The values survived under a different key. |
| Increase the amount by one | Caught | The test could detect a changed amount. |

Shipping has no registered mutation test. Its ledger explicitly reports `not_run`.

### What the verification ledger covers

| Verified for the example | Outside the checks |
| --- | --- |
| The request payload matches the expected keys and values for each passing input. | Sending the HTTP request and parsing the response. |
| The named sibling caller keeps its expected payload for each passing input. | Other callers and inputs outside the recorded cases. |
| Each candidate is checked against the export policy. | Permission to export. Every tournament ledger records `"export_authorized": false`. |

A recommendation means the patch is ready for review. [Inspect the ledger implementation](migration-studio/verification_ledger.py).

## How it works

### Review a migration in your own workspace

1. **Inputs** — Choose **Try invoice sample** or supply your old and new OpenAPI JSON files and Python source. Select **Analyze changes**.
2. **Impact** — Follow the affected request back to its helper. Check which callers share that code.
3. **Review** — Confirm the meaning of the field mapping and inspect the proposed diff. In the invoice sample, look for a change in `client.py` while `payloads.py` stays untouched.
4. **Verify** — Approve the diff and run static checks. Run behavior tests in an appropriate local environment before applying the patch.
5. **Export** — Download the approved patch and its supporting evidence.

In the [original local invoice run](migration-studio/evidence/v1-6-shared-helper-review.json), the client went from **1/4 to 4/4 checks passing**. Those tests measure a separate workflow from the Winter payload comparisons above.

### Inside the Winter verification engine

```mermaid
flowchart TD
    A["OpenAPI contracts and Python source"] --> B["Trace the request and shared helper"]
    B --> C["Confirmed field mapping"]
    C --> D["Generate three candidate patches"]
    D --> E["Check export rules"]
    D --> F["Probe the request and sibling caller"]
    A --> G["Run two mutations on the pinned invoice test"]
    E --> H["Verification ledger"]
    F --> H
    G --> H
    H --> I["Review diffs, failing inputs and coverage limits"]
```

The probe interprets a limited set of Python expressions without importing the supplied project. Export policy is checked separately. That distinction explains why an adapter can pass every payload check and still be blocked from export.

## Responsible AI by design

- **The developer decides.** An optional model can suggest a mapping. You confirm its meaning, approve the patch and authorize any local test execution.
- **Missing information stops the edit.** Open **Demo tests → Missing business value**. When the new API requires a region and the client has no source for it, Studio asks for input.
- **The examples are reproducible.** The Sample agent routes a plain-language request to one of four prepared examples. The Migration workspace analyzes the files you select. The Winter comparisons use deterministic checks.

## Run locally

Install Git and Python 3.12. From a terminal run

```sh
git clone --branch feature/winter-verification-engine --single-branch https://github.com/AnanthKumar1810/api-migrant-ps04.git
cd api-migrant-ps04/migration-studio
python server.py --open --port 0
```

On Windows, substitute `py -3.12` for `python`. The server opens a browser on `127.0.0.1` using an available port. If the browser does not open, follow the URL printed in your terminal. Stop the server with Ctrl+C.

**Storage and consent.** Local runs persist in `migration-studio/.state` after the tab closes. Set `--state-dir` to a private, non-synced directory if required. A configured model can receive selected source context after consent. Review downloaded evidence before sharing it. [Read the data-handling and security guide](migration-studio/SECURITY.md).

## Reproduce the results

At [`53c72af`](https://github.com/AnanthKumar1810/api-migrant-ps04/commit/53c72afb70ac82e90a060b4a8da4104afebd46cd), the selected regression suite passed **168 tests and 74 subtests** on Python 3.12.10 with pytest 9.2.0. The browser’s **8/8 demo cases** are a separate check.

<details>
<summary><strong>Generate the invoice and shipping ledgers, rebuild Studio and run regression tests</strong></summary>

From `migration-studio/`, run these commands to generate a ledger for each example and rebuild both Studio entry points.

```sh
python tournament.py > invoice-ledger.json
python tournament.py --input fixtures/tournament-shipping.json > shipping-ledger.json
python build_replay.py
```

To reproduce the recorded test run in a clean Python 3.12 virtual environment, use the same test selection.

```sh
python -m pip install pytest==9.2.0 requests httpx
python -m pytest -q tests_semantic_drift.py tests_tournament.py tests_engine.py tests_benchmark.py tests_explorer.py tests_shared_payloads.py::SharedPayloadTests tests_semantics.py tests_response_workflow.py tests_model.py tests_guards.py test_workflow.py tests_privacy.py tests_browser_scope.py
```

You can also run these tests with the standard library test runner.

```sh
python -m unittest tests_semantic_drift tests_tournament tests_engine tests_benchmark tests_explorer tests_shared_payloads.SharedPayloadTests tests_semantics tests_response_workflow tests_model tests_guards test_workflow tests_privacy tests_browser_scope
```

The suite checks both embedded ledgers against the Python engine, script hashes, stale confirmations, unsupported inputs, file limits and local storage. Custom execution is a separate workflow requiring approval and qualified Linux isolation. The selected suite does not qualify that environment.

</details>

## Supported scope

| Area | Current boundary |
| --- | --- |
| Contracts and code | OpenAPI 3.0 JSON and supported Python request patterns. Ambiguous mappings require manual review. |
| Payment simulation | A narrowly specified whole-rupee to paise request change. Unrecognized wording or extra schema changes stop the conversion. |
| Public browser | 100 Python files · 1 MiB total · 256 KB per file (256,000 bytes). Custom analysis loads Pyodide from jsDelivr. |
| Local Studio | Up to 30 Python files totaling 256,000 bytes. The full request also has a 1,000,000-byte limit. |

Browser folder and ZIP selection skips hidden paths, `venv`, `node_modules`, `__pycache__` and non-Python files. Select a smaller set if analysis times out. A successful static check is a reason to continue reviewing and testing a patch.

## Documentation

| Goal | Start here |
| --- | --- |
| Walk through the product | [User guide](GUIDE.md) · [Two-minute Winter demo script](WINTER-DEMO.md) · [3D explorer](GUIDE.md#explore-in-3d) |
| Review the design | [Architecture](migration-studio/ARCHITECTURE.md) · [Supported changes](migration-studio/SUPPORT.md) · [Security and privacy](migration-studio/SECURITY.md) |
| Inspect the patch decision | [Strategy generator](migration-studio/strategy_generator.py) · [Payload probes](migration-studio/counterexample_engine.py) · [Export policy](migration-studio/candidate_validation.py) |
| Verify the evidence | [Mutation audit](migration-studio/test_blindness.py) · [Ledger](migration-studio/verification_ledger.py) · [Payment detector](migration-studio/semantic_drift.py) |
| Work on Studio | [Replay UI](migration-studio/winter.js) · [Build script](migration-studio/build_replay.py) · [Contributing](GUIDE.md#contributing) · [MIT License](LICENSE) |

## Roadmap

- **Local CLI** — Package the tournament so developers can compare patches and save a ledger from a single command.
- **Python tracing** — Follow payloads through additional helper calls and variable aliases.
- **Response handling** — Trace changed response fields to the calculations that use them.
- **Pull request checks** — Publish a short summary of failing inputs and policy decisions through GitHub Actions.

## Project history and disclosure

**Prior work.** The [pre-Winter baseline](https://github.com/AnanthKumar1810/api-migrant-ps04/tree/b1283004ac99eef016b04316c0433ee011d6ff94) includes the earlier API Migration Agent, [Edvinci PS-04](https://api-migrant-ps04.vercel.app/) and subsequent improvements. Contract comparison, Python tracing, approval and export controls, missing-field refusal, response conversion, invoice tests and the 3D explorer already existed.

**Winter contribution.** This branch adds the mutation audit, competing patches, sibling counterexamples, downloadable ledger, request-side currency replay, invoice and shipping comparisons, and privacy guidance in Studio.

**AI assistance.** ChatGPT/Codex assisted with implementation, debugging, tests, documentation and demo preparation. Claude and Gemini assisted with design and review. The showcased examples use deterministic checks and require no model API key.

---

<div align="center">

**API Migrant · Creators AI Winter Challenge**

[Review the Winter changes](https://github.com/AnanthKumar1810/api-migrant-ps04/compare/b1283004ac99eef016b04316c0433ee011d6ff94...feature/winter-verification-engine) · [Original PS-04 video](https://d2ol7oe51mr4n9.cloudfront.net/user_3NRd8dAF5ZwQvHFYvBEHRSv2HQe/7a200d65-b750-4d2d-a215-771ba4232211.mp4) · [Back to top](#api-migrant)

</div>
