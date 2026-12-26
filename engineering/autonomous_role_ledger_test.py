"""Pure engineering fixtures for independent V2 accounting and compatibility."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import sqlite3
import unittest
from engineering.autonomous_admission import ROLES
from engineering.autonomous_research import LedgerError, ResearchLedger, _MAX_INT, _SECOND as NS
from engineering.autonomous_role_ledger import RoleResearchLedger

AUTH=b'fixture authority only'

class RoleLedgerTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup);self.path=Path(tmp.name)/'v2.sqlite'
        self.ledger,self.head=RoleResearchLedger.create(self.path,batch='fixture',budget_seconds=60,role_caps={r:10 for r in ROLES},authority=AUTH,global_exit_ns=100*NS)

    def args(self,role='execution',run='run-a',e=5,n=3,d=2,**kw):
        return dict(dict(run=run,role=role,session='session-'+role,lane='lane-'+role,reserve_seconds=e,factor_numerator=n,factor_denominator=d,factor_original=('factor '+role).encode()),**kw)

    def reserve(self,**kwargs):
        args=self.args(**kwargs);receipt=self.ledger.reserve_manifest(self.head,**args);self.head=self.ledger.reserve(self.head,factor_receipt=receipt,**args);return args,receipt

    def start(self,run='run-a',started=0,original=b'start a'):
        receipt=self.ledger.start_manifest(self.head,run=run,started_ns=started,original=original);self.head=self.ledger.start(self.head,run=run,started_ns=started,original=original,receipt=receipt);return receipt

    def settle(self,run='run-a',finished=2*NS+1,intervals=None,kind='observed',original=b'meter a',outcome='settled'):
        kw=dict(run=run,finished_ns=finished,intervals=[[0,finished]] if intervals is None else intervals,meter_kind=kind,original=original,outcome=outcome);receipt=self.ledger.meter_manifest(self.head,**kw);self.head=self.ledger.settle(self.head,receipt=receipt,**kw);return receipt

    def status(self):return self.ledger.status(self.head)

    def test_weighted_ceil_and_independent_original_replay(self):
        args,factor=self.reserve();start=self.start();meter=self.settle();s=self.status();self.assertEqual(s['charged_seconds'],4);self.assertEqual(s['observed_window_charge_seconds'],4);self.assertEqual(s['upper_bound_charge_seconds'],0);self.assertEqual(s['roles']['execution']['charged'],4);self.assertEqual(s['held_seconds'],0)
        proof=self.ledger.verify_run(self.head,run='run-a',authority=AUTH,factor_original=args['factor_original'],factor_receipt=factor,start_original=b'start a',start_receipt=start,meter_original=b'meter a',meter_receipt=meter)
        self.assertTrue(proof['source_bytes_match']);self.assertFalse(proof['factor_verified']);self.assertFalse(s['dispatch_authorized']);self.assertFalse(s['scientific_acceptance'])
        with self.assertRaises(LedgerError):self.ledger.verify_run(self.head,run='run-a',authority=AUTH,factor_original=b'wrong',factor_receipt=factor,start_original=b'start a',start_receipt=start,meter_original=b'meter a',meter_receipt=meter)

    def test_role_limit_and_total_caps(self):
        with self.assertRaises(LedgerError):self.reserve(e=11)
        for i,role in enumerate(sorted(ROLES)):self.reserve(role=role,run=f'r{i}',e=10)
        self.assertEqual(self.status()['held_seconds'],60);self.assertEqual(self.status()['available_seconds'],0)
        with self.assertRaises(LedgerError):self.reserve(run='overflow')

    def test_cross_role_concurrent_atomic_reservation(self):
        # Each connection uses the same independently retained prior Anchor.
        prior=self.head;barrier=threading.Barrier(2)
        args=[self.args(role=r,run=f'r{i}',e=10) for i,r in enumerate(('execution','evidence'))]
        receipts=[self.ledger.reserve_manifest(prior,**a) for a in args]
        def task(i):
            barrier.wait()
            try:return RoleResearchLedger(self.path).reserve(prior,factor_receipt=receipts[i],**args[i])
            except LedgerError:return None
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(task,range(2)))
        self.assertEqual(sum(x is not None for x in results),1);self.head=next(x for x in results if x is not None);self.assertEqual(self.status()['held_seconds'],10)
        self.reserve(role='mathematics',run='new',e=10);self.assertEqual(self.status()['held_seconds'],20)

    def test_same_role_concurrent_overreservation(self):
        prior=self.head;barrier=threading.Barrier(2);args=[self.args(run=f'r{i}',e=8) for i in range(2)];receipts=[self.ledger.reserve_manifest(prior,**a) for a in args]
        def task(i):
            barrier.wait()
            try:return RoleResearchLedger(self.path).reserve(prior,factor_receipt=receipts[i],**args[i])
            except LedgerError:return None
        with ThreadPoolExecutor(max_workers=2) as pool:result=list(pool.map(task,range(2)))
        self.assertEqual(sum(x is not None for x in result),1);self.head=next(x for x in result if x is not None)
        with self.assertRaises(LedgerError):self.reserve(run='other',e=8)
        self.assertEqual(self.status()['held_seconds'],8)

    def test_invalid_factors_and_integer_types(self):
        for n,d in ((0,1),(1,0),(-1,2),(2,2),(True,1),(1.0,2),(_MAX_INT+1,1)):
            with self.subTest(n=n,d=d),self.assertRaises(LedgerError):self.reserve(n=n,d=d)
        for e in (0,-1,True,1.0,_MAX_INT+1):
            with self.subTest(e=e),self.assertRaises(LedgerError):self.reserve(e=e)

    def test_run_id_alias_rejected_even_after_terminal(self):
        self.reserve();self.head=self.ledger.transition(self.head,run='run-a',action='cancel')
        with self.assertRaises(LedgerError):self.reserve(run='RUN-A')

    def test_same_role_reuses_exact_locked_factor_legitimately(self):
        self.reserve();self.start();self.settle(finished=NS)
        self.reserve(run='next');self.start(run='next',started=NS,original=b'new start')
        self.settle(run='next',finished=2*NS,intervals=[[NS,2*NS]],original=b'new meter')
        self.assertEqual(self.status()['roles']['execution']['charged'],4)

    def test_cross_category_original_digest_reuse_rejected(self):
        self.reserve()
        with self.assertRaises(LedgerError):self.start(original=b'factor execution')
        self.start()
        with self.assertRaises(LedgerError):self.reserve(role='evidence',run='other',factor_original=b'start a')
        for raw in (b'start a',b'factor execution'):
            with self.assertRaises(LedgerError):self.settle(original=raw)
        self.settle(finished=NS)
        with self.assertRaises(LedgerError):self.reserve(role='evidence',run='other',factor_original=b'meter a')
        self.reserve(run='next')
        with self.assertRaises(LedgerError):self.start(run='next',started=NS,original=b'meter a')

    def test_factor_receipt_wrong_original_factor_and_replay(self):
        a=self.args();receipt=self.ledger.reserve_manifest(self.head,**a)
        for b in (dict(a,factor_numerator=5),dict(a,factor_original=b'other'),dict(a,run='other')):
            with self.assertRaises(LedgerError):self.ledger.reserve(self.head,factor_receipt=receipt,**b)
        self.head=self.ledger.reserve(self.head,factor_receipt=receipt,**a)
        with self.assertRaises(LedgerError):self.ledger.reserve(self.head,factor_receipt=receipt,**a)

    def test_cross_role_alias_and_factor_proof_reuse(self):
        self.reserve()
        for kw in ({'session':'SESSION-EXECUTION'},{'lane':'LANE-EXECUTION'},{'factor_original':b'factor execution'}):
            with self.assertRaises(LedgerError):self.reserve(role='evidence',run='other',**kw)

    def test_cancel_releases_only_unstarted_and_binding_stays(self):
        self.reserve();self.head=self.ledger.transition(self.head,run='run-a',action='cancel');self.assertEqual(self.status()['held_seconds'],0)
        with self.assertRaises(LedgerError):self.reserve(run='b',session='other')
        self.reserve(run='b');self.start(run='b');
        with self.assertRaises(LedgerError):self.ledger.transition(self.head,run='b',action='cancel')

    def test_unknown_remains_reserved_and_cannot_cancel(self):
        self.reserve();self.start();self.head=self.ledger.transition(self.head,run='run-a',action='unknown');s=self.status();self.assertEqual(s['held_seconds'],5);self.assertEqual(s['runs']['run-a']['status'],'unknown');self.assertTrue(s['blocked']);self.assertEqual(s['available_for_new_reservation_seconds'],0)
        with self.assertRaises(LedgerError):self.ledger.transition(self.head,run='run-a',action='cancel')
        with self.assertRaises(LedgerError):self.reserve(run='other')
        with self.assertRaises(LedgerError):self.reserve(role='evidence',run='other')
        self.settle();self.assertEqual(self.status()['held_seconds'],0);self.assertFalse(self.status()['blocked'])

    def test_start_receipt_binds_factor_and_deadline(self):
        self.reserve();receipt=self.ledger.start_manifest(self.head,run='run-a',started_ns=0,original=b'start')
        with self.assertRaises(LedgerError):self.ledger.start(self.head,run='run-a',started_ns=NS,original=b'start',receipt=receipt)
        self.head=self.ledger.start(self.head,run='run-a',started_ns=0,original=b'start',receipt=receipt)
        self.assertEqual(self.status()['runs']['run-a']['deadline_ns'],3*NS)

    def test_global_deadline_and_no_positive_window(self):
        self.reserve();receipt=self.ledger.start_manifest(self.head,run='run-a',started_ns=99*NS,original=b'start');self.head=self.ledger.start(self.head,run='run-a',started_ns=99*NS,original=b'start',receipt=receipt);self.assertEqual(self.status()['runs']['run-a']['deadline_ns'],100*NS)
        self.reserve(role='evidence',run='b',e=1,n=2,d=1)
        with self.assertRaises(LedgerError):self.ledger.start_manifest(self.head,run='b',started_ns=0,original=b'other')

    def test_deadline_breach_preserved_and_blocks_new_start(self):
        self.reserve();self.reserve(role='evidence',run='other');self.start();self.settle(finished=4*NS,intervals=[[0,NS]])
        s=self.status();self.assertEqual(s['charged_seconds'],2);self.assertTrue(s['runs']['run-a']['breach']);self.assertTrue(s['blocked'])
        with self.assertRaises(LedgerError):self.start(run='other',original=b'other')
        with self.assertRaises(LedgerError):self.reserve(role='mathematics',run='new')

    def test_weighted_overrun_is_recorded_not_discarded(self):
        self.reserve();self.start();self.settle(finished=8*NS,kind='upper-bound',outcome='failed');s=self.status();self.assertEqual(s['charged_seconds'],12);self.assertEqual(s['upper_bound_charge_seconds'],12);self.assertEqual(s['observed_window_charge_seconds'],0);self.assertEqual(s['roles']['execution']['overrun'],2);self.assertEqual(s['runs']['run-a']['status'],'failed');self.assertTrue(s['blocked'])

    def test_no_false_upper_bound_or_empty_overlapping_windows(self):
        self.reserve();self.start()
        for kind,windows in [('upper-bound',[[0,NS]]),('observed',[]),('observed',[[0,NS],[NS-1,2*NS]]),('observed',[[0,NS*4]])]:
            with self.subTest(kind=kind,windows=windows),self.assertRaises(LedgerError):self.settle(finished=2*NS,kind=kind,intervals=windows)
        self.assertEqual(self.status()['held_seconds'],5)

    def test_meter_wrong_receipt_and_replay(self):
        self.reserve();self.start();kw=dict(run='run-a',finished_ns=NS,intervals=[[0,NS]],meter_kind='observed',original=b'meter',outcome='settled');receipt=self.ledger.meter_manifest(self.head,**kw)
        with self.assertRaises(LedgerError):self.ledger.settle(self.head,receipt=receipt,**dict(kw,original=b'other'))
        self.head=self.ledger.settle(self.head,receipt=receipt,**kw)
        with self.assertRaises(LedgerError):self.ledger.settle(self.head,receipt=receipt,**kw)
        self.reserve(run='b');self.start(run='b',started=NS,original=b'start b')
        b=dict(run='b',finished_ns=2*NS,intervals=[[NS,2*NS]],meter_kind='observed',original=b'meter',outcome='settled');fresh=self.ledger.meter_manifest(self.head,**b)
        with self.assertRaises(LedgerError):self.ledger.settle(self.head,receipt=fresh,**b)

    def test_start_original_replay_and_previous_termination(self):
        self.reserve();self.start();self.settle();self.reserve(run='b')
        with self.assertRaises(LedgerError):self.start(run='b',started=2*NS+1,original=b'start a')
        with self.assertRaises(LedgerError):self.start(run='b',started=0,original=b'fresh')

    def test_exact_integer_boundary_keeps_large_overrun(self):
        # Huge factor must still permit a one-second window to demonstrate a
        # representable start: max total partition permits this role allocation.
        tmp=self.path.parent/'large.sqlite';cap=_MAX_INT-5
        caps={r:1 for r in ROLES};caps['execution']=cap
        self.ledger,self.head=RoleResearchLedger.create(tmp,batch='large',budget_seconds=_MAX_INT,role_caps=caps,authority=AUTH,global_exit_ns=_MAX_INT)
        self.reserve(e=cap,n=cap,d=1);self.start();self.settle(finished=2*NS,kind='upper-bound');s=self.status();self.assertEqual(s['charged_seconds'],2*cap);self.assertGreater(s['charged_seconds'],_MAX_INT);self.assertTrue(s['blocked'])

    def test_existing_v1_ledger_not_reinterpreted_or_replaced(self):
        path=self.path.parent/'v1.sqlite';ledger,anchor=ResearchLedger.create(path,batch='legacy',budget_seconds=10,authority=AUTH,legacy_accounting='unverified');original=path.read_bytes()
        with self.assertRaises(LedgerError):RoleResearchLedger(path).status(anchor)
        with self.assertRaises(FileExistsError):RoleResearchLedger.create(path,batch='v2',budget_seconds=60,role_caps={r:10 for r in ROLES},authority=AUTH,global_exit_ns=100*NS)
        self.assertEqual(path.read_bytes(),original);self.assertEqual(ledger.status(anchor)['budget_seconds'],10)

    def test_stale_external_anchor_and_tamper(self):
        prior=self.head;self.reserve()
        with self.assertRaises(LedgerError):self.ledger.status(prior)
        self.assertEqual(self.status()['held_seconds'],5)
        with closing(sqlite3.connect(self.path)) as db, db:db.execute('UPDATE events SET chain=? WHERE sequence=?',('0'*64,2))
        with self.assertRaises(LedgerError):self.ledger.status(self.head)

    def test_missing_original_bytes_rejected(self):
        with self.assertRaises(LedgerError):self.reserve(factor_original=b'')
        self.reserve()
        with self.assertRaises(LedgerError):self.ledger.start_manifest(self.head,run='run-a',started_ns=0,original=b'')
        self.start()
        with self.assertRaises(LedgerError):self.ledger.meter_manifest(self.head,run='run-a',finished_ns=NS,intervals=[[0,NS]],meter_kind='observed',original=b'',outcome='settled')

if __name__=='__main__':unittest.main()
