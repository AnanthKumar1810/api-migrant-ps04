"""Offline SARIF/CI/Git handoff; no remote token and no repository writes."""
from pathlib import Path
from .contracts import validate
from .jsonio import ContractError, canonical, digest, loads
from .snapshot import safe_relative
from .review_archive import read_archive, validate_review, write_archive


def sarif(report_bytes):
    if len(report_bytes) > 16*1024*1024:
        raise ContractError('Analysis exceeds limit')
    report = loads(report_bytes.decode('utf-8'))
    validate(report, 'analysis')
    results = []
    for usage in report['usages']:
        path = usage['source']['path']; safe_relative(path)
        results.append({'ruleId': 'API001', 'level': 'warning',
            'message': {'text': 'API contract change reaches this '+usage['kind']+' usage; engineer review is required.'},
            'locations': [{'physicalLocation': {'artifactLocation': {'uri': path},
                'region': {'startLine': usage['source']['start_line']}}}],
            'partialFingerprints': {'usage/v1': usage['id']}})
    for unused in report['coverage_gaps'] + report['contract_issues']:
        results.append({'ruleId': 'API002', 'level': 'error', 'message': {
            'text': 'Unresolved analysis coverage or unsupported contract construct; affected verification must be blocked.'}})
    return {'version': '2.1.0', '$schema': 'https://json.schemastore.org/sarif-2.1.0.json',
        'runs': [{'tool': {'driver': {'name': 'API Migration Agent', 'version': '0.8.0', 'rules': [
            {'id': 'API001', 'shortDescription': {'text': 'Affected API consumer usage'}},
            {'id': 'API002', 'shortDescription': {'text': 'Unresolved analysis coverage'}}]}},
            'results': results, 'properties': {'analysis_sha256': digest(report_bytes),
                'scope': 'Static analysis only; no verification verdict. Source snippets and absolute roots are omitted.'}}]}


def git_handoff(review_archive, output):
    gate = validate_review(review_archive)
    files,loaded_hash = read_archive(review_archive,include_hash=True)
    if loaded_hash!=gate['archive_sha256']:
        raise ContractError('Review archive changed during Git handoff')
    # The exact diff was already checked against original/candidate bytes by the gate.
    patch = files['bundle/candidate.patch']
    handoff = {'schema_version': '0.8', 'kind': 'verified-git-review',
        'review_archive_sha256': gate['archive_sha256'], 'context': gate['context'],
        'patch_sha256': digest(patch), 'scope': gate['scope'],
        'instructions': ['Review the diff and context.',
            'Check that the target working tree matches the recorded original identity.',
            'Run git apply --check -p1 migration.patch in your reviewed checkout.',
            'Apply and commit through your normal review process; re-run your CI.'],
        'limits': ['No branch, commit, pull request or remote update is created.',
            'Verified only for the declared fixture; no guarantee for unrelated repositories.']}
    return write_archive(output, {'migration.patch': patch, 'handoff.json': canonical(handoff)+b'\n',
        'impact.sarif': canonical(sarif(files['analysis/analysis.json']))+b'\n'}, 'handoff-manifest.json', '0.8')
