"""Explicit response mappings. No expression evaluation or supplied-code execution."""
import ast
import copy
import difflib
import json
import math

from candidate_validation import protected_path, validate_candidate

TRANSFORMS = {'identity': 'Keep the selected JSON value unchanged',
              'divide_by_100': 'Divide integer minor units by 100; return a Python float'}


def _operation(value, finding, side):
    import engine as e
    for (method, path), (operation, item) in e._operations(value[side]).items():
        if finding['operation'] == method.upper() + ' ' + path:
            return method, path, operation, item
    raise e.EngineError('The response operation is missing from one contract.')


def fields(value, finding, side):
    import engine as e
    method, path, operation, _ = _operation(value, finding, side)
    pointer = '/paths/' + e._ptr(path) + '/' + method + '/responses/200'
    response, pointer = e._resolved_pointer(operation.get('responses', {}).get('200', {}), value[side], pointer)
    media = response.get('content', {}).get('application/json', {})
    if not isinstance(media, dict) or 'schema' not in media:
        raise e.EngineError('Explicit response mapping supports a declared 200 application/json schema.')
    result, budget = [], [1000]
    def visit(schema, keys, declaration, required, refs=()):
        budget[0] -= 1
        if budget[0] < 0 or len(keys) > 8:
            raise e.EngineError('Response mapping exceeds the eight-level / 1000-node field bound.')
        if '$ref' in schema:
            if schema['$ref'] in refs:
                raise e.EngineError('Recursive response mappings require manual review.')
            refs += (schema['$ref'],)
        schema, declaration = e._resolved_pointer(schema, value[side], declaration)
        if any(k in schema for k in ('allOf', 'oneOf', 'anyOf')) or schema.get('nullable'):
            return
        if schema.get('type') == 'object' or 'properties' in schema:
            for key, child in schema.get('properties', {}).items():
                visit(child, keys + [key], declaration + '/properties/' + e._ptr(key),
                      required and key in schema.get('required', []), refs)
        elif keys and schema.get('type') in ('string', 'integer', 'number', 'boolean'):
            result.append({'path': '/' + '/'.join(e._ptr(k) for k in keys), 'keys': keys,
                           'type': schema['type'], 'required': required, 'schema': schema,
                           'spec_pointer': declaration, 'description': schema.get('description', '')})
    visit(media['schema'], [], pointer + '/content/application~1json/schema', True)
    return result


def options(value, finding):
    import engine as e
    try:
        return {'old': fields(value, finding, 'old_spec'), 'new': fields(value, finding, 'new_spec'),
                'transforms': TRANSFORMS, 'status_code': '200', 'media_type': 'application/json'}
    except (e.EngineError, TypeError, KeyError, AttributeError) as error:
        return {'old': [], 'new': [], 'transforms': TRANSFORMS, 'unavailable_reason': str(error)[:400]}


def _definition(tree, function, name, before):
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    stores = [n for n in ast.walk(function) if isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, (ast.Store, ast.Del))]
    if len(stores) != 1 or any(isinstance(n, (ast.Global, ast.Nonlocal)) and name in n.names for n in ast.walk(function)):
        return None
    assignment = parents[stores[0]]
    if not ((isinstance(assignment, ast.Assign) and len(assignment.targets) == 1 and assignment.targets[0] is stores[0]) or
            (isinstance(assignment, ast.AnnAssign) and assignment.target is stores[0])):
        return None
    if assignment not in function.body or function.body.index(assignment) >= function.body.index(before):
        return None
    return assignment


def _chain(node):
    keys = []
    while isinstance(node, ast.Subscript):
        if not isinstance(node.slice, ast.Constant) or not isinstance(node.slice.value, str):
            return None, None
        keys.insert(0, node.slice.value)
        node = node.value
    return node, keys


def _origin(tree, expression, method, path, policy):
    """Bind a response read to one direct HTTP call in a straight-line function."""
    import engine as e
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    statement = expression
    while statement in parents and not isinstance(parents[statement], (ast.FunctionDef, ast.AsyncFunctionDef, ast.Module, ast.Lambda)):
        statement = parents[statement]
    function = parents.get(statement)
    if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)) or statement not in function.body:
        return None, 'Response reads inside control flow or outside a local function require manual review.'
    if not isinstance(statement, (ast.Assign, ast.AnnAssign, ast.Return, ast.Expr)):
        return None, 'Response reads inside control flow require manual review.'
    root, _ = _chain(expression)
    data_name = root.id if isinstance(root, ast.Name) else None
    before = statement
    if data_name:
        assignment = _definition(tree, function, data_name, before)
        if not assignment:
            return None, None
        root, before = assignment.value, assignment
    if not (isinstance(root, ast.Call) and isinstance(root.func, ast.Attribute) and root.func.attr == 'json'
            and not root.args and not root.keywords and isinstance(root.func.value, ast.Name)):
        return None, None
    response_name = root.func.value.id
    response_assignment = _definition(tree, function, response_name, before)
    if not response_assignment:
        return None, 'Response object is reassigned, nonlocal or not dominated by a direct HTTP call.'
    call = response_assignment.value
    if not isinstance(call, ast.Call):
        return None, None
    bindings = e._Bindings(tree)
    name = call.func.value.id if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name) else call.func.id if isinstance(call.func, ast.Name) else None
    binding = bindings.resolved(call, name) if name else None
    direct = binding and ((isinstance(call.func, ast.Attribute) and call.func.attr == method and binding[0] == 'module') or
                          (isinstance(call.func, ast.Name) and binding[:2] == ('function', method)))
    if not direct:
        return None, None
    url = call.args[0] if call.args else next((k.value for k in call.keywords if k.arg == 'url'), None)
    if e._literal_url(url) != path:
        return None, None
    if not policy['declared']:
        return None, 'Response mapping requires an explicit absolute API server origin.'
    error = e._origin_check(url, tree, policy)
    if error:
        return None, error
    # Control flow can invalidate the connection even if the lexical names match.
    start, stop = function.body.index(response_assignment), function.body.index(statement)
    if any(isinstance(s, (ast.If, ast.For, ast.While, ast.Try, ast.With, ast.Match, ast.AsyncFor, ast.AsyncWith)) for s in function.body[start:stop]):
        return None, 'Control flow between HTTP response and field access needs manual review.'
    for variable in filter(None, (data_name, response_name)):
        for read in (n for n in ast.walk(function) if isinstance(n, ast.Name) and n.id == variable and isinstance(n.ctx, ast.Load)):
            parent = parents.get(read)
            if variable == response_name:
                if not (isinstance(parent, ast.Attribute) and parent.attr in ('json', 'raise_for_status')
                        and isinstance(parents.get(parent), ast.Call)):
                    return None, 'Response object escapes or has an unsupported consumer.'
            elif not (isinstance(parent, ast.Subscript) and parent.value is read):
                return None, 'Parsed response escapes, is mutated or has a dynamic consumer.'
            else:
                scope = read
                while scope in parents and parents[scope] is not function:
                    scope = parents[scope]
                    if isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
                        return None, 'Parsed response is captured by a nested scope.'
                outer = parent
                while isinstance(parents.get(outer), ast.Subscript) and parents[outer].value is outer:
                    outer = parents[outer]
                if isinstance(outer.ctx, (ast.Store, ast.Del)):
                    return None, 'Parsed response is mutated or deleted.'
    return {'call_line': call.lineno, 'data_name': data_name, 'response_name': response_name}, None


def plan(value, finding, submitted):
    import engine as e
    if not isinstance(finding, dict) or finding.get('kind') != 'response_changed' or not isinstance(submitted, dict):
        raise e.EngineError('Select a response finding and supply an explicit mapping object.')
    allowed = {'version', 'finding_id', 'old_path', 'new_path', 'transform', 'rationale', 'mapping_hash'}
    if set(submitted) - allowed:
        raise e.EngineError('Mapping contains unsupported fields; executable expressions are not accepted.')
    if type(submitted.get('version', 1)) is not int or submitted.get('version', 1) != 1 or submitted.get('finding_id', finding['id']) != finding['id']:
        raise e.EngineError('Mapping version or finding does not match this analysis.')
    chosen = options(value, finding)
    old = next((x for x in chosen['old'] if x['path'] == submitted.get('old_path')), None)
    new = next((x for x in chosen['new'] if x['path'] == submitted.get('new_path')), None)
    if not old or not new:
        raise e.EngineError('Select existing old and new primitive response fields from the contract.')
    if not old['required'] or not new['required']:
        raise e.EngineError('Optional response fields need an explicit missing-value policy; automatic mapping is unavailable.')
    transform = submitted.get('transform')
    if not isinstance(transform, str) or transform not in TRANSFORMS:
        raise e.EngineError('Choose a declared conversion rule; formulas and Python code are not accepted.')
    if transform == 'identity' and old['keys'] == new['keys']:
        raise e.EngineError('This identity mapping makes no semantic source change. Select the changed response field.')
    if transform == 'identity' and not (e._primitive_compatible(old['schema'], new['schema']) or
            old['type'] == 'number' and new['type'] == 'integer' and all(set(x['schema']) <= {'type', 'description', 'title', 'example', 'examples', 'deprecated'} for x in (old, new))):
        raise e.EngineError('Identity mapping requires compatible primitive response types and constraints.')
    if transform == 'divide_by_100' and not (old['type'] == 'number' and new['type'] == 'integer' and
            all(set(x['schema']) <= {'type', 'description', 'title', 'example', 'examples', 'deprecated'} for x in (old, new))):
        raise e.EngineError('Divide-by-100 supports integer minor units into an unconstrained legacy number only; rounding and other constraints require manual work.')
    rationale = submitted.get('rationale')
    if not isinstance(rationale, str) or not rationale.strip() or len(rationale) > 1000:
        raise e.EngineError('Explain the business meaning of this mapping in 1–1000 characters.')
    mapping = {'version': 1, 'finding_id': finding['id'], 'old_path': old['path'], 'new_path': new['path'],
               'transform': transform, 'rationale': rationale.strip()}
    mapping['mapping_hash'] = e.digest({'input_hash': e.digest(value), 'mapping': mapping})
    if submitted.get('mapping_hash') and submitted['mapping_hash'] != mapping['mapping_hash']:
        raise e.EngineError('The mapping no longer matches its source and contract snapshot.')
    method, path, operation, item = _operation(value, finding, 'old_spec')
    edits, gaps = [], []
    for file in value['files']:
        if protected_path(file['path']):
            continue
        tree = ast.parse(file['content'])
        parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
        for node in ast.walk(tree):
            if not isinstance(node, ast.Subscript) or isinstance(parents.get(node), ast.Subscript) and parents[node].value is node:
                continue
            root, keys = _chain(node)
            if keys != old['keys']:
                continue
            origin, error = _origin(tree, node, method, path, e._origin_policy(value['old_spec'], operation, item))
            if error:
                gaps.append(f"{file['path']}:{node.lineno}: {error}")
            if not origin:
                continue
            if node.lineno != node.end_lineno:
                gaps.append('Multiline response expressions require manual review.')
                continue
            before = ast.get_source_segment(file['content'], node)
            base = ast.get_source_segment(file['content'], root)
            after = base + ''.join('[' + json.dumps(k, ensure_ascii=False) + ']' for k in new['keys'])
            if transform == 'divide_by_100':
                after = '(' + after + ' / 100)'
            edits.append({'path': file['path'], 'line': node.lineno, 'column': node.col_offset + 1,
                'end_line': node.end_lineno, 'end_column': node.end_col_offset, 'before': before, 'after': after,
                'kind': 'explicit_response_mapping', 'finding_id': finding['id'],
                'spec_sources': {'old': old['spec_pointer'], 'new': new['spec_pointer']},
                'call_line': origin['call_line'], 'semantic_mapping_hash': mapping['mapping_hash'],
                'explanation': rationale.strip(), 'conversion': TRANSFORMS[transform]})
    if gaps or not edits:
        raise e.EngineError('; '.join(gaps[:4]) if gaps else 'No safely connected direct response field reads were found. Wrappers and cross-function response data flow need manual review.')
    return {'mapping': mapping, 'edits': edits, 'old_field': old, 'new_field': new,
            'summary': f"{old['path']} → {new['path']}; {TRANSFORMS[transform]}; {len(edits)} response read(s)."}


def build_candidate(value, finding, submitted):
    import engine as e
    prepared = plan(value, finding, submitted)
    files = copy.deepcopy(value['files'])
    for file in files:
        for edit in sorted((x for x in prepared['edits'] if x['path'] == file['path']), key=lambda x: (x['line'], x['column']), reverse=True):
            file['content'] = e._apply_edit(file['content'], edit)
    checks = validate_candidate(value['files'], files, prepared['edits'])
    diffs = []
    for old, new in zip(value['files'], files):
        if old['content'] != new['content']:
            for line in difflib.unified_diff(old['content'].splitlines(keepends=True), new['content'].splitlines(keepends=True), fromfile='a/' + old['path'], tofile='b/' + old['path']):
                diffs.append(line if line.endswith('\n') else line + '\n\\ No newline at end of file\n')
    return {'files': files, 'diff': ''.join(diffs), 'finding_id': finding['id'], 'source_hash': e.digest(value),
            'candidate_hash': e.digest(files), 'semantic_mapping': prepared['mapping'],
            'semantic_mapping_hash': prepared['mapping']['mapping_hash'], 'edits': prepared['edits'],
            'checks': checks + [{'name': 'Explicit semantic mapping and source binding', 'status': 'passed'}, {'name': 'Behavioral verification', 'status': 'not_run'}],
            'blast_radius': {'files': len({x['path'] for x in prepared['edits']}), 'call_sites': len({(x['path'], x['call_line']) for x in prepared['edits']}), 'edits': len(prepared['edits'])},
            'rationale': prepared['summary'] + ' Business decision: ' + prepared['mapping']['rationale'],
            'mode': 'deterministic', 'model_used': False}


def verify_examples(value, candidate, examples):
    """Run the declared mapping on JSON data only; never on uploaded Python."""
    import engine as e
    mapping = candidate.get('semantic_mapping')
    finding = next((f for f in e.analyze(value)['findings'] if f['id'] == candidate.get('finding_id')), None)
    prepared = plan(value, finding, mapping)
    if not isinstance(examples, list) or not 1 <= len(examples) <= 20:
        raise e.EngineError('Provide 1–20 paired response examples with an explicit expected legacy value.')
    try:
        if len(json.dumps(examples, allow_nan=False).encode()) > 64000:
            raise ValueError()
    except (ValueError, TypeError, RecursionError):
        raise e.EngineError('Response examples must be finite JSON data totaling no more than 64 KB.') from None
    rows = [[], []]
    def read(payload, keys):
        for key in keys:
            if not isinstance(payload, dict) or key not in payload:
                raise ValueError('Required object path is missing.')
            payload = payload[key]
        return payload
    def matches_type(value, kind):
        return (kind == 'boolean' and type(value) is bool or kind == 'string' and type(value) is str or
                kind == 'integer' and type(value) is int or kind == 'number' and type(value) in (int, float) and math.isfinite(value))
    names = set()
    for index, case in enumerate(examples, 1):
        if not isinstance(case, dict) or set(case) != {'name', 'old_response', 'new_response', 'expected'} or not isinstance(case['name'], str) or not 1 <= len(case['name']) <= 100 or case['name'] in names:
            raise e.EngineError('Each example needs a unique name, old_response, new_response and expected; extra fields are not accepted.')
        names.add(case['name'])
        for side, field in enumerate((prepared['old_field'], prepared['new_field'])):
            try:
                expected = case['expected']
                if not matches_type(expected, prepared['old_field']['type']):
                    raise ValueError('Expected legacy value has the wrong primitive type.')
                actual = read(case['old_response' if side == 0 else 'new_response'], field['keys'])
                if not matches_type(actual, field['type']):
                    raise ValueError('Selected response value has the wrong primitive type.')
                if side and mapping['transform'] == 'divide_by_100':
                    actual = actual / 100
                if actual != expected:
                    raise ValueError('Value does not match the explicit expected legacy value.')
                rows[side].append({'name': case['name'], 'status': 'passed'})
            except (ValueError, TypeError, OverflowError):
                rows[side].append({'name': case['name'], 'status': 'failed', 'reason': 'Missing path, incompatible primitive type or value differs from the declared expectation.'})
    matrix = [{'label': label, 'cases': cases, 'passed': sum(c['status'] == 'passed' for c in cases),
               'failed': sum(c['status'] == 'failed' for c in cases), 'total': len(cases)}
              for label, cases in zip(('Old response / expected legacy value', 'Mapped new response / expected legacy value'), rows)]
    success = all(row['failed'] == 0 for row in matrix)
    return {'status': 'data_passed' if success else 'data_failed', 'mode': 'response_examples', 'executed': False,
            'application_code_executed': False, 'matrix': matrix, 'examples': copy.deepcopy(examples),
            'examples_hash': e.digest(examples), 'candidate_hash': candidate['candidate_hash'],
            'semantic_mapping_hash': mapping['mapping_hash'],
            'reason': 'Only the explicit JSON mapping was evaluated against user-supplied expected values. Application code and tests were not executed.',
            'limits': ['Passing examples do not verify application behavior.', 'Expected values are supplied by the operator; they are not an independent correctness oracle.']}
