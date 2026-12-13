"""Locked behavior checks, not editable by a proposed migration."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[2]).resolve()))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import httpx
import client

client.API_BASE_URL = sys.argv[1]
cases = []
for value in json.loads(sys.argv[3]):
    try:
        response = client.create_customer(value)
        assert response == {"customer_id": value, "status": "active"}, "Response did not preserve customer identity and status"
        cases.append({"name": "create_customer:" + value, "status": "passed"})
    except httpx.HTTPStatusError as error:
        # Only this exact old request rejected by the new API is a positive control.
        mismatch = (error.response.status_code == 422
                    and error.response.json() == {"error": "Expected exactly customer_id"}
                    and json.loads(error.request.content) == {"user_id": value})
        cases.append({"name": "create_customer:" + value, "status": "failed",
                      "failure_kind": "old_request_key" if mismatch else "http_error",
                      "error": str(error)[:300]})
    except Exception as error:
        cases.append({"name": "create_customer:" + value, "status": "failed",
                      "failure_kind": "unexpected_error", "error": str(error)[:300]})
passed = sum(c["status"] == "passed" for c in cases)
print(json.dumps({"passed": passed, "failed": len(cases) - passed, "total": len(cases), "cases": cases,
                  "httpx_version": httpx.__version__}, ensure_ascii=False))
sys.exit(0 if passed == len(cases) else 1)

