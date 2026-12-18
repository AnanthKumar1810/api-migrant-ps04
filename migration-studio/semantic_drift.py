"""Narrow, consent-bound request replay. No provider calls or response conversions."""
import copy
from decimal import Decimal

import engine

MAX_RUPEES = 10**10


def payment_contract(unit):
    schema = {"type": "object", "required": ["amount"], "properties": {
        "amount": {"type": "integer", "description": f"Amount in {unit}"}}}
    return {"openapi": "3.0.3", "info": {"title": "Synthetic payments", "version": "1"},
            "paths": {"/payments": {"post": {
                "requestBody": {"required": True, "content": {"application/json": {"schema": schema}}},
                "responses": {"200": {"description": "Accepted"}}}}}}


def detect(old_spec, new_spec, path="/payments", field="amount"):
    """Return a proposal only for an otherwise identical, direct integer request."""
    def amount(spec):
        if not spec["openapi"].startswith("3.0."):
            raise ValueError("OpenAPI 3.0 required")
        op = spec["paths"][path]["post"]
        body = op["requestBody"]["content"]["application/json"]["schema"]
        if (body.get("type") != "object" or field not in body.get("required", [])
                or any(k in body for k in ("oneOf", "anyOf", "allOf", "$ref"))):
            raise ValueError("Expected a required direct field")
        prop = body["properties"][field]
        if prop.get("type") != "integer" or set(prop) != {"description", "type"}:
            raise ValueError("Only unconstrained integer amounts are supported")
        return prop

    before, after = copy.deepcopy(old_spec), copy.deepcopy(new_spec)
    try:
        first, last = amount(before), amount(after)
        for spec in (before, after):
            spec.get("info", {}).pop("version", None)
        units = (first.pop("description"), last.pop("description"))
    except (KeyError, AttributeError, TypeError) as exc:
        raise ValueError("Missing request evidence") from exc
    if before != after or units != ("Amount in Indian rupees", "Amount in paise"):
        raise ValueError("Ambiguous unit change or additional drift. Review manually.")
    return {"operation": "POST " + path, "field": field, "old": units[0], "new": units[1],
            "binding": engine.digest([old_spec, new_spec, path, field])}


def replay(old_spec, new_spec, rupees, *, confirmation=None, path="/payments", field="amount"):
    proposal = detect(old_spec, new_spec, path, field)
    if type(rupees) is not int or not 1 <= rupees <= MAX_RUPEES:
        raise ValueError("Enter a positive whole rupee amount within the demo limit")
    expected = Decimal(rupees)

    def provider(wire, scale):
        # Synthetic provider accepts both integers. Its ledger defines the business outcome.
        booked = Decimal(wire).scaleb(scale)
        return {"http": 200, "wire": wire, "booked": format(booked, ".2f"),
                "matches": booked == expected}

    result = {"proposal": proposal, "original": provider(rupees, 0),
              "broken": provider(rupees, -2), "patched": None}
    if confirmation is not None:
        if confirmation != proposal["binding"]:
            raise ValueError("Confirmation does not match this contract pair")
        result["patched"] = provider(rupees * 100, -2)
    return result
