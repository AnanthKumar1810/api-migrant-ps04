from client import create_invoice

def run():
    invoice = create_invoice("Ananth", 100)
    return invoice["id"]

def unrelated():
    return {"customer_name": "local display label"}
