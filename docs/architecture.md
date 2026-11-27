# 工程架构与运行指南

本文描述工程使用方式，不改变冻结规范。Python 3.10 及以上，冻结工具使用标准库。各原始包及归档是参考实现和审议证据；新增入口与验收代码位于冻结目录之外，不能取代参考引擎。参照 [M4 架构](../proposals/RP-004/v0.3/M-RIA-RP-004_v0.3_M4_review.md)、[M5 工具](../proposals/RP-005/v0.4/M-RIA-RP-005_v0.4_M5_review.md) 和 [RP-006](../proposals/RP-006/v0.2/README.md)。

流程：输入事实与配置经人工核验后由 M4 参考引擎进行测量和 G1 计算；M5 负责试评流程及报告；联合工具从 M5 归档进行候选研究与验证。其哈希、时间和角色字段检查均不能证明现实世界中的身份、授权、墙钟时间或数据隔离。历史记录须按原版本重放。

## 独立运行冻结验收

从仓库根目录，在 PowerShell 或 Linux shell 中使用对应平台的 Python 3.10+ 命令。以下示例为直接调用原始工具；执行前后须核查冻结文件，保留原始输出及错误输出。不要使用 `-O` 或 `-OO`，也不要依赖优化模式运行断言测试。

```text
python proposals/RP-001/Rev.3/M-RIA-RP-001_Rev.3_G1_validation.py
python proposals/RP-002/v0.2/M-RIA-RP-002_v0.2_M2_validation.py
python proposals/RP-003/v0.2/M-RIA-RP-003_v0.2_M3_validation.py
python proposals/RP-004/v0.3/validate.py
python proposals/RP-005/v0.4/validate_m5.py
python proposals/RP-006/v0.2/validate_joint.py
```

各工具须使用其文档要求的工作目录和环境；原始结果的逐字节比较、子进程优化检查及输出签名也是验收组成部分，单看退出码不够。PREP-02 的 `preflight.py --out <新目录>` 会生成证据文件；选择仓库外有权限的新路径，勿覆盖历史结果，细节见 [PREP-02](../research/PREP-02/README.md)。Linux、GitHub Actions Windows 与用户本地 Windows 的结果应分别保存，不能相互替代。

真实研究数据不得放入仓库；在授权的隔离存储中操作。构造样例和参考实现不授予现实访问、签名或发布权限。

## 统一工程入口

在仓库根目录使用 Python 3.10+。`status` 的研究人数和案件数是 2026-11-27 快照，未来需依据真实记录更新；本入口不签发行政批准。

```text
python -m engineering status
python -m engineering baseline
python -m engineering integrity
python -m engineering regression all --out <不存在的输出目录>
python -m engineering regression M4 --out <不存在的输出目录>
python -m engineering engine --out <不存在的输出目录>
python -m engineering pilot --help
python -m engineering joint --help
```

`engine --out <新目录>` 调用 M4 合成示例。`python -m engineering engine --input <输入.json> --out <新文件.json>` 使用冻结引擎计算显式输入：顶层包含 `roles`、`authorities`、`configurations` 数组、`plan`、`case`、`evaluation`；配置、计划和案件各自提供 `content`、`actor`、`at`，计算请求提供 `actor`、`at`。各内容结构、配置摘要、计划摘要、角色和时间约束均以冻结引擎为准；调用者必须提供已核实的事实与授权，包装器不会生成或认证这些信息。输出包含结果和可校验的参考引擎归档，不赋予真实决策权限。输出文件必须不存在。

`pilot`、`joint` 透传参数至对应冻结工具；具体参数以工具帮助与冻结文档为准。保存自动化生成的原始输出和摘要，独立核验其完整性后再用于审议。不同平台各自运行并留存证据。
