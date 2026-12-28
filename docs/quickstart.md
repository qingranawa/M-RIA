# 快速入门 | Quick start

本指南复用 M4 冻结参考引擎的构造示例，不创建新的评分规则，不代表真实试评授权。This guide runs the existing synthetic reference-engine example; it does not constitute empirical validation or research authorization.

## 运行 | Run

需要 Python 3.10 或更高版本及 Git。冻结工具仅依赖 Python 标准库。以下命令适用于常见 shell；如系统使用 python3 命令，请相应替换。

```sh
git clone https://github.com/qingranawa/M-RIA.git
cd M-RIA
python -m engineering status
python -m engineering engine --out ../mria-synthetic-demo
```

输出目录必须不存在，重复运行时更换目录名称。建议保存执行时的 Git commit 和 Python 版本。

```sh
git rev-parse HEAD
python --version
```

## 示例与输出 | Example and outputs

示例由 [demo.py](../research/IRRM/proposals/RP-004/v0.3/demo.py) 调用冻结验证程序中的构造夹具，使用虚构案件与虚构权限记录。无需收集真实数据或自行构造输入。程序导出归档并重放计算，检查重放结果摘要与运行标识一致。

| 文件 | 含义 / Meaning |
| --- | --- |
| case.json | 构造案件 / Synthetic case |
| result.json | 四臂候选计算结果 / Candidate four-arm results |
| archive.json | 可重放的计算归档 / Replayable archive |
| trust_fixture.json | 构造角色与权限主体 / Synthetic trust fixture |
| archive.sha256 | 归档摘要 / Archive digest |

终端打印案件、运行与归档标识，以及 A/B/C/D 四臂的区间和 G1 结果。A 使用旧目录及 IRI₇，B 使用新目录及 IRI₇，C 使用新目录及 IRI₅，D 使用新目录及 IRI₅ 和研究阈值。未知评分按冻结规范形成区间；区间及 G1 结果须按对应规则理解，不能解释为统计置信区间或正式批准。

The printed bounds and G1 values are candidate outputs. Unknown scores contribute to bounds according to the frozen specification; these are not statistical confidence intervals. No output grants actual authority to initiate research.

进一步阅读 [模型与变量](model.md)、[工程架构](architecture.md) 和 [审议状态](../governance/review-status.md)。自定义输入和真实研究必须另行满足相应配置、证据与授权要求。不要向公开仓库提交真实案件、身份资料、凭据或未解盲数据。
