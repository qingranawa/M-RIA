# ENG-002 证据索引

- `environment.json`, `0.*`–`3.*`：Codex Cloud Linux 现有锚定、负向、入口及完整构造回归命令与退出码和原始输出。`regression/summary.json` 有每个子命令、退出码、环境、报告比较与输出摘要；同目录保留原始子进程 stdout/stderr、断言探针、前后文件清单及 PREP 结果。路径是运行时路径，复现时需使用新的输出目录。
- `math.*`, `sqs.*`, `m4.*`, `m5.*`, `m6.*`：各单元独立测试的 stdout、stderr 与退出码；命令、规范依据和测试数见 `../units/` 对应记录。`sqs-counterexample.*` 是已知缺陷的反例；测试的 expected failure 不能计为通过。`m6-initial-failed.stderr` 是测试开发时错误假设的保留记录，解释见单元报告。
- `m4-read-repro.*`：读取内存对照，命令 `python tests/eng002_m4_read_repro.py`；`m4-existing.*` 是现有入口测试。
- `final-independent/results.json` 记录统一重跑的命令、退出码、环境及逐项原始输出；该次 SQS 有一个 expected failure；之后新增测试见 `final-independent-v2/results.json`，SQS 有三个 expected failures，均为 SQS-01。
- `supplement/results.json` 为后续扩充的数学、SQS 和 M5 测试实际重跑结果；SQS 17 项中 3 项为同一缺陷的 expected failure。
- `final-baseline.*`：修改工程入口之后运行 `python engineering/baseline_check.py` 的工作树结果。
- `../evidence-governance/`：独立临时 Git 仓库测试普通及 -OO 运行、GitHub API 的记录；远程 Windows 构造运行有 GitHub 状态但 artifact 获取被拒。未获得用户本地 Windows 原始记录。

运行环境均为构造数据；任何输出均非真实研究结果。参见各报告中的 PARTIAL / NOT_TESTED 和信任边界。
