"""Strict negative controls; no science or generated real receipts."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import verify_dual_objects as v

ROOT = v.HERE.parents[4]
RAW = (v.HERE / 'dual-object-lock.json').read_bytes()
LOCK = v.read_lock(RAW)


class DualObjects(unittest.TestCase):
    def test_real_git_and_live(self):
        value = v.verify(ROOT)
        self.assertEqual(value['fixed_originals_verified'], v.COUNT)
        self.assertEqual(value['active_equivalent_paths_verified'], v.COUNT)
        self.assertEqual(value['pinned_link_only_objects'], 4)
        self.assertFalse(value['dispatch_authorized'])
        self.assertFalse(value['actual_resource_lock'])
        self.assertFalse(value['science_started'])
        self.assertIsNone(value['actual_usage'])

    def test_mutated_lock(self):
        for keys, value in [
            (('historical_source_commit',), '0'*40),
            (('active_anchor',), '1'*40),
            (('entries', 0, 'current', 'path'), 'unregistered.md'),
            (('entries', 0, 'historical', 'blob'), '2'*40),
            (('entries', 0, 'current', 'sha256'), '3'*64),
            (('entries', 0, 'registration'), 'fake'),
        ]:
            x = copy.deepcopy(LOCK)
            item = x
            for k in keys[:-1]:
                item = item[k]
            item[keys[-1]] = value
            with self.assertRaisesRegex(ValueError, 'lock digest'):
                v.read_lock(json.dumps(x).encode())

    def test_wrong_git_object_and_missing_path(self):
        object_ = LOCK['entries'][0]['historical']
        for change in [{'path':'missing.md'}, {'blob':'0'*40},
                       {'sha256':'1'*64}, {'mode':'100755'},
                       {'size_bytes':-1}, {'commit': 'main'}]:
            target = object_.copy()
            target.update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                v.read_git_object(ROOT, target)

    def test_path_rejection(self):
        for path in ('../outside', '/absolute', 'a/../b', 'x\\y', 'x:y', 'a//b'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                v.safe_path(path)

    def test_live_missing_changed_and_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            item = {'path':'input.md'}
            with self.assertRaisesRegex(ValueError,'missing'):
                v.check_live(root, item, b'original')
            (root / 'input.md').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'live bytes'):
                v.check_live(root, item, b'original')
            (root / 'input.md').unlink()
            (root / 'other').write_bytes(b'original')
            (root / 'input.md').symlink_to(root / 'other')
            with self.assertRaisesRegex(ValueError,'indirect'):
                v.check_live(root, item, b'original')

    def test_bad_registration_rejected_after_parse(self):
        x = copy.deepcopy(LOCK)
        entry = next(i for i in x['entries'] if i['registration'] is not None)
        entry['registration'] = 'fake'
        with mock.patch.object(v, 'read_lock', return_value=x):
            with self.assertRaisesRegex(ValueError, 'unregistered'):
                v.verify(ROOT)


if __name__ == '__main__':
    unittest.main()
