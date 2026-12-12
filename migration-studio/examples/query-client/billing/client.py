"""Synthetic integration example. This is not a third-party validated client."""
import requests as transport


def lookup_customer(customer_id):
    response = transport.get(
        "https://billing.example.test/customers",
        params={"user_id": customer_id, "include": "balance"},
        timeout=10,
    )
    response.raise_for_status()
    return response.json()
