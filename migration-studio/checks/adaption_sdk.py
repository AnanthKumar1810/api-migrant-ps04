"""Exercise the installed SDK and upload bytes without contacting Adaption or S3."""
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

import httpx
from adaption import Adaption

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import adaption_lab as lab

calls = []
uploaded = []
base = '/api/v1/datasets'
target = 'https://storage.example.test/train'


def handle(request):
    assert request.headers['authorization'] == 'Bearer sdk-test'
    assert request.url.host == 'api.prod.adaptionlabs.ai'
    calls.append((request.method, request.url.path))
    body = json.loads(request.content or b'{}')
    if request.url.path == base:
        source = body['source']
        assert source['file_format'] == 'jsonl' and source['processing_mode'] == 'raw'
        assert source['column_mapping'] == lab.COLUMNS
        result = dict(dataset_id='ds', status='pending',
                      upload_instructions=dict(url=target, method='PUT', s3_key='train'))
    elif request.url.path == base + '/ds/upload/complete':
        assert body['sha256'] == hashlib.sha256(uploaded[0]).hexdigest()
        result = dict(dataset_id='ds', status='running')
    elif request.url.path == base + '/ds/status':
        result = dict(dataset_id='ds', status='succeeded', row_count=450)
    elif request.url.path == '/api/v1/autoscientist':
        assert body['dataset_id'] == 'ds' and body['max_iterations'] == 1
        assert body['training_method'] == body['data_format'] == 'instruction'
        assert body['column_mapping'] == lab.COLUMNS and body['model'] == 'test-base'
        result = dict(id='experiment', dataset_id='ds', model='test-base', status='pending',
                      created_at='2026-12-13T00:00:00Z', iterations_completed=0, max_iterations=1,
                      target_win_rate=0.8, training_method='instruction', download_available=False)
    else:
        raise AssertionError(request.url)
    return httpx.Response(200, json=result)


def put(url, *, content, headers, **kwargs):
    assert url == target and 'authorization' not in {k.lower() for k in headers}
    data = b''.join(content)
    assert [json.loads(line) for line in data.splitlines()] == lab.rows()
    uploaded.append(data)
    return httpx.Response(200, request=httpx.Request('PUT', url))


with patch.dict('os.environ', {}, clear=True), patch('httpx.put', side_effect=put):
    http = httpx.Client(transport=httpx.MockTransport(handle))
    with Adaption(api_key='sdk-test', base_url=lab.reviewer.API, http_client=http, max_retries=0) as client:
        assert lab.train(client, 'test-base')['id'] == 'experiment'
assert len(calls) == 4 and len(uploaded) == 1
print('SDK upload and training request passed with simulated responses. No live experiment.')
