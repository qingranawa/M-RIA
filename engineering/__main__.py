"""工程入口：委托已冻结的参考实现，不复制模型算法。"""
import json
import os
from pathlib import Path
import subprocess
import sys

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
    'engine': 'proposals/RP-004/v0.3/demo.py',
    'pilot': 'proposals/RP-005/v0.4/pilot.py',
    'joint': 'proposals/RP-006/v0.2/joint.py',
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
        obj = {
            'snapshot_date': '2026-12-06',
            'status_basis': '仓库可核验记录；不推断仓库外情况',
            'candidate_baselines': BASELINES,
            'PR-13': {
                'state': 'MERGED_LIMITED_SCOPE',
                'merge_commit': 'df9a21bced76fc0e14db62b38a7b3465454d2a77',
            },
            'JR01_theory_review': 'ACCEPTED_LIMITED_SCOPE',
            'JR01_formal_ruling': 'SIGNED_2026-12-06',
            'JR02_proposal': 'R-JR02-001 v0.1',
            'JR02_approval': 'AMENDMENT_APPROVED_AND_STARTED_2026-12-06',
            'JR02_started': True,
            'JR02_start_record': 'modules/IRRM/extensions/JIRRM/reviews/JR02第一阶段启动记录-2026-12-06.md',
            'JR02_branch': 'JR02/001-first-phase-research',
            'JR02_base_commit': '3e62d3658230416526980c24e137950babbcf8d9',
            'JR02_ai_resource_cap_hours': 16,
            'JR02_independent_human_review_required_for_final_acceptance': True,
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
