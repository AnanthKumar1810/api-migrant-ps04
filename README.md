# API Migrant

API Migrant helps Python developers find the HTTP request affected by an OpenAPI change, review a focused patch and check its behavior before applying it.

**[Try the live demo](https://api-migrant-ps04.vercel.app/)** · **[Watch the 2:58 demo video](https://d2ol7oe51mr4n9.cloudfront.net/user_3NRd8dAF5ZwQvHFYvBEHRSv2HQe/7a200d65-b750-4d2d-a215-771ba4232211.mp4)**

An invoice test can pass even when the billing API rejects the request. The test checks the values, but the API now expects the name under `customer_display_name` instead of `customer_name`. A global rename would also change an internal label, so API Migrant traces the request to find the one call that needs a fix.

[Run all 8 demo tests](https://api-migrant-ps04.vercel.app/#tests) · [Run locally](#run-locally) · [See results](#results)

![Python 3.12 or newer](https://img.shields.io/badge/Python-3.12%2B-3776AB) ![OpenAPI 3.0 JSON](https://img.shields.io/badge/OpenAPI-3.0%20JSON-087F70) ![Browser runtime Pyodide](https://img.shields.io/badge/Browser-Pyodide-34495E)

## Where to start

**API Migrant** is the project. **Migration Studio** (Studio) is its full local interface. The public demo runs a lighter version of the same analysis engine in your browser. The [original API Migration Agent](#project-history) is the earlier project this builds on.

| Choose | What it does | What it checks |
| --- | --- | --- |
| [Sample agent](https://api-migrant-ps04.vercel.app/#samples) | Matches a plain-language request to one of four prepared examples. | Checks the HTTP method, destination and payload for a precomputed patch, or explains why an edit is unsafe. |
| [Migration](https://api-migrant-ps04.vercel.app/) | Analyzes the invoice sample or your own contracts and Python files from scratch. | Rebuilds the approved patch, checks its hash and compiles the candidate. |
| [Local Studio](#run-locally) | Runs the full workflow on your machine. | Can compare the original and patched clients against your tests after you approve execution and Linux isolation passes. |

The public demo needs no login, installation or API key. Neither browser mode runs your Python application.

[Try the demo](#try-the-demo) · [Explore in 3D](#explore-in-3d) · [Local examples](#try-two-examples) · [Approvals](#what-you-approve) · [How it works](#how-it-works) · [Project map](#project-map)

## Try the demo

### Analyze a project in your browser

Open [Migration](https://api-migrant-ps04.vercel.app/). Choose **Try invoice sample** to load two contracts and Python files, or supply your own OpenAPI 3.0 JSON files and a focused Python project.

1. **Inputs** — Select **Analyze changes**. The first analysis loads Pyodide 0.27.7 from jsDelivr. The [browser worker](docs/studio-worker.js) parses the selected source in your tab without importing the client.
2. **Impact** — Select a finding, inspect the affected call and confirm the field meaning. If a required value is missing, stop and investigate.
3. **Review** — Inspect the diff and approve the exact candidate.
4. **Verify** — Run static checks to rebuild the patch, compare its hash and compile the candidate. This does not exercise application behavior.
5. **Export** — Download the patch and review evidence. Run the relevant behavior tests locally before applying it.

The Python workspace needs a network connection to load the runtime. The [offline HTML download](https://github.com/AnanthKumar1810/api-migrant-ps04/raw/refs/heads/main/docs/index.html) supports the sample agent, demo tests and Django map. Use synthetic inputs for public demonstrations.

### Try a plain-language request

Open the [Sample agent](https://api-migrant-ps04.vercel.app/#samples). **Paste this as your request:**

> Upgrade the customer client from user_id to customer_id.

1. Select **Run migration**. Follow the five steps in **Execution plan** to see which sample was chosen and which checks ran.
2. Inspect **Patch review**. The outgoing JSON key changes to `customer_id`. The Python variable stays `user_id`.

   ```diff
   -        json={"user_id": user_id},
   +        json={"customer_id": user_id},
   ```

3. **Save patch** stays disabled until you review the diff and approve the local export. You can then save the patch, updated client or evidence report. Choose **Decline** or edit the request to clear approval.

### Eight cases for reviewers

Open [Demo tests](https://api-migrant-ps04.vercel.app/#tests) and select **Run all 8 tests**. Choose any row to compare the expected and actual outcomes, inspect tool activity or **Try in sample agent**. **Download results** saves a JSON summary.

| Case | What to look for |
| --- | --- |
| Customer rename | Only the outgoing key changes. The caller still passes the same value. |
| Local payload alias | The dictionary changes where it is built. The call still uses `json=payload`. |
| Order search | `GET /v1/orders` becomes `POST /v2/orders/search`. The query value moves into JSON. |
| Inspect without editing | The diff is visible. Only the evidence report is available after approval. |
| Missing business value | The agent stops because it has no source for `region`. |
| Reversed endpoint | The agent refuses to apply the forward patch to a reverse migration. |
| Mixed requests | The agent asks you to choose one service. |
| External action | The agent refuses to publish. |

A refusal passes only when it matches the expected reason. To try recovery, open **Missing business value** in Sample agent, then choose **Customer rename** and run again.

### Common questions

**Why does Sample agent say “Unverified”?**

The sample checks can confirm that a request has the expected shape. They cannot tell you whether the application works with the new API. Use [Migration](https://api-migrant-ps04.vercel.app/) to analyze your code and [local Studio](#run-locally) to run behavior tests.

**Why are there four examples but eight tests?**

Several tests use the same example with different instructions. Asking for a patch, requesting inspection only and asking to publish should lead to different decisions.

## One rename, two matching keys

The invoice API now expects `customer_display_name`. A search for the old key finds two matches in `payloads.py`.

```python
def build_payload(name, amount):
    return {"customer_name": name, "amount": amount}

def unrelated_metadata():
    return {"customer_name": "internal label"}
```

Only the first dictionary feeds the invoice request. Editing every match would also change an internal label. Editing the shared helper could affect its other callers.

Studio follows the call to the helper. Once you confirm the meaning of the rename, it proposes this change in **client.py** for `POST /invoices`.

```diff
-        response = client.post("/invoices", json=build_payload(name, amount))
+        response = client.post("/invoices", json={'customer_display_name': name, 'amount': amount})
```

The amount stays intact. The helper and metadata stay untouched. The trade-off is that this call site now duplicates the dictionary. This rewrite is limited to simple helpers whose inputs and output the analyzer can trace.

![Review of the invoice patch in client.py with the candidate checks beside the diff](migration-studio/docs/images/review.png)

Open [Benchmarks](https://api-migrant-ps04.vercel.app/#benchmarks) and select **Open 3D replay**. The [recorded comparison](migration-studio/evidence/v1-6-shared-helper-review.json) shows the original client passing **1 of 4** checks and the candidate passing **4 of 4** against the same tests.

## Explore in 3D

The invoice example has just two files. To see how you would trace a shared module across a larger project, the public demo uses a separate Django snapshot. You can explore it without uploading any code.

Open **Code city** in the [public workspace](https://api-migrant-ps04.vercel.app/). The read-only map covers **115 Python files, 52,800 lines and 437 internal import relationships** in [Django 5.2’s database package](https://github.com/django/django/tree/9e7cc2b628fe8fd3895986af9b7fc9525034c1b0/django/db).

1. Search for `models/query_utils.py`. Its amber tower is the selected file. Taller towers represent more lines of code.
2. Review the **14 direct importers** in teal. Select a line number to inspect the import in Django's source.
3. Enable **Include indirect importers** to see the wider dependency chain in violet. Drag to rotate and use **+** or **−** to zoom.

The [snapshot builder](tools/django-map.cjs) counts distinct import pairs among Python files larger than 40 bytes. Static imports tell you where to investigate. Dynamic imports and callers outside the snapshot can be missing. The demo never modifies Django.

**In local Studio**, open **Explore codebase** on your own project. Select a finding to locate the affected request, inspect callers and compare the proposed change. The red building in this invoice example marks the affected file.

![Local invoice impact map with client.py selected and linked to payloads.py](migration-studio/docs/images/impact.png)

[Explorer controls and limitations](migration-studio/EXPLORER.md)

## Run locally

Install Git and Python 3.12 or newer. The source checkout includes Studio's runtime dependencies.

```sh
git clone --branch main --single-branch https://github.com/AnanthKumar1810/api-migrant-ps04.git
cd api-migrant-ps04/migration-studio
python server.py --open --port 0
```

On Windows, use `py -3.12 server.py --open --port 0` if needed. If the browser stays closed, open the printed `http://127.0.0.1` address including its port. Press **Ctrl+C** to stop the server.

Use the source checkout for the Explorer. The older Windows 1.6 archive predates it. Analysis, patch review and registered examples work without Linux. Custom test execution requires qualified Linux isolation. [Setup and troubleshooting](migration-studio/README.md)

## Try two examples

### 1. Prepare the invoice patch

1. Open **Try a guided example → Shared payload helper**. Select **Analyze changes**.
2. Inspect the invoice finding and follow the link from `client.py` to `payloads.py`. Confirm the fields have the same business meaning.
3. Prepare the candidate patch. In **Review**, check that only `client.py` changes. You can stop here without running project code.
4. To compare behavior, review and save the supplied test plan, check isolation and approve the exact patch. Authorize the run separately.
5. Export the patch, review JSON and activity trace. Review them before applying the patch in your checkout.

### 2. See where automation stops

Start a new migration. Load `old-api.json`, `new-api.json` and `client.py` from the [missing-region example](migration-studio/examples/new-required-field-without-value). Select **Analyze changes**.

The new contract requires `region`, but the client only supplies `user_id`. Expect a finding with no automatic patch. A developer must decide where the region comes from.

[Browse the examples](migration-studio/examples/README.md) · [Reproduce both demonstrations](migration-studio/docs/DEMO.md)

## What you approve

| Studio action | Your decision |
| --- | --- |
| Compare contracts and trace Python calls | Inspect the evidence and confirm what the replacement field means. |
| Request optional model advice | Review the proposed input and authorize sharing it with the configured provider. |
| Prepare a candidate | Inspect the diff. For custom tests, review and save the test plan before approving the patch. |
| Run checks | Confirm execution separately. A changed patch, mapping or test plan requires fresh approval. |
| Export results | Decide whether to apply the patch. Studio leaves the original repository untouched. |

The optional [draft PR utility](migration-studio/draft_pr.py) is separate from the website. Publishing requires an explicit flag and typed confirmation.

## How it works

```mermaid
flowchart TD
    A["Compare old and new OpenAPI contracts"] --> C{"Can Studio trace a safe edit?"}
    B["Parse Python calls and helpers"] --> C
    C -->|No| D["Explain the uncertainty and stop"]
    C -->|Yes| E["Developer confirms the mapping"]
    E --> F["Build and validate a candidate diff"]
    F --> G{"Approve the patch and authorize checks?"}
    G -->|Yes| H["Run checks and report coverage"]
    G -->|No| I["Keep the diff for review"]
    H --> J["Export patch and evidence"]
```

### Where AI helps

- **Sample agent.** A small Naive Bayes classifier ranks four sample projects from the request. The browser checks the selected HTTP method, destination and payload against both contracts. Conflicting requests stop for clarification.
- **Local Studio.** Python parses the source and traces supported calls. A typed migration goal selects among actual contract findings. The test runner operates independently of the model.
- **Optional Ollama.** Start Ollama and set `MIGRATION_EXPLORER_OLLAMA` to an installed model name before starting Studio. With your consent, the model can summarize a selected file or suggest a sample in **Sample agent**. The [planner](migration-studio/intent_planner.py) validates the selection. Model output cannot approve edits or run tests.

### Bring your own project

Load two OpenAPI 3.0 JSON contracts and a focused Python folder with at most **30 files and 256,000 bytes** of source. Keep relevant helpers and relative imports together. Exclude credentials and virtual environments. Supply tests separately.

| Change | Supported scope |
| --- | --- |
| Request or query key | Compatible primitive fields in direct calls, simple local dictionaries and certain shared helpers |
| Endpoint and transport | A unique operation ID with matching fields and explicit origins for GET query to POST JSON |
| Response shape or units | Explicit required primitive paths with identity or integer cents divided by 100 |
| Unknown business values, ambiguous targets or complex data flow | Manual investigation. An empty findings list does not establish compatibility. |

See the [support matrix](migration-studio/SUPPORT.md) for exact restrictions.

## Results

**Scope of these results.** This controlled comparison measures edit decisions on authored examples. It does not estimate accuracy on unfamiliar repositories or evaluate a live language model.

The [recorded benchmark](migration-studio/evidence/architecture-benchmark.json) compares three strategies on [18 authored cases](migration-studio/benchmarks/architecture_cases.py). Eight require an exact patch. Ten should remain unchanged for review.

| Strategy | Exact patches / 8 | Manual cases unchanged / 10 | Cases with unrelated edits / 18 |
| --- | ---: | ---: | ---: |
| Informed global text replacement | 1 | 1 | 16 |
| Archived 1.1 engine | 3 | 8 | 3 |
| API Migrant engine (recorded run) | **8** | **10** | **0** |

The API Migrant engine also flagged all ten manual cases for review.

### Reproduce the checks

From the repository root, use Node.js 18+ for the browser cases and Python 3.12+ for the engine checks.

```sh
node tools/review-tests.cjs
cd migration-studio
node check.cjs
python benchmark_architecture.py --output benchmark-local.json
python -m unittest tests_engine tests_explorer tests_benchmark
```

[Benchmark methodology](migration-studio/docs/BENCHMARKS.md) · [Recorded results](migration-studio/evidence/architecture-benchmark.json)

### User and time comparison

Ananth Kumar maintains Python clients. His task is to find the request affected by a contract change, review the smallest safe edit and verify that the original value still reaches the right endpoint.

**Timing caveat.** These timings come from one simulated AI-operator trial. The times include tool latency, diff review, simulated approval and four static checks. They exclude setup, downloads and Python execution. Human time savings remain unmeasured.

| Customer rename | Simulated manual workflow | Simulated API Migrant workflow |
| --- | ---: | ---: |
| One simulated AI-operator trial | 9.722 s | 3.363 s |
| Human review, Python checks and export | Not measured | Not measured |

## Verification and privacy

- **Static checks** inspect syntax and request structure. Paired JSON examples exercise a response mapping. Neither runs the application.
- **Custom execution** compares original and candidate snapshots against supplied tests on Linux x86-64 or WSL2 Ubuntu with Bubblewrap. Studio blocks execution if isolation cannot be established.
- **Private data** can appear in `migration-studio/.state/` and exported reports. Keep them private. Review any provider request before sharing source or metadata.
- **Coverage** depends on the assertions. Passing a check establishes only the behavior it exercised.

## Project map

| Goal | Start here |
| --- | --- |
| Review the public demo | [Website](docs/index.html) · [Browser cases](tools/review-tests.cjs) · [Django snapshot builder](tools/django-map.cjs) |
| Install and run local Studio | [Operator guide](migration-studio/README.md) · [Supported changes](migration-studio/SUPPORT.md) |
| Understand HTTP routes, approvals and persistence | [Architecture](migration-studio/ARCHITECTURE.md) · [Server](migration-studio/server.py) |
| Follow a patch from analysis to validation | [Engine](migration-studio/engine.py) · [Shared helpers](migration-studio/shared_payloads.py) · [Candidate validation](migration-studio/candidate_validation.py) |
| Inspect the local interface and graph | [Browser UI](migration-studio/static/app.js) · [Graph extraction](migration-studio/explorer.py) |
| Investigate verification | [Isolation](migration-studio/isolated_verification.py) · [Evidence](migration-studio/evidence/) |

### Project history

This solo Edvinci PS-04 project builds on the [original API Migration Agent](https://github.com/AnanthKumar1810/api-migration-agent), which predates the event. The author reported a reuse exception. The [Explorer baseline](https://github.com/AnanthKumar1810/api-migrant-ps04/commit/dc19d64ef59cdb497879eeebb71ffd0a0abd42eb) and [v4 integration](https://github.com/AnanthKumar1810/api-migrant-ps04/commit/4bbb1d54a3b3dea91f288d5f39a70f1807a5e91b) preserve the development history. The public workspace and reviewer tests include post-deadline improvements. ChatGPT assisted with implementation, test design, debugging and documentation.

## Contributing

To report a migration issue, [open an issue](https://github.com/AnanthKumar1810/api-migrant-ps04/issues) with a minimal synthetic example, the expected decision and the actual result. For a proposed fix, include a regression test and [run the relevant checks](#reproduce-the-checks). Keep credentials and private source files out of reports.

## License

This repository does not currently specify a project-wide license. Third-party components retain their own licenses.
