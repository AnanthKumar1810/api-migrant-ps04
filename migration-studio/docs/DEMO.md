# Two decisions to reproduce in Migration Studio

[Who does what](../../README.md#who-does-what) · [Matching rules](../../README.md#what-gets-matched-and-by-whom) · [Quick start](../../README.md#run-locally) · [Input files](../examples/README.md) · [Benchmark](BENCHMARKS.md)

Use the branch source for the local app. These steps use synthetic inputs. You can demonstrate both decisions without Linux, a model account or an external service.

## A. Change one request

1. Open **Try a guided example → Shared payload helper**. The [fixture](../fixtures/shared-helper-project.json) contains the contracts, two Python files and a separate test plan.
2. Compare the two occurrences of `customer_name` in `payloads.py`. One builds a request. The other stores internal metadata.
3. Select **Analyze changes** and inspect the finding on `POST /invoices`. Open **Explore codebase**. Follow the connection from `client.py` to `payloads.py`, then return to Changes.
4. Confirm the meaning of the field rename and prepare the candidate. The diff must affect only the request in `client.py`. Check that the new key is `customer_display_name` and the amount is preserved.
5. On a qualified system, follow the [isolated comparison steps](../README.md#shared-payload-helper-walkthrough-15). Open the exported patch and review JSON. Otherwise label the demonstration as static review.

## B. Leave a missing value to the developer

1. Start a new migration and open [new-required-field-without-value](../examples/new-required-field-without-value/).
2. Load the two contracts and the Python file separately. Analyze the request to `POST /customers`.
3. Inspect the new required `region` field. The developer has to supply a business rule. The expected output is a manual finding with no repair.

## What to show in a recording

| Time | Visible evidence |
| --- | --- |
| 0:00–0:30 | Two matching keys, then the invoice contract change |
| 0:30–0:55 | Request, helper and human confirmation |
| 0:55–1:25 | One changed file and the preserved amount |
| 1:25–1:50 | Checks actually run and their scope |
| 1:50–2:15 | Missing region and no patch |
| 2:15–2:45 | Reproduced benchmark and final diff |

Use the [archived review](../evidence/v1-6-shared-helper-review.json) only with a recorded-result label. The local source branch and the separately hosted browser workspace have different execution modes and controls.
