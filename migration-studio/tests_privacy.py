"""Regression tests for the Winter public and local data-handling notices."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class PrivacyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.web = (ROOT.parent / "docs/index.html").read_text(encoding="utf-8")
        cls.local = (ROOT / "static/app.js").read_text(encoding="utf-8")

    def test_visible_before_inputs(self):
        for target in ('id="oldFile"', 'id="newFile"', 'id="oldJson"', 'id="pyFiles"', 'id="pyFolder"'):
            self.assertLess(self.web.index('id="data-choice"'), self.web.index(target))
            self.assertLess(self.web.index('id="before-files"'), self.web.index(target))
        notice = self.web.split('id="before-files"')[1].split('<details>')[0]
        for phrase in ('jsDelivr', 'non-sensitive', 'browser worker'):
            self.assertIn(phrase, notice)

    def test_setup_is_winter_specific(self):
        repo = 'https://github.com/AnanthKumar1810/api-migrant-ps04'
        branch = 'feature/winter-verification-engine'
        self.assertNotIn(repo + '#run-locally', self.web)
        self.assertIn(repo + '/tree/' + branch + '#run-locally', self.web)
        self.assertIn(repo + '/blob/' + branch + '/migration-studio/SECURITY.md', self.web)
        command = self.web.split('id="data-choice"')[1].split('<pre><code>')[1].split('</code>')[0]
        self.assertIn(command, (ROOT.parent / 'README.md').read_text(encoding='utf-8'))
        self.assertIn('--branch ' + branch, command)

    def test_public_dependencies_and_restrictions(self):
        worker = (ROOT.parent / 'docs/studio-worker.js').read_text(encoding='utf-8')
        self.assertIn("connect-src 'none'; worker-src 'self'", self.web)
        self.assertIn('https://cdn.jsdelivr.net/pyodide/v0.27.7/full/', worker)
        self.assertNotRegex(self.web + worker, r'\b(localStorage|sessionStorage|indexedDB|sendBeacon)\b')
        self.assertNotIn('data-studio="yes"', self.web)

    def test_local_storage_and_model_opt_in(self):
        notice = self.local.split('id="local-data-title"')[1].split('</section>')[0]
        for phrase in ('.state', '--state-dir', 'provider', 'snippets', 'Closing the tab'):
            self.assertIn(phrase, notice)
        self.assertLess(self.local.index('id="local-data-title"'), self.local.index('id="guided-examples"'))
        for name in ('use-model', 'model-consent'):
            control = re.search(r'<input[^>]*id="' + name + r'"[^>]*>', self.local)
            self.assertIsNotNone(control)
            self.assertNotIn('checked', control.group())

    def test_real_loopback_storage_and_restart(self):
        import json
        from urllib.request import urlopen
        from test_workflow import WorkflowTests

        class TemporaryStudio(WorkflowTests):
            pass

        TemporaryStudio.setUpClass()
        self.addCleanup(TemporaryStudio.tearDownClass)
        studio = TemporaryStudio()
        self.assertTrue(studio.base.startswith('http://127.0.0.1:'))
        with urlopen(studio.base + '/app.js', timeout=5) as response:
            self.assertIn('local-data-title', response.read().decode())
        item = studio.analyzed()
        saved = Path(studio.temp.name) / (item['id'] + '.json')
        self.assertEqual(json.loads(saved.read_text(encoding='utf-8'))['input']['files'],
                         item['input']['files'])
        TemporaryStudio.stop_server()
        TemporaryStudio.start_server()
        self.assertEqual(studio.ok('/api/runs/' + item['id'])['input'], item['input'])
