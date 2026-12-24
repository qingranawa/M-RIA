# 科学验证基础设施

## 1. 用途与边界

基础设施管理实验定义、合成夹具执行、检查点和核验报告，可为 IRRM、JIRRM、RICM 提供统一接入。当前仅开放离线工程夹具，不改变模型、参数、判据、冻结规范或既有研究协议。试验运行结果仅用于工程验收。

公共实现位于 `engineering/research_validation/`，测试位于其 `tests/`。独立 GitHub Actions 工作流 `.github/workflows/mqg-rvc.yml`（MQG/RVC）在 Ubuntu 和 Windows 检验工程夹具，规范聚合状态为 `MQG / RVC / Required Fixture Results`，不替代既有 CI。名称迁移期间保留 `Research Validation Gate` 以兼容原必需状态。验证研发分支全部拉取请求（包括公共基线同步）完整执行该门禁；发行集成按来源或实际相关文件变更执行独立检查，其他发行改动仅核查范围。其余分支治理及长期规划由公共治理机制登记。

## 2. 本机演示

需要 Git 工作树和 Python 3.11，无第三方 Python 依赖。先选择 Git 工作树之外一个尚不存在的目录：

```bash
python -m engineering.research_validation demo --out /tmp/mria-validation-example
python -m unittest discover -v -s engineering/research_validation/tests
```

Windows 可将输出改为当前账户拥有的绝对临时路径，例如 `"$env:TEMP\mria-validation-example"`。演示只运行四个确定性参数网格夹具。命令打印阶段、完成数、预登记锁、结果根和尝试事件链根的 SHA-256 摘要。可读报告位于 `<out>/plan/validation/reports/report.json`。

使用独立保留的三个摘要核验结果，以下尖括号为需替换的实际值：

```text
python -m engineering.research_validation verify --workdir <out>/plan --partition validation --dataset <out>/datasets/validation.jsonl --lock-sha256 <锁摘要> --result-sha256 <结果摘要> --ledger-sha256 <账本摘要>
```

`report` 接受相同的工作目录、分区、数据路径和锁摘要，用原始检查点复算报告，不运行夹具。不完整运行保留实际计数和 `incomplete`；未经独立锚证明的恢复不升级为可信完成。

## 3. 工程接口与执行设计

应用以本地可信代码登记适配器，配置只包含数据，不导入模块、不执行命令、不调用模型供应商。下表是执行设计，不预先决定科学抽样方法、指标或验收规则。

| 类型 | 配置 | 执行 |
|---|---|---|
| 蒙特卡洛 | `monte_carlo`，`levels`、`draws` | 从登记的离散因子水平按确定性序列重复抽取 |
| 边界条件 | `boundary`，`levels` | 每因子首末两个登记值，其他因子置于首个水平 |
| 全局敏感性 | `global_sensitivity`，`levels` | 逐索引执行预登记全因子组合，供后续方法分析 |
| AI 独立评审 | `ai_independent_review`，`reviewers` | 每案拆至不同夹具席位；回调仅收到该席输入及私有副本，不把其他席输出传入 |
| 对抗性反例 | `adversarial_counterexample`，`variants` | 应用显式登记的夹具字段变化，验证反例处理接口 |
| 缺失证据 | `missing_evidence`，`masks` | 对固定输入移除预登记字段，入锁前拒绝不存在的字段 |
| 参数搜索 | `parameter_search`，`levels` | 按笛卡儿积索引逐一运行候选组合，不自行选择最优参数 |
| 跨模型联合 | `cross_model`，`scenarios` | 向明确登记的组合夹具入口调度每个场景 |

- `write_fixture_dataset(path, rows)` 写入显式声明工程夹具的本机 JSONL；每条记录含唯一 `id` 及 JSON 对象 `payload`。
- `preregister(config, calibration, validation, out)` 核验两组都在工作树外，检测原始 ID 或规范化载荷重复，并按两组锁定设计实际展开适配器输入后再次拒绝载荷交集；锁定源数据与有效展开的计数及摘要、运行设计、种子域与适配器版本。不覆盖已有锁。
- `run(out, partition, dataset_path, lock_sha256, adapter, workers=..., batch_size=..., max_units=...)` 只加载指定分区并重新验证源数据及真实展开摘要。固定输入、种子与适配器下，调度顺序、线程数、批大小和断点不改变结果摘要；资源时间与账本摘要允许有差异。种子域由预登记基础设计与两组源摘要确定，不循环依赖有效展开摘要。这里的重叠判断针对适配器接收的规范化 JSON 载荷，不证明人与组织、语义等价类或统计独立性。
- `adapters.core_adapter` 复用 CORE `RunRequest` 和 `ModelDispatcher`；`cross_model_adapter` 复用 CORE `PlanRequest`，ENG 与各模型通过既有可信适配器接入，计算逻辑仍由原实现负责。适配器版本由调用者固定并核对。
- `isolated_review_adapter` 针对不同席位接受不同的本机夹具回调。它不连接专业 AI 服务，也不提供进程级沙箱或作出实际独立性认证。实际研究需另行验证执行环境、权限及评审独立性。
- `report` 输出完成数、预期数及约定 `metrics` 数值字段的计数、最小值、最大值和均值；不执行推断统计。`verify` 用独立保留的摘要核验检查点和已导出文件。锁摘要、结果摘要及独立资源事件链摘要是完整性锚，不是身份签名。调用者需要在工作目录之外独立保存原始 `checkpoint_anchor(summary)`（结果根、账本根及事件数）。恢复传入 `previous_checkpoint=此前独立保存的锚`；不能从可修改的本机报告临时算出新锚替代此前的凭证。

成功结果、尝试状态和追加事件链在同一 SQLite 事务中提交；每个结果必须与唯一成功尝试及其终结事件对应，拒绝范围错误、事件孤立、删除、重复和投影不一致。恢复先核验此前导出和调用者保留的两根凭证，失败单位留待下一次运行。未知尝试单独计数，不猜测耗时。

异常退出后若检查点已经超前于此前可核验凭证，或没有独立保留的凭证，默认拒绝续跑。只有显式 `allow_unanchored_recovery=True` 才允许受限恢复，账本永久保留恢复标记，全部单位完成仍为 `complete-unanchored`、`trusted_complete=false`。已有凭证不匹配时即使设置受限恢复也拒绝；结果与账本都需要独立核验。本机 `report` 仅重新计算、未核对独立外部凭证，明确标为未验证且不能提取此前执行凭证；完整核验使用 `verify`。空数据库在初始发布前原子创建；既存零字节文件仅在未留存任何此前凭证或导出时允许显式受限恢复。不保证有副作用的回调恰好执行一次，接口只用于可重复的可信本机夹具。资源报告中的耗时是各回调单调时钟用时之和，不代表人时、外部模型工时或费用。

## 4. 数据、检查点与规模

工作目录与输入夹具均置于 Git 仓库外；无法安全核验仓库边界时拒绝操作。每个分区分别存储原始数据证据和导出；运行入口不接受第二分区的数据文件。

```text
<外置工作目录>/
  datasets/                      原始工程夹具，两分区各自文件
  plan/
    lock.json                    预登记配置、源与有效展开承诺，不含输入记录
    calibration/                 校准夹具运行目录
      raw/units.sqlite3          逐单位原始输出、摘要、追加尝试事件链
      raw/writer.sqlite3         进程间互斥锁
      logs/resources.json        尝试数、失败及可测用时
      statistics/summary.json    已完成输出的确定性汇总
      reports/report.json       可核对的最终或中间报告
    validation/                  独立的同构验证目录
```

单位索引流式遍历、按批调度并增量落盘，不先构建笛卡儿积；预登记有效载荷查重需要保存摘要集合，运行仅复核所选分区。当前本地限制为每分区 20 万个夹具记录、256 MiB 源 JSONL、100 万个运行单位，单条规范化 JSON 上限 1 MiB；实际运行需根据机器内存和输出占用分批。报告从提交行按索引流式复核，重复内容、缺失文件及摘要不符不会被默认为成功。

大规模使用时按实验 ID、锁摘要、分区及分片编号在受控对象存储或加密私有数据卷分类管理，固定输入与结果清单摘要，保留权限隔离、独立保管、留存周期、资源预算和复算说明。在正式研究方案中另定分片分配与跨分片查重，验明各分片并复算总清单后再归档。Git 只保存框架、配置模板、许可公开的合成夹具和摘要证据，不保存大规模原始输入、原始输出或个人资料。当前不配置远端存储，也不将 fixture 标签视为数据真实性或权限的证明。可修改本机全部 SQLite 和导出文件的主体可重新计算未经外部保留的摘要；真实性需独立保管的凭证及必要身份签名，不能由框架自证。
