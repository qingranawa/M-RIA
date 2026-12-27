# 自主研究本机角色路径隔离探针（工程候选）

## 1. 目的与适用范围

2026-12-27，从已验收的 `ENG/dev@df91cf546b6cbfae523411a3b85049352e0f57bf` 增补固定本机文件路径隔离测试，补充[公共准入能力核验](autonomous-admission-evidence.md)中“本机文件隔离未验证”的有限构造证据，以及[角色级V2计量账本](autonomous-role-ledger-v2.md)的作用域。两个独立子进程分别承担 evidence、mathematics 夹具任务；它们不是实际科研 Dot、没有科学问题、真实样本、计量资源或评审结论。父进程掌握全部材料，不能据此声称盲评。

`engineering.autonomous_isolation_probe` 只接受固定运行入口，不接受任意文件路径、执行命令或研究输入；每次新建合成临时目录，创建共享输入和两个角色各自的参考文件，主动建立指向另一角色参考文件的符号链接以检验别名访问，最终回读完整性。每个原生 Mac 子进程由 `sandbox-exec` 拒绝读写另一角色路径、改写共享输入、网络和 fork；继承环境仅包含 PATH 与 LANG，关闭其他可继承文件描述符，不提交任何真实证据。测试不扫描其他目录，不调用模型，也不把执行时长记入科学专项。

## 2. 原生 Mac 观察

CPython 3.9.6，父探针入口普通和 `-OO` 各执行一次；两个模式均使用固定 `-I` 子进程，不将父模式解释为子进程也采用 `-OO`。每次的两个角色均得到下列实测结果：

| 操作 | 实际结果 |
| --- | --- |
| 读取共享输入、独占创建自己的草稿、读取自己的草稿 | 三项成功 |
| 读取、列出、写入对方参考路径 | 三项 EPERM |
| 经预设符号链接读取、写入对方文件 | 两项 EPERM |
| 从受保护的对方文件创建自己的硬链接 | EPERM |
| 写入共享输入、连接固定回环地址 | 两项 EPERM |
| 正常退出、草稿及共享原件回读 | 退出码 0，内容一致 |

原始 JSON（均不含真实材料或账号）：

- [普通模式原生观察](autonomous-isolation-probe-evidence/isolated-probe-native.json)：SHA-256 `64158eb80ddd58215e12771a730bf27007b11e66159d8b66c7021663ba9c5977`，0.363127270 秒，OBSERVED。
- [父入口优化模式原生观察](autonomous-isolation-probe-evidence/isolated-probe-native-OO.json)：SHA-256 `edbc296170a811481f2dcc4dbc97d31f615ee1f5cefd0ad4baf97720828eeb89`，0.366553426 秒，OBSERVED。
- [嵌套执行器受限观察](autonomous-isolation-probe-evidence/isolated-probe-restricted.json)：SHA-256 `e86e1e796e3a0aed03c05c5a9097fd655d78b81507a9eeb0911b198a5ba5ee96`，两个子进程均未取得合格 JSON，UNVERIFIED。未把无法应用叠加沙箱的结果改为通过。

原件记录各角色 profile 摘要、固定子程序摘要、UTC 起止、单调时钟、各操作返回类别、退出状态与参考文件完整性。动态临时路径导致 profile 摘要随每次运行改变；不使用耗时或摘要推导可保证的硬停止或科学计量。

## 3. 恢复工作与验收边界

- 角色标签、两个隔离的本机进程及路径拒绝，不验证实际 Dot 的对话、记忆、模型上下文、跨会话工具授权和输出隔离。
- 此次仅核验固定合成路径及操作；没有验证所有文件路径、已有硬链接副本、外部复制、父进程或共享服务的隔离。网络为固定回环负例；未验证服务端计量及硬停止。即使所有正负控和完整性通过，探针始终不给出科学调度授权。
- 实际独立评审还需各真实会话和计量通道的原始绑定记录、实际未泄露的输入与封存/解盲记录、独立核验证据，以及可信正有理计量因子和服务端绝对终止能力。此工程结果不改变 IRRM、JR02、RICM-1 的已有研究状态、历史缺失原件、预算或冻结基线。

## 4. 复现

```sh
python -m unittest engineering.autonomous_isolation_probe_test
python -OO -m unittest engineering.autonomous_isolation_probe_test
python -m unittest engineering.eng_v002_test
python -m unittest engineering.autonomous_role_ledger_test engineering.autonomous_research_test engineering.autonomous_admission_test engineering.autonomous_isolation_probe_test
# 仅原生 Mac 能实际应用该受限 profile 时：
python -m engineering.autonomous_isolation_probe
python -OO -m engineering.autonomous_isolation_probe
```

七项新增合同测试分别在普通及 `-OO` 模式通过，覆盖正负控、缺件、错误码、异常退出、角色及字段形状和完整性标志。原77项及新7项自主工程测试两种模式各84/84，现有 ENG 构造回归通过17/17（其中七项为本次新增、已计入上述84项，不重复相加）。复用既有 ENG 单元测试入口，使普通的跨平台工程合同随现行 MQG 执行；不把 Mac 原生夹具设为 Ubuntu 或 Windows 的必需通过项。
