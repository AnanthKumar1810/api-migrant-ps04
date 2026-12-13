"""Exercise raw contracts in Chromium with a disposable local server."""
import json
import shutil
import sys
from playwright.sync_api import sync_playwright, expect


def check(page, side, upload):
    editor = page.locator(f'#{side}-spec')
    original = editor.input_value()
    # The second spelling is an escaped equivalent of "paths".
    duplicate = r'{"pa\u0074hs":{},' + original.lstrip()[1:]
    if upload:
        page.set_input_files(f'#{side}-file', dict(name='duplicate.json',
                             mimeType='application/json', buffer=duplicate.encode()))
        expect(editor).to_have_value(duplicate)
    else:
        editor.evaluate('el => el.closest("details").open = true')
        editor.fill(duplicate)
    with page.expect_response('**/api/analyze') as result:
        page.click('#analyze')
    assert result.value.status == 400, result.value.text()
    expect(page.locator('#error')).to_contain_text(f'{side}_spec: Duplicate JSON')
    expect(editor).to_be_focused()
    expect(editor).to_have_value(duplicate)
    editor.fill(original)


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which('chromium'))
    page = browser.new_page()
    page.goto(sys.argv[1])
    page.click('#guided-examples summary')
    page.click('[data-action=sample]')
    page.wait_for_selector('#ready-progress[value="3"]', state='attached')
    check(page, 'old', False)
    check(page, 'new', True)
    with page.expect_response('**/api/analyze') as analysis:
        page.click('#analyze')
    assert analysis.value.ok, analysis.value.text()
    assert json.loads(analysis.value.text())['input']['old_spec']['openapi'].startswith('3.0.')
    page.wait_for_selector('#steps [data-step=impact][aria-current]')
    print('Passed duplicate-key editor, upload and recovery checks.')
    browser.close()
