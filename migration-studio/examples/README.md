# Choose a migration example

[Start Studio](../../README.md#run-locally) · [Two-case walkthrough](../docs/DEMO.md) · [Supported changes](../SUPPORT.md)

For a first run, open **Try a guided example → Shared payload helper**. For the folders below, select the current and new contract JSON files separately. Add the corresponding Python files, including subfolders. Select **Analyze changes**. The adjacent combined JSON files are programmatic inputs, not browser workspace imports.

| Example | Expected decision |
| --- | --- |
| [Local dictionary](local-json-alias/) | Trace a local JSON payload and review a rename from user_id to customer_id. |
| [Query parameter](query-client/) | Review the same rename in a Requests query. Look in billing/client.py. |
| [Transport change](unique-endpoint-method-transport/) | Review GET /v1/orders with query parameters becoming POST /v2/orders/search with JSON. |
| [Required region](new-required-field-without-value/) | No automatic patch. Decide how to obtain the required value. |
| [Request review](request-wrapper-review/) | The direct request in service/client.py produces a review finding without a supported automatic edit. |
| [Nested response](nested-response-and-unit-change/) | Investigate the response shape and units. The engine cannot infer their business meaning. |
| [Explicit response](explicit-response/) | Review the consumer and downstream service before selecting response paths and conversion. |

The [original contract](old-api.json), [new contract](new-api.json) and [client](client.py) at this level are the split customer sample. Use the registered guided example for its built-in checks. Importing arbitrary files does not grant permission to run code on the host.

These examples are synthetic. See [the operator guide](../README.md) for separate custom tests and the Linux isolation requirements.
