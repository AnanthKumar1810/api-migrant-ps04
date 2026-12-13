"""Use a real local Studio server and a simulated checkpoint on temporary ports."""
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import sys
import tempfile
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server
import adaption_review

requests = []


class Checkpoint(BaseHTTPRequestHandler):
    def do_POST(self):
        assert self.path == '/v1/chat/completions' and not self.headers.get('Authorization')
        data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        assert data['model'] == 'simulated-checkpoint'
        text = data['messages'][0]['content']
        assert 'client.py' not in text and 'invoice.example.test' not in text
        requests.append(text)
        advice = dict(decision='map_response', reason='Confirm <b>currency</b> and rounding.',
                      old_path='/total', new_path='/billing/amount_cents', transform='divide_by_100')
        if len(requests) % 2 == 0:
            advice['transform'] = 'unsupported'
        payload = json.dumps({'choices': [{'message': {'content': json.dumps(advice)}}]}).encode()
        self.send_response(200)
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def serve(stack, handler):
    app = stack.enter_context(ThreadingHTTPServer(('127.0.0.1', 0), handler))
    Thread(target=app.serve_forever, daemon=True).start()
    stack.callback(app.shutdown)
    return app, f'http://127.0.0.1:{app.server_port}'


with ExitStack() as stack:
    _, local = serve(stack, Checkpoint)
    stack.enter_context(patch.object(adaption_review, 'LOCAL', local + '/v1/chat/completions'))
    stack.enter_context(patch.dict('os.environ', {'ADAPTION_LOCAL_MODEL': 'simulated-checkpoint',
                                                 'ADAPTION_API_KEY': 'dummy-never-forward'}))
    app, url = serve(stack, server.Handler)
    app.workflow = server.Workflow(stack.enter_context(tempfile.TemporaryDirectory()))
    stack.callback(app.workflow.lock_file.close)
    pw = stack.enter_context(sync_playwright())
    browser = pw.chromium.launch(executable_path=shutil.which('chromium'))
    stack.callback(browser.close)
    for width in (1440, 820, 390):
        page = browser.new_page(viewport={'width': width, 'height': 860})
        page.set_default_timeout(8000)
        errors = []
        page.on('pageerror', lambda ex: errors.append(str(ex)))
        page.goto(url)
        page.click('#guided-examples summary')
        page.click('[data-action=response-sample]')
        page.click('#analyze')
        page.click('.advisor > summary')
        button = page.locator('[data-action=adaption-review]')
        assert button.is_disabled()
        before = len(requests)
        with page.expect_response('**/adaption-preview') as response:
            page.get_by_text('Preview shared fields', exact=True).click()
        preview = response.value.json()
        page.wait_for_selector('[data-field-preview][data-state=ready]')
        assert page.locator('.preview-sides small').all_text_contents() == ['number · Required', 'integer · Required']
        page.get_by_text('Exact metadata JSON', exact=True).click()
        assert json.loads(page.locator('[data-field-preview] pre').inner_text()) == preview['metadata']
        assert button.is_disabled() and not page.is_checked('[data-review-consent]')
        assert len(requests) == before and page.evaluate('document.body.scrollWidth <= innerWidth')
        page.check('[data-review-consent]')
        with page.expect_request('**/adaption-review') as review:
            button.click()
        page.wait_for_selector('[data-fill-mapping]')
        assert review.value.post_data_json['prompt_sha256'] == preview['prompt_sha256']
        assert len(requests) == before + 1 and requests[-1] == adaption_review.prompt(preview['metadata'])
        assert button.is_disabled() and page.locator('[data-review-output] b').count() == 0
        assert '<b>currency</b>' in page.locator('[data-review-output]').inner_text()
        assert page.evaluate('document.body.scrollWidth <= innerWidth')
        page.click('[data-fill-mapping]')
        assert page.input_value('#semantic-transform') == 'divide_by_100'
        assert page.input_value('#semantic-old') == '/total'
        assert page.input_value('#semantic-new') == '/billing/amount_cents'
        assert page.input_value('#semantic-rationale') == ''
        assert page.is_disabled('#save-semantic') and not page.is_checked('#semantic-confirm')
        page.click('.advisor > summary')
        page.check('[data-review-consent]')
        button.click()
        page.wait_for_selector('#error')
        assert 'unsupported' in page.locator('#error').inner_text()
        assert page.input_value('#semantic-transform') == 'divide_by_100'
        assert all(not r['approved'] and r['semantic_mapping'] is None for r in app.workflow.runs.values())
        assert not errors, errors
        page.close()
        print(f'Passed mapping advice and error recovery at {width}px')
    assert len(requests) == 6

    with patch.dict('os.environ', {}, clear=True):
        page = browser.new_page(viewport={'width': 390, 'height': 860})
        page.set_default_timeout(8000)
        page.goto(url)
        page.click('#guided-examples summary')
        page.click('[data-action=response-sample]')
        page.wait_for_selector('#ready-progress[value="3"]', state='attached')
        editor = page.locator('#new-spec')
        contract = json.loads(editor.input_value())
        schema = contract['paths']['/invoice']['get']['responses']['200']['content']['application/json']['schema']
        name = '<b>markup</b>' + 'x' * 80
        schema['properties'][name] = {'type': 'string', 'description': 'hidden-description'}
        editor.evaluate('el => el.closest("details").open = true')
        editor.fill(json.dumps(contract))
        page.click('#analyze')
        page.get_by_text('View contract and source evidence', exact=True).first.click()
        page.get_by_text('Preview shared fields', exact=True).first.click()
        page.wait_for_selector('[data-field-preview][data-state=ready]')
        panel = page.locator('[data-field-preview]').first
        assert 'string · Optional' in panel.inner_text() and 'hidden-description' not in panel.inner_text()
        assert '<b>markup' in panel.inner_text() and panel.locator('b').count() == 0
        assert page.locator('[data-action=adaption-review]').count() == 0 and len(requests) == 6
        assert page.evaluate('document.body.scrollWidth <= innerWidth')
        page.close()
        print('Passed local preview without credentials at 390px')
