"""Registered first-party consumer; its public result shape must stay stable."""
from client import get_total


def invoice_summary(customer_id):
    amount = get_total(customer_id)
    return {"amount": amount, "display": f"USD {amount:.2f}"}
