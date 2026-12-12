import httpx

def search(user_id):
    return httpx.get("https://api.example.test/v1/orders", params={"user_id": user_id})
