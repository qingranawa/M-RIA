# 工程架构与运行指南

工程工具使用 Python 3.10 及以上版本，冻结工具仅依赖标准库。原始程序及归档作为参考实现和审议证据保存。新增工程入口与验收代码位于冻结目录之外，计算规则以参考引擎为准。

相关文档：[M4 参考引擎](../research/IRRM/proposals/RP-004/v0.3/M-RIA-RP-004_v0.3_M4_review.md)、[M5 试评工具](../research/IRRM/proposals/RP-005/v0.4/M-RIA-RP-005_v0.4_M5_review.md) 和 [RP-006 联合工具](../research/IRRM/proposals/RP-006/v0.2/README.md)。

事实与配置经人工核验后，由 M4 引擎完成测量和 G1 计算。M5 负责试评及报告，联合工具依据 M5 归档完成后续研究与验证。实际身份、授权、运行时间和数据隔离须独立核验。历史记录按原版本重放。

## 总体架构

| 层级 | 组成 | 责任边界 |
|---|---|---|
| 科学模型层 | IRRM、JIRRM、RICM 及未来科学模型 | 维护科学规范、模型版本、证据条件与裁定规则 |
| 核心工程层 | CORE、ENG | CORE 管理模型注册、版本钉扎与调度，ENG 承担统一计算、运行适配和复现 |
| 应用生态层 | M-RIA 应用生态（MAE） | 提供应用产品、交互界面、开放接口和配套工具 |

计算请求由 MAE 应用按统一契约和权限提交，经 CORE 解析模型与依赖版本，由 ENG 执行相应适配和计算。应用负责呈现结果、证据引用及适用范围，不重复实现科学计算逻辑。产品可以独立测试、版本化、部署和发布，兼容关系与版本证据随发行记录登记。产品职责、前端技术方向及目录规划见 [MAE 产品规划与架构设计](../governance/mae.md)。

## 运行冻结验收程序

在仓库根目录使用 PowerShell 或 Linux shell，按各工具要求的工作目录和环境执行以下命令。关闭 Python 优化模式，不使用 `-O` 或 `-OO`。

```text
python proposals/RP-001/Rev.3/M-RIA-RP-001_Rev.3_G1_validation.py
python proposals/RP-002/v0.2/M-RIA-RP-002_v0.2_M2_validation.py
python proposals/RP-003/v0.2/M-RIA-RP-003_v0.2_M3_validation.py
python proposals/RP-004/v0.3/validate.py
python proposals/RP-005/v0.4/validate_m5.py
python proposals/RP-006/v0.2/validate_joint.py
```

执行前后核对冻结文件。记录退出码并保留原始 stdout 和 stderr，按照对应规范进行逐字节比较、子进程优化检查及输出签名核验。

PREP-02 使用 `preflight.py --out <新目录>` 生成证据文件。输出目录应位于仓库之外，具有相应权限且不覆盖历史结果，详见 [PREP-02](../research/PREP-02/README.md)。

Linux、GitHub Actions Windows 和本地 Windows 的验证结果分别保存。真实研究数据在授权的隔离存储中处理，访问、签名和发布须取得实际授权。

## 统一工程入口

在仓库根目录使用 Python 3.10 及以上版本。`status` 显示截至 2026-12-06 的仓库登记快照；案件和评审员数值不代表对仓库外情况的断言。PR #13 的限定范围合并、JR01 文档理论复核建议、正式裁定/GJ-1/M5-E 状态分开报告。真实启动批准另行办理。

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

### 计算输入

`engine --out <新目录>` 运行 M4 构造示例。使用以下命令计算指定输入：

```text
python -m engineering engine --input <输入.json> --out <新文件.json>
```

输出文件必须不存在。输入结构如下：

| 字段 | 内容 |
|---|---|
| `roles` | 角色 |
| `authorities` | 权限主体 |
| `configurations` | 配置数组 |
| `plan` | 研究计划 |
| `case` | 案件 |
| `evaluation` | 计算请求 |

配置、计划和案件分别提供 `content`、`actor` 和 `at`，计算请求提供 `actor` 和 `at`。字段结构、配置摘要、计划摘要、角色和时间要求以冻结引擎为准。输入须使用已核实的事实和授权记录。

输出包含计算结果及可校验的参考引擎归档，正式决定另行授权。

### 试评与联合工具

`pilot` 和 `joint` 将参数传递至对应冻结工具，具体用法见命令帮助及冻结文档。各平台分别运行并保存原始输出与摘要，经独立核验后用于审议。


## 跨模块验证基础设施

规模化验证作为跨模块的工程支撑，由 CORE 解析模型与配置身份、ENG 提供通用执行能力，验证设施负责计划锁定、数据分区、独立调度、运行记录及工件追溯。权威科学规范和正式研究档案由各模型所属模块维护，应用界面不承担验证判据。分支、目录、工件存储及验收边界见 [科学验证战略与基础设施治理](../governance/research-validation.md)。
