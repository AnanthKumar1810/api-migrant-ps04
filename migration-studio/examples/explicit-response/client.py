"""Registered first-party invoice client; sample-only execution profile."""
import httpx

API_BASE_URL = "https://invoice.example.test"


def get_total(customer_id):
    response = httpx.get(f"{API_BASE_URL}/invoice", params={"customer_id": customer_id})
    response.raise_for_status()
    data = response.json()
    return data["total"]
