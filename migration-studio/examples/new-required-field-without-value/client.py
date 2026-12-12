import httpx

def create(user_id):
    return httpx.post("https://api.example.test/customers", json={"user_id": user_id})
