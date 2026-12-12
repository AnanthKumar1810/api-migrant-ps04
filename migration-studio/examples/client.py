"""Registered synthetic customer API client used for the controlled demo."""
import httpx

API_BASE_URL = "https://api.example.test"


def create_customer(user_id):
    response = httpx.post(
        f"{API_BASE_URL}/customers",
        json={"user_id": user_id},
    )
    response.raise_for_status()
    return response.json()
