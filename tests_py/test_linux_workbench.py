"""Actual HTTP review workflow through isolated verification; Linux required."""
import json
import platform
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests_py')]
import test_workbench as support
from api_migration.workbench import check_review_export
from api_migration.migration_files import inventory


class LinuxWorkbench(unittest.TestCase):
    def test_actual_http_review_verification_and_export(self):
        self.assertEqual(platform.system(),'Linux','Actual Linux is required, never skip')
        support.setUpModule()
        self.addCleanup(support.tearDownModule)
        fixture=support.HTTPTests(methodName='test_static_ui_and_security_headers')
        fixture.setUp();self.addCleanup(fixture.doCleanups)
        run=fixture.analyzed();candidate,_=fixture.build(run)
        route='/api/runs/'+run['id']+'/actions'
        status,_,_=fixture.call(route,{'action':'approve','revision':candidate['revision'],'actor':'Linux API reviewer',
            'reviewed':True,'context_hash':candidate['candidate']['context_hash']})
        self.assertEqual(status,202)
        approved=support.wait_for(fixture.manager,run['id'])
        self.assertEqual(approved['stage'],'approved')
        status,_,_=fixture.call(route,{'action':'verify','revision':approved['revision'],'actor':'Linux API reviewer'})
        self.assertEqual(status,202)
        verified=support.wait_for(fixture.manager,run['id'],timeout=120)
        self.assertEqual(verified['stage'],'completed',verified)
        self.assertEqual(verified['display_outcome'],'VERIFIED_PATCH',verified)
        self.assertEqual(len(verified['verification']['checks']),6)
        status,data,_=fixture.call('/api/runs/'+run['id']+'/export')
        self.assertEqual(status,200)
        path=fixture.base/'review.zip';path.write_bytes(data);check_review_export(path)
        self.assertEqual(inventory(fixture.repo),fixture.before)


if __name__=='__main__':unittest.main(verbosity=2)
