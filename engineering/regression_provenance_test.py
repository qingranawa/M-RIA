"""Checks only CI evidence attribution; no frozen cases are executed."""
import contextlib
import io
import json
import subprocess
import unittest
from unittest import mock

from engineering import regression


SHA = 'a' * 40
ENV = {
    'GITHUB_ACTIONS': 'true',
    'GITHUB_REPOSITORY': 'qingranawa/M-RIA',
    'GITHUB_RUN_ID': '1234567890',
    'GITHUB_RUN_ATTEMPT': '2',
    'GITHUB_EVENT_NAME': 'pull_request',
    'GITHUB_SHA': SHA,
}


class ActionsProvenanceTest(unittest.TestCase):
    def test_local_replay_does_not_require_git(self):
        with mock.patch.object(regression.subprocess, 'check_output') as git:
            self.assertIsNone(regression.actions_provenance({}))
            git.assert_not_called()

    def test_matches_checkout_not_pr_head_and_records_run_attempt(self):
        env = dict(ENV, GITHUB_HEAD_REF='ENG/example')
        with mock.patch.object(regression.subprocess, 'check_output', return_value=SHA + '\n') as git:
            self.assertEqual(regression.actions_provenance(env), {
                'repository': 'qingranawa/M-RIA',
                'run_id': '1234567890',
                'run_attempt': '2',
                'event': 'pull_request',
                'checkout_sha': SHA,
            })
            git.assert_called_once_with(
                ['git', 'rev-parse', '--verify', 'HEAD^{commit}'],
                cwd=regression.ROOT, stderr=subprocess.DEVNULL, encoding='ascii', timeout=15,
            )

    def test_missing_and_malformed_metadata_never_runs_git(self):
        for key, malformed in (
            ('GITHUB_REPOSITORY', '../bad/repo'), ('GITHUB_RUN_ID', '0'),
            ('GITHUB_RUN_ATTEMPT', '01'), ('GITHUB_EVENT_NAME', 'push\n'),
            ('GITHUB_SHA', 'abc123'),
        ):
            for value in (None, malformed):
                with self.subTest(key=key, value=value):
                    env = ENV.copy()
                    if value is None:
                        del env[key]
                    else:
                        env[key] = value
                    with mock.patch.object(regression.subprocess, 'check_output') as git:
                        with self.assertRaisesRegex(RuntimeError, key):
                            regression.actions_provenance(env)
                        git.assert_not_called()

    def test_wrong_checkout_or_git_error_is_rejected(self):
        for result, error, reason in (
            ('b' * 40, None, 'does not match'),
            (None, subprocess.CalledProcessError(128, ['git']), 'Could not verify'),
            (None, subprocess.TimeoutExpired(['git'], 15), 'Could not verify'),
        ):
            with self.subTest(reason=reason):
                with mock.patch.object(regression.subprocess, 'check_output', return_value=result, side_effect=error):
                    with self.assertRaisesRegex(RuntimeError, reason):
                        regression.actions_provenance(ENV)

    def test_wrong_checkout_writes_failed_summary_without_running_cases(self):
        with mock.patch.dict(regression.os.environ, ENV, clear=True), \
                mock.patch.object(regression.sys, 'argv', ['regression', 'all', '--out', 'evidence']), \
                mock.patch.object(regression.Path, 'resolve', return_value=regression.ROOT / 'evidence'), \
                mock.patch.object(regression.Path, 'mkdir'), \
                mock.patch.object(regression.subprocess, 'check_output', return_value='b' * 40), \
                mock.patch.object(regression, 'snapshot') as snapshot, \
                mock.patch.object(regression, 'write_json') as write_json, \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(regression.main(), 1)
            snapshot.assert_not_called()
            write_json.assert_called_once()
        path, summary = write_json.call_args.args
        self.assertEqual(path.name, 'summary.json')
        self.assertFalse(summary['pass'])
        self.assertEqual(summary['results'], {})
        self.assertIn('HEAD does not match GITHUB_SHA', summary['error'])
        self.assertEqual(json.loads(output.getvalue()), summary)


if __name__ == '__main__':
    unittest.main()
