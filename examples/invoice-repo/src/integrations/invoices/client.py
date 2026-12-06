"""Original integration. Phase 2 intentionally leaves it incompatible with v2."""
import json
import os
import sys
import urllib.error
import urllib.request
from invoice_codec import payload


def create_invoice(customer, amount):
    request = urllib.request.Request(os.environ["API_BASE_URL"] + "/invoices",
                                     data=json.dumps(payload(customer, amount)).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=2) as response:
            value = json.load(response)
        return {"invoice_id": value["id"], "status": value["status"]}
    except urllib.error.HTTPError as error:
        return {"error": json.load(error)["error"]}


if __name__ == "__main__":
    value = json.load(sys.stdin)
    print(json.dumps(create_invoice(value["customer"], value["amount"])))
