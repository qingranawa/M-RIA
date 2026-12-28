"""ENG 候选构造工具：参考归档重放及盲评流程演练，不用于真实研究。"""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import re
import subprocess
import sys

from .engine_input import load_engine

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / 'research/IRRM/proposals/RP-004/v0.3/example'
PILOT = ROOT / 'research/IRRM/proposals/RP-005/v0.4/pilot.py'
CUSTODIAN = 'synthetic-custodian'
QUEUES = ('calibration', 'validation')
ROLES = ('model', 'reference')
OBSERVATIONS = frozenset({'SUPPORT', 'OPPOSE', 'INSUFFICIENT'})


def _candidate(format_name):
    return {'format': format_name, 'status': 'SYNTHETIC_CANDIDATE_ONLY',
            'data_classification': 'synthetic', 'authorized_for_real_use': False}


def replay_receipt(*, archive_pin=None, run_pin=None):
    """重放受版本保护的固定示例；可额外核对独立取得的期望摘要。"""
    for pin in (archive_pin, run_pin):
        if pin is not None and (not isinstance(pin, str) or not re.fullmatch(r'[0-9a-f]{64}', pin)):
            raise ValueError('invalid digest')
    engine = load_engine()

    def read(name):
        return engine.parse((FIXTURE / name).read_text(encoding='utf-8'))

    archive = read('archive.json')
    trust = read('trust_fixture.json')
    fixture_archive_pin = (FIXTURE / 'archive.sha256').read_text(encoding='ascii').strip()
    if archive_pin is not None and archive_pin != fixture_archive_pin:
        raise ValueError('archive digest mismatch')
    # 归档、结果与信任夹具是不同冻结文件；外部引用者仍须独立固定提交及摘要。
    expected = read('result.json')
    expected_run = engine.digest(expected)
    if run_pin is not None and run_pin != expected_run:
        raise ValueError('run digest mismatch')
    replayed = engine.restore_archive(archive, fixture_archive_pin, trust['roles'],
                                      trust['authorities']).replay(expected_run)
    if replayed != expected:
        raise ValueError('replayed result differs from the frozen fixture')
    report = _candidate('ENG-RP004-REPLAY/1')
    report.update(
        reference='RP-004 v0.3', archive_format=archive['format'],
        archive_sha256=fixture_archive_pin, engine_sha256=archive['engine_hash'],
        input_sha256=replayed['input_hash'], run_sha256=expected_run,
        events=len(archive['audit']),
        results={arm: {key: value for key, value in outcome.items()
                       if key in {'status', 'bounds', 'I', 'G1', 'rule'}}
                 for arm, outcome in replayed['results'].items()},
    )
    return report


def _frozen_orders(cases, reviewers, seed):
    # 冻结 pilot 导入时更改 sys.path。隔离子进程运行原函数，不复制 AB/BA 分配规则，
    # 也不让它改变当前进程已加载的 RP-004 引擎。
    runner = (
        "import json, runpy, sys; "
        "assignments = runpy.run_path(sys.argv[1])['assignments']; "
        "print(json.dumps(assignments(*json.load(sys.stdin))))"
    )
    completed = subprocess.run(
        [sys.executable, '-I', '-B', '-c', runner, str(PILOT)],
        input=json.dumps([cases, reviewers, seed]), encoding='utf-8',
        capture_output=True, check=True, timeout=20,
    )
    return json.loads(completed.stdout)


class ReviewExercise:
    """演练两组的视图和收件约束。调用者不是经过认证的真人。"""

    def __init__(self, *, seed, cases_per_queue=4):
        if type(seed) is not int or not 0 <= seed < 2**32:
            raise ValueError('seed must be an unsigned 32-bit integer')
        if type(cases_per_queue) is not int or not 1 <= cases_per_queue <= 24:
            raise ValueError('cases per queue must be from 1 to 24')
        self._seed = seed
        self._allocations = {}
        self._responses = {}
        self._audit = []
        for lane, queue in enumerate(QUEUES):
            cases = [f'synthetic-{queue}-case-{i:02d}' for i in range(1, cases_per_queue + 1)]
            people = {role: [f'synthetic-{queue}-{role}-{i}' for i in range(1, 4)]
                      for role in ROLES}
            orders = _frozen_orders(cases, people['model'], seed + (lane << 32))
            for case in cases:
                for role, principals in people.items():
                    for principal in principals:
                        order = orders[case][principal] if role == 'model' else None
                        self._allocations[(principal, case)] = {
                            'principal': principal, 'case': case, 'queue': queue,
                            'role': role, 'order': order,
                        }

    def _audit_event(self, operation, status, **details):
        self._audit.append(dict(sequence=len(self._audit) + 1,
                                operation=operation, status=status, **details))

    def _allocation(self, principal, case, operation):
        key = (principal, case) if isinstance(principal, str) and isinstance(case, str) else None
        if key not in self._allocations:
            self._audit_event(operation, 'REJECTED', reason='not_assigned')
            raise PermissionError('not assigned in this rehearsal')
        return key

    def _next_phase(self, key):
        record = self._allocations[key]
        phases = tuple(record['order']) if record['role'] == 'model' else ('REFERENCE',)
        count = len(self._responses.get(key, ()))
        return phases[count] if count < len(phases) else None

    def view(self, principal, case):
        """只投影该案例的合成证据和当前任务；不暴露评分或历史。"""
        key = self._allocation(principal, case, 'view')
        phase = self._next_phase(key)
        if phase is None:
            return None
        return {'case': case, 'phase': phase,
                'evidence': f'{case}：构造材料，仅用于流程演练；无真实资料。'}

    def submit(self, principal, case, phase, observation):
        key = self._allocation(principal, case, 'submit')
        expected = self._next_phase(key)
        if expected is None or phase != expected:
            self._audit_event('submit', 'REJECTED', reason='phase_mismatch')
            raise ValueError('submission would be out of order or duplicate')
        if not isinstance(observation, str) or observation not in OBSERVATIONS:
            self._audit_event('submit', 'REJECTED', reason='invalid_observation')
            raise ValueError('only fixed synthetic observation codes are accepted')
        self._responses.setdefault(key, []).append(observation)
        self._audit_event('submit', 'ACCEPTED', principal=principal, case=case, phase=phase)

    def custody_report(self, principal):
        """返回演练分配/收件证据，不返回原始评分或未登记身份。"""
        if principal != CUSTODIAN:
            self._audit_event('report', 'REJECTED', reason='not_custodian')
            raise PermissionError('custodian rehearsal role required')
        report = _candidate('ENG-REVIEW-EXERCISE/1')
        report.update(
            assignment_reference='RP-005 v0.4',
            seed=self._seed,
            assignments=deepcopy(list(self._allocations.values())),
            expected_submissions=sum(2 if item['role'] == 'model' else 1
                                     for item in self._allocations.values()),
            accepted_events=sum(row['status'] == 'ACCEPTED' for row in self._audit),
            rejected_events=sum(row['status'] == 'REJECTED' for row in self._audit),
            audit_events=deepcopy(self._audit),
        )
        return report


def review_demo(*, seed, cases_per_queue=4):
    exercise = ReviewExercise(seed=seed, cases_per_queue=cases_per_queue)
    for record in exercise.custody_report(CUSTODIAN)['assignments']:
        person, case = record['principal'], record['case']
        while (view := exercise.view(person, case)) is not None:
            exercise.submit(person, case, view['phase'], 'INSUFFICIENT')
    return exercise.custody_report(CUSTODIAN)


def dispatch(operation, parameters):
    """最小内嵌 API：只接受构造工具的显式参数，不启用任何传输或生产输入。"""
    if type(parameters) is not dict:
        raise ValueError('expected a parameter object')
    if operation == 'replay' and set(parameters) <= {'archive_pin', 'run_pin'}:
        return replay_receipt(**parameters)
    if (operation == 'review' and 'seed' in parameters
            and set(parameters) <= {'seed', 'cases_per_queue'}):
        return review_demo(**parameters)
    raise ValueError('unsupported operation or parameters')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    replay = commands.add_parser('replay', help='重放冻结构造归档以及精确候选结果')
    replay.add_argument('--archive-pin')
    replay.add_argument('--run-pin')
    review = commands.add_parser('review', help='演练独立参照、双队列及 AB/BA 收件流程')
    review.add_argument('--seed', required=True, type=int)
    review.add_argument('--cases-per-queue', default=4, type=int)
    args = parser.parse_args(argv)
    try:
        parameters = vars(args).copy()
        operation = parameters.pop('command')
        report = dispatch(operation, parameters)
    except (ValueError, RuntimeError, OSError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        parser.exit(2, f'ENG 构造验证未完成：{type(exc).__name__}: {exc}\n')
    print(json.dumps(report, ensure_ascii=True, sort_keys=True, indent=2, allow_nan=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
