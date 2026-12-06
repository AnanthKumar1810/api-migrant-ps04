"""Create, inspect and locally approve byte-bound candidate bundles."""
import ast
import difflib
import tempfile
from dataclasses import asdict
from pathlib import Path
from .approvals import MappingApproval
from .jsonio import ContractError, canonical, digest, read_json
from .migration_files import inventory, manifest, identity, write_tree, write_json, require_external_output
from .planning import make_plan


def apply_edit(files, edit):
    files = dict(files)
    raw = files[edit['path']]
    start,end = edit['start_byte'],edit['end_byte']
    if type(start) is not int or type(end) is not int or not 0<=start<end<=len(raw):
        raise ContractError('Invalid edit offsets')
    expected = bytes.fromhex(edit['expected_hex'])
    replacement = bytes.fromhex(edit['replacement_hex'])
    if digest(raw)!=edit['original_sha256'] or raw[start:end]!=expected or expected==replacement:
        raise ContractError('Stale or empty edit')
    changed = raw[:start]+replacement+raw[end:]
    ast.parse(changed.decode('utf-8'))
    files[edit['path']] = changed
    return files


def build_candidate(repo, report_bytes, approval, output):
    output = require_external_output(repo,output)
    plan = make_plan(repo,report_bytes,approval)
    original = inventory(repo)
    if manifest(original)!=plan['files']:
        raise ContractError('Source changed before candidate copy')
    candidate = apply_edit(original,plan['edit'])
    if identity(candidate)==identity(original):
        raise ContractError('Candidate is unchanged')
    output.parent.mkdir(parents=True,exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix='candidate-staging-',dir=output.parent))
    # Failed staging trees are retained for inspection; no partial bundle is published.
    write_tree(staging/'original',original)
    write_tree(staging/'candidate',candidate)
    (staging/'analysis.json').write_bytes(report_bytes)
    write_json(staging/'mapping-approval.json',asdict(approval))
    write_json(staging/'plan.json',plan)
    path = plan['edit']['path']
    difference = ''.join(difflib.unified_diff(original[path].decode().splitlines(keepends=True),
        candidate[path].decode().splitlines(keepends=True),fromfile='original/'+path,tofile='candidate/'+path))
    (staging/'candidate.patch').write_bytes(difference.encode('utf-8'))
    from .rename_fixture import fixture_identity
    context = {'schema_version':'0.5','plan_id':plan['id'],'original_tree_hash':identity(original),
        'candidate_tree_hash':identity(candidate),'policy_sha256':plan['policy_sha256'],
        'fixture_hash':fixture_identity(),'verification_profile':'linux-bwrap-offline-v1',
        'changed_files':[path]}
    write_json(staging/'candidate.json',context)
    if inventory(repo)!=original or inventory(staging/'original')!=original or inventory(staging/'candidate')!=candidate:
        raise ContractError('Input or candidate changed during publication')
    if output.exists():
        raise ContractError('Output appeared during candidate creation')
    staging.rename(output)
    return context


def inspect_candidate(bundle):
    bundle = Path(bundle)
    context = read_json(bundle/'candidate.json')
    approval = MappingApproval(**read_json(bundle/'mapping-approval.json'))
    raw = (bundle/'analysis.json').read_bytes()
    plan = make_plan(bundle/'original',raw,approval)
    if plan!=read_json(bundle/'plan.json'):
        raise ContractError('Plan does not match approved analysis and source')
    original,candidate = inventory(bundle/'original'),inventory(bundle/'candidate')
    if candidate!=apply_edit(original,plan['edit']):
        raise ContractError('Candidate differs from the exact approved edit')
    from .rename_fixture import fixture_identity
    expected = {'schema_version':'0.5','plan_id':plan['id'],'original_tree_hash':identity(original),
        'candidate_tree_hash':identity(candidate),'policy_sha256':plan['policy_sha256'],
        'fixture_hash':fixture_identity(),'verification_profile':'linux-bwrap-offline-v1',
        'changed_files':[plan['edit']['path']]}
    if context!=expected:
        raise ContractError('Candidate context mismatch')
    path = plan['edit']['path']
    patch = ''.join(difflib.unified_diff(original[path].decode().splitlines(keepends=True),
        candidate[path].decode().splitlines(keepends=True),fromfile='original/'+path,tofile='candidate/'+path))
    if (bundle/'candidate.patch').read_bytes()!=patch.encode('utf-8'):
        raise ContractError('Displayed diff differs from actual candidate')
    return context


def approve_candidate(bundle, actor_id):
    if not isinstance(actor_id,str) or not actor_id.strip() or len(actor_id)>100:
        raise ContractError('A local reviewer identifier is required')
    context = inspect_candidate(bundle)
    approval = {'schema_version':'0.5','decision':'approved','actor_id':actor_id,
        'candidate_hash':context['candidate_tree_hash'],'context_hash':digest(canonical(context))}
    write_json(Path(bundle)/'candidate-approval.json',approval)
    return approval


def require_candidate_approval(bundle, context):
    approval = read_json(Path(bundle)/'candidate-approval.json')
    if set(approval)!={'schema_version','decision','actor_id','candidate_hash','context_hash'} or approval['schema_version']!='0.5' or approval['decision']!='approved' or not isinstance(approval['actor_id'],str) or not approval['actor_id'].strip() or len(approval['actor_id'])>100 or approval['candidate_hash']!=context['candidate_tree_hash'] or approval['context_hash']!=digest(canonical(context)):
        raise ContractError('Missing or stale candidate approval')
    return approval
