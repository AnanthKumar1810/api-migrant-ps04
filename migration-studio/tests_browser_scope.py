"""Exercise the shipped worker's first-party Python modules without a CDN."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT.parent / 'docs'
HTML = (PUBLIC / 'index.html').read_text(encoding='utf8')
WORKER = (PUBLIC / 'studio-worker.js').read_text(encoding='utf8')


class BrowserScopeTests(unittest.TestCase):
    def test_baseline_is_visible_and_opens_existing_dialog(self):
        card = HTML.split('<section id="django-baseline"')[1].split('</section>')[0]
        for phrase in ('data-open', 'aria-controls="atlas"', '115 Python files', 'Pre-Winter', 'Read-only'):
            self.assertIn(phrase, card)
        self.assertIn("document.querySelectorAll('[data-open]')", HTML)
        self.assertIn('<dialog id="atlas"', HTML)
        self.assertIn('anchor.before(host)', HTML)
        self.assertLess(HTML.index('id="django-baseline"'), HTML.index('id="oldFile"'))

    def test_browser_boundaries_and_filtered_zip(self):
        modules = json.loads(re.search(r'^const modules=(.*);$', WORKER, re.M)[1])
        bootstrap = json.loads(next(line.strip()[len('py.runPython('):-2] for line in WORKER.splitlines() if line.strip().startswith('py.runPython(')))
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            for name, src in modules.items():
                self.assertTrue(name.isidentifier())
                (base / (name + '.py')).write_text(src, encoding='utf8')
            (base / 'sample.json').write_bytes((ROOT / 'fixtures/sample.json').read_bytes())
            checks = """
sample = json.load(open('sample.json', encoding='utf8'))
req = dict(action='analyze', old_spec=json.dumps(sample['old_spec']), new_spec=json.dumps(sample['new_spec']))
files = sample['files'][:1] + [dict(path=f'm{i}.py', content='#'+('a'*10000)) for i in range(99)]
size = sum(len(f['content'].encode()) for f in files)
files[-1]['content'] += 'a' * (1048576 - size)
assert task(dict(req,files=files))['findings']
assert len(files)==100
for bad in [files+[dict(path='extra.py',content='')], files[:-1]+[dict(path='x.py',content=files[-1]['content']+'!')]]:
    try: task(dict(req,files=bad))
    except engine.EngineError as exc: assert '100 Python' in str(exc) or '1 MiB' in str(exc)
    else: raise AssertionError('over limit accepted')
buf=io.BytesIO()
with zipfile.ZipFile(buf,'w') as z:
    for path in ['.git/a.py','__pycache__/b.py','app/venv/d.py','node_modules/f.py','foo.md','app/ok.py']:
        z.writestr(path,'pass')
assert unpack(base64.b64encode(buf.getvalue())) == [dict(path='app/ok.py', content='pass')]
"""
            run = subprocess.run([sys.executable, '-I', '-c', "import sys;sys.path.insert(0,'.')\n" + bootstrap + checks],
                                 cwd=base, capture_output=True, text=True, timeout=30)
            self.assertEqual(run.returncode, 0, run.stderr)

    def test_ui_and_worker_version(self):
        self.assertIn('./studio-worker.js?v=2', HTML)
        self.assertIn('list.length>100||', HTML)
        self.assertIn('bytes(f.content),0)>1048576', HTML)
