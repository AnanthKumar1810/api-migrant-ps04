# API Migrant | Agent Stack 48

**Track 02 - Tools & Toolkits for AI Agents.** Check a migration patch against its approval, test evidence and activity log before a coding agent hands it to a developer.

[Interactive demo](https://raw.githack.com/AnanthKumar1810/api-migration-agent/agent-stack-48/agent-stack-48/index.html) | [MCP setup and architecture](agent-stack-48/README.md) | [Submission and build history](agent-stack-48/SUBMISSION.md)

Run the offline workflow with Node.js 22+ from this branch.

```sh
node agent-stack-48/demo.mjs
node --test agent-stack-48/audit.test.mjs
```

The competition toolkit lives in [agent-stack-48](agent-stack-48/). The following guide covers the existing producer that supplies the examples.

---

# API Migration Agent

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
git clone --branch feature/adaption-migration-review --single-branch https://github.com/AnanthKumar1810/api-migration-agent.git
cd api-migration-agent/migration-studio
python server.py --open --port 0
```

On Windows you can substitute `py -3.12` for `python`. If the browser stays closed, open the printed `http://127.0.0.1` address including its port. Press Ctrl+C to stop the server.

**Windows without Python** — Download the [packaged 1.6 release](downloads/API_Migration_Agent_1_6_Windows.zip), extract it and run `Start.cmd`. That package predates the explorer. Use the source commands above for the screens shown here.

No Linux setup is needed to analyze files, inspect a diff or explore dependencies. Running custom application tests requires qualified Linux isolation. [Setup and troubleshooting](migration-studio/README.md)

## Optional mapping advice

[Configure Adaption, train a reviewer and compare results](migration-studio/docs/ADAPTION.md) · [Run the OxCode development task](migration-studio/docs/ADAPTION.md#use-oxcode-for-a-development-task)

You can inspect the proposed model input without an account. After analysis, open **View contract and source evidence → Preview shared fields**. Studio shows the current and replacement fields side by side. Expand **Exact metadata JSON** to inspect every field the reviewer would receive. This preview stays on your computer.

With a model configured, the preview is under **Get mapping advice**. You authorize one request for selected contract metadata. Studio checks suggestions against the current finding. For a nested response you can copy a suggestion into a draft, check its units and explain the business rule yourself. You still control every mapping, patch approval and test run.

## Try two examples

For a quick walkthrough, open [review/index.html](review/index.html) in a browser after cloning. Switch between a reviewed invoice rename and a missing business value. This offline guide uses recorded examples. Launch Studio with the command above to run the analysis and tests yourself.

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

[Consolidated test results and branch history](migration-studio/docs/RELEASE_CHECKS.md)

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
