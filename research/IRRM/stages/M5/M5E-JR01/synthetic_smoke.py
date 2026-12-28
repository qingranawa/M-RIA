"""Constructed shared-batch checks; JR01 tools are theoretical, not a scoring API."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[5]
EXPECTED = 'b19d300e3d6b90568d19c107a9fcbdf423b1ad4c8f78ad598017d72fbde9e155'
MEMBER = 'proposals/RP-007/v0.3-errata/validate_jr01.py'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--jr-errata-zip', type=Path, required=True)
    args = parser.parse_args()
    raw = args.jr_errata_zip.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == EXPECTED, 'JR01 errata archive digest mismatch')
    with tempfile.TemporaryDirectory(prefix='mria-ji-') as tmp:
        root = Path(tmp)
        # Only extract the exact checked member, never arbitrary archive paths.
        with zipfile.ZipFile(args.jr_errata_zip) as archive:
            require(archive.namelist().count(MEMBER) == 1, 'ambiguous JR01 member')
            source = archive.read(MEMBER)
        path = root / 'jr_validate.py'
        path.write_bytes(source)
        spec = importlib.util.spec_from_file_location('jr_validate', path)
        jr = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(jr)
        sys.path.insert(0, str(ROOT / 'research/IRRM/proposals/RP-006/v0.2'))
        import validate_joint as joint_test
        pilot = joint_test.boot(root / 'frozen')
        import validate_m5 as fixture
        joint_test.__dict__.update({k: v for k, v in vars(fixture).items()
                                    if not k.startswith('_') and k not in
                                    {'ROOT', 'main', 'require', 'Q', 'Path', 'sys', 'tempfile'}})
        manifest, registry = joint_test.fixture_batch(root / 'calibration', 'cal')
        require(manifest['mode'] == 'SYNTHETIC_TOOL_TEST', 'synthetic mode required')
        report = pilot.analyze(manifest, registry, root / 'calibration')
        details = {row['case_id']: row for row in report['case_details']}
        observations = []
        for entry in manifest['cases']:
            cid = entry['case_id']
            status = details[cid]['joint']['C']['status']
            # A deliberately narrow adapter: only M5's explicit configuration
            # block is mapped. Other JR inputs are synthetic annotations, not
            # claims extracted from the M5 record.
            pending = status == 'CONFIG_PENDING'
            domain = jr.state_range([], config_valid=False, coverage_known=False)[0] if pending else None
            if pending:
                require(domain == 'CONFIG_PENDING' and not details[cid]['main_eligible']['C'],
                        'configuration block mismatch')
            observations.append({'case_id': cid, 'm5_c_status': status,
                                 'jr_domain': domain, 'mapped_config_pending': pending})
        require(any(o['mapped_config_pending'] for o in observations), 'fixture lacks config block')
        require(jr.eligibility(permission=0, signed=False)[1] is False, 'unexpected authorization')
        completed = subprocess.run([sys.executable, str(ROOT/'research/IRRM/proposals/RP-006/v0.2/validate_joint.py')],
                                   cwd=ROOT, text=True, capture_output=True)
        require(completed.returncode == 0, 'RP-006 constructed regression failed')
        print(json.dumps({'scope': 'SYNTHETIC_TOOL_TEST', 'm5_enrolled': report['enrolled_count'],
                          'm5_case_count': report['case_count'], 'jr_checks': observations,
                          'permission_grants_execution': False, 'rp006_result': '16 constructed groups passed',
                          'combined': 'narrow configuration-block mapping passed; real integration not validated'},
                         ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
