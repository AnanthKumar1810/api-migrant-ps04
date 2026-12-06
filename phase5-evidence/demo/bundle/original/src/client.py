import httpx
from payloads import build_payload

def create_invoice(name, amount):
    with httpx.Client(base_url="http://127.0.0.1:8765", trust_env=False, timeout=2.0) as client:
        response = client.post("/invoices", json=build_payload(name, amount))
        return response.json()
