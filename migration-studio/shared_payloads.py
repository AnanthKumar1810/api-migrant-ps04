"""Bounded pure helper expansion AT THE CALL SITE, never shared-definition edits.

No imports or execution of source. A supported helper returns one literal dict
of primitive constants/parameters. Arguments are simple names/constants, used
at most once. Rebinding, dynamic namespaces, decorators and wrappers fail closed.
"""
import ast
import copy
from urllib.parse import urlsplit
from candidate_validation import protected_path

METHODS = {'get', 'post', 'put', 'patch', 'delete', 'head', 'options'}
DYNAMIC = {'eval', 'exec', 'globals', 'locals', 'vars', 'setattr', 'delattr', 'getattr', '__import__'}


def parents(tree):
    return {c: p for p in ast.walk(tree) for c in ast.iter_child_nodes(p)}


def extra_binding(node, name):
    if isinstance(node, (ast.MatchAs, ast.MatchStar, ast.ExceptHandler)):
        return node.name == name
    return isinstance(node, ast.MatchMapping) and node.rest == name


def client_url(tree, bindings, call, method):
    """Recognize only a nonescaping with httpx.Client(base_url=literal) binding."""
    if not isinstance(call.func, ast.Attribute) or call.func.attr != method or not isinstance(call.func.value, ast.Name):
        return None
    name = call.func.value.id
    links = parents(tree)
    current = call
    while current in links and not isinstance(links[current], (ast.With, ast.FunctionDef, ast.Module)):
        current = links[current]
    context = links.get(current)
    if not isinstance(context, ast.With) or current not in context.body or len(context.items) != 1:
        return None
    owner = links.get(context)
    if not isinstance(owner, ast.FunctionDef) or context not in owner.body:
        return None
    item = context.items[0]
    ctor = item.context_expr
    if not isinstance(item.optional_vars, ast.Name) or item.optional_vars.id != name or not isinstance(ctor, ast.Call):
        return None
    if not isinstance(ctor.func, ast.Attribute) or ctor.func.attr != 'Client' or not isinstance(ctor.func.value, ast.Name):
        return None
    binding = bindings.resolved(ctor, ctor.func.value.id)
    if not binding or binding[0] != 'module':
        return None
    imports = [n for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names if a.name == 'httpx' and (a.asname or a.name) == ctor.func.value.id]
    if len(imports) != 1 or ctor.args or any(k.arg not in {'base_url', 'trust_env', 'timeout'} for k in ctor.keywords):
        return None
    values = {k.arg: k.value for k in ctor.keywords}
    if len(values) != len(ctor.keywords) or any(not isinstance(v, ast.Constant) for v in values.values()):
        return None
    base = values.get('base_url')
    if not base or not isinstance(base.value, str):
        return None
    parsed = urlsplit(base.value)
    if parsed.scheme not in {'http', 'https'} or not parsed.netloc or parsed.path not in {'', '/'} or parsed.query or parsed.fragment or parsed.username or parsed.password:
        return None
    if any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in DYNAMIC for n in ast.walk(tree)):
        return None
    if sum(isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, (ast.Store, ast.Del)) for n in ast.walk(owner)) != 1:
        return None
    if any(isinstance(n, ast.arg) and n.arg == name or isinstance(n, (ast.Global, ast.Nonlocal)) and name in n.names for n in ast.walk(owner)):
        return None
    for node in ast.walk(owner):
        if extra_binding(node, name) or (isinstance(node, ast.alias) and (node.asname or node.name.split('.')[0]) in {name, '*'}) or (
                isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name):
            return None
        if isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, ast.Load):
            attribute = links.get(node)
            request = links.get(attribute)
            if not (isinstance(attribute, ast.Attribute) and isinstance(attribute.ctx, ast.Load)
                    and attribute.attr in METHODS and isinstance(request, ast.Call) and request.func is attribute
                    and request in set(ast.walk(context))):
                return None
    url = call.args[0] if call.args else next((k.value for k in call.keywords if k.arg == 'url'), None)
    if len(call.args) > 1 or not isinstance(url, ast.Constant) or not isinstance(url.value, str) or not url.value.startswith('/') or url.value.startswith('//'):
        return None
    target = urlsplit(url.value)
    if target.query or target.fragment:
        return None
    return ast.Constant(base.value.rstrip('/') + url.value)


def expand(files, caller, tree, call):
    """Return an instantiated AST dict, helper identity, or a review reason."""
    if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name):
        return None, None, 'Shared helpers require a direct named helper call in the HTTP payload.'
    name = call.func.id
    inventory = {f['path']: ast.parse(f['content']) for f in files}
    # Ignore disconnected, import-free modules with no references to this helper.
    imported = {a.name.split('.')[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    imported.update(n.module.split('.')[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module)

    def relevant(path, module):
        return path == caller or path.split("/")[0].removesuffix(".py") in imported or any(isinstance(n, (ast.Import, ast.ImportFrom))
            or isinstance(n, ast.FunctionDef) and n.name == name
            or isinstance(n, ast.Name) and n.id == name for n in ast.walk(module))

    if any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in DYNAMIC
           for path, t in inventory.items() if relevant(path, t) for n in ast.walk(t)):
        return None, None, 'Dynamic namespace access prevents shared helper expansion.'
    matches = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name]
    helper_tree, helper_path = tree, caller
    if not matches:
        imports = [(n, a) for n in tree.body if isinstance(n, ast.ImportFrom) for a in n.names if (a.asname or a.name) == name]
        if len(imports) != 1 or imports[0][0].level or not imports[0][0].module:
            return None, None, 'Helper must be a unique top-level function or absolute from-import in the supplied snapshot.'
        declaration, alias = imports[0]
        helper_path = declaration.module.replace('.', '/') + '.py'
        if helper_path not in inventory or protected_path(helper_path):
            return None, None, 'Helper module is missing or protected.'
        helper_tree = inventory[helper_path]
        matches = [n for n in helper_tree.body if isinstance(n, ast.FunctionDef) and n.name == alias.name]
    else:
        alias = None
    if len(matches) != 1:
        return None, None, 'Helper definition is missing or ambiguous.'
    helper = matches[0]
    if any(extra_binding(n, name) or extra_binding(n, helper.name)
           for t in (tree, helper_tree) for n in ast.walk(t)):
        return None, None, 'Helper binding is shadowed.'
    if any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in DYNAMIC
           for n in ast.walk(helper_tree)):
        return None, None, 'Dynamic namespace access in helper module.'
    for path, module in inventory.items():
        links = parents(module)
        for node in ast.walk(module):
            if isinstance(node, ast.Attribute) and node.attr == '__dict__':
                return None, None, 'Reflective dictionary access makes helper bindings uncertain.'
            if isinstance(node, ast.Name) and node.id in {name, helper.name} and isinstance(node.ctx, ast.Load):
                parent = links.get(node)
                if not isinstance(parent, ast.Call) or parent.func is not node:
                    return None, None, 'Helper function escapes direct invocation.'
            if isinstance(node, ast.Name) and node.id in {name, helper.name} and isinstance(node.ctx, (ast.Store, ast.Del)):
                return None, None, 'Helper binding is reassigned or deleted.'
            if isinstance(node, ast.arg) and node.arg in {name, helper.name}:
                return None, None, 'Helper binding is shadowed by a parameter.'
            if isinstance(node, ast.Attribute) and node.attr in {name, helper.name} and isinstance(node.ctx, (ast.Store, ast.Del)):
                return None, None, 'Helper attribute is mutated.'
            if isinstance(node, ast.ImportFrom) and any(a.name == '*' for a in node.names):
                return None, None, 'Wildcard imports make helper provenance uncertain.'
            if isinstance(node, (ast.Global, ast.Nonlocal)) and set(node.names) & {name, helper.name}:
                return None, None, 'Global/nonlocal helper rebinding is unsupported.'
    # No nested duplicate definitions/import collisions in the caller or helper.
    for module, identifier in ((tree, name), (helper_tree, helper.name)):
        definitions = sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name == identifier for n in ast.walk(module))
        imports = sum((a.asname or a.name.split('.')[0]) == identifier for n in ast.walk(module) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names)
        if definitions + imports != 1:
            return None, None, 'Helper lexical binding is ambiguous.'
    args = helper.args
    body = helper.body[1:] if helper.body and isinstance(helper.body[0], ast.Expr) and isinstance(helper.body[0].value, ast.Constant) and isinstance(helper.body[0].value.value, str) else helper.body
    if (helper.decorator_list or helper.returns or args.defaults or args.kw_defaults or args.vararg or args.kwarg or args.kwonlyargs
            or any(a.annotation for a in args.posonlyargs + args.args) or len(body) != 1
            or not isinstance(body[0], ast.Return) or not isinstance(body[0].value, ast.Dict)):
        return None, None, 'Helper must be undecorated and return one literal dictionary without defaults, annotations, branches or side effects.'
    params = [a.arg for a in args.posonlyargs + args.args]
    if call.keywords or len(call.args) != len(params) or call.lineno != call.end_lineno:
        return None, None, 'Helper invocation requires matching positional arguments on one line.'
    simple = lambda n: isinstance(n, ast.Name) or isinstance(n, ast.Constant) and type(n.value) in {str, int, float, bool, type(None)}
    if not all(simple(n) for n in call.args):
        return None, None, 'Helper arguments must be names or primitive literals; evaluated expressions require manual review.'
    payload = body[0].value
    keys = [k.value if isinstance(k, ast.Constant) and isinstance(k.value, str) else None for k in payload.keys]
    if None in keys or len(keys) != len(set(keys)):
        return None, None, 'Helper dictionary keys must be unique literal strings.'
    reads = [n.id for n in payload.values if isinstance(n, ast.Name)]
    if len(reads) != len(set(reads)) or any(n not in params for n in reads) or not all(simple(n) for n in payload.values):
        return None, None, 'Helper values must be primitive constants or unrepeated parameters.'
    if reads != params:
        return None, None, 'Helper parameter reads must preserve argument order.'
    values = dict(zip(params, call.args))
    instantiated = copy.deepcopy(payload)
    instantiated.values = [copy.deepcopy(values[n.id]) if isinstance(n, ast.Name) else copy.deepcopy(n) for n in payload.values]
    return instantiated, {'kind': 'shared_helper_callsite', 'helper_path': helper_path, 'helper_name': helper.name,
                          'helper_line': helper.lineno, 'strategy': 'Expand only this HTTP payload; shared definition and other callers remain unchanged.'}, None


def renamed(expression, old, new):
    payload = ast.parse(expression, mode='eval').body
    for key in payload.keys:
        if key.value == old:
            key.value = new
    return ast.unparse(payload)
