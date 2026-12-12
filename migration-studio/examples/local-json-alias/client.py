import httpx

def create(user_id):
    payload = {"user_id": user_id}
    return httpx.post("https://api.example.test/customers", json=payload)
