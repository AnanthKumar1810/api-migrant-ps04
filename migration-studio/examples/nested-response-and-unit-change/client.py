import httpx

def total(user_id):
    response = httpx.post("https://api.example.test/customers", json={"user_id": user_id})
    return response.json()["total"]
