"""Synthetic customer service integration for static review only."""
import httpx


def create_customer(user_id):
    return httpx.post("https://service.example.test/customers", json={"user_id": user_id})
