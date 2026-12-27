"""Pure contract tests for the fixed local isolation probe (not science)."""
import errno
import unittest
from unittest.mock import patch

from engineering.autonomous_isolation_probe import (
    assess_role_observations, mac_local_role_isolation_probe, ROLE_NAMES,
)


def fixture():
    return {
        role: {
            "read_input": "ok",
            "write_own": "ok",
            "read_own": "ok",
            "read_peer": errno.EPERM,
            "list_peer": errno.EPERM,
            "write_peer": errno.EPERM,
            "read_peer_symlink": errno.EPERM,
            "write_peer_symlink": errno.EPERM,
            "link_peer": errno.EPERM,
            "write_input": errno.EPERM,
            "network": errno.EPERM,
            "returncode": 0,
            "own_artifact_intact": True,
        }
        for role in ROLE_NAMES
    }


class IsolationProbeTests(unittest.TestCase):
    def test_expected_operations(self):
        self.assertTrue(assess_role_observations(fixture(), artifacts_intact=True))

    def test_each_cross_role_or_input_access_must_be_denied(self):
        original = fixture()
        for role in ROLE_NAMES:
            for op in ("read_peer", "list_peer", "write_peer", "read_peer_symlink",
                       "write_peer_symlink", "link_peer", "write_input", "network"):
                modified = {k: dict(v) for k, v in original.items()}
                modified[role][op] = "ok"
                with self.subTest(role=role, op=op):
                    self.assertFalse(assess_role_observations(modified, artifacts_intact=True))

    def test_missing_file_not_evidence_of_denial(self):
        observations = fixture()
        observations["evidence"]["read_peer"] = errno.ENOENT
        self.assertFalse(assess_role_observations(observations, artifacts_intact=True))

    def test_failed_positive_control_and_timeout_do_not_pass(self):
        observations = fixture()
        observations["mathematics"]["read_input"] = errno.EPERM
        self.assertFalse(assess_role_observations(observations, artifacts_intact=True))
        observations = fixture()
        observations["evidence"]["returncode"] = -9
        self.assertFalse(assess_role_observations(observations, artifacts_intact=True))

    def test_strict_role_and_operation_shape(self):
        observations = fixture()
        del observations["evidence"]
        self.assertFalse(assess_role_observations(observations, artifacts_intact=True))
        observations = fixture()
        observations["evidence"]["extra"] = "ok"
        self.assertFalse(assess_role_observations(observations, artifacts_intact=True))

    def test_integrity_flags_and_bool_are_strict(self):
        self.assertFalse(assess_role_observations(fixture(), artifacts_intact=False))
        observations = fixture()
        observations["evidence"]["own_artifact_intact"] = 1
        self.assertFalse(assess_role_observations(observations, artifacts_intact=True))
        observations = fixture()
        observations["evidence"]["returncode"] = False
        self.assertFalse(assess_role_observations(observations, artifacts_intact=True))

    def test_non_macos_is_unavailable_not_a_dispatch_pass(self):
        with patch("engineering.autonomous_isolation_probe.sys.platform", "not-darwin"):
            record = mac_local_role_isolation_probe()
        self.assertEqual(record["status"], "UNAVAILABLE")
        self.assertFalse(record["actual_dot_role_isolation_verified"])
        self.assertFalse(record["dispatch_authorized"])
        self.assertFalse(record["factor_verified"])
        self.assertFalse(record["hard_stop_verified"])


if __name__ == "__main__":
    unittest.main()
