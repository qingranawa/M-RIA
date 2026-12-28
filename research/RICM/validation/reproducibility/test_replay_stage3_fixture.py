"""Negative and positive checks on the historical Git-object pins."""
from pathlib import Path
import unittest
from unittest.mock import patch
from research.RICM.validation.reproducibility import replay_stage3_fixture as replay

ROOT = Path(__file__).resolve().parents[4]


class Stage3HistoricalFixtureTests(unittest.TestCase):
    def test_actual_historical_git_pins(self):
        replay.verify(ROOT)

    def test_wrong_blob_is_rejected(self):
        pins = dict(replay.PINNED)
        path = next(iter(pins))
        pins[path] = ('0' * 40, pins[path][1])
        with patch.object(replay, 'PINNED', pins), self.assertRaisesRegex(ValueError, 'blob mismatch'):
            replay.verify(ROOT)

    def test_wrong_digest_is_rejected(self):
        pins = dict(replay.PINNED)
        path = next(iter(pins))
        pins[path] = (pins[path][0], '0' * 64)
        with patch.object(replay, 'PINNED', pins), self.assertRaisesRegex(ValueError, 'bytes mismatch'):
            replay.verify(ROOT)


if __name__ == '__main__':
    unittest.main()
