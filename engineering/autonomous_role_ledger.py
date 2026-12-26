"""Versioned role-budget journal: engineering fixtures only, no dispatch API.

V1 databases and source files remain unchanged. V2 uses the existing SQLite
transaction/anchor primitives but its own format, schema and receipt bindings.
Input receipts establish byte consistency only, not actual model metering,
scientific permission, platform identity, hard stopping or distributed locking.
"""
from contextlib import closing
from fractions import Fraction
import json
import math
from pathlib import Path

from engineering.autonomous_admission import ROLES
from engineering.autonomous_research import (
    Anchor, LedgerError, ResearchLedger, _MAX_BYTES, _SECOND, _canonical,
    _digest, _fields, _id, _lookup, _natural, _pin, _unique,
)

FORMAT = "MRIA-AUTO-ROLE-LEDGER/2"
HELD = frozenset({"reserved", "running", "unknown"})


def _require(condition, message):
    if not condition:
        raise LedgerError(message)


def _fraction(n, d):
    f = Fraction(_natural(n, positive=True), _natural(d, positive=True))
    _require((n, d) == (f.numerator, f.denominator), "factor must be reduced positive rational")
    return f


def _role(value):
    _require(type(value) is str and value in ROLES, "unknown role")
    return value


def _deadline(start, reserve, factor, global_exit):
    out = min(start + (reserve // factor) * _SECOND, global_exit)
    _require(out > start, "no positive execution window")
    return out


def _original_digest(content):
    _require(type(content) is bytes and bool(content), "nonempty original evidence bytes required")
    return _digest(content)


def _receipt_hash(content, expected):
    _require(type(content) is bytes and content == expected, "receipt does not bind exact fixture event")
    return _digest(content)


class _RoleState:
    def __init__(self):
        self.baseline = None
        self.runs = {}
        self.bindings = {}

    def totals(self):
        by = {role: {"charged": 0, "held": 0} for role in sorted(ROLES)}
        for r in self.runs.values():
            by[r['role']]['charged'] += r.get('charged', 0)
            if r['status'] in HELD:
                by[r['role']]['held'] += r['reserve']
        return by

    def blocked(self):
        by = self.totals()
        return (any(r.get('breach', False) or r['status']=='unknown' for r in self.runs.values()) or
                any(sum(v.values()) > self.baseline['role_caps'][r] for r, v in by.items()) or
                sum(sum(v.values()) for v in by.values()) > self.baseline['budget_seconds'])

    def distinct_original_category(self, category, digest):
        categories = {"factor_original_sha256", "start_original_sha256", "meter_original_sha256"}
        _require(category in categories, "unknown original category")
        _require(all(r.get(other)!=digest for r in self.runs.values() for other in categories-{category}),
                 "original evidence digest reused across categories")

    def reserve_receipt(self, event):
        keys = ('run','role','session','lane','reserve','factor_numerator','factor_denominator','factor_original_sha256')
        return _canonical({'format':'MRIA-ROLE-RESERVATION/2','batch':self.baseline['batch'],
                           'authority_sha256':self.baseline['authority_sha256'],
                           'global_exit_ns':self.baseline['global_exit_ns'],
                           **{k:event[k] for k in keys}})

    def start_receipt(self, run, started, original):
        r = _lookup(self.runs, _id(run)); f = _fraction(r['factor_numerator'],r['factor_denominator'])
        latest = _deadline(_natural(started),r['reserve'],f,self.baseline['global_exit_ns'])
        return _canonical({'format':'MRIA-ROLE-START/2','batch':self.baseline['batch'],'run':run,
                           'factor_reservation_sha256':r['factor_receipt_sha256'],
                           'started_ns':started,'deadline_ns':latest,'start_original_sha256':_pin(original)})

    def meter_receipt(self, run, finished, intervals, meter_kind, original, outcome):
        r = _lookup(self.runs, _id(run))
        _require('start_receipt_sha256' in r, 'run lacks start binding')
        return _canonical({'format':'MRIA-ROLE-METER/2','batch':self.baseline['batch'],'run':run,
                           'factor_reservation_sha256':r['factor_receipt_sha256'],
                           'start_receipt_sha256':r['start_receipt_sha256'],
                           'finished_ns':_natural(finished),'intervals':intervals,'meter_kind':meter_kind,
                           'meter_original_sha256':_pin(original),'outcome':outcome})

    def apply(self,e):
        tag = e.get('event') if type(e) is dict else None
        if self.baseline is None:
            _fields(e,'event','format','batch','budget_seconds','role_caps','authority_sha256','global_exit_ns','mode')
            _require(tag=='baseline' and e['format']==FORMAT and e['mode']=='engineering-fixture','invalid v2 fixture baseline')
            _id(e['batch']); _pin(e['authority_sha256']); _natural(e['global_exit_ns'],positive=True)
            caps=e['role_caps']; total=_natural(e['budget_seconds'],positive=True)
            _require(type(caps) is dict and set(caps)==ROLES and sum(_natural(v,positive=True) for v in caps.values())==total,
                     'six role caps must equal total pool')
            self.baseline=e; return
        if tag=='reserve':
            _fields(e,'event','run','role','session','lane','reserve','factor_numerator','factor_denominator','factor_original_sha256','factor_receipt_sha256')
            run,role=_id(e['run']),_role(e['role']); _unique(self.runs,run)
            _require(all(existing.casefold()!=run.casefold() for existing in self.runs),'run id alias reused')
            session,lane=_id(e['session']),_id(e['lane']); reserve=_natural(e['reserve'],positive=True)
            _fraction(e['factor_numerator'],e['factor_denominator']); _pin(e['factor_original_sha256'])
            self.distinct_original_category('factor_original_sha256',e['factor_original_sha256'])
            _require(_pin(e['factor_receipt_sha256'])==_digest(self.reserve_receipt(e)),'factor reservation receipt mismatch')
            _require(not self.blocked(),'unresolved accounting breach blocks reservation')
            binding=(session,lane,e['factor_numerator'],e['factor_denominator'],e['factor_original_sha256'])
            if role in self.bindings:
                _require(self.bindings[role]==binding,'role binding changed')
            _require(all(r==role or (value[0].casefold()!=session.casefold() and value[1].casefold()!=lane.casefold() and value[4]!=binding[4])
                         for r,value in self.bindings.items()),'cross-role session/lane/factor original reuse')
            _require(not any(r['role']==role and r['status'] in HELD for r in self.runs.values()),'role has unresolved reservation')
            by=self.totals(); _require(sum(by[role].values())+reserve<=self.baseline['role_caps'][role],'insufficient role budget')
            _require(sum(sum(v.values()) for v in by.values())+reserve<=self.baseline['budget_seconds'],'insufficient shared pool')
            self.bindings[role]=binding; self.runs[run]={**e,'status':'reserved'}; return
        if tag in {'start','cancel','unknown','settle'}:
            fields={'start':('event','run','started_ns','start_original_sha256','start_receipt_sha256'),
                    'cancel':('event','run'),'unknown':('event','run'),
                    'settle':('event','run','finished_ns','intervals','meter_kind','meter_original_sha256','meter_receipt_sha256','outcome')}
            _fields(e,*fields[tag]); r=_lookup(self.runs,_id(e['run'])); status=r['status']
            if tag=='cancel':
                _require(status=='reserved','only unstarted reservation may be cancelled');r['status']='cancelled';return
            if tag=='unknown':
                _require(status=='running','only running fixture may become unresolved');r['status']='unknown';return
            if tag=='start':
                _require(status=='reserved' and not self.blocked(),'fixture start blocked')
                started=_natural(e['started_ns']); original=_pin(e['start_original_sha256']); receipt=_pin(e['start_receipt_sha256'])
                self.distinct_original_category('start_original_sha256',original)
                _require(all(x is r or (x.get('start_original_sha256')!=original and x.get('start_receipt_sha256')!=receipt)
                             for x in self.runs.values()),'start artifact reused')
                _require(all(x is r or x['role']!=r['role'] or x.get('finished_ns',-1)<=started for x in self.runs.values()),'start precedes earlier role termination')
                _require(receipt==_digest(self.start_receipt(e['run'],started,original)),'start receipt mismatch')
                f=_fraction(r['factor_numerator'],r['factor_denominator'])
                r.update(status='running',started_ns=started,deadline_ns=_deadline(started,r['reserve'],f,self.baseline['global_exit_ns']),start_original_sha256=original,start_receipt_sha256=receipt);return
            _require(status in {'running','unknown'},'only running or unresolved fixture may settle')
            finished=_natural(e['finished_ns']);original=_pin(e['meter_original_sha256']);receipt=_pin(e['meter_receipt_sha256'])
            self.distinct_original_category('meter_original_sha256',original)
            _require(finished>r['started_ns'],'termination must follow start')
            _require(e['outcome'] in ('settled','failed') and e['meter_kind'] in ('observed','upper-bound'),'invalid fixture outcome or meter kind')
            _require(all(x is r or (x.get('meter_original_sha256')!=original and x.get('meter_receipt_sha256')!=receipt)
                         for x in self.runs.values()),'meter artifact reused')
            windows=e['intervals'];_require(type(windows) is list and bool(windows),'activity windows required')
            if e['meter_kind']=='upper-bound':
                _require(windows==[[r['started_ns'],finished]],'upper bound must cover complete fixture wall window')
            ns=0;prev=r['started_ns']
            for w in windows:
                _require(type(w) is list and len(w)==2,'invalid activity interval')
                start,end=map(_natural,w);_require(prev<=start<end<=finished,'invalid or overlapping window');ns+=end-start;prev=end
            _require(receipt==_digest(self.meter_receipt(e['run'],finished,windows,e['meter_kind'],original,e['outcome'])),'meter receipt mismatch')
            # Python exact integers intentionally retain an overrun even above
            # signed-64-bit limits of the input domain; never truncate a charge.
            charge=math.ceil(_fraction(r['factor_numerator'],r['factor_denominator'])*ns/_SECOND)
            r.update(status=e['outcome'],finished_ns=finished,charged=charge,meter_kind=e['meter_kind'],
                     meter_original_sha256=original,meter_receipt_sha256=receipt,
                     breach=charge>r['reserve'] or finished>r['deadline_ns']);return
        raise LedgerError('unknown v2 event')


class RoleResearchLedger:
    """Separate V2 fixture journal, reuse V1 transaction primitive only."""
    _connect=ResearchLedger._connect
    _append=ResearchLedger._append
    _read=ResearchLedger._read

    def __init__(self,path):self.path=Path(path)

    @staticmethod
    def _insert(db,prior,event):
        seq=prior.sequence+1 if prior else 1;data=_canonical(event)
        _require(len(data)<=_MAX_BYTES,'event too large')
        digest=_digest(_canonical([prior.sha256 if prior else FORMAT,seq,_digest(data)]))
        db.execute('INSERT INTO events VALUES(?,?,?)',(seq,data,digest));return Anchor(seq,digest)

    @staticmethod
    def _replay(db,expected):
        state,head=_RoleState(),None
        for seq,payload,chain in db.execute('SELECT sequence,payload,chain FROM events ORDER BY sequence'):
            _require(type(payload) is bytes and len(payload)<=_MAX_BYTES,'invalid serialized event')
            try:event=json.loads(payload);canonical=_canonical(event)
            except (ValueError,TypeError,UnicodeError,RecursionError) as exc:raise LedgerError('invalid serialized event') from exc
            _require(canonical==payload and seq==(head.sequence+1 if head else 1),'invalid event sequence')
            digest=_digest(_canonical([head.sha256 if head else FORMAT,seq,_digest(payload)]))
            _require(digest==chain,'event digest mismatch');state.apply(event);head=Anchor(seq,digest)
        _require(isinstance(expected,Anchor) and head==expected,'external receipt does not pin current v2 ledger')
        return state,head

    @classmethod
    def create(cls,path,*,batch,budget_seconds,role_caps,authority,global_exit_ns):
        event={'event':'baseline','format':FORMAT,'batch':batch,'budget_seconds':budget_seconds,'role_caps':role_caps,
               'authority_sha256':_original_digest(authority),'global_exit_ns':global_exit_ns,'mode':'engineering-fixture'}
        _RoleState().apply(event);obj=cls(path)
        with obj.path.open('xb'):pass
        with closing(obj._connect()) as db,db:
            db.execute('CREATE TABLE events(sequence INTEGER PRIMARY KEY,payload BLOB NOT NULL,chain TEXT NOT NULL)');head=cls._insert(db,None,event)
        return obj,head

    @staticmethod
    def _reservation(run,role,session,lane,reserve_seconds,factor_numerator,factor_denominator,factor_original):
        return {'event':'reserve','run':run,'role':role,'session':session,'lane':lane,'reserve':reserve_seconds,
                'factor_numerator':factor_numerator,'factor_denominator':factor_denominator,'factor_original_sha256':_original_digest(factor_original)}

    def reserve_manifest(self,expected,**kwargs):return self._read(expected).reserve_receipt(self._reservation(**kwargs))
    def reserve(self,expected,*,factor_receipt,**kwargs):
        event=self._reservation(**kwargs);event['factor_receipt_sha256']=_receipt_hash(factor_receipt,self._read(expected).reserve_receipt(event));return self._append(expected,event)
    def start_manifest(self,expected,*,run,started_ns,original):return self._read(expected).start_receipt(run,started_ns,_original_digest(original))
    def start(self,expected,*,run,started_ns,original,receipt):
        event={'event':'start','run':run,'started_ns':started_ns,'start_original_sha256':_original_digest(original),'start_receipt_sha256':_receipt_hash(receipt,self.start_manifest(expected,run=run,started_ns=started_ns,original=original))};return self._append(expected,event)
    def transition(self,expected,*,run,action):
        _require(action in ('cancel','unknown'),'invalid fixture transition');return self._append(expected,{'event':action,'run':run})
    def meter_manifest(self,expected,*,run,finished_ns,intervals,meter_kind,original,outcome):
        return self._read(expected).meter_receipt(run,finished_ns,intervals,meter_kind,_original_digest(original),outcome)
    def settle(self,expected,*,run,finished_ns,intervals,meter_kind,original,outcome,receipt):
        event={'event':'settle','run':run,'finished_ns':finished_ns,'intervals':intervals,'meter_kind':meter_kind,'meter_original_sha256':_original_digest(original),'outcome':outcome,
               'meter_receipt_sha256':_receipt_hash(receipt,self.meter_manifest(expected,run=run,finished_ns=finished_ns,intervals=intervals,meter_kind=meter_kind,original=original,outcome=outcome))};return self._append(expected,event)
    def status(self,expected):
        state=self._read(expected);by=state.totals();charged=sum(v['charged'] for v in by.values());held=sum(v['held'] for v in by.values());budget=state.baseline['budget_seconds']
        observed=sum(r.get('charged',0) for r in state.runs.values() if r.get('meter_kind')=='observed')
        upper=sum(r.get('charged',0) for r in state.runs.values() if r.get('meter_kind')=='upper-bound')
        return {'format':FORMAT,'scope':'engineering-fixture-only','batch':state.baseline['batch'],'budget_seconds':budget,'charged_seconds':charged,'held_seconds':held,
                'available_seconds':max(0,budget-charged-held),'available_for_new_reservation_seconds':0 if state.blocked() else max(0,budget-charged-held),
                'observed_window_charge_seconds':observed,'upper_bound_charge_seconds':upper,'overrun_seconds':max(0,charged-budget),'encumbered_overrun_seconds':max(0,charged+held-budget),'blocked':state.blocked(),
                'roles':{r:{**v,'cap':state.baseline['role_caps'][r],'available':max(0,state.baseline['role_caps'][r]-sum(v.values())),'overrun':max(0,v['charged']-state.baseline['role_caps'][r])} for r,v in by.items()},
                'runs':{k:{'status':v['status'],'charged':v.get('charged',0),'breach':v.get('breach',False),'meter_kind':v.get('meter_kind'),'deadline_ns':v.get('deadline_ns')} for k,v in state.runs.items()},
                'factor_verified':False,'measurement_validated':False,'hard_stop_verified':False,'authority_validated':False,'dispatch_authorized':False,'scientific_acceptance':False}

    def verify_run(self,expected,*,run,authority,factor_original,factor_receipt,start_original,start_receipt,meter_original,meter_receipt):
        state=self._read(expected);r=_lookup(state.runs,_id(run));_require(r['status'] in ('settled','failed'),'unsettled fixture run')
        _require(_digest(authority)==state.baseline['authority_sha256'],'authority digest mismatch')
        for key,content in (('factor_original_sha256',factor_original),('factor_receipt_sha256',factor_receipt),('start_original_sha256',start_original),('start_receipt_sha256',start_receipt),('meter_original_sha256',meter_original),('meter_receipt_sha256',meter_receipt)):
            _require(_digest(content)==r[key],'fixture original digest mismatch: '+key)
        return {'scope':'engineering-fixture-only','source_bytes_match':True,'factor_verified':False,'measurement_validated':False,'hard_stop_verified':False,'authority_validated':False,'dispatch_authorized':False,'scientific_acceptance':False}
