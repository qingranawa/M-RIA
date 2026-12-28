"""工程入口：委托已冻结的参考实现，不复制模型算法。"""
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys

from engineering.v003_ricm_readiness import registry_path

ROOT = Path(__file__).resolve().parent.parent
BASELINES = {
    'M1': 'RP-001 Rev.3', 'M2': 'RP-002 v0.2', 'M3': 'RP-003 v0.2',
    'M4': 'RP-004 v0.3', 'M5-P': 'RP-005 v0.4',
    'PREP-02': 'PREP-02', 'RP-006': 'RP-006 v0.2',
}
COMMANDS = {
    'integrity': 'engineering/baseline_check.py',
    'governance': 'engineering/governance_check.py',
    'regression': 'engineering/regression.py',
    'engine': 'research/IRRM/proposals/RP-004/v0.3/demo.py',
    'pilot': 'research/IRRM/proposals/RP-005/v0.4/pilot.py',
    'joint': 'research/IRRM/proposals/RP-006/v0.2/joint.py',
}


def jr02_snapshot():
    """展示当前分支的 JR02 登记；不据此裁定批准、续跑或验收。"""
    registry = json.loads(registry_path(ROOT).read_text(encoding='utf-8'))
    if not isinstance(registry, dict) or not isinstance(registry.get('proposals'), list):
        raise ValueError('提案登记须为数组')
    entries = [p for p in registry['proposals'] if isinstance(p, dict) and p.get('id') == 'R-JR02-001']
    if len(entries) > 1:
        raise ValueError('R-JR02-001 登记重复')
    entry = entries[0] if entries else {}
    approval = entry.get('conditional_approval') or {}
    if not isinstance(approval, dict):
        raise ValueError('R-JR02-001 启动登记无效')
    state = approval.get('status')
    started_at = approval.get('started_at_utc')
    started = None
    if state in ('conditional_approved_pending_start_gates', 'amendment_approved_pending_pr_merge'):
        if started_at is None and entry.get('status') == 'candidate':
            started = False
    elif isinstance(started_at, str):
        try:
            day = datetime.strptime(started_at, '%Y-%m-%dT%H:%M:%SZ').date().isoformat()
        except ValueError:
            day = None
        if day is not None and state == 'started_' + day and entry.get('status') == 'in_research':
            started = True
    version = entry.get('version')
    return {
        'JR02_proposal': 'R-JR02-001 ' + version if isinstance(version, str) else None,
        'JR02_approval': state.upper() if started is not None else None,
        'JR02_started': started,
        'JR02_started_at_utc': started_at if started is True else None,
        'JR02_continuation_status': approval.get('continuation_status') if started is True else None,
    }

def main():
    if len(sys.argv) < 2 or sys.argv[1] in ('-h', '--help'):
        print('用法: python -m engineering {status|baseline|integrity|governance|regression|engine|pilot|joint} [参数]')
        print('engine 调用冻结版合成示例；其他参数直接传给相应冻结工具或工程工具。')
        return 0
    command, args = sys.argv[1], sys.argv[2:]
    if command in ('status', 'baseline'):
        if args:
            print('此命令不接受参数', file=sys.stderr)
            return 2
        try:
            jr02 = jr02_snapshot()
        except (OSError, ValueError) as exc:
            print('无法读取 JR02 治理登记: ' + str(exc), file=sys.stderr)
            return 1
        obj = {
            'snapshot_date': '2026-12-06',
            'status_basis': 'JR02 来自当前分支机器登记；其他状态为注明日期的历史快照；不推断仓库外情况',
            'candidate_baselines': BASELINES,
            'PR-13': {
                'state': 'MERGED_LIMITED_SCOPE',
                'merge_commit': 'df9a21bced76fc0e14db62b38a7b3465454d2a77',
            },
            'JR01_theory_review': 'ACCEPTED_LIMITED_SCOPE',
            'JR01_formal_ruling': 'SIGNED_2026-12-06',
            **jr02,
            'empirical_validation': 'NOT_COMPLETED',
            'real_cases': 0,
            'independent_human_reviewers': 0,
            'GJ-1': 'NOT_STARTED',
            'M5-E': 'DEFERRED',
            'M6': 'NOT_COMPLETED',
            'release': 'NOT_AUTHORIZED',
        }
        print(json.dumps(obj, ensure_ascii=False, indent=2))
        return 0
    if command not in COMMANDS:
        print('未知命令: ' + command, file=sys.stderr)
        return 2
    # 防止 demo 默认写入既有目录，避免覆盖样例或历史证据。
    if command == 'engine':
        if '--input' in args:
            COMMANDS['engine'] = 'engineering/engine_input.py'
        elif len(args) != 2 or args[0] != '--out' or Path(args[1]).exists():
            print('engine 合成示例需要不存在的输出目录：--out PATH；自定义输入使用 --input FILE --out FILE', file=sys.stderr)
            return 2
    env = dict(os.environ, PYTHONOPTIMIZE='0', PYTHONIOENCODING='utf-8', PYTHONDONTWRITEBYTECODE='1')
    return subprocess.run([sys.executable, str(ROOT / COMMANDS[command]), *args], env=env).returncode


if __name__ == '__main__':
    sys.exit(main())
