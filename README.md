# API Migrant · Python API migration with a 3D Codebase Explorer

**[Run the 8 demo tests](https://api-migrant-ps04.vercel.app/#tests)** · **[Open the workspace](https://api-migrant-ps04.vercel.app/)** · [Download a standalone copy](https://github.com/AnanthKumar1810/api-migrant-ps04/raw/refs/heads/main/docs/index.html) · [Inspect the recorded run](migration-studio/evidence/v1-6-shared-helper-review.json)

### Reviewer walkthrough

1. Open **Demo tests → Run all 8 tests**. Select a case to compare the expected outcome against the actual diff or stop reason. Download results for a JSON summary. Nothing is approved or published by running tests.
2. Choose **Customer rename → Try in workspace**. Confirm the JSON key changes and the Python variable stays intact. Downloads should unlock only after approval. Decline or edit the request to clear approval.
3. Try **Missing business value** and **Reversed endpoint**. A safe stop is a pass only if it matches the expected reason. Switch to **Order search** to recover.
4. Use the manual checks below the test list for the dependency map and invoice replay. The eight cases check browser behavior on four sample projects. The invoice comparison is recorded Python evidence, outside this score.

Run the same fixture assertions locally with `node tools/review-tests.cjs`. For a custom prompt in the workspace, try the following.

> Upgrade the customer client from user_id to customer_id.

**Explore the map.** The live workspace starts with a read-only [Django 5.2 database package](https://github.com/django/django/tree/9e7cc2b628fe8fd3895986af9b7fc9525034c1b0/django/db) snapshot. Its 115 Python files contain 52,800 lines and 437 distinct internal import pairs. Each tower is a module. Height scales with the square root of line count. Amber marks the selected file and teal marks direct importers.

1. Select **Expand**. Start with `models/query_utils.py`. Its 14 direct importers are the first places to inspect if its public interface changes. Click a line number to verify an import in Django.
2. Toggle **Include indirect importers** to see the wider review scope in violet. Search for `models/sql/query.py` to compare. Drag to rotate or zoom in and drag to pan.
3. The map is independent of the four synthetic migration samples. No code is changed in Django. The [snapshot builder](tools/django-map.cjs) reads a pinned local Django checkout. It uses static import patterns, including imports inside functions. Dynamic loading and external callers are outside the graph. An import alone does not prove a break.

Click **Run migration**. Watch the five steps, then inspect the diff. The outgoing JSON key becomes `customer_id`. The Python value stays `user_id`. Tick the approval box to save the patch, client and PR evidence. Decline or edit the request to revoke approval.

Select **Open 3D replay** below the migration panel for the separate recorded two-file example. If the site does not load, save **docs/index.html** and open it locally. No account, API key or installation is required. Use synthetic inputs only. This browser demo has four precomputed examples and reports **Unverified** because it checks request shapes without executing Python. Full project analysis, custom 3D exploration, optional Ollama and isolated execution run locally.

| Try next | Expected behavior |
|---|---|
| Move order search from GET to POST | GET /v1/orders with query parameters becomes POST /v2/orders/search with JSON |
| Add the missing region | **Needs input**. No business value is invented. Choose Customer and run again. |
| Review the local payload alias | Evidence only. No client or patch download. |
| Reverse the order endpoints | Stop before producing an edit. |

## What failed, and what changed

Ananth Kumar maintains Python HTTP clients. His task is to identify the affected request, confirm a field's meaning, update that request and check behavior without changing unrelated callers.

- **Earlier invoice experiment.** The unit test stayed green while two of three behavior checks failed after the contract changed. This is a previously reported observation, not a fresh run.
- **Separate shared-helper run.** [Recorded checks](migration-studio/evidence/v1-6-shared-helper-review.json) went from **1/4 to 4/4** for the invoice request. The candidate changed the caller and left the shared dictionary builder intact.
- **Same host, two paths.** [Destination tests](migration-studio/test_destination.py) capture HTTPX requests to /billing and /reporting with a mock transport, assert the exact payloads and reject a helper with a dynamic destination. These new Python tests still need execution.

## Run the full local application

```sh
git clone https://github.com/AnanthKumar1810/api-migrant-ps04.git
cd api-migrant-ps04/migration-studio
python server.py --open --port 0
```

Use Python 3.12+. Select **Try a guided example → Shared payload helper → Explore codebase**. Select a building to inspect its source and callers. For the controlled runtime comparison choose **Request field rename**, analyze, confirm the mapping, inspect and approve the exact patch, then separately authorize verification. **Ready to review** requires a passing executed check for the approved candidate. Review remaining findings before release.

## Your own project

Choose the old and new OpenAPI JSON contracts and a small Python source folder. Enter a goal such as "Rename user_id to customer_id on /customers". The goal selector uses actual findings and refuses ambiguous choices. Confirm the intended finding before generating a patch. No provider is needed for custom goal matching. Click Explore codebase before analysis for a repository view or select a call site after analysis to highlight the impact. Drag to rotate, Shift-drag to pan, scroll to zoom. Inspect connections, source, callers and proposed changes. These views represent static evidence, not observed runtime calls. The profile supports up to 30 files and 256 KB of Python and the engine's documented migration classes. The offline sample-only page remains a separate tutorial.

## Optional local model

Run Ollama separately, pull a model, then set MIGRATION_EXPLORER_OLLAMA to its exact model name in the server environment before starting. The Explorer can request consent to summarize a file through the local endpoint. In Sample agent, opt in to route one request through that same model. The local model selects a sample. Explicit action verbs determine the mode, with review requests taking precedence. Code supplies the allowlisted mapping and tool sequence. The confidence value is a model self-report. Unknown or conflicting choices stop. The custom Studio patch proposal still uses its own optional provider configuration. Do not send private code without permission.

## Reviewed workflow

Use Python 3.12+ and Node 18+. The checkout includes agent/catalog.js for the static demo. After editing the engine or fixtures, run python build_catalog.py and node bundle.cjs from migration-studio. Serve only the agent directory for an offline sample demo. The model option and full workspace require the local Studio server. Do not expose that server publicly.

The optional second opinion uses the existing server provider settings and sends the typed sample request only after consent. The model proposes a source, target, intent and ordered tool list. The server verifies all fields against the sample catalog, retries malformed plans once and stops on uncertainty. A conflicting local classification blocks the edit. The confidence number is a model estimate. Tool execution stays local and bounded. Custom projects still use Studio's independent review path.

Use Import Python folder for a small project with nested modules. Review the file list first. Analyze the two specifications, check the impact and approve a candidate. Custom tests require qualified Linux isolation. Verification now checks the edited call or expression lines, not just file imports. A line hit cannot prove argument values. Add explicit assertions for method, URL, payload, value and response. An inconclusive check is a reason for human review. Studio records the results and retains prior attempts. A changed mapping requires fresh approval.

For optional draft pull requests, use only a trusted Studio export from a verified run and a separate clean checkout at the exact target base. Run python draft_pr.py export.json CHECKOUT OWNER/REPO for a local preview. The --publish option requires a typed confirmation before network activity and expects authenticated Git and GitHub CLI. It creates a branch and draft PR only. If PR creation fails after a push, check the printed branch before retrying. Never treat an unsigned export as a trusted origin.

Run node check.cjs and python -m unittest discover -p "test*.py". For browser smoke tests install Playwright and Chromium separately and run python browser_check.py. The intent provider is mocked in tests. Actual publication is outside the test suite.

## Run

Open migration-studio/agent/index.html in a browser or serve only migration-studio/agent as a static directory. No dependencies, network access or keys are needed for the sample agent. For local Python analysis, run python server.py --open --port 0 from migration-studio with Python 3.12+, then open the sample agent from the inputs screen. Use source checkout, not the old packaged executable.

1. Ask “Migrate the customer client from user_id to customer_id”. Inspect the five tool steps and the diff. The argument user_id must remain unchanged.
2. Decide whether the fields mean the same thing. Approve the export to save client.py and the evidence JSON, or decline. Editing the request invalidates approval. There is no automatic send, publish, payment, booking or deletion.
3. Try “Move order search from GET to POST” or “Review the local payload alias”. Review mode offers evidence only.
4. Try “Add the missing region”. No source for region exists. The agent stops. Choose Customer to retry safely.
5. In local mode the Studio link loads the original synthetic sample. Click Analyze changes to run the existing AST engine. It rebuilds the patch independently. Its own approval and execution limits still apply. The registered customer fixture supports the controlled HTTPX comparison.

## Model and tools

A small local multinomial Naive Bayes classifier uses weighted token evidence and Laplace smoothing over four embedded training groups. It ranks samples. Conflicting intents and low margins stop the run. This is constrained intent classification, not a general language model. An OpenAPI reader compares required inputs. A restricted HTTPX reader inspects one synthetic call, the Python engine supplies the previously generated change, and the reader checks it against both contracts. This is static verification, not proof of runtime compatibility. External models run only with configured credentials and explicit consent. ChatGPT assisted with code, test design and documentation.

## Evaluation

Run node check.cjs from migration-studio with Node 18+. Then run python test_agent_integration.py to compare with the Python engine and test the local HTTP routes. Unknown vocabulary may trigger clarification even for valid paraphrases. The revised in-memory JavaScript evaluation passed 30 scenarios plus duplicate-call and value-drift checks. These are targeted regression cases, not an estimate of accuracy on real projects. A simulated DOM harness covers approval, decline, stale results and review-only output. These checks do not establish browser compatibility or Python test results.

### Additional evaluation

Run `node evaluate.cjs` in migration-studio. Six additional requests produced **3 correct fixes, 3 correct refusals, 0 wrong edits and 0 missed fixes** in the JavaScript harness. The runner checks exact candidate text and rejects a tampered diff. Two refusals are regressions discovered during review. These are variations on known fixtures, not six unseen repositories.

### Time comparison

| Operator and scope | Manual-style | Sample agent |
|---|---:|---:|
| AI operator, one synthetic customer rename on 4bbb1d5 | 9.722 s | 3.363 s |
| Ananth, full task including Python checks and export | Pending | Pending |

Both simulated runs included source and diff review, simulated approval and four static contract assertions. They produced identical client code. Tool latency is included. Setup, actual browser downloads and Python runtime tests are excluded. These times cannot establish human time savings. For a human comparison, time three matched trials from opening the specifications through review, the same behavior tests and saving the patch. Report both medians and any incorrect edits separately.

### Provenance and disclosure

[Original project](https://github.com/AnanthKumar1810/api-migration-agent) predates the event. The author reported a reuse exception. Retain the organizer's confirmation separately. That exception does not establish late submission permission. The imported history includes the engine and the [Explorer baseline](https://github.com/AnanthKumar1810/api-migrant-ps04/commit/dc19d64ef59cdb497879eeebb71ffd0a0abd42eb). The [v4 integration](https://github.com/AnanthKumar1810/api-migrant-ps04/commit/4bbb1d54a3b3dea91f288d5f39a70f1807a5e91b) adds the sample agent, goal selection, optional model routing and tests. Later review fixes include endpoint validation, clearer verdicts, the signed-out demo and new regressions. Do not count post-deadline commits as work submitted during the event. No private approval correspondence is included.

---

## Migration Studio technical guide

**Migration Studio helps Python developers trace an OpenAPI change to a specific HTTP request, review a proposed patch and check it before touching their repository.**

[Run locally](#run-locally) · [Try two examples](#try-two-examples) · [What you approve](#what-you-approve) · [How it works](#how-it-works) · [Results](#results) · [Project map](#project-map)

Python 3.12+ · OpenAPI 3.0 JSON · Local browser UI · No model key required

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

The amount stays intact. The helper and metadata stay untouched. The trade-off is a duplicated dictionary at this call site. This rewrite is limited to simple helpers whose inputs and output the analyzer can trace.

![Review of the invoice patch in client.py with the candidate checks beside the diff](migration-studio/docs/images/review.png)

## Run locally

For this branch, including Codebase Explorer, use Python 3.12 or newer. The app includes its runtime dependencies. From a terminal with Git installed, run

```bash
git clone https://github.com/AnanthKumar1810/api-migrant-ps04.git
cd api-migrant-ps04/migration-studio
python server.py --open --port 0
```

On Windows you can substitute `py -3.12` for `python`. If the browser stays closed, open the printed `http://127.0.0.1` address including its port. Press Ctrl+C to stop the server.

**Windows without Python** — Download the [packaged 1.6 release](downloads/API_Migration_Agent_1_6_Windows.zip), extract it and run `Start.cmd`. That package predates the explorer. Use the source commands above for the screens shown here.

No Linux setup is needed to analyze files, inspect a diff or explore dependencies. Running custom application tests requires qualified Linux isolation. [Setup and troubleshooting](migration-studio/README.md)

## Try two examples

### 1. Prepare the invoice patch

1. In **Project files**, open **Try a guided example → Shared payload helper**. Select **Analyze changes**.
2. In **Changes**, select the invoice finding. Inspect the contract and the link between `client.py` and `payloads.py`. Confirm the field mapping only after reviewing its meaning.
3. Choose **Prepare candidate patch**. In **Review**, compare the diff with the example above. Only `client.py` should change. You can stop here without executing any project code.
4. For an isolated comparison, inspect the supplied tests, save the reviewed plan, check isolation and approve the exact patch. Separately authorize the run. The [recorded invoice run](migration-studio/evidence/v1-6-shared-helper-review.json) passed **1 of 4** checks before the change and **4 of 4** afterward.
5. In **Export**, download the patch, review JSON and activity trace. Inspect the patch in your normal code review process. Studio never writes it into the original repository.

### 2. See where automation stops

Start a new migration. From [this customer example](migration-studio/examples/new-required-field-without-value), choose `old-api.json`, `new-api.json` and `client.py` in their corresponding fields. Analyze the change.

The new contract requires `region`. The request has only `user_id`. A developer needs to decide where the region comes from. Expect a finding and **no automatic patch**.

[Browse all examples and expected decisions](migration-studio/examples/README.md) · [Reproduce the two demonstrations](migration-studio/docs/DEMO.md)

## What you approve

Once you select **Analyze changes**, the agent compares the contracts, finds affected Python calls and shows the evidence. You can inspect the findings and dependency map without approving any edits.

| What the agent does | What you decide |
| --- | --- |
| Suggests a possible rename, such as `customer_name` → `customer_display_name`. | **Confirm the meaning** before it prepares a patch. If a required value is missing, such as `region`, the agent leaves the code unchanged for manual review. |
| Offers an optional AI-assisted proposal. | **Allow sharing** the selected code and finding before the request is sent. You can continue with the rules engine alone. |
| Prepares a diff and checks which lines changed. | **Approve or reject the exact patch.** For custom tests, review and save the test plan first. Your approval covers that patch and plan together. |
| Checks that the approved version is still current. | **Confirm the run separately.** Approving the patch does not start tests. Changing the patch, mapping or test plan requires fresh approval. |
| Makes the patch and review evidence available for download. | **You decide whether to apply it.** The agent never writes to your original repository, merges a change or deploys it. |

## How it works

```mermaid
flowchart TD
    A["Old and new OpenAPI contracts"] --> C["Compare operations and fields"]
    B["Python source snapshot"] --> D["Trace requests and helpers"]
    C --> E{"Supported change with enough evidence?"}
    D --> E
    E -->|No| F["Report for manual review"]
    E -->|Yes| G["Developer confirms the mapping"]
    G --> H["Build and validate the exact diff"]
    H --> I{"Approve patch and test plan?"}
    I -->|Revise| G
    I -->|Approve| J["Run authorized checks"]
    J --> K["Export patch and scoped results"]
```

### Explore the code behind a finding

![Invoice impact map with client.py selected and linked to payloads.py](migration-studio/docs/images/impact.png)

Open **Explore codebase** to follow imports and callers, inspect source or compare proposed links. In this view the red building marks the directly affected request. A connection is a reason to inspect a file, not permission to change it. [Explorer controls and limitations](migration-studio/EXPLORER.md)

### Bring your own project

Select two OpenAPI 3.0 JSON contracts and a focused Python folder of at most **30 files and 256 KB**. Keep relative imports and relevant helpers together. Exclude credentials and virtual environments. Supply maintained tests separately.

| Change | Supported scope |
| --- | --- |
| Request or query key | Compatible primitive fields in direct calls, simple local dictionaries and certain shared helpers |
| Endpoint and transport | A unique operation ID with matching fields and explicit origins for GET query to POST JSON |
| Response shape or units | Explicit required primitive paths with identity or integer cents divided by 100 |
| Unknown business values, ambiguous targets or complex data flow | Manual investigation. An empty findings list does not establish compatibility. |

See the [support matrix](migration-studio/SUPPORT.md) for exact restrictions.

## Results

The [18 authored cases](migration-studio/benchmarks/architecture_cases.py) exercise two decisions. Eight have a precise expected patch. Ten should be left unchanged for review.

| Strategy | Exact patches / 8 | Manual cases unchanged / 10 | Cases with unrelated edits / 18 |
| --- | ---: | ---: | ---: |
| Informed global text replacement | 1 | 1 | 16 |
| Archived 1.1 engine | 3 | 8 | 3 |
| Current engine | **8** | **10** | **0** |

The current engine also flagged all ten manual cases. These controlled examples measure edit decisions. They do not estimate accuracy on arbitrary repositories or test a live model.

From `migration-studio/`, reproduce the comparison without replacing the archived report and run focused regression tests.

```bash
python benchmark_architecture.py --output benchmark-local.json
python -m unittest tests_engine tests_explorer tests_benchmark
```

[Recorded comparison](migration-studio/evidence/architecture-benchmark.json) · [How to interpret and reproduce results](migration-studio/docs/BENCHMARKS.md)

## Verification and privacy

- **Static checks** parse and compile the candidate. **Paired JSON examples** exercise a selected response mapping. Neither runs the application.
- **Custom execution** compares original and candidate snapshots against separate developer-supplied unittest files. It requires qualified Linux x86-64 or WSL2 Ubuntu with Python and bubblewrap. If qualification fails, execution is blocked. No fallback runs uploaded code directly on the host.
- **Local state** includes source and review material under `migration-studio/.state/` by default. Treat this directory and exports as sensitive. An optional provider request can send code outside your machine. Review [data handling and isolation](migration-studio/SECURITY.md) before enabling model assistance.
- **Coverage** depends on your assertions. Passing the selected tests does not establish live API compatibility or production readiness.

## Project map

| If you want to… | Start here |
| --- | --- |
| Install Studio or run maintained tests | [Operator guide](migration-studio/README.md) |
| Understand the HTTP server, approvals and persistence | [Architecture](migration-studio/ARCHITECTURE.md) · [server.py](migration-studio/server.py) |
| Follow analysis through validation | [engine.py](migration-studio/engine.py) · [shared_payloads.py](migration-studio/shared_payloads.py) · [candidate_validation.py](migration-studio/candidate_validation.py) |
| Work on the interface or graph | [Browser UI](migration-studio/static/) · [Graph extraction](migration-studio/explorer.py) · [UI checks](migration-studio/ui-tests/README.md) |
| Investigate verification | [Isolation code](migration-studio/isolated_verification.py) · [Evidence](migration-studio/evidence/) |
| Navigate earlier versions and the original CLI | [Documentation index](docs/README.md) |

The maintained browser application lives in **migration-studio/**. Root-level phase guides, the separate CLI and prior release archives document earlier work.
