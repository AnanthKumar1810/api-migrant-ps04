# API Migrant

**An API returned HTTP 200. A ₹5,000 payment became ₹50.**

The payment provider changed the unit from rupees to paise. The field was still an integer, so the request succeeded. API Migrant lets you replay that failure, confirm the conversion and check the amount the provider would actually book.

For Python developers updating REST clients, Migration Studio also answers a second question. **If I change a shared helper, which other caller breaks?**

[Open the Winter demo](https://api-migrant-winter.vercel.app/) · [Run locally](#run-locally) · [Two-minute walkthrough](WINTER-DEMO.md) · [Review the Winter changes](https://github.com/AnanthKumar1810/api-migrant-ps04/compare/b1283004ac99eef016b04316c0433ee011d6ff94...feature/winter-verification-engine)

> **Working with private code?** Use [Local Studio](#run-locally). It saves source and contracts on your machine. Leave optional AI assistance off to avoid sending snippets to a provider. Use synthetic data on the public site.

## How the patch tournament works

```mermaid
flowchart TD
    A["Old and new OpenAPI contracts + Python files"] --> B["Trace the request and shared helper with Python AST"]
    B --> C["Developer confirms the field mapping"]
    C --> D["Generate three candidate patches"]
    D --> E["Check each patch against export policy"]
    D --> F["Probe the request and the other caller"]
    D --> G["Check the pinned invoice test against two mutations"]
    E --> H["Verification ledger"]
    F --> H
    G --> H
    H --> I["Review the diff, failing input and limits"]
```

The tournament interprets a limited set of payload expressions without importing the supplied project. It compares behavior and export policy separately. A recommendation never authorizes an edit.

## Try it in two minutes

| Open | Try | What to look for |
| --- | --- | --- |
| **Payment units** | Confirm the conversion, then change the amount. | 500,000 paise restores ₹5,000. Editing the amount clears approval. No real payment is sent. |
| **Patch tournament → Invoice** | Select **Shared helper**, then **Call site**. | The quote for Ada loses `customer_name` after the shared edit. Changing only the invoice preserves the quote. |
| **Patch tournament → Shipping** | Switch to the second example and inspect the failing input. | The shipping request needs `destination`. The preview still expects `port`. |
| **Verification ledger** | Download the JSON after switching examples. | Each file contains the active example’s diffs, checks, policy decisions and unverified behavior. |
| **Explore 3D Code City** | Search for `models/query_utils.py`. | Inspect 14 direct importers in the read-only Django 5.2 snapshot of 115 files and 437 internal imports. This pre-Winter map shows dependencies, not runtime coverage. |

The payment replay is interactive. The tournament displays **recorded Python results** generated when Studio is built. To run the comparisons yourself, use the [commands below](#reproduce-the-results). To analyze a new project, select **Try invoice sample** or supply supported files in the workspace.

## What each patch proved

The invoice client uses `httpx`. The shipping client uses `requests`. Each input pair produces two observations, one for the updated request and one for the caller that must keep its existing behavior.

| Patch | Invoice and quote | Shipping and preview | Decision |
| --- | ---: | ---: | --- |
| Rename the key in the shared helper | 3/6 | 2/4 | Reject. Every tested sibling call broke. |
| Change only the request site | 6/6 | 4/4 | Recommend for developer review. |
| Add an adapter | 6/6 | 4/4 | Block export. This policy forbids adding a function. |

### Why a passing test missed the bug

The existing invoice test, `PayloadTests.test_values`, checked the values in the payload. The mutation audit ran that same test after two deliberate changes.

| Change | Test response | Meaning |
| --- | --- | --- |
| Rename the helper key | Missed | The values survived under a different key. |
| Increase the amount by one | Caught | The test could detect a changed amount. |

Shipping has no registered mutation test. Its ledger explicitly reports `not_run`. The payload probes do not establish end-to-end HTTP behavior, response parsing, other callers or untested inputs.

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

From `migration-studio/`, run these commands to generate a ledger for each example and rebuild both Studio entry points.

```sh
python tournament.py > invoice-ledger.json
python tournament.py --input fixtures/tournament-shipping.json > shipping-ledger.json
python build_replay.py
```

Run the selected regression suite with the Python standard library.

```sh
python -m unittest tests_semantic_drift tests_tournament tests_engine tests_benchmark tests_explorer tests_shared_payloads.SharedPayloadTests tests_semantics tests_response_workflow tests_model tests_guards test_workflow tests_privacy tests_browser_scope
```

The suite checks both embedded ledgers against the Python engine, script hashes, stale confirmations, unsupported inputs, file limits and local storage. Custom execution is a separate workflow requiring approval and qualified Linux isolation. The selected suite does not qualify that environment.

## Supported scope

| Area | Current boundary |
| --- | --- |
| Contracts and code | OpenAPI 3.0 JSON and supported Python request patterns. Ambiguous mappings require manual review. |
| Payment simulation | A narrowly specified whole-rupee to paise request change. Unrecognized wording or extra schema changes stop the conversion. |
| Public browser | Up to 100 selected Python files, 1 MiB combined and 256,000 bytes per file. Custom analysis loads Pyodide from jsDelivr. |
| Local Studio | Up to 30 Python files totaling 256,000 bytes. The full request also has a 1,000,000-byte limit. |

Browser folder and ZIP selection skips hidden paths, `venv`, `node_modules`, `__pycache__` and non-Python files. Select a smaller set if analysis times out. A successful static check is a reason to continue reviewing and testing a patch.

## Project history and disclosure

**Prior work.** The [pre-Winter baseline](https://github.com/AnanthKumar1810/api-migrant-ps04/tree/b1283004ac99eef016b04316c0433ee011d6ff94) includes the earlier API Migration Agent, [Edvinci PS-04](https://api-migrant-ps04.vercel.app/) and subsequent improvements. Contract comparison, Python tracing, approval and export controls, missing-field refusal, response conversion, invoice tests and the 3D explorer already existed.

**Winter contribution.** This branch adds the mutation audit, competing patches, sibling counterexamples, downloadable ledger, request-side currency replay, invoice and shipping comparisons, and privacy guidance in Studio.

**AI assistance.** ChatGPT/Codex assisted with implementation, debugging, tests, documentation and demo preparation. Claude and Gemini assisted with design and review. The showcased examples use deterministic checks and require no model API key.

## Source guide

- [Strategy generator](migration-studio/strategy_generator.py) · [Export policy](migration-studio/candidate_validation.py) · [Counterexample engine](migration-studio/counterexample_engine.py)
- [Mutation audit](migration-studio/test_blindness.py) · [Verification ledger](migration-studio/verification_ledger.py) · [Payment detector](migration-studio/semantic_drift.py)
- [Replay UI](migration-studio/winter.js) · [Bundle generator](migration-studio/build_replay.py) · [Architecture](migration-studio/ARCHITECTURE.md) · [License](LICENSE)
