"""Regenerate both Studio entry points with identical, traceable demo data."""
import base64
import hashlib
import json
from pathlib import Path
import re

import semantic_drift as payments
import tournament

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT.parent / "docs/index.html"
LOCAL = ROOT / "static/app.js"
MARK = "// BEGIN MIGRATION REPLAY"
END = "// END MIGRATION REPLAY"


def digest(script):
    return "sha256-" + base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()


def bundle():
    old = payments.payment_contract("Indian rupees")
    new = payments.payment_contract("paise")
    shipping = json.loads((ROOT / "fixtures/tournament-shipping.json").read_text(encoding="utf-8"))
    data = {"invoice": tournament.compare(**tournament.example()),
            "shipping": tournament.compare(**shipping),
            "proposal": payments.detect(old, new), "limit": payments.MAX_RUPEES}
    encoded = json.dumps(data, sort_keys=True).replace("<", r"\u003c")
    code = (ROOT / "winter.js").read_text(encoding="utf-8")
    return MARK + "\n" + code.replace("__WINTER_DATA__", encoded).rstrip() + "\n" + END


def build():
    script = bundle()
    public = PUBLIC.read_text(encoding="utf-8")
    local = LOCAL.read_text(encoding="utf-8").split(MARK)[0].rstrip()
    original = re.search(r'<script>(.*?)</script>', public, re.S).group(1)
    allowed = digest(original)
    if "'"+allowed+"'" not in public:
        raise ValueError("Original Studio script has an unexpected CSP hash")
    if MARK in public:
        former = public.split("<script>"+MARK)[1].split("</script>")[0]
        public = public.replace("<script>"+MARK+former+"</script>", "")
        public = public.replace(" '"+digest(MARK+former)+"'", "")
    public = public.replace("script-src '"+allowed+"'", "script-src '"+allowed+"' '"+digest(script)+"'")
    public = public.replace("</body></html>", "<script>"+script+"</script></body></html>")
    if public.count(MARK) != 1 or digest(script) not in public:
        raise ValueError("Unexpected Studio template")
    PUBLIC.write_text(public, encoding="utf-8", newline="\n")
    LOCAL.write_text(local+"\n\n"+script+"\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    build()
