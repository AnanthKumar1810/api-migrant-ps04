"""Portable archive, operations, privacy and pilot-contract regressions."""
import copy
import json
import os
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from api_migration.jsonio import ContractError,canonical,digest
from api_migration.review_archive import read_archive,write_archive,validate_review
from api_migration.workbench_store import Journal,Conflict
from api_migration.workspace_ops import backup,restore
from api_migration.sealing import create_key,read_key
from api_migration.pilot import aggregate,validate_observation
from api_migration.analysis import analyze
from api_migration.integrations import sarif
from api_migration.workbench import Workbench


class Temporary(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.base=Path(self.temp.name)


class ArchiveTests(Temporary):
    def archive(self,files):
        target=self.base/'sample.zip'
        with zipfile.ZipFile(target,'w') as z:
            for name,data in files:z.writestr(name,data)
        return target

    def test_roundtrip(self):
        p=self.base/'valid.zip';write_archive(p,{'a.txt':b'hello'},'manifest.json','0.8')
        self.assertEqual(read_archive(p,'manifest.json','0.8'),{'a.txt':b'hello'})
        if os.name=='posix':self.assertEqual(p.stat().st_mode & 0o777,0o600)

    def test_never_overwrites_output(self):
        p=self.base/'valid.zip';p.write_bytes(b'existing')
        with self.assertRaises(FileExistsError):write_archive(p,{},'manifest.json','0.8')
        self.assertEqual(p.read_bytes(),b'existing')

    def test_traversal(self):
        with self.assertRaises(ContractError):read_archive(self.archive([('../escape',b'x')]))

    def test_path_complexity_is_bounded(self):
        with self.assertRaises(ContractError):read_archive(self.archive([('a/'*33+'file',b'x')]))

    def test_case_collisions(self):
        with self.assertRaises(ContractError):read_archive(self.archive([('A.txt',b'a'),('a.txt',b'b')]))

    def test_case_colliding_directories(self):
        with self.assertRaises(ContractError):read_archive(self.archive([('A/one',b'a'),('a/two',b'b')]))

    def test_portable_reserved_names(self):
        for name in ['CON.txt','folder/NUL','file.','folder/COM1.txt']:
            with self.subTest(path=name):
                with self.assertRaises(ContractError):read_archive(self.archive([(name,b'a')]))

    def test_file_directory_collision(self):
        with self.assertRaises(ContractError):read_archive(self.archive([('file',b'a'),('file/child',b'b')]))

    def test_symlink(self):
        info=zipfile.ZipInfo('escape');info.create_system=3;info.external_attr=0o120777<<16
        with self.assertRaises(ContractError):read_archive(self.archive([(info,b'/private')]))

    def test_non_regular_entry(self):
        info=zipfile.ZipInfo('pipe');info.create_system=3;info.external_attr=0o010600<<16
        with self.assertRaises(ContractError):read_archive(self.archive([(info,b'')]))

    def test_missing_manifest(self):
        with self.assertRaises(ContractError):read_archive(self.archive([('file',b'a')]))

    def test_manifest_does_not_replace_semantic_gate(self):
        p=self.base/'forged.zip';write_archive(p,{'review.json':b'{"display_outcome":"VERIFIED_PATCH"}'},'review-export-manifest.json','0.6')
        with self.assertRaises(ContractError):validate_review(p)

    def test_bad_zip_is_actionable(self):
        p=self.base/'bad.zip';p.write_bytes(b'not a zip')
        with self.assertRaisesRegex(ContractError,'ZIP'):read_archive(p)

    def test_data_substitution(self):
        manifest={'schema_version':'0.6','files':[{'path':'file','bytes':1,'sha256':digest(b'a')}]}
        with self.assertRaises(ContractError):read_archive(self.archive([('file',b'b'),('review-export-manifest.json',canonical(manifest))]))


class OperationsTests(Temporary):
    def workspace(self):
        root=self.base/'workspace';j=Journal(root);run=j.create();j.finish(run,'analyzing','failed',error='first-party recovery exercise');j.close()
        (root/'evidence.txt').write_bytes(b'private evidence');return root,run

    def test_backup_restore_preserves_journal_and_files(self):
        root,run=self.workspace();archive=self.base/'backup.zip';backup(root,archive)
        restored=self.base/'restored';restore(archive,restored)
        if os.name=='posix':self.assertEqual(restored.stat().st_mode & 0o777,0o700)
        self.assertEqual((restored/'evidence.txt').read_bytes(),b'private evidence')
        journal=Journal(restored)
        try:self.assertEqual(journal.get(run)['error'],'first-party recovery exercise')
        finally:journal.close()

    def test_backup_refuses_live_owner(self):
        root,_=self.workspace();j=Journal(root)
        try:
            with self.assertRaises(Conflict):backup(root,self.base/'backup.zip')
        finally:j.close()

    def test_restore_never_overwrites(self):
        root,_=self.workspace();p=self.base/'backup.zip';backup(root,p)
        with self.assertRaises(ContractError):restore(p,root)
        self.assertEqual((root/'evidence.txt').read_bytes(),b'private evidence')

    def test_backup_output_cannot_be_inside_workspace(self):
        root,_=self.workspace()
        with self.assertRaises(ContractError):backup(root,root/'backup.zip')

    def test_restore_rejects_forged_database(self):
        p=self.base/'bad.zip';write_archive(p,{'review.sqlite':b'fake'},'workspace-backup-manifest.json','0.8')
        with self.assertRaises(ContractError):restore(p,self.base/'restored')
        self.assertFalse((self.base/'restored').exists())

    def test_corrupt_journal_releases_lock(self):
        root=self.base/'corrupt';root.mkdir();(root/'review.sqlite').write_bytes(b'bad database')
        for _ in range(2):
            with self.assertRaisesRegex(ContractError,'journal'):Journal(root)

    def test_workspace_is_bound_to_registered_repository(self):
        first=self.base/'first';second=self.base/'second';first.mkdir();second.mkdir()
        Workbench(first,self.base/'workspace').close()
        with self.assertRaisesRegex(Conflict,'another registered repository'):Workbench(second,self.base/'workspace')
        Workbench(first,self.base/'workspace').close()


class KeyTests(Temporary):
    def test_key_is_secret_and_exclusive(self):
        p=self.base/'operator.key';value=create_key(p)
        self.assertNotIn(read_key(p).hex(),json.dumps(value));self.assertEqual(len(read_key(p)),32)
        with self.assertRaises(FileExistsError):create_key(p)

    def test_bad_key_length(self):
        p=self.base/'bad.key';p.write_bytes(b'short')
        with self.assertRaises(ContractError):read_key(p)

    def test_linked_key_is_rejected(self):
        p=self.base/'operator.key';create_key(p);link=self.base/'link.key'
        os.link(p,link)
        with self.assertRaises(ContractError):read_key(link)

    def test_posix_group_permissions_are_rejected(self):
        p=self.base/'operator.key';create_key(p)
        if os.name=='posix':
            p.chmod(0o640)
            with self.assertRaises(ContractError):read_key(p)
        else:self.assertEqual(len(read_key(p)),32)


class PilotTests(Temporary):
    def value(self):
        return {'schema_version':'0.8','participant_alias':'engineer-example','consent_recorded':True,
            'review_archive_sha256':'a'*64,'task_completed':True,'elapsed_seconds':100,'corrections':0,
            'clarity_rating':4,'failure_categories':[]}

    def test_empty_report_never_invents_participants(self):
        value=aggregate([]);self.assertEqual(value['status'],'NOT_STARTED');self.assertIsNone(value['completion_rate'])

    def test_valid_self_report(self):self.assertEqual(validate_observation(self.value()),self.value())

    def test_failed_setup_can_be_recorded_without_export(self):
        from api_migration.pilot import record
        value=self.value();value['task_completed']=False;value['review_archive_sha256']=None;value['failure_categories']=['setup']
        path=self.base/'failed.json';record(value,None,path)
        self.assertEqual(aggregate([path])['completion_rate'],0)

    def test_requires_recorded_consent(self):
        value=self.value();value['consent_recorded']=False
        with self.assertRaises(ContractError):validate_observation(value)

    def test_booleans_are_not_durations(self):
        value=self.value();value['elapsed_seconds']=True
        with self.assertRaises(ContractError):validate_observation(value)

    def test_no_names_or_extra_personal_data(self):
        value=self.value();value['email']='someone@example.invalid'
        with self.assertRaises(ContractError):validate_observation(value)

    def test_duplicate_records_are_not_more_participants(self):
        a=self.base/'a.json';b=self.base/'b.json';a.write_text(json.dumps(self.value()));b.write_bytes(a.read_bytes())
        with self.assertRaises(ContractError):aggregate([a,b])

    def test_unknown_categories_rejected(self):
        value=self.value();value['failure_categories']=['unknown']
        with self.assertRaises(ContractError):validate_observation(value)


class SarifTests(Temporary):
    def test_relative_locations_without_source_snippets_or_absolute_roots(self):
        report=analyze(ROOT/'examples/request-rename-repo',self.base/'analysis')
        raw=(self.base/'analysis/analysis.json').read_bytes();value=sarif(raw)
        self.assertEqual(value['version'],'2.1.0');self.assertTrue(value['runs'][0]['results'])
        text=json.dumps(value)
        self.assertNotIn('internal label',text);self.assertNotIn(str(ROOT),text)
        self.assertNotIn('"snippet":',text);self.assertNotIn('VERIFIED_PATCH',text)
        for result in value['runs'][0]['results']:
            for loc in result.get('locations',[]):self.assertFalse(loc['physicalLocation']['artifactLocation']['uri'].startswith('/'))


class SourcePrivacyTests(Temporary):
    def test_nested_credentials_are_rejected_before_copy(self):
        from api_migration.source_privacy import check_source
        for name in ['config/.env','config/production.key','config/id_ed25519']:
            with self.subTest(path=name):
                with self.assertRaises(ContractError):check_source({name:b'not printed'})

    def test_private_key_marker_is_rejected(self):
        from api_migration.source_privacy import check_source
        with self.assertRaises(ContractError):check_source({'config/tls.txt':b'-----BEGIN PRIVATE KEY-----'})

    def test_workbench_does_not_copy_detected_secret(self):
        import time
        repo=self.base/'repo';shutil.copytree(ROOT/'examples/request-rename-repo',repo)
        (repo/'config').mkdir();(repo/'config/.env').write_bytes(b'EXAMPLE_SECRET=fixture')
        manager=Workbench(repo,self.base/'workspace')
        try:
            run=manager.new_run();deadline=time.monotonic()+5
            while manager.store.get(run['id'])['stage']=='analyzing' and time.monotonic()<deadline:time.sleep(.01)
            self.assertEqual(manager.store.get(run['id'])['stage'],'failed')
            self.assertFalse((self.base/'workspace/runs'/run['id']/'source').exists())
        finally:manager.close()


if __name__=='__main__':unittest.main(verbosity=2)
