"""Independent M4 boundary checks derived from RP-004 v0.3 §§2, 5–7."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engineering.engine_input import load_engine

class M4Security(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = load_engine()
        example = ROOT / 'proposals/RP-004/v0.3/example'
        cls.archive = json.loads((example/'archive.json').read_text())
        cls.pin = (example/'archive.sha256').read_text().strip()
        cls.trust = json.loads((example/'trust_fixture.json').read_text())
        rows = cls.archive['audit']
        def ev(kind, field):
            row = next(r for r in rows if r['kind'] == kind)
            return {'content':row['body'][field], 'actor':row['actor'], 'at':row['at']}
        cls.data = {**cls.trust, 'configurations':[{'content':r['body']['content'], 'actor':r['actor'], 'at':r['at']} for r in rows if r['kind']=='CONFIG_REGISTER'], 'plan':ev('PLAN_FREEZE','plan'), 'case':ev('CASE_LOCK','case'), 'evaluation':{'actor':next(r for r in rows if r['kind']=='EVALUATE')['actor'], 'at':next(r for r in rows if r['kind']=='EVALUATE')['at']}}

    def test_exact_json_and_shape(self):
        parse = self.engine.parse
        self.assertEqual(parse('{"x":1,"fraction":"1/3"}'), {'x':1,'fraction':'1/3'})
        for raw in ('{"x":1,"x":2}', '{"x":0.5}', '{"x":NaN}', '{"x":Infinity}', '{"x":-Infinity}', '['*21+'0'+']'*21, '{"x":'+str(2**512)+'}'):
            with self.subTest(raw=raw[:50]), self.assertRaises((ValueError, RecursionError)):
                parse(raw)

    def test_roles_and_archive_trust(self):
        m=self.engine
        restored=m.restore_archive(self.archive,self.pin,**self.trust)
        self.assertTrue(restored.audit.export())
        modified=copy.deepcopy(self.archive)
        modified['audit'][0]['actor']='forged'
        with self.assertRaises(ValueError): m.restore_archive(modified,self.pin,**self.trust)
        bad=copy.deepcopy(self.trust)
        bad['roles']={}
        with self.assertRaises((ValueError,KeyError)): m.restore_archive(self.archive,self.pin,**bad)

    def test_archive_restoration_in_fresh_process(self):
        source = '''from pathlib import Path
import json
from engineering.engine_input import load_engine
p=Path("proposals/RP-004/v0.3/example")
m=load_engine()
e=m.restore_archive(json.loads((p/"archive.json").read_text(encoding="utf-8")),(p/"archive.sha256").read_text().strip(),**json.loads((p/"trust_fixture.json").read_text(encoding="utf-8")))
print(len(e.audit.export()))
'''
        run=subprocess.run([sys.executable,'-c',source],cwd=ROOT,capture_output=True,text=True)
        self.assertEqual(run.returncode,0,run.stderr)
        self.assertEqual(int(run.stdout),len(self.archive['audit']))

    def test_configuration_scope_version_and_roles(self):
        m=self.engine
        e=m.Engine(**self.trust)
        first=self.data['configurations'][0]
        config=first['content']
        with self.assertRaisesRegex(ValueError,'actor lacks config_approver'):
            e.registry.register(config,'r1',first['at'])
        self.assertEqual(len(e.audit.export()),0)
        for entry in self.data['configurations']:
            e.registry.register(entry['content'],entry['actor'],entry['at'])
        with self.assertRaisesRegex(ValueError,'immutable version'):
            e.registry.register(config,first['actor'],first['at'])
        plan=copy.deepcopy(self.data['plan']['content'])
        plan['organization_id']='unrelated-org'
        before=len(e.audit.export())
        with self.assertRaisesRegex(ValueError,'outside case organization scope'):
            e.freeze_plan(plan,self.data['plan']['actor'],self.data['plan']['at'])
        self.assertEqual(len(e.audit.export()),before)
        with self.assertRaisesRegex(ValueError,'actor lacks case_locker'):
            e.freeze_plan(self.data['plan']['content'],'r1',self.data['plan']['at'])

    def test_permission_revocation_and_actor_isolation(self):
        e=self.engine.Engine(**self.trust)
        grant={'id':'g1','dataset':'logs','person':'r1','purpose':'analysis','fields':['x'],
               'start':'2026-01-01T00:00:00Z','end':'2026-02-01T00:00:00Z',
               'basis':'example authority','commitment':'WILL_GRANT_AT_OR_BEFORE_ISSUANCE'}
        req={k:grant[k] for k in ('id','dataset','person','purpose','fields','start','end')}
        req['id']='req1'; req['grant_id']='g1'
        t0='2026-01-01T00:00:00Z'; t1='2026-01-02T00:00:00Z'; t2='2026-01-03T00:00:00Z'
        with self.assertRaisesRegex(ValueError,'no dataset authority'):
            e.permissions.plan(grant,'dataB',t0)
        e.permissions.plan(grant,'dataA',t0)
        self.assertTrue(e.permissions.ready([req],t0,provisional=True))
        self.assertFalse(e.permissions.ready([req],t0))
        with self.assertRaisesRegex(ValueError,'wrong grant authority'):
            e.permissions.sign('g1','dataB',t1)
        e.permissions.sign('g1','dataA',t1)
        self.assertTrue(e.permissions.ready([req],t1))
        with self.assertRaisesRegex(ValueError,'invalid revocation'):
            e.permissions.revoke('g1','dataB',t2)
        e.permissions.revoke('g1','dataA',t2)
        self.assertFalse(e.permissions.ready([req],t2))
        self.assertFalse(e.permissions.ready([req],t2,provisional=True))

    def test_unauthorized_evaluation_is_error_not_g1_e(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp); source=d/'input.json'; out=d/'archive.json'
            bad=copy.deepcopy(self.data)
            bad['evaluation']['actor']='locker'
            source.write_text(json.dumps(bad),encoding='utf-8')
            run=subprocess.run([sys.executable,'-m','engineering','engine','--input',str(source),'--out',str(out)],cwd=ROOT,capture_output=True)
            self.assertNotEqual(run.returncode,0)
            self.assertIn(b'actor lacks reviewer',run.stderr)
            self.assertFalse(out.exists())

    def test_cli_rejects_without_creating_or_overwriting(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp); source=d/'source'; out=d/'out'; target=d/'target'
            cmd=[sys.executable,'-m','engineering','engine','--input',str(source),'--out',str(out)]
            valid=json.dumps(self.data).encode()
            for payload in [b'{"x":1,"x":2}', b'{"x":1e0}', b'['*21+b'0'+b']'*21, b' '*4_000_001, b'\xff']:
                source.write_bytes(payload)
                run=subprocess.run(cmd,cwd=ROOT,capture_output=True)
                self.assertNotEqual(run.returncode,0); self.assertFalse(out.exists())
                out.write_bytes(b'preserve')
                run=subprocess.run(cmd,cwd=ROOT,capture_output=True)
                self.assertNotEqual(run.returncode,0); self.assertEqual(out.read_bytes(),b'preserve')
                out.unlink()
            source.write_bytes(valid)
            run=subprocess.run(cmd,cwd=ROOT,capture_output=True)
            self.assertEqual(run.returncode,0,run.stderr)
            output=json.loads(out.read_text())
            self.assertEqual(output['archive'],self.archive)
            self.assertEqual(output['archive_sha256'],self.pin)
            out.unlink(); target.write_bytes(b'preserve')
            try: out.symlink_to(target)
            except OSError: self.skipTest('symlink unavailable')
            run=subprocess.run(cmd,cwd=ROOT,capture_output=True)
            self.assertNotEqual(run.returncode,0)
            self.assertEqual(target.read_bytes(),b'preserve')

if __name__ == '__main__': unittest.main(verbosity=2)
