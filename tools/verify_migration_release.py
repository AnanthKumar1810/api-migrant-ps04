"""Extract and exercise a Migration Studio 1.6 release without provider keys.

Run with Python 3.12+: python tools/verify_migration_release.py --archives DIR --workdir NEW_DIRECTORY
The work directory is kept for inspection; an existing directory is never overwritten.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET
import zipfile


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--archives', type=Path, required=True)
    parser.add_argument('--workdir', type=Path, required=True)
    args = parser.parse_args()
    args.workdir.mkdir(parents=True, exist_ok=False)
    results = []
    for kind in ('Windows', 'Source'):
        archive_path = args.archives / ('API_Migration_Agent_1_6_' + kind + '.zip')
        target = (args.workdir / kind.lower()).resolve()
        target.mkdir()
        with zipfile.ZipFile(archive_path) as archive:
            assert archive.testzip() is None
            for info in archive.infolist():
                assert (target / info.filename).resolve().is_relative_to(target), 'Archive path escapes extraction directory.'
                assert '/.state/' not in info.filename and '__pycache__' not in info.filename
            archive.extractall(target)
        root = target / 'migration-studio'
        manifest = json.loads((root / 'PACKAGE_MANIFEST.json').read_text(encoding='utf-8'))
        for item in manifest['files']:
            assert hashlib.sha256((root / item['path']).read_bytes()).hexdigest() == item['sha256'], item['path']
        result = {'archive': archive_path.name, 'distribution': kind, 'manifest_hashes': 'passed', 'private_state_excluded': True}
        if kind == 'Source':
            assert not (root / 'runtime').exists()
            results.append(result)
            continue
        env = {k: v for k, v in os.environ.items() if k not in ('GEMINI_API_KEY', 'OPENAI_API_KEY', 'MIGRATION_PROVIDER', 'MIGRATION_MODEL')}
        process = subprocess.Popen([str(root / 'runtime/python.exe'), '-u', str(root / 'server.py'), '--port', '0'],
            cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        try:
            url = process.stdout.readline().strip()
            assert url.startswith('http://127.0.0.1:'), 'Extracted application did not start.'
            def get(route):
                with urlopen(url + route, timeout=120) as response:
                    return json.load(response)
            status = get('/api/status')
            assert status['version'] == '1.6.0'
            token = status['csrf_token']
            def post(route, payload):
                request = Request(url + route, data=json.dumps(payload).encode(),
                    headers={'Content-Type': 'application/json', 'X-CSRF-Token': token})
                with urlopen(request, timeout=120) as response:
                    return json.load(response)
            def candidate(run, finding):
                return post('/api/runs/' + run['id'] + '/candidate', {'revision': run['revision'], 'finding_id': finding, 'mapping_confirmed': True})
            def approve(run):
                return post('/api/runs/' + run['id'] + '/approve', {'revision': run['revision'], 'reviewed': True,
                    'candidate_hash': run['candidate']['candidate_hash'], 'semantic_mapping_hash': run['candidate'].get('semantic_mapping_hash'), 'verification_plan_hash': run.get('verification_plan_hash')})
            run = post('/api/analyze', {'input': get('/api/sample')})
            run = approve(candidate(run, next(f['id'] for f in run['analysis']['findings'] if f['repair_supported'])))
            run = post('/api/runs/' + run['id'] + '/verify', {'revision': run['revision'], 'execute_confirmed': True})
            assert run['verification']['status'] == 'passed'
            assert [r['passed'] for r in run['verification']['matrix']] == [4, 0, 4]
            result['request_workflow'] = '4/4 -> 0/4 -> 4/4'
            def response_candidate(inputs):
                run = post('/api/analyze', {'input': inputs})
                finding = next(f['id'] for f in run['analysis']['findings'] if f['kind'] == 'response_changed')
                run = post('/api/runs/' + run['id'] + '/map-response', {'revision': run['revision'], 'finding_id': finding,
                    'semantics_confirmed': True, 'mapping': {'old_path': '/total', 'new_path': '/billing/amount_cents',
                        'transform': 'divide_by_100', 'rationale': 'Release qualification: integer cents must preserve the legacy major-unit float.'}})
                return approve(candidate(run, finding))
            run = response_candidate(get('/api/response-sample'))
            run = post('/api/runs/' + run['id'] + '/verify', {'revision': run['revision'], 'execute_confirmed': True})
            assert run['verification']['status'] == 'passed'
            assert [r['passed'] for r in run['verification']['matrix']] == [6, 0, 6]
            with urlopen(url + '/api/runs/' + run['id'] + '/junit', timeout=10) as response:
                assert len(ET.fromstring(response.read()).findall('.//testcase')) == 18
            result['response_workflow'] = '6/6 -> 0/6 -> 6/6'
            result['registered_junit'] = 'passed'
            inputs = get('/api/response-sample')
            inputs['files'][0]['content'] += '\nraise RuntimeError("UPLOADED_CODE_MUST_NOT_RUN")\n'
            run = response_candidate(inputs)
            assert not run['verification_supported']
            try:
                post('/api/runs/' + run['id'] + '/verify', {'revision': run['revision'], 'execute_confirmed': True})
                raise AssertionError('Custom execution was unexpectedly accepted.')
            except HTTPError as error:
                assert error.code == 400
            run = post('/api/runs/' + run['id'] + '/verify-examples', {'revision': run['revision'],
                'examples': get('/api/response-example-cases'), 'examples_confirmed': True})
            exported = get('/api/runs/' + run['id'] + '/export')
            assert exported['verification_status'] == 'passed_mapping_examples_only'
            assert not exported['application_code_verified'] and not run['verification']['executed']
            example = get('/api/custom-example')
            custom = response_candidate(example['input'])
            custom = post('/api/runs/' + custom['id'] + '/verification-plan', {'revision': custom['revision'], 'plan': example['plan'], 'tests_reviewed': True})
            custom = approve(custom)
            custom = post('/api/runs/' + custom['id'] + '/verify-custom', {'revision': custom['revision'], 'execute_confirmed': True, 'verification_plan_hash': custom['verification_plan_hash']})
            assert custom['verification']['status'] == 'passed', custom['verification']
            assert custom['verification']['regression_demonstrated']
            assert [r['passed'] for r in custom['verification']['matrix']] == [0, 3]
            assert get('/api/runs/' + custom['id'] + '/export')['verification_status'] == 'passed_supplied_isolated_checks'
            result['custom_isolated_workflow'] = 'original 0/3; candidate 3/3; real boundary qualified'
            shared = get('/api/shared-helper-example')
            run = post('/api/analyze', {'input': shared['input']})
            run = candidate(run, next(f['id'] for f in run['analysis']['findings'] if f['repair_supported']))
            run = post('/api/runs/' + run['id'] + '/verification-plan', {'revision': run['revision'], 'plan': shared['plan'], 'tests_reviewed': True})
            run = approve(run)
            run = post('/api/runs/' + run['id'] + '/verify-custom', {'revision': run['revision'], 'execute_confirmed': True, 'verification_plan_hash': run['verification_plan_hash']})
            assert run['verification']['status'] == 'passed', run['verification']
            assert [r['passed'] for r in run['verification']['matrix']] == [1, 4]
            result['shared_helper_workflow'] = 'original 1/4; candidate 4/4; shared definition unchanged'
            result.update(custom_source_execution_without_plan='refused', custom_response_examples='passed_without_code_execution',
                          bundled_runtime_startup='passed', provider_credentials_required=False)
        finally:
            process.terminate()
            process.wait(timeout=10)
        results.append(result)
    (args.archives / 'API_Migration_Agent_1_6_Package_Check.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
