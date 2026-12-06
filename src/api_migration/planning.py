"""Deterministic plans: one reviewed UTF-8 literal dictionary key, no execution."""
import ast
import io
import json
import tokenize
from dataclasses import asdict
from pathlib import Path
from .analysis import collect
from .approvals import load_reviewed_report, select_approved_records, validate_rename_changes
from .contracts import within, PROTECTED
from .jsonio import ContractError, canonical, digest, loads
from .migration_files import inventory, manifest, identity

POLICY = {'schema_version':'0.5','strategy':'literal_request_key_v1',
          'fixture_id':'request-rename-v1','editable_roots':['src'],
          'protected_roots':['tests','contracts','wheelhouse','migrations']}


def key_edit(raw, source, old_key, new_key):
    try:
        encoding,_ = tokenize.detect_encoding(io.BytesIO(raw).readline)
        if encoding.lower()!='utf-8':
            raise ContractError('Only UTF-8 without BOM is supported for edits')
        text = raw.decode('utf-8')
        tree = ast.parse(text)
    except (UnicodeError,SyntaxError,RecursionError) as error:
        raise ContractError('Source cannot be parsed') from error
    matches = []
    for node in ast.walk(tree):
        if not isinstance(node,ast.Dict):
            continue
        keys = [key for key in node.keys if key is not None]
        for key in keys:
            if not isinstance(key,ast.Constant) or key.value!=old_key:
                continue
            position = (key.lineno,key.end_lineno,key.col_offset,key.end_col_offset)
            expected = (source['start_line'],source['end_line'],source['start_column'],source['end_column'])
            if position!=expected:
                continue
            if any(key is None for key in node.keys) or any(not isinstance(k,ast.Constant) or not isinstance(k.value,str) for k in keys):
                raise ContractError('Dynamic or expanded dictionary keys require review')
            values = [key.value for key in keys]
            if len(values)!=len(set(values)) or new_key in values:
                raise ContractError('Duplicate or colliding request key')
            if key.lineno!=key.end_lineno:
                raise ContractError('Multiline keys are unsupported')
            lines = raw.splitlines(keepends=True)
            start = sum(map(len,lines[:key.lineno-1]))+key.col_offset
            end = sum(map(len,lines[:key.end_lineno-1]))+key.end_col_offset
            literal = raw[start:end]
            tokens = list(tokenize.generate_tokens(io.StringIO(literal.decode()).readline))
            strings = [token for token in tokens if token.type==tokenize.STRING]
            if len(strings)!=1 or literal[:1] not in (b"'",b'"') or literal.startswith((b"'''",b'"""')):
                raise ContractError('Only ordinary single string literals are editable')
            replacement = json.dumps(new_key,ensure_ascii=True).encode('ascii')
            matches.append({'path':source['path'],'original_sha256':digest(raw),
                'start_byte':start,'end_byte':end,'expected_hex':literal.hex(),
                'replacement_hex':replacement.hex()})
    if len(matches)!=1:
        raise ContractError('Approved source range does not identify exactly one dictionary key')
    return matches[0]


def make_plan(repo, report_bytes, approval):
    root = Path(repo).resolve(strict=True)
    files = inventory(root)
    from .source_privacy import check_source
    check_source(files)
    config,_,_,_,inputs = collect(root)
    report = load_reviewed_report(report_bytes,approval)
    if report['inputs']!=manifest(inputs):
        raise ContractError('Repository inputs differ from reviewed analysis')
    if report['coverage_gaps'] or report['contract_issues']:
        raise ContractError('Unresolved analysis requires review')
    mapping,usage = select_approved_records(report,approval)
    old,new = validate_rename_changes(report,mapping,usage)
    if set(mapping['change_ids'])!={c['id'] for c in report['changes']}:
        raise ContractError('Other API changes remain outside the approved rename')
    # Every removed-field usage must be covered by this one edit, not silently dropped.
    related = [u for u in report['usages'] if set(u['change_ids']) & set(mapping['change_ids'])]
    removed_id = usage['change_ids'][0]
    for item in related:
        if removed_id in item['change_ids'] and (item['kind']!='request_field' or item['certainty']!='confirmed' or item['source']!=usage['source']):
            raise ContractError('Additional affected locations require another reviewed plan')
    policy = loads(files.get('migration-policy.json',b'').decode('utf-8'))
    if policy!=POLICY:
        raise ContractError('Unsupported deterministic migration policy')
    path = usage['source']['path']
    if path not in files:
        raise ContractError('Approved source path is absent from the snapshot')
    roots = config['repair']['editable_roots']
    protected = PROTECTED | set(config['repair']['protected_roots']) | set(policy['protected_roots'])
    if not path.endswith('.py') or not any(within(path,r) for r in roots) or not any(within(path,r) for r in policy['editable_roots']) or any(within(path,r) for r in protected) or any(p in protected for p in path.split('/')):
        raise ContractError('Source path is not editable')
    edit = key_edit(files[path],usage['source'],old,new)
    plan = {'schema_version':'0.5','strategy':POLICY['strategy'],'approval':asdict(approval),
        'original_tree_hash':identity(files),'files':manifest(files),'old_key':old,'new_key':new,
        'policy_sha256':digest(files['migration-policy.json']),'edit':edit,
        'scope':'One reviewed top-level request-key rename; runtime verification required'}
    plan['id'] = 'plan-'+digest(canonical(plan))
    if inventory(root)!=files:
        raise ContractError('Repository changed during planning')
    return plan
