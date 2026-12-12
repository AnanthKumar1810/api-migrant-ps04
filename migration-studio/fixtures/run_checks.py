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
for value in ["customer-001", "customer-002", "unicode-\u03bb", "space value"]:
    try:
        response = client.create_customer(value)
        assert response == {"customer_id": value, "status": "active"}, "Response did not preserve customer identity and status"
        cases.append({"name": "create_customer:" + value, "status": "passed"})
    except Exception as error:
        cases.append({"name": "create_customer:" + value, "status": "failed", "error": str(error)[:300]})
passed = sum(c["status"] == "passed" for c in cases)
print(json.dumps({"passed": passed, "failed": len(cases) - passed, "total": len(cases), "cases": cases,
                  "httpx_version": httpx.__version__}, ensure_ascii=False))
sys.exit(0 if passed == len(cases) else 1)

