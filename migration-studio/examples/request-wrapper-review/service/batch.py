"""Synthetic wrapper with payload mutation outside the repair profile."""
import httpx


def create_batch_customer(user_id):
    payload = {"user_id": user_id}
    payload.update({"extra": True})
    return httpx.post("https://service.example.test/customers", json=payload)
