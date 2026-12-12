"""Labeled synthetic design cases. No application in this module is executed."""
import copy


def contract(key="user_id", *, method="post", path="/customers", operation_id="createCustomer", query=False):
    schema = {"type": "string"}
    op = {"operationId": operation_id, "responses": {"200": {"description": "Synthetic successful response"}}}
    if query:
        op["parameters"] = [{"name": key, "in": "query", "required": True, "schema": schema}]
    else:
        op["requestBody"] = {"required": True, "content": {"application/json": {"schema": {
            "type": "object", "required": [key], "properties": {key: schema}}}}}
    return {"openapi": "3.0.3", "info": {"title": "Synthetic benchmark API", "version": "1"},
            "servers": [{"url": "https://api.example.test"}], "paths": {path: {method: op}}}


def cases():
    result = []
    def add(identifier, source, expected=None, *, category="request_key", old=None, new=None,
            files=None, expected_files=None, replacements=None, reason=""):
        sources = files or [{"path": "client.py", "content": source}]
        automatic = expected is not None or expected_files is not None
        target = expected_files or ([{"path": "client.py", "content": expected}] if automatic else copy.deepcopy(sources))
        result.append({"id": identifier, "category": category, "expected_decision": "auto" if automatic else "manual",
                       "reason": reason, "input": {"name": identifier, "old_spec": old or contract(),
                       "new_spec": new or contract("customer_id"), "files": sources}, "expected_files": target,
                       "naive_replacements": replacements if replacements is not None else [["user_id", "customer_id"]]})

    literal = 'import httpx\n\ndef create(user_id):\n    return httpx.post("https://api.example.test/customers", json={"user_id": user_id})\n'
    add("literal_json", literal, literal.replace('"user_id":', '"customer_id":'))
    query = literal.replace(".post(", ".get(").replace("json=", "params=")
    add("literal_query", query, query.replace('"user_id":', '"customer_id":'), old=contract(method="get", query=True), new=contract("customer_id", method="get", query=True))
    alias = 'import httpx\n\ndef create(user_id):\n    payload = {"user_id": user_id}\n    return httpx.post("https://api.example.test/customers", json=payload)\n'
    add("local_json_alias", alias, alias.replace('"user_id":', '"customer_id":'))
    query_alias = alias.replace("payload", "params").replace(".post(", ".get(").replace("json=", "params=")
    add("local_query_alias", query_alias, query_alias.replace('"user_id":', '"customer_id":'), old=contract(method="get", query=True), new=contract("customer_id", method="get", query=True))
    twohop = alias.replace('    return httpx', '    body = payload\n    return httpx').replace("json=payload", "json=body")
    add("two_hop_alias", twohop, twohop.replace('"user_id":', '"customer_id":'))
    unrelated = literal.replace('    return httpx', '    # user_id is also a local identifier and a cache field.\n    cache = {"user_id": user_id}\n    return httpx')
    add("unrelated_symbols_and_comments", unrelated, unrelated.replace('json={"user_id":', 'json={"customer_id":'))
    test_source = literal.replace("def create", "def test_create")
    add("protected_tests_with_application", "", files=[{"path": "client.py", "content": literal}, {"path": "tests/test_client.py", "content": test_source}],
        expected_files=[{"path": "client.py", "content": literal.replace('"user_id":', '"customer_id":')}, {"path": "tests/test_client.py", "content": test_source}], reason="Only application source may change; tests are read-only.")
    add("alias_mutation", alias.replace('    return httpx', '    payload["debug"] = True\n    return httpx'), reason="Payload mutation invalidates the bounded alias proof.")
    add("alias_escape", alias.replace('    return httpx', '    observe(payload)\n    return httpx'), reason="Unknown call may mutate or retain the payload.")
    add("alias_rebinding", alias.replace('    return httpx', '    payload = {"user_id": "other"}\n    return httpx'), reason="Multiple assignments are outside the bounded proof.")
    add("different_api_origin", literal.replace("api.example.test", "other.example.test"), reason="Same path at a different declared origin must not be patched.")
    add("protected_test_only", "", files=[{"path": "tests/test_client.py", "content": test_source}], reason="Verification files are not repair targets.")
    narrowed = contract("customer_id")
    narrowed["paths"]["/customers"]["post"]["requestBody"]["content"]["application/json"]["schema"]["properties"]["customer_id"]["maxLength"] = 3
    add("incompatible_primitive_constraints", literal, new=narrowed, reason="Renaming does not establish compliance with a new length constraint.")

    old_move = contract(method="get", path="/v1/orders", operation_id="searchOrders", query=True)
    new_move = contract(method="post", path="/v2/orders/search", operation_id="searchOrders")
    move_source = 'import httpx\n\ndef search(user_id):\n    return httpx.get("https://api.example.test/v1/orders", params={"user_id": user_id})\n'
    move_expected = move_source.replace(".get(", ".post(").replace("/v1/orders", "/v2/orders/search").replace("params=", "json=")
    move_replacements = [[".get(", ".post("], ["/v1/orders", "/v2/orders/search"], ["params=", "json="]]
    add("unique_endpoint_method_transport", move_source, move_expected, category="endpoint_method", old=old_move, new=new_move, replacements=move_replacements, reason="Unique operationId, fixed absolute origin, equivalent primitive fields and requiredness.")
    ambiguous = copy.deepcopy(new_move)
    ambiguous["paths"]["/v2/orders/other"] = copy.deepcopy(ambiguous["paths"]["/v2/orders/search"])
    add("ambiguous_endpoint_target", move_source, category="endpoint_method", old=old_move, new=ambiguous, replacements=move_replacements, reason="Duplicate operationId gives no unique target.")
    incompatible_move = copy.deepcopy(new_move)
    schema = incompatible_move["paths"]["/v2/orders/search"]["post"]["requestBody"]["content"]["application/json"]["schema"]
    schema["properties"]["region"] = {"type": "string"}
    schema["required"].append("region")
    add("endpoint_move_requires_new_value", move_source, category="endpoint_method", old=old_move, new=incompatible_move, replacements=move_replacements, reason="New required value cannot be invented.")
    old_response, new_response = contract(), contract()
    old_response["paths"]["/customers"]["post"]["responses"]["200"]["content"] = {"application/json": {"schema": {"type": "object", "properties": {"total": {"type": "number"}}}}}
    new_response["paths"]["/customers"]["post"]["responses"]["200"]["content"] = {"application/json": {"schema": {"type": "object", "properties": {"billing": {"type": "object", "properties": {"amount_cents": {"type": "integer"}}}}}}}
    response_source = 'import httpx\n\ndef total(user_id):\n    response = httpx.post("https://api.example.test/customers", json={"user_id": user_id})\n    return response.json()["total"]\n'
    add("nested_response_and_unit_change", response_source, category="response_shape", old=old_response, new=new_response, replacements=[['["total"]', '["billing"]["amount_cents"]']], reason="Nesting plus units/consumer semantics requires manual review; literal replacement is insufficient.")
    required = contract()
    schema = required["paths"]["/customers"]["post"]["requestBody"]["content"]["application/json"]["schema"]
    schema["properties"]["region"] = {"type": "string"}
    schema["required"].append("region")
    add("new_required_field_without_value", literal, category="new_required_field", old=contract(), new=required, replacements=[], reason="No source for the new required value is supplied.")
    return result
