# API Migrant · Winter Challenge

**A payment API returns HTTP 200, but ₹5,000 becomes ₹50.** Try the synthetic replay to see how changing a request field's unit can leave a client looking healthy while the booked amount is wrong.

[Open the Winter demo](https://api-migrant-winter.vercel.app/) · [Run locally](#run-locally) · [Original PS-04 site](https://api-migrant-ps04.vercel.app/) · [Migration Studio guide](GUIDE.md)

## Working with private code?

[Run Local Studio](#run-locally) for internal contracts and source. The local server saves analyzed inputs on disk. Keep optional model assistance disabled when code must stay on your machine.

Use the public site with synthetic examples. Browser analysis uses a worker that loads Pyodide from jsDelivr. [Review storage, network access and execution boundaries](migration-studio/SECURITY.md) before selecting files.

## Try the two examples

1. Open **Payment units**. Review the two descriptions of `POST /payments`, confirm the unit change, and inspect the amount sent in each request. Change the input to reset confirmation. No money moves.
2. Open **Patch tournament**. Compare the three diffs. The shared-helper edit breaks the legacy quote. The scoped call-site change preserves it. The adapter passes the payload checks but introduces a function, which the existing export policy blocks.
3. Inspect the expanded counterexample and download the verification ledger. The original test catches an amount error but misses the key rename.

The tournament replays recorded Python evidence for this example. The current request detector supports a narrowly defined whole-rupee to paise change. It does not infer currency units from arbitrary descriptions or modify uploaded projects. The existing response-side conversion is separate.

## Explore a codebase

Open **Explore 3D Code City** below the public replays. This pre-Winter Django 5.2 snapshot maps 115 files and 437 internal imports. Search for `models/query_utils.py` to inspect 14 direct importers. The map describes static imports. The tournament separately tests supported payloads.

Browser analysis accepts up to 100 selected Python files totaling 1 MiB (1,048,576 UTF-8 bytes), with a 256,000-byte import cap per file. Folder and ZIP imports filter out hidden paths, virtual environments named `venv`, `node_modules`, `__pycache__` and non-Python files. Select a smaller subset if analysis times out. Local Studio still accepts 30 files totaling 256,000 bytes. Use Local Studio for private code regardless of size.

## What the three patches demonstrate

| Strategy | Invoice payload | Legacy quote | Decision |
|---|---|---|---|
| Rename the shared key | Pass | Fail | Reject and show the first failing input |
| Modify the invoice call | Pass | Pass | Recommend for developer review |
| Wrap the request in an adapter | Pass | Pass | Block export because the patch adds a function |

Each strategy gets the same three synthetic input pairs. For example, the legacy quote for Ada still needs `customer_name`. Editing the helper changes it to `customer_display_name`. The audit runs the original `test_values` method against two mutations to show why a passing test can miss this regression.

## Run locally

```sh
git clone --branch feature/winter-verification-engine --single-branch https://github.com/AnanthKumar1810/api-migrant-ps04.git
cd api-migrant-ps04/migration-studio
python server.py --open --port 0
```

Open the printed loopback URL. By default, local runs persist in `migration-studio/.state`. To choose a different private folder, add `--state-dir` followed by its absolute path to the server command. Keep this folder outside shared or synced directories.

Use Python 3.12. On Windows you can substitute `py -3.12` for `python`. The two browser examples work offline. Analyzing custom projects in the public workspace requires Pyodide from jsDelivr. Keep proprietary projects in the local Studio.

## Reproduce the checks

From `migration-studio/` with Python 3.12 and pytest installed, run

```sh
python tournament.py
python build_replay.py
python -m pytest -q tests_tournament.py tests_semantic_drift.py tests_engine.py tests_benchmark.py tests_explorer.py tests_shared_payloads.py::SharedPayloadTests tests_semantics.py tests_response_workflow.py tests_model.py tests_guards.py
```

The selected suite passed 134 tests locally. It covers a second shipping example, policy rejection, stale confirmations and existing migration behavior. It does not qualify arbitrary repositories or live payment processing.

The [tournament](migration-studio/tournament.py) interprets supported payload expressions without importing untrusted code. Only the pinned first-party test is used in the mutation audit. Custom execution still requires explicit authorization and a qualified isolation environment.

## Project history and AI assistance

The [pre-Winter baseline](https://github.com/AnanthKumar1810/api-migrant-ps04/commit/b1283004ac99eef016b04316c0433ee011d6ff94) includes the earlier API Migration Agent, Edvinci PS-04 work, and later improvements. It already had OpenAPI comparison, Python tracing, approval and export controls, missing-field refusal, invoice tests and a 3D explorer.

This branch adds the mutation audit, competing patches, sibling counterexamples, verification ledger, request-unit replay and Studio integration. AI tools assisted with design, implementation, tests, debugging and documentation. The examples use deterministic checks.

[Review the Winter changes](https://github.com/AnanthKumar1810/api-migrant-ps04/compare/b1283004ac99eef016b04316c0433ee011d6ff94...feature/winter-verification-engine)

## Implementation map

- [Patch generation](migration-studio/strategy_generator.py), [counterexamples](migration-studio/counterexample_engine.py) and [mutation audit](migration-studio/test_blindness.py)
- [Request unit detector](migration-studio/semantic_drift.py) and [verification ledger](migration-studio/verification_ledger.py)
- [Replay UI](migration-studio/winter.js) and [bundle generator](migration-studio/build_replay.py). Regenerate both entry points after changing the evidence or UI.
- [Original architecture](migration-studio/ARCHITECTURE.md) and [license](LICENSE)
