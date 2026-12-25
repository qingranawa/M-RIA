"""No-score tabletop simulation; does not implement or authorize a real study."""
from datetime import datetime


def inspect(cal, val, lock, unblind):
    # Missing identifiers cannot establish either independence or a timeline.
    if any(not isinstance(group, (list, tuple)) or not group for group in (cal, val)) or any(
        not isinstance(x, dict)
        or not isinstance(x.get('id'), str) or not x['id'].strip()
        or not isinstance(x.get('cluster'), str) or not x['cluster'].strip()
        for group in (cal, val) for x in group
    ):
        return 'STOP_INCOMPLETE_COHORT'
    a, b = ({x['id'] for x in group} for group in (cal, val))
    # RP-005 requires unique enrollment IDs before any cohort comparison.
    if len(a) != len(cal) or len(b) != len(val):
        return 'STOP_DUPLICATE_CASE'
    clusters = ({x['cluster'] for x in group} for group in (cal, val))
    ca, cb = clusters
    if a & b or ca & cb:
        return 'STOP_OVERLAP'
    try:
        lock_time, unblind_time = (datetime.fromisoformat(t) for t in (lock, unblind))
        if (lock_time.utcoffset() is None or unblind_time.utcoffset() is None
                or lock_time >= unblind_time):
            return 'STOP_LOCK_ORDER'
    except (TypeError, ValueError, OverflowError):
        return 'STOP_LOCK_ORDER'
    return 'TABLETOP_OK'


def exercise(label, actual, expected):
    if actual != expected:
        raise SystemExit(f'{label}: expected {expected}, got {actual}')
    print(f'{label}: {actual}')


def main():
    calibration = [{'id': 'C-01', 'cluster': 'C-cluster'}]
    validation = [{'id': 'V-01', 'cluster': 'V-cluster'}]
    lock = '2026-01-01T12:00:00+00:00'
    later = '2026-01-02T12:00:00+00:00'
    exercise('separate_and_ordered', inspect(calibration, validation, lock, later), 'TABLETOP_OK')
    exercise('duplicate_enrollment', inspect(calibration * 2, validation, lock, later), 'STOP_DUPLICATE_CASE')
    exercise('same_case', inspect(calibration, [{'id': 'C-01', 'cluster': 'V-cluster'}], lock, later), 'STOP_OVERLAP')
    exercise('same_cluster', inspect(calibration, [{'id': 'V-01', 'cluster': 'C-cluster'}], lock, later), 'STOP_OVERLAP')
    exercise('no_lock', inspect(calibration, validation, None, later), 'STOP_LOCK_ORDER')
    exercise('early_unblind', inspect(calibration, validation, lock, lock), 'STOP_LOCK_ORDER')
    # Model only: an invalid attempt retains an earlier sealed snapshot;
    # no storage, access control, or actual rollback is implemented here.
    sealed = ('synthetic-sealed-v1',)
    attempt = inspect(calibration, validation, None, later)
    retained = sealed if attempt != 'TABLETOP_OK' else ('synthetic-new',)
    exercise('failed_attempt_preserves_snapshot', retained, sealed)
    print('scope: SYNTHETIC TABLETOP ONLY; no real isolation or authorization verified')


if __name__ == '__main__':
    main()
