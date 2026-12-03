"""No-score tabletop simulation; does not implement or authorize a real study."""
from datetime import datetime


def inspect(cal, val, lock, unblind):
    ids = ({x['id'] for x in group} for group in (cal, val))
    a, b = ids
    clusters = ({x['cluster'] for x in group} for group in (cal, val))
    ca, cb = clusters
    if a & b or ca & cb:
        return 'STOP_OVERLAP'
    if lock is None or unblind is None or datetime.fromisoformat(lock) >= datetime.fromisoformat(unblind):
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
