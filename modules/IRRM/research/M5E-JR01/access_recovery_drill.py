"""Temporary synthetic role-view and file-recovery drill; not a security boundary."""
from pathlib import Path
import shutil
import tempfile


class PracticeView:
    """All callers share one OS identity; this interface only models allowed views."""
    def __init__(self, root):
        self.root = root
        self.locked = False

    def read(self, role, item):
        allowed = {
            'calibration': {'shared', 'calibration'},
            'validation': {'shared', 'validation'} if self.locked else {'shared'},
            'second_pass': {'shared'},
            'custodian': {'shared', 'calibration', 'validation', 'first_record'},
        }
        if role not in allowed or item not in allowed[role]:
            raise PermissionError('practice view unavailable')
        return (self.root / (item + '.txt')).read_text(encoding='utf-8')


def require(condition, label):
    if not condition:
        raise RuntimeError(label + ': FAIL')
    print(label + ': PASS')


def denied(view, role, item):
    try:
        view.read(role, item)
    except PermissionError:
        return True
    return False


def main():
    with tempfile.TemporaryDirectory(prefix='mria-practice-') as tmp:
        root = Path(tmp)
        samples = {'shared': 'SYNTHETIC shared materials',
                   'calibration': 'SYNTHETIC calibration v1',
                   'validation': 'SYNTHETIC validation v1',
                   'first_record': 'SYNTHETIC first-pass note'}
        for name, value in samples.items():
            (root / (name + '.txt')).write_text(value, encoding='utf-8')
        view = PracticeView(root)
        require(view.read('calibration', 'calibration') == samples['calibration'] and
                view.read('calibration', 'shared') == samples['shared'], 'calibration_read')
        require(denied(view, 'calibration', 'validation') and
                denied(view, 'validation', 'validation'), 'validation_locked')
        require(view.read('second_pass', 'shared') == samples['shared'] and
                denied(view, 'second_pass', 'first_record'), 'first_record_hidden')
        require(view.read('custodian', 'first_record') == samples['first_record'], 'custodian_read')
        # Practice lock event; this is not a signed or externally witnessed lock.
        view.locked = True
        require(view.read('validation', 'validation') == samples['validation'] and
                denied(view, 'calibration', 'validation'), 'validation_after_lock')

        live = root / 'calibration.txt'
        snapshot = root / 'snapshot.txt'
        control = root / 'validation.txt'
        shutil.copyfile(live, snapshot)
        before_control = control.read_bytes()
        try:
            with live.open('w', encoding='utf-8') as stream:
                stream.write('SYNTHETIC incomplete update')
                raise OSError('simulated interrupted write')
        except OSError:
            shutil.copyfile(snapshot, live)
        require(live.read_text(encoding='utf-8') == samples['calibration'] and
                snapshot.read_text(encoding='utf-8') == samples['calibration'], 'snapshot_restored')
        require(control.read_bytes() == before_control, 'control_unchanged')
        print('APPLICATION_LAYER_ONLY: same OS identity; synthetic files; no real authorization or isolation proven')


if __name__ == '__main__':
    main()
