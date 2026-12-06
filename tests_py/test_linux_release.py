"""Actual verified-export integration, custody, backup and crash qualification."""
import contextlib
import copy
import io
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests_py')]
import test_workbench as support
from api_migration.jsonio import ContractError,canonical,digest
from api_migration.review_archive import read_archive,write_archive,validate_review
from api_migration.sealing import create_key,seal,verify_seal
from api_migration.integrations import git_handoff,sarif
from api_migration.workspace_ops import backup,restore
from api_migration.pilot import record,aggregate
from api_migration.migration_files import inventory
from api_migration.workbench import Workbench
from api_migration.workbench_store import Journal
from api_migration.release_cli import main
setUpModule=support.setUpModule
tearDownModule=support.tearDownModule


class LinuxRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if platform.system()!='Linux':raise RuntimeError('Actual Linux required; this suite never skips')
        cls.fixture=support.HTTPTests(methodName='test_static_ui_and_security_headers')
        cls.fixture.setUp();cls.addClassCleanup(cls.fixture.doCleanups)
        f=cls.fixture;run=f.analyzed();candidate,_=f.build(run);route='/api/runs/'+run['id']+'/actions'
        status,_,_=f.call(route,{'action':'approve','revision':candidate['revision'],'actor':'automated-release-qualification',
            'reviewed':True,'context_hash':candidate['candidate']['context_hash']})
        if status!=202:raise RuntimeError('Candidate approval failed')
        approved=support.wait_for(f.manager,run['id'])
        status,_,_=f.call(route,{'action':'verify','revision':approved['revision'],'actor':'automated-release-qualification'})
        if status!=202:raise RuntimeError('Verification could not start')
        cls.verified=support.wait_for(f.manager,run['id'],timeout=120)
        if cls.verified['display_outcome']!='VERIFIED_PATCH':raise RuntimeError(str(cls.verified))
        cls.archive=f.manager.export(run['id']);cls.files=read_archive(cls.archive)
        cls.key=f.base/'operator.key';cls.receipt=f.base/'receipt.json';create_key(cls.key);seal(cls.archive,cls.key,cls.receipt)
        cls.run_id=run['id']
        f.stop()  # Backup qualification requires a stopped owner.

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.base=Path(self.temp.name)

    def rewrite(self,files):
        path=self.base/'rewritten.zip';write_archive(path,files,'review-export-manifest.json','0.6');return path

    def test_actual_ci_gate(self):
        self.assertEqual(validate_review(self.archive)['outcome'],'VERIFIED_PATCH')

    def test_sarif_matches_official_schema(self):
        import jsonschema
        schema=json.loads((ROOT/'vendor/sarif/sarif-schema-2.1.0.json').read_text())
        jsonschema.validate(sarif(self.files['analysis/analysis.json']),schema)

    def test_sealed_ci_gate(self):
        self.assertEqual(verify_seal(self.archive,self.key,self.receipt)['seal'],'matched')
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['ci-check','--archive',str(self.archive),'--key',str(self.key),'--receipt',str(self.receipt)]),0)

    def test_ci_refuses_implicit_unsealed_input(self):
        with contextlib.redirect_stderr(io.StringIO()):self.assertEqual(main(['ci-check','--archive',str(self.archive)]),2)

    def test_ci_explicit_local_mode(self):
        with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(main(['ci-check','--archive',str(self.archive),'--allow-unsealed-local']),0)

    def test_different_key_rejected(self):
        key=self.base/'other.key';create_key(key)
        with self.assertRaises(ContractError):verify_seal(self.archive,key,self.receipt)

    def test_receipt_modification_rejected(self):
        value=json.loads(self.receipt.read_text());value['archive_sha256']='0'*64
        p=self.base/'receipt.json';p.write_text(json.dumps(value))
        with self.assertRaises(ContractError):verify_seal(self.archive,self.key,p)

    def test_seal_rejects_different_archive_bytes(self):
        rewritten=self.rewrite(self.files)
        self.assertNotEqual(digest(rewritten.read_bytes()),digest(self.archive.read_bytes()))
        with self.assertRaises(ContractError):verify_seal(rewritten,self.key,self.receipt)

    def test_rehashed_manifest_cannot_hide_changed_log(self):
        files=dict(self.files);name=next(n for n in files if n.startswith('verification/logs/'))
        files[name]+=b'\nchanged'
        with self.assertRaises(ContractError):validate_review(self.rewrite(files))

    def test_displayed_diff_cannot_disagree_with_candidate(self):
        files=dict(self.files);review=json.loads(files['review.json']);review['candidate']['diff']='forged diff'
        files['review.json']=canonical(review)
        with self.assertRaises(ContractError):validate_review(self.rewrite(files))

    def test_rehashed_report_cannot_turn_incomplete_into_verified(self):
        files=dict(self.files);report=json.loads(files['verification/verification.json']);report['checks'].pop()
        review=json.loads(files['review.json']);review['verification']=report
        files['verification/verification.json']=canonical(report);files['review.json']=canonical(review)
        with self.assertRaises(ContractError):validate_review(self.rewrite(files))

    def test_git_patch_applies_exact_candidate_without_touching_original(self):
        handoff=self.base/'handoff.zip';git_handoff(self.archive,handoff)
        files=read_archive(handoff,'handoff-manifest.json','0.8')
        patch=self.base/'migration.patch';patch.write_bytes(files['migration.patch'])
        checkout=self.base/'checkout';shutil.copytree(self.fixture.repo,checkout)
        env={'PATH':os.defpath,'HOME':str(self.base),'GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null'}
        command=['git','--no-optional-locks','-c','core.hooksPath=/dev/null','-c','core.fsmonitor=false','apply','-p1']
        subprocess.run(command+['--check',str(patch)],cwd=checkout,env=env,check=True,capture_output=True)
        subprocess.run(command+[str(patch)],cwd=checkout,env=env,check=True,capture_output=True)
        expected={name[len('bundle/candidate/'):]:data for name,data in self.files.items() if name.startswith('bundle/candidate/')}
        self.assertEqual(inventory(checkout),expected)
        self.assertEqual(inventory(self.fixture.repo),self.fixture.before)

    def test_backup_restore_retains_actual_verified_history(self):
        output=self.base/'backup.zip';backup(self.fixture.base/'workspace',output)
        recovered=self.base/'recovered';restore(output,recovered)
        manager=Workbench(self.fixture.repo,recovered)
        try:
            self.assertEqual(manager.view(self.run_id)['display_outcome'],'VERIFIED_PATCH')
            validate_review(manager.export(self.run_id))
        finally:manager.close()

    def test_real_process_crash_recovers_without_replaying(self):
        root=self.base/'crashed'
        code='import sys,os;sys.path.insert(0,sys.argv[1]);from api_migration.workbench_store import Journal;j=Journal(sys.argv[2]);j.create();os._exit(17)'
        result=subprocess.run([sys.executable,'-I','-c',code,str(ROOT/'src'),str(root)],capture_output=True,timeout=10)
        self.assertEqual(result.returncode,17)
        journal=Journal(root)
        try:
            rows=journal.list();self.assertEqual(len(rows),1);self.assertEqual(rows[0]['stage'],'interrupted')
            self.assertEqual(journal.get(rows[0]['id'])['data'],{})
        finally:journal.close()

    def test_pilot_record_uses_real_export_but_stays_self_reported(self):
        # Synthetic human measurements exist only in this temporary unit fixture.
        value={'schema_version':'0.8','participant_alias':'engineer-automated-fixture','consent_recorded':True,
            'review_archive_sha256':digest(self.archive.read_bytes()),'task_completed':True,'elapsed_seconds':1,
            'corrections':0,'clarity_rating':5,'failure_categories':[]}
        p=self.base/'observation.json';self.assertEqual(record(value,self.archive,p)['origin'],'self_reported_by_operator')
        self.assertEqual(aggregate([p])['status'],'SELF_REPORTED_OBSERVATIONS')


if __name__=='__main__':unittest.main(verbosity=2)
