"""Conservative, straight-line local dictionary provenance (no source execution)."""
import ast


def resolve_payload(tree, call, value, max_hops=2):
    if isinstance(value, ast.Dict):
        return value, {"kind": "direct_literal", "chain": []}, None
    if not isinstance(value, ast.Name):
        return None, None, "Payload is neither a literal dictionary nor a supported local alias."
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    current = call
    while current in parents and not isinstance(parents[current], (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.Module)):
        current = parents[current]
    function = parents.get(current)
    if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)) or current not in function.body:
        return None, None, "Payload aliases require a straight-line local function body."
    call_statement = current
    if not isinstance(call_statement, (ast.Expr, ast.Return, ast.Assign, ast.AnnAssign)):
        return None, None, "Payload aliases inside control flow require manual review."
    arguments = function.args.posonlyargs + function.args.args + function.args.kwonlyargs
    argument_names = {a.arg for a in arguments}
    if function.args.vararg:
        argument_names.add(function.args.vararg.arg)
    if function.args.kwarg:
        argument_names.add(function.args.kwarg.arg)
    for node in ast.walk(function):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"locals", "globals", "vars", "eval", "exec"}:
            return None, None, "Dynamic namespace access makes alias provenance uncertain."
    chain, allowed_loads = [], {}
    name, load, upper = value.id, value, function.body.index(call_statement)
    for _ in range(max_hops):
        if any(isinstance(n, (ast.Global, ast.Nonlocal)) and name in n.names for n in ast.walk(function)):
            return None, None, "Global/nonlocal payload aliases are outside the local provenance proof."
        if name in argument_names or name in allowed_loads:
            return None, None, "Payload alias is a parameter or cyclic reference."
        stores = [n for n in ast.walk(function) if isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, (ast.Store, ast.Del))]
        if len(stores) != 1:
            return None, None, "Payload alias must have exactly one assignment and no reassignment or deletion."
        store = stores[0]
        assignment = parents.get(store)
        simple = (isinstance(assignment, ast.Assign) and len(assignment.targets) == 1 and assignment.targets[0] is store)
        simple |= isinstance(assignment, ast.AnnAssign) and assignment.target is store and assignment.value is not None
        if not simple or assignment not in function.body or function.body.index(assignment) >= upper:
            return None, None, "Payload assignment must dominate the HTTP call in the same straight-line body."
        index = function.body.index(assignment)
        if any(not isinstance(stmt, (ast.Assign, ast.AnnAssign, ast.Expr)) or isinstance(stmt, ast.Expr) for stmt in function.body[index + 1:upper]):
            return None, None, "Intervening control flow or expression statements make alias provenance uncertain."
        allowed_loads[name] = load
        # The name is allowed only at the next alias or this HTTP payload.
        # Extra reads include updates, item writes, returns, closures and escapes.
        loads = [n for n in ast.walk(function) if isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Load)]
        if loads != [load]:
            return None, None, "Payload alias is mutated, captured, reused or escapes its sole HTTP use."
        chain.append({"name": name, "line": assignment.lineno, "use_line": load.lineno})
        assigned_value = assignment.value
        if isinstance(assigned_value, ast.Dict):
            return assigned_value, {"kind": "local_alias", "hops": len(chain), "chain": list(reversed(chain))}, None
        if not isinstance(assigned_value, ast.Name):
            return None, None, "Payload alias does not originate in a literal dictionary."
        name, load, upper = assigned_value.id, assigned_value, index
    return None, None, f"Payload alias exceeds the {max_hops}-assignment bound."
