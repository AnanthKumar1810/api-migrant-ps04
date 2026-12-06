"""Candidate verification under the existing Linux isolation backend only.

The versioned deterministic pipeline does not alter the legacy model-repair
verdict policy or claim that mocked/Windows checks are sandbox qualification.
"""
import copy
import os
import platform
from pathlib import Path
from .candidates import inspect_candidate, require_candidate_approval
from .contracts import load_config, validate
from .jsonio import ContractError, canonical, digest, loads
from .migration_files import inventory, identity, manifest, write_tree, write_json, require_external_output
from .rename_fixture import behavior_cases, compare_observations, fixture_identity

PHASES = ('old_baseline','new_original','new_candidate')
UNIT_IDS = ['test_client.PayloadTests.test_values']


def unit_observations(raw):
    if not isinstance(raw,dict) or raw.get('kind')!='project_observation' or raw.get('fixture_ready') is not True:
        raise ContractError('Malformed project observation')
    value = loads(raw['stdout'])
    rows = value.get('cases',[])
    if value.get('kind')!='unittest_results' or not isinstance(rows,list) or any(not isinstance(row,dict) for row in rows) or sorted(row.get('id','') for row in rows)!=UNIT_IDS or any(set(row)!={'id','status'} or row['status'] not in ('passed','failed','skipped') for row in rows):
        raise ContractError('Project cases missing, duplicated or unregistered')
    if type(raw['returncode']) is not int or raw['returncode'] not in (0,1) or (raw['returncode']==0)!=all(row['status']=='passed' for row in rows):
        raise ContractError('Project exit contradicts observed cases')
    return rows


def assess_verification(report):
    if report['stop_reason']=='cancelled':
        return 'CANCELLED'
    if report['evidence_origin']!='executed' or report['stop_reason']!='none':
        return 'VERIFICATION_INCOMPLETE'
    if report['input_integrity'] is not True or report['candidate_approval_valid'] is not True:
        return 'NEEDS_REVIEW'
    checks = report['checks']
    expected = {(phase,kind) for phase in PHASES for kind in ('project_tests','behavior')}
    pairs = [(row['phase'],row['kind']) for row in checks]
    if len(pairs)!=len(set(pairs)) or set(pairs)!=expected:
        return 'VERIFICATION_INCOMPLETE'
    for row in checks:
        ids = UNIT_IDS if row['kind']=='project_tests' else [case['id'] for case in report['cases']]
        cases = row['cases']
        if row['status'] not in ('passed','failed') or sorted(case['id'] for case in cases)!=sorted(ids) or any(case['status'] not in ('passed','failed') for case in cases):
            return 'VERIFICATION_INCOMPLETE'
        if (row['status']=='passed')!=all(case['status']=='passed' for case in cases):
            return 'VERIFICATION_INCOMPLETE'
        expected_hash = report['context']['candidate_tree_hash'] if row['phase']=='new_candidate' else report['context']['original_tree_hash']
        if row['source_hash']!=expected_hash or row['environment_hash']!=report['environment_hash'] or row['fixture_hash']!=report['fixture_hash']:
            return 'VERIFICATION_INCOMPLETE'
    def selected(phase,kind):
        return next(row for row in checks if row['phase']==phase and row['kind']==kind)
    if any(selected('old_baseline',kind)['status']!='passed' for kind in ('project_tests','behavior')):
        return 'BASELINE_INVALID'
    original = selected('new_original','behavior')
    if selected('new_original','project_tests')['status']!='passed' or original['status']!='failed' or not any(case.get('rename_regression_observed') is True for case in original['cases']):
        return 'NEEDS_REVIEW'
    if any(selected('new_candidate',kind)['status']!='passed' for kind in ('project_tests','behavior')):
        return 'PATCH_FAILED'
    return 'VERIFIED_PATCH'


def index_export(output):
    files = inventory(output)
    write_json(Path(output)/'export-manifest.json',{'schema_version':'0.5','files':manifest(files)})


def verify_migration_export(output):
    from .jsonio import read_json
    files = inventory(output)
    expected = read_json(Path(output)/'export-manifest.json')
    files.pop('export-manifest.json',None)
    if set(expected)!={'schema_version','files'} or expected['schema_version']!='0.5' or expected['files']!=manifest(files):
        raise ContractError('Verification export changed, is incomplete or contains unindexed files')
    return {'integrity':'matched','authenticity':'not established by a hash manifest'}


def verify_candidate(bundle, output, cancelled=None):
    bundle = Path(bundle).resolve(strict=True)
    output = require_external_output(bundle,output)
    context = inspect_candidate(bundle)
    approval = require_candidate_approval(bundle,context)
    config = load_config(bundle/'original/api-migration.json')
    output.parent.mkdir(parents=True,exist_ok=True)
    output.mkdir()
    report = {'schema_version':'0.5','outcome':'VERIFICATION_INCOMPLETE','verified':False,
        'evidence_origin':'not_executed','stop_reason':'none','context':context,
        'approval':approval,'fixture_hash':fixture_identity(),'cases':behavior_cases(),
        'checks':[],'input_integrity':False,'candidate_approval_valid':True,
        'environment_hash':None,'qualification':'Linux integration not established by portable tests',
        'scope':'request-rename-v1: approved literal key edit and registered behavioral cases',
        'limitations':['Local operator approval, not shared-service authentication',
            'Declared fixture behavior, not proof for arbitrary integrations',
            'Native Linux namespace profile; no hostile multi-tenant qualification']}
    try:
        if platform.system()!='Linux' or platform.machine()!='x86_64':
            raise ContractError('Linux x86-64 isolation is required; consumer host execution is forbidden')
        if cancelled and cancelled():
            raise InterruptedError('cancelled')
        # Imports that depend on fcntl and POSIX stay behind the platform gate.
        from .controller import doctor, validate_lock, job_defaults, _redact
        from .sandbox import command, execute, environment_identity
        from .contracts import DATA
        from .jsonio import atomic_json
        from .snapshot import inventory as isolated_inventory
        readiness = doctor()
        write_json(output/'doctor.json',readiness)
        if readiness['ready'] is not True:
            raise ContractError('Linux isolation doctor failed; no fallback')
        if config['preparation']['profile_id']!='offline-wheels-v1' or config['preparation']['allow_network'] or config['execution']['profile_id']!='linux-bwrap-offline-v1' or config['model']['enabled']:
            raise ContractError('Unsupported deterministic execution profile')
        if config['verification']['fixture_id']!='request-rename-v1' or {c['kind'] for c in config['verification']['checks']}!={'behavior','project_tests'} or len(config['verification']['checks'])!=2:
            raise ContractError('Registered rename fixture and both check kinds are required')
        commands = {'project_tests':['python','-m','unittest','discover','-s','tests','-v'],
                    'behavior':['api-migration-fixture','request-rename-v1']}
        for check in config['verification']['checks']:
            expected_count = len(UNIT_IDS) if check['kind']=='project_tests' else len(report['cases'])
            if check['command']!=commands[check['kind']] or check['expected_min_cases']!=expected_count:
                raise ContractError('Check command or required case count is outside the registered profile')
        write_tree(output/'original',inventory(bundle/'original'))
        write_tree(output/'candidate',inventory(bundle/'candidate'))
        # Snapshots are immutable mounts; byte identities are rechecked after execution.
        for name in ('original','candidate'):
            for path in (output/name).rglob('*'):
                if path.is_file():
                    path.chmod(0o444)
        source,candidate = output/'original',output/'candidate'
        lock = validate_lock(source)
        prepared = output/'prepared'
        prepared.mkdir()
        profile = environment_identity(config,lock)
        job_path = output/'job.json'
        job = {**job_defaults(config),'mode':'prepare','cpu_seconds':30}
        atomic_json(job_path,job)
        preparation = execute(command(source,DATA/'invoice',prepared,prepared,'prepare',job_path,os.getpid()),
            timeout=config['preparation']['timeout_seconds'],log_limit=config['execution']['max_log_bytes'],cancel=cancelled)
        (output/'preparation.log').write_bytes(_redact(preparation.stdout+preparation.stderr))
        if preparation.status=='cancelled':
            raise InterruptedError('cancelled')
        if preparation.status!='completed' or preparation.returncode:
            raise ContractError('Isolated offline dependency preparation failed')
        profile['prepared_tree_hash'] = identity(dict(isolated_inventory(prepared)))
        report['environment_hash'] = digest(canonical(profile))
        write_json(output/'environment.json',profile)
        report['evidence_origin'] = 'executed'
        (output/'logs').mkdir()
        for phase,api,tree in [('old_baseline','old',source),('new_original','new',source),('new_candidate','new',candidate)]:
            for kind in ('project_tests','behavior'):
                if cancelled and cancelled():
                    raise InterruptedError('cancelled')
                job = {**job_defaults(config),'mode':'rename-check','api_version':api,
                    'check_kind':kind,'timeout_seconds':min(20,config['execution']['timeout_seconds']),
                    'cases':[{'id':case['id'],'input':case['input']} for case in report['cases']]}
                atomic_json(job_path,job)
                observed = execute(command(tree,DATA/'invoice',prepared,None,'rename-check',job_path,os.getpid()),
                    timeout=job['timeout_seconds']+5,log_limit=config['execution']['max_log_bytes'],cancel=cancelled)
                log = _redact(observed.stdout+b'\nSTDERR\n'+observed.stderr)
                log_name = f'logs/{phase}-{kind}.log'
                (output/log_name).write_bytes(log)
                if observed.status=='cancelled':
                    raise InterruptedError('cancelled')
                rows,status = [],'infrastructure_error'
                if observed.status=='completed' and observed.returncode==0:
                    raw = loads(observed.stdout.decode('utf-8'))
                    rows = unit_observations(raw) if kind=='project_tests' else compare_observations(raw,report['cases'],api)
                    status = 'passed' if all(row['status']=='passed' for row in rows) else 'failed'
                report['checks'].append({'phase':phase,'kind':kind,'status':status,'cases':rows,
                    'source_hash':context['candidate_tree_hash'] if phase=='new_candidate' else context['original_tree_hash'],
                    'environment_hash':report['environment_hash'],'fixture_hash':report['fixture_hash'],
                    'duration_ms':observed.duration_ms,'log_path':log_name,'log_sha256':digest(log)})
                if status=='infrastructure_error':
                    raise ContractError('Worker failed, timed out or exceeded output limit')
        fresh = inspect_candidate(bundle)
        require_candidate_approval(bundle,fresh)
        if fresh!=context or identity(inventory(source))!=context['original_tree_hash'] or identity(inventory(candidate))!=context['candidate_tree_hash'] or identity(dict(isolated_inventory(prepared)))!=profile['prepared_tree_hash'] or fixture_identity()!=context['fixture_hash']:
            raise ContractError('Source, candidate, dependencies or trusted fixture changed')
        report['input_integrity'] = True
        report['qualification'] = 'Real registered fixture checks completed under Linux namespace isolation'
        if cancelled and cancelled():
            raise InterruptedError('cancelled')
    except (InterruptedError,KeyboardInterrupt):
        report['stop_reason'] = 'cancelled'
    except (ContractError,OSError,ValueError,KeyError,TypeError) as error:
        report['stop_reason'] = 'incomplete'
        report['error'] = {'type':type(error).__name__,'detail':str(error)[:500]}
    report['outcome'] = assess_verification(report)
    report['verified'] = report['outcome']=='VERIFIED_PATCH'
    validate(report,'migration-verification')
    write_json(output/'verification.json',report)
    lines = ['# Candidate verification','',f"Outcome: **{report['outcome']}**",'',report['scope'],'',
             '| Phase | Check | Status |','| --- | --- | --- |']
    lines += [f"| {row['phase']} | {row['kind']} | {row['status']} |" for row in report['checks']]
    lines += ['','Qualification: '+report['qualification']]
    if 'error' in report:
        lines += ['','Incomplete: '+report['error']['detail']]
    (output/'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    index_export(output)
    verify_migration_export(output)
    return report
