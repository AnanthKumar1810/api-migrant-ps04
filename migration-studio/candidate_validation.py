"""Independent pre-review validation. Compilation never executes source."""
import ast
from pathlib import PurePosixPath


class ValidationError(ValueError):
    pass


def protected_path(path):
    parts = PurePosixPath(path).parts
    name = parts[-1].lower() if parts else ""
    return any(part.lower() in {"test", "tests", "tests_py", "testing"} for part in parts[:-1]) or name in {"conftest.py", "test.py", "tests.py"} or name.startswith(("test_", "tests_")) or name.endswith("_test.py")


def symbol_inventory(tree):
    found = []
    def visit(node, scope=()):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            scope = scope + ((type(node).__name__, node.name),)
            signature = ast.dump(node.args, include_attributes=False) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) else None
            found.append((scope, signature))
        for child in ast.iter_child_nodes(node):
            visit(child, scope)
    visit(tree)
    return found


def validate_candidate(original_files, candidate_files, edits):
    original = {f["path"]: f["content"] for f in original_files}
    candidate = {f["path"]: f["content"] for f in candidate_files}
    if set(original) != set(candidate) or len(original) != len(original_files) or len(candidate) != len(candidate_files):
        raise ValidationError("Candidate cannot add, remove or duplicate files.")
    changed = [path for path in original if original[path] != candidate[path]]
    if not changed:
        raise ValidationError("Candidate is empty: no source changed.")
    if any(protected_path(path) for path in changed):
        raise ValidationError("Verification and test source files are protected from automatic edits.")
    meaningful = False
    for path in changed:
        try:
            before = ast.parse(original[path], filename=path)
            after = ast.parse(candidate[path], filename=path)
        except SyntaxError as error:
            raise ValidationError(f"{path}:{error.lineno}: candidate syntax error: {error.msg}") from error
        meaningful |= ast.dump(before, include_attributes=False) != ast.dump(after, include_attributes=False)
        if symbol_inventory(before) != symbol_inventory(after):
            raise ValidationError(f"{path}: candidate removed, renamed, added or changed a function/class signature.")
        try:
            compile(candidate[path], path, "exec", dont_inherit=True)
        except (SyntaxError, ValueError, TypeError) as error:
            raise ValidationError(f"{path}: compile-only validation failed: {error}") from error
    if not meaningful:
        raise ValidationError("Candidate contains only cosmetic or AST-equivalent changes.")
    if not edits or any(not e.get("finding_id") or not e.get("spec_sources", {}).get("old") or not e.get("spec_sources", {}).get("new") for e in edits):
        raise ValidationError("Every edit requires a finding and old/new contract source pointers.")
    for path, source in original.items():
        lines = source.splitlines(keepends=True)
        spans = sorted((e for e in edits if e.get("path") == path), key=lambda e: (e["line"], e["column"]), reverse=True)
        next_span = None
        for edit in spans:
            line, start, end = edit["line"], edit["column"] - 1, edit["end_column"]
            if line != edit["end_line"] or not 1 <= line <= len(lines) or not 0 <= start < end:
                raise ValidationError("Candidate edit has an invalid or unsupported source span.")
            if next_span and line == next_span[0] and end > next_span[1]:
                raise ValidationError("Candidate edit spans overlap.")
            raw = lines[line - 1].encode("utf-8")
            if raw[start:end].decode("utf-8") != edit["before"]:
                raise ValidationError("Candidate edit does not match original source evidence.")
            lines[line - 1] = (raw[:start] + edit["after"].encode("utf-8") + raw[end:]).decode("utf-8")
            next_span = (line, start)
        if "".join(lines) != candidate[path]:
            raise ValidationError("Candidate contains changes outside the declared contract-linked edits.")
    if any(e.get("path") not in original for e in edits):
        raise ValidationError("Candidate edit points outside the source inventory.")
    return [{"name": name, "status": "passed"} for name in [
        "Non-empty candidate", "Meaningful AST change", "Python AST parsing", "Function/class and signature preservation",
        "Compile without execution", "Protected test files unchanged", "Every edit linked to contract evidence"]]
