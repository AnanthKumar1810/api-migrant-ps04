def build_payload(name, amount):
    return {"customer_display_name": name, "amount": amount}

def unrelated_metadata():
    return {"customer_name": "internal label"}
