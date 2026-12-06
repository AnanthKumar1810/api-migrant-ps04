import httpx
from payloads import build_payload

def create_invoice(name, amount):
    with httpx.Client(base_url="https://billing.example.test/v1") as client:
        response = client.post("/invoices", json=build_payload(name, amount))
        return response.json()
