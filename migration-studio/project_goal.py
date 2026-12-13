"""Bind a typed goal to actual findings. No inferred values, approvals or execution."""
import re


def choose(text, findings):
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 350:
        raise ValueError("Describe one migration in 1–350 characters.")
    text = text.casefold()
    if re.search(r"\b(publish|send|push|deploy|pay|book|delete|remove|undo|reverse|rollback|never|not|cancel)\b", text):
        return None, "Only inspection and patch review are supported here."
    review = bool(re.search(r"\b(show|review|inspect|explain|analy[sz]e|compare|where|impact|check)\b", text))
    terms = re.findall(r"[\w.-]+|/[^\s,;]+", text)
    identifiers = {t for t in terms if "_" in t or t.startswith("/")}
    def matches(f):
        op = f["operation"].casefold()
        old, new = (str(f.get(k) or "").casefold() for k in ("old_field","new_field"))
        paths = {op.split(" ",1)[-1],str(f.get("target_operation","")).casefold().split(" ",1)[-1]}
        if identifiers - ({old,new}|paths):
            return False
        if f["kind"] == "operation_transport_mapping":
            return bool(paths & set(terms)) and not re.search(r"post\s*(?:to|->|→)\s*get", text)
        if not old or not new or old==new:
            return False
        if old in terms and new in terms:
            return terms.index(old)<terms.index(new)
        return review and (old in terms or new in terms or bool(paths & set(terms)))
    options = [f for f in findings if f.get("repair_supported") and matches(f)]
    if len(options)!=1:
        return None, "No unique supported mapping. Include the exact old and new field names in order and the endpoint. Review the findings below."
    f = options[0]
    return f["id"], ("Inspect" if review else "Review proposed mapping for")+" "+f["operation"]+". Check the highlighted calls before approving."
