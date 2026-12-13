# API Migration Agent

**Migration Studio helps Python developers trace an OpenAPI change to a specific HTTP request, review a proposed patch and check it before touching their repository.**

[Who does what](#who-does-what) · [Matching rules](#what-gets-matched-and-by-whom) · [Run locally](#run-locally) · [Try two examples](#try-two-examples) · [How it works](#how-it-works) · [Results](#results) · [Project map](#project-map)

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
git clone --branch feature/codebase-explorer --single-branch https://github.com/AnanthKumar1810/api-migration-agent.git
cd api-migration-agent/migration-studio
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

## Who does what

**The agent finds structural matches. You decide what they mean.** Here, “agent” means Studio’s analysis, patch and verification code. The optional language model has a smaller role, explained below.

| Studio screen | What the agent does | What you do |
| --- | --- | --- |
| **1 · Project files** | Reads the two contracts and the supplied Python snapshot. | Identify the current API and its replacement. Include the client and relevant helpers. Keep test files separate. |
| **2 · Changes** | Compares operations and fields, traces supported HTTP calls and lists unresolved references. | Inspect the provider, file and line. Select one finding. Confirm a rename, define a response mapping or leave the finding for manual work. |
| **3 · Review** | Builds the exact diff and checks syntax, permitted edit locations, signatures and protected tests. | Read the changed lines and check what should stay untouched. For custom execution, review and save your test plan. Reject the patch or approve that specific version. |
| **4 · Verification** | Checks that approval still matches the patch, mapping and any saved plan. Runs the selected checks only after confirmation. | Choose the evidence you need. Supply expected values for JSON examples or authorize isolated tests. Inspect failures and missing coverage. |
| **5 · Export** | Packages the patch, review record and activity trace with the recorded outcome. | Download and inspect the artifacts, apply the patch in your own branch, run broader tests and decide whether to merge or deploy. |

### What gets matched and by whom

| Match | How Studio finds a candidate | What requires your judgment |
| --- | --- | --- |
| Old operation → new operation | First compares HTTP method and path. For a supported endpoint move, checks for a unique shared `operationId`, explicit origins and compatible fields. | Confirm that the replacement performs the same business operation. Ambiguous or unsupported moves need manual migration. |
| Operation → Python call | Traces supported Requests and HTTPX calls by method and path. Checks the old contract’s declared server origin when available. | If no server is declared, verify the provider yourself. Two services can both expose `POST /invoices`. Inspect unresolved calls separately. |
| Old request key → new key | Looks for one removed and one added field in the same request body or query. Checks primitive compatibility, required status, traceable uses and key collisions. | Confirm that both keys carry the same information. Matching types alone cannot establish that a customer name is a display name. |
| Old response → new response | Lists supported primitive paths and validates the selected mapping. | Choose both paths, the conversion and the expected result. Confirm the units with the API owner if they are unclear. |
| Original code → proposed code | Compares the candidate with the allowed edit. For isolated custom checks, runs the same reviewed tests against both snapshots. | Decide whether the assertions cover the behavior you rely on. If both versions pass, the tests have not demonstrated a fix. |

**Example — who supplies the expected answer?** In the [billing example](migration-studio/fixtures/custom-project.json), you choose old path `/total`, new path `/billing/amount_cents` and division by 100. For a paired JSON check, you might supply these values.

```json
[
  {
    "name": "Invoice with fractional units",
    "old_response": {"total": 12.5},
    "new_response": {"billing": {"amount_cents": 1250}},
    "expected": 12.5
  }
]
```

Studio compares the old value and the converted new value **separately** against your expected value. If you choose the identity conversion instead, the new value is 1250 and fails that comparison. This check evaluates data only. Running the client requires a separate execution path.

## How it works

```mermaid
flowchart TD
    A["You supply contracts and Python files"] --> B["Studio traces affected calls"]
    B --> C{"Enough evidence for a supported edit?"}
    C -->|No| D["Report the gap for manual review"]
    C -->|Yes| E["You confirm the mapping"]
    E --> F["Studio builds and validates the diff"]
    F --> G{"Do you approve this version?"}
    G -->|Reject| H["Revise the decision or stop"]
    G -->|Approve| I["You choose and authorize checks"]
    I --> J["Studio records the outcome"]
    J --> K["You review the evidence and decide whether to apply"]
```

**Three separate decisions** matter here. Confirming a mapping allows Studio to prepare a patch. Approving that patch records the exact version you reviewed. Running custom tests requires separate consent and a qualified environment. Changing the mapping, rebuilding the patch or editing the saved plan requires fresh approval.

**Where AI fits.** The [rules engine](migration-studio/engine.py) constructs the supported edit first. If you opt in and consent to sending the selected code and finding to a provider, the [model](migration-studio/model.py) can propose and explain an edit. Studio rejects a proposal that differs from the allowed source change. The model cannot approve the patch, change the expected test result or authorize execution. [Review and approval implementation](migration-studio/server.py)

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
