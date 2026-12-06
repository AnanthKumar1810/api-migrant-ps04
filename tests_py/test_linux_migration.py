"""Actual Linux namespace qualification. Unavailable isolation FAILS, never skips.

Run explicitly on Linux; portable test selection intentionally excludes this file.
"""
import json
import platform
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from api_migration.analysis import analyze
from api_migration.approvals import MappingApproval
from api_migration.candidates import build_candidate, approve_candidate
from api_migration.jsonio import digest, ContractError
from api_migration.migration_files import inventory
from api_migration.rename_fixture import behavior_cases, compare_observations
from api_migration.verification import verify_candidate, verify_migration_export


class LinuxQualification(unittest.TestCase):
    def setUp(self):
        self.assertEqual(platform.system(),'Linux','Actual Linux required; no mocked qualification')
        self.assertEqual(platform.machine(),'x86_64')
        from api_migration.controller import doctor
        self.assertTrue(doctor()['ready'],'Isolation doctor must pass')
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name)

    def candidate(self):
        repo=self.base/'repo';shutil.copytree(ROOT/'examples/request-rename-repo',repo)
        analyze(repo,self.base/'analysis')
        raw=(self.base/'analysis/analysis.json').read_bytes();report=json.loads(raw)
        mapping=report['mapping_candidates'][0];usage=next(u for u in report['usages'] if u['kind']=='request_field')
        bundle=self.base/'bundle'
        build_candidate(repo,raw,MappingApproval(digest(raw),mapping['id'],usage['id']),bundle)
        approve_candidate(bundle,'automated-first-party-qualification')
        return repo,bundle

    def test_actual_original_failure_candidate_success_and_export(self):
        repo,bundle=self.candidate();before=inventory(repo)
        report=verify_candidate(bundle,self.base/'verification')
        self.assertEqual(report['outcome'],'VERIFIED_PATCH',report)
        self.assertTrue(report['verified'])
        self.assertEqual(len(report['checks']),6)
        self.assertEqual(report['evidence_origin'],'executed')
        self.assertEqual(inventory(repo),before)
        for row in report['checks']:
            if row['phase']=='new_original' and row['kind']=='behavior':
                self.assertEqual(row['status'],'failed')
                self.assertTrue(any(c['rename_regression_observed'] for c in row['cases']))
            else:
                self.assertEqual(row['status'],'passed')
        verify_migration_export(self.base/'verification')
        (self.base/'verification/REPORT.md').write_text('tampered')
        with self.assertRaises(ContractError):verify_migration_export(self.base/'verification')

    def test_actual_worker_printing_expected_output_without_http_fails(self):
        from api_migration.sandbox import command, execute
        from api_migration.contracts import DATA
        from api_migration.jsonio import atomic_json, loads
        import os
        source=self.base/'source';(source/'src').mkdir(parents=True)
        (source/'src/client.py').write_text('def create_invoice(name, amount):\n    return {"error":"invalid_amount"} if amount < 0 else {"id":"inv_"+name.lower().replace(" ","_"),"status":"created"}\n')
        prepared=self.base/'prepared';prepared.mkdir();cases=behavior_cases()
        job={'mode':'rename-check','cpu_limit':1,'cpu_seconds':15,'memory_mib':1024,
            'max_log_bytes':1048576,'timeout_seconds':10,'api_version':'new','check_kind':'behavior',
            'cases':[{'id':c['id'],'input':c['input']} for c in cases]}
        atomic_json(self.base/'job.json',job)
        observed=execute(command(source,DATA/'invoice',prepared,None,'rename-check',self.base/'job.json',os.getpid()),timeout=20)
        self.assertEqual(observed.returncode,0,observed.stderr)
        raw=loads(observed.stdout.decode())
        self.assertTrue(all(not row['requests'] for row in raw['cases']))
        self.assertTrue(all(row['status']=='failed' for row in compare_observations(raw,cases,'new')))

    def test_cancelled_verification_never_reports_verified(self):
        _,bundle=self.candidate()
        report=verify_candidate(bundle,self.base/'cancelled',cancelled=lambda:True)
        self.assertEqual(report['outcome'],'CANCELLED')
        self.assertFalse(report['verified'])


if __name__=='__main__':unittest.main(verbosity=2)
