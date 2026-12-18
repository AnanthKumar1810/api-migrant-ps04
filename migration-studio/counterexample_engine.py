"""Bounded payload probes. No imports, eval, or execution of workspace code."""
import ast

from strategy_generator import function, literal_keys, literal_return, source


def helper_payload(files, provenance, args):
    fn = function(files, provenance["helper_path"], provenance["helper_name"])
    names = [a.arg for a in fn.args.posonlyargs + fn.args.args]
    return _dictionary(literal_return(fn), dict(zip(names, args, strict=True)))


def _dictionary(node, env):
    if not isinstance(node, ast.Dict):
        raise ValueError("Expected a literal payload")

    literal_keys(node)

    def read(expr):
        if isinstance(expr, ast.Name):
            if expr.id not in env:
                raise ValueError("Unknown payload variable")
            return env[expr.id]
        if isinstance(expr, ast.Constant):
            return expr.value
        if (isinstance(expr, ast.Subscript) and isinstance(expr.value, ast.Name)
                and isinstance(expr.slice, ast.Constant)):
            data = env.get(expr.value.id)
            if not isinstance(data, dict) or expr.slice.value not in data:
                raise ValueError("Unknown payload key")
            return data[expr.slice.value]
        raise ValueError("Unsupported value expression")

    return {key.value: read(expr) for key, expr in zip(node.keys, node.values, strict=True)}


def _wire(tree, usage):
    matches = [k.value for n in ast.walk(tree) if isinstance(n, ast.Call)
               and n.lineno == usage["call_line"] for k in n.keywords if k.arg == "json"
               and k.value.col_offset + 1 == usage["column"]]
    if len(matches) != 1:
        raise ValueError("Cannot identify the payload after editing")
    return matches[0]


def _request(files, usage, env, helper_name):
    path = usage["path"]
    expr = _wire(ast.parse(source(files, path)), usage)
    if isinstance(expr, ast.Dict):
        return _dictionary(expr, env)
    if not isinstance(expr, ast.Call) or not isinstance(expr.func, ast.Name) or expr.keywords:
        raise ValueError("Expected a direct positional payload call")
    adapter = expr.func.id == "_migrant_wire_payload"
    if adapter and len(expr.args) != 1:
        raise ValueError("Expected one adapter argument")
    call = expr.args[0] if adapter else expr
    if (not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name)
            or call.func.id != helper_name or call.keywords
            or not all(isinstance(a, ast.Name) and a.id in env for a in call.args)):
        raise ValueError("Unexpected helper")
    data = helper_payload(files, usage["provenance"], [env[a.id] for a in call.args])
    if adapter:
        fn = function(files, path, expr.func.id)
        data = _dictionary(literal_return(fn), {"payload": data})
    return data


def _sibling(files, usage, name, helper_name, args):
    # One explicit, existing direct sibling. Do not infer runtime coverage from imports.
    fn = function(files, usage["path"], name)
    params = [a.arg for a in fn.args.args]
    call = fn.body[0].value if isinstance(fn.body[0], ast.Return) else None
    if (len(fn.body) != 1 or fn.decorator_list or not isinstance(call, ast.Call)
            or not isinstance(call.func, ast.Name) or call.func.id != helper_name
            or call.keywords or not all(isinstance(a, ast.Name) for a in call.args)
            or [a.id for a in call.args] != params or len(params) != len(args)
            or helper_name in params):
        raise ValueError("Sibling must directly return the same helper with forwarded parameters")
    return helper_payload(files, usage["provenance"], args)


def probe(files, finding, candidates, sibling, inputs):
    """Use the confirmed key mapping as the oracle, independently of candidate edits."""
    usage = finding["usages"][0]
    original = _wire(ast.parse(source(files, usage["path"])), usage)
    if (not isinstance(original, ast.Call) or not isinstance(original.func, ast.Name)
            or original.keywords or not all(isinstance(a, ast.Name) for a in original.args)):
        raise ValueError("Expected a direct helper with positional variables")
    helper = original.func.id
    names = [a.id for a in original.args]
    if not isinstance(inputs, list) or not 1 <= len(inputs) <= 32:
        raise ValueError("Supply 1–32 argument vectors")
    rows = []
    for args in inputs:
        if (not isinstance(args, list) or len(args) != len(names)
                or any(type(v) not in (str, bool, int) for v in args)):
            raise ValueError("Expected one string, boolean or integer per argument")
        env = dict(zip(names, args, strict=True))
        old = _request(files, usage, env, helper)
        expected = dict(old)
        expected[finding["new_field"]] = expected.pop(finding["old_field"])
        legacy = _sibling(files, usage, sibling, helper, args)
        rows.append((args, env, expected, legacy))

    results = []
    for item in candidates:
        failures = []
        for args, env, expected, legacy in rows:
            changed = item["files"]
            checks = [(finding["operation"], expected, _request(changed, usage, env, helper)),
                      (sibling, legacy, _sibling(changed, usage, sibling, helper, args))]
            for check, wanted, observed in checks:
                if wanted != observed:
                    failures.append(dict(check=check, arguments=args, expected=wanted, observed=observed))
        result = {k: v for k, v in item.items() if k != "files"}
        result.update(probes=2 * len(rows), failed=len(failures),
                      behavior="failed" if failures else "passed",
                      counterexample=failures[0] if failures else None)
        results.append(result)
    return results
