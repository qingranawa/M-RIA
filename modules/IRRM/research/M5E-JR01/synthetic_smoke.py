"""Synthetic contract demonstration, not an implementation of JR01 or a real pilot."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
case = {'mode': 'SYNTHETIC', 'case_id': 'SYN-001', 'objective': 'compare two fictional approaches',
        'evidence_cutoff': '2026-01-01', 'activities': ['A', 'B'],
        'first_score_visible': False, 'permission_verified': False}
# Contract stub: both views receive the same frozen case ID and cutoff. These
# are conceptual stand-ins, not the unavailable JR01 reference implementation.
m5 = {'case_id': case['case_id'], 'evidence_cutoff': case['evidence_cutoff'],
      'blind_ok': not case['first_score_visible']}
jr = {'case_id': case['case_id'], 'evidence_cutoff': case['evidence_cutoff'],
      'objective_recorded': bool(case['objective']), 'activities_recorded': len(case['activities']) > 1,
      'authorized_to_start': case['permission_verified']}
if not (m5['case_id'] == jr['case_id'] and m5['evidence_cutoff'] == jr['evidence_cutoff']
        and m5['blind_ok'] and jr['objective_recorded'] and jr['activities_recorded']
        and jr['authorized_to_start'] is False):
    raise SystemExit('synthetic contract failed')
run = subprocess.run([sys.executable, str(ROOT / 'proposals/RP-006/v0.2/validate_joint.py')],
                     cwd=ROOT, text=True, capture_output=True)
print(run.stdout, end='')
if run.stderr:
    print(run.stderr, file=sys.stderr, end='')
if run.returncode:
    raise SystemExit(run.returncode)
print(json.dumps({'scope': 'SYNTHETIC_STUB_ONLY', 'm5_contract': m5, 'jr01_stub': jr,
                  'combined': 'contract demonstration only; real integration NOT verified'}, ensure_ascii=False))
