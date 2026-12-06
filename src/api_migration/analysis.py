"""Portable read-only analysis, with bounded inputs and content-addressed evidence."""
import io
import os
import stat
import tokenize
from pathlib import Path
from .jsonio import ContractError, loads, canonical, digest
from .contracts import validate, config_errors
from .contract_diff import compare, stable_id
from .source_analysis import Analyzer


def checked_path(root, relative):
    relative = Path(relative)
    if relative.is_absolute() or '..' in relative.parts or ':' in str(relative):
        raise ContractError('Input path must stay within repository')
    current = root
    for part in relative.parts:
        current = current / part
        info = current.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 1024:
            raise ContractError('Symlinks and reparse points are not accepted')
    if not current.resolve().is_relative_to(root):
        raise ContractError('Input escaped repository')
    return current


def collect(root):
    inputs = {}
    def read(relative, limit=2*1024*1024):
        path = checked_path(root, relative)
        if not path.is_file():
            raise ContractError('Input must be a regular file')
        with path.open('rb') as stream:
            data = stream.read(limit+1)
        if len(data)>limit:
            raise ContractError('Input exceeds configured byte limit')
        inputs[Path(relative).as_posix()] = data
        return data
    config = validate(loads(read('api-migration.json').decode('utf-8')), 'project')
    errors = config_errors(config)
    if errors:
        raise ContractError('Invalid project configuration: '+','.join(errors))
    old = loads(read(config['integration']['old_contract']).decode('utf-8'))
    new = loads(read(config['integration']['new_contract']).decode('utf-8'))
    notes = config['integration'].get('migration_notes')
    if notes:
        read(notes)  # Provenance only: prose cannot confirm a rename.
    sources = {}
    byte_count = 0
    for source_root in config['repository']['source_roots']:
        directory = checked_path(root, source_root)
        if not directory.is_dir():
            raise ContractError('Source root must be a directory')
        for folder, directories, files in os.walk(directory, followlinks=False):
            directories.sort()
            for name in directories:
                checked_path(root, (Path(folder)/name).relative_to(root))
            for name in sorted(files):
                if not name.endswith('.py'):
                    continue
                relative = (Path(folder)/name).relative_to(root).as_posix()
                if relative in sources:
                    continue
                if len(sources)>=config['repository']['max_source_files']:
                    raise ContractError('Source file limit exceeded')
                data = read(relative, config['repository']['max_source_bytes']-byte_count)
                byte_count += len(data)
                try:
                    encoding,_ = tokenize.detect_encoding(io.BytesIO(data).readline)
                    sources[relative] = data.decode(encoding)
                except (UnicodeError, SyntaxError) as error:
                    raise ContractError('Invalid Python source encoding') from error
    if not sources:
        raise ContractError('No Python source files found in configured roots')
    return config, old, new, sources, inputs


def analyze(repo, output):
    root = Path(repo).resolve(strict=True)
    output = Path(output).absolute()
    if output.resolve().is_relative_to(root):
        raise ContractError('Analysis output must be outside the consumer repository')
    if output.exists():
        raise ContractError('Refusing to overwrite existing analysis output')
    config, old_data, new_data, sources, inputs = collect(root)
    differences, old, new = compare(old_data, new_data)
    traced = Analyzer(sources, old.operations, differences['changes'], config['analysis']['max_call_depth']).run()
    manifest = [{'path':name,'sha256':digest(data),'bytes':len(data)} for name,data in sorted(inputs.items())]
    report = {'schema_version':'0.3','analysis_id':stable_id('analysis',{'inputs':manifest,'engine':'0.3.0','profile':'oas-json-fields-python-sync-v1'}),
        'profile':'oas-json-fields-python-sync-v1','execution_performed':False,
        'review_required':True,
        'verification_status':'NOT_PERFORMED','inputs':manifest, **differences, **traced,
        'limitations':[
            'Static evidence does not prove runtime reachability or integration correctness.',
            'Unreported usages are not proven absent; only configured Python roots are inspected.',
            'Schema roots, media-type/status changes, callbacks, links and webhooks require manual review.',
            'Only JSON object fields, basic parameters, endpoints, servers and security are compared.',
            'Response accesses are not conditioned on an observed HTTP status.',
            'Matching removed and added fields produces proposals, never an approved semantic rename.']}
    # Recollect to detect additions, removals and mutations before publishing.
    if collect(root)[4] != inputs:
        raise ContractError('Inputs changed during analysis; retry from a stable checkout')
    validate(report, 'analysis')
    output.parent.mkdir(parents=True, exist_ok=True)
    output.mkdir()  # Exclusive creation: no existing report can be silently replaced.
    raw = canonical(report)+b'\n'
    with (output/'analysis.json').open('xb') as stream:
        stream.write(raw)
    rows = ['# API migration impact analysis','',
        f"Analysis: `{report['analysis_id']}`",'',
        f"{len(report['changes'])} structural changes; {len(report['usages'])} source usages; "
        f"{len(report['coverage_gaps'])} source coverage gaps.", '',
        'This is read-only static analysis. Verification has not been performed.','',
        '## Changes','']
    rows += [f"- `{c['id']}`: {c['kind']} in {c['old_operation'] or c['new_operation']} ({c['area']})." for c in report['changes']]
    rows += ['', '## Source evidence','']
    rows += [f"- {u['certainty']}: {u['source']['path']}:{u['source']['start_line']} — {u['kind']} → {', '.join(u['change_ids'])}" for u in report['usages']]
    rows += ['', '## Coverage gaps','']
    rows += [f"- {g['code']}: {g['source']['path']}:{g['source']['start_line']}" for g in report['coverage_gaps']]
    rows += ['', '## Limits','']+[f'- {v}' for v in report['limitations']]
    (output/'analysis.md').write_text('\n'.join(rows)+'\n',encoding='utf-8')
    (output/'manifest.json').write_bytes(canonical({'analysis.json':digest(raw),'analysis.md':digest((output/'analysis.md').read_bytes())})+b'\n')
    return {'analysis_id':report['analysis_id'],'review_required':report['review_required'],
        'changes':len(report['changes']),'usages':len(report['usages']),
        'coverage_gaps':len(report['coverage_gaps']),'output':str(output),'verified':False}
