# AI 自主研究编排账本（工程候选）

## 使用范围与边界

`engineering/autonomous_research.py` 提供跨研究任务**单个前瞻授权批次**的共同预算、证据索引与独立回执核查。它是协调层，不是新的科学计算引擎；既有 research-validation 的规划、隔离分区、确定性执行、checkpoint 和局部 attempt ledger 仍负责运行。既有 ENG 冻结回放组件仍负责冻结示例复现，JR02/RICM 的历史对账仍按原始凭证与正式异常处置处理。

本库接受相互分离的工程夹具、模拟、公开资料分析和受限资料分析类别，但**登记并不授予**实际研究、数据使用、外部许可或科学验收权限。受限资料保留在合法的私有工作环境；SQLite 文件只记标识、摘要和计量窗口，不写入源数据或模型输出。含私有标识、计量信息的数据库也不得提交公开仓库。当前测试全为合成软件夹具，无真实研究或评审人员数据。

## 工程接口

- `create(path, batch, budget_seconds, authority, legacy_accounting)`：开立一个明确的新授权批次。哈希绑定授权原件，历史未知只以 `unverified` 登记，不核定为零，不沿用未经证实的历史剩余量。预算按 AI 等效秒计量；确切计量换算办法由生效授权确定，人时、资金、外采和其他资源仍独立核对。
- `register`：输入原件字节、源标识与分类，返回独立保管的外部 Anchor。源标识不可重用，文件字节不入数据库。
- `plan`：锁定研究模式、规范 Git 提交、预登记设计、执行器版本和输入证据引用；模拟不能将受限资料直接登记为模拟输入，分类须经过另行核验。
- `reserve`、`transition`：统一协调者向各模块任务分配前瞻预算预留。原子 SQLite 写入结合外部 Anchor 的比较，防止同一批次多个 Dot 同时超额预留。未执行的任务可释放；中断后标记 `unknown`，继续保留整笔预算并封锁该计量通道，直至提供原件结算。不以失联或日志缺失推算零工时。
- `start_manifest`、`start`：仅已预留任务可启动。先取得独立计时来源的启动原件，绑定批次、任务、通道和 Unix 纳秒开始时间；将新外部 Anchor 独立封存后才开始执行。开始原件不能重复使用，同一通道的下一任务不能早于前次终止时间。实际时间的真实性不由哈希证明，须核查原件来源与计时基准。
- `meter_manifest`：将可核原始计量凭证的摘要、任务、通道与活跃窗口绑定成确定性记录。窗口采用 UTC Unix 整数纳秒，同一来源基准；开始、终止与计量窗口通过确定性绑定核查，活动不得早于已锁定的开始时刻或晚于终止时刻；相同 lane 的窗口不得重叠，不同并行 lane 分别累计；每个任务实际窗口合计向上舍入到秒。原始计量凭证不得给多个任务重复计入。若平台只提供一个汇总工时，先完成独立归属核查并取得可审计的逐任务原件，不直接拆分推估。
- `execution_manifest`：绑定计划、规范版本、设计/执行器/输入证据摘要及实际输出工件摘要。输出可直接是既有 validation runner 的导出原件（保留其 checkpoint 独立回执进行原有专用复核），也可为其他工程执行的原件。
- `settle`：验证上述绑定，登记实际计量；失败仍计量，但不能登记成功工件；超出预留的真实计量照实记录。实际支付超额和预算包含未结算预留的风险分别列示；发生超额禁止继续预留及启动，不能修改历史消除超额。
- `status` 与 `verify_run`：依赖协调者独立保管的外部 Anchor，重放完整事件序列及业务约束；再次核对调用方提交的原始授权、计划、输入、计量、结果文件字节。输出是工程完整性核对，明确不证明计量真实性、授权有效性、独立评审人身份或科学有效性。

## 最小工程夹具

以下固定示例没有调用任何科学模型；源数据和授权均为合成夹具。所有返回的 Anchor 必须立即存到独立受控位置，不能在同一个 SQLite 数据库里读取当前摘要后称为独立证明。

```python
from engineering.autonomous_research import ResearchLedger

ledger, head = ResearchLedger.create("fixture.sqlite3", batch="fixture-01",
    budget_seconds=60, authority=b"synthetic fixture", legacy_accounting="unverified")
artifacts = {
    "design": b"synthetic design",
    "adapter": b"synthetic adapter",
    "source": b"synthetic input",
}
for identifier, kind in (("design", "plan"), ("adapter", "adapter"), ("source", "synthetic-input")):
    head = ledger.register(head, source=identifier, kind=kind, content=artifacts[identifier])
head = ledger.plan(head, plan="fixture-plan", mode="engineering-fixture",
    protocol_commit="a"*40, design="design", adapter="adapter", inputs=["source"])
head = ledger.reserve(head, run="run-01", plan="fixture-plan",
    lane="fixture-lane", reserve_seconds=10)
artifacts["start-original"] = b"synthetic start provenance"
head = ledger.register(head, source="start-original", kind="start-original",
    content=artifacts["start-original"])
artifacts["start-receipt"] = ledger.start_manifest(head, run="run-01",
    started_ns=0, original="start-original")
head = ledger.register(head, source="start-receipt", kind="start-receipt",
    content=artifacts["start-receipt"])
head = ledger.start(head, run="run-01", started_ns=0,
    original="start-original", receipt="start-receipt")

# 仅演练封装结果：生产使用须由受控计量/执行工具提供可核原始凭证。
artifacts["raw-meter"] = b"synthetic meter original"
artifacts["result"] = b"synthetic result"
for identifier, kind in (("raw-meter", "meter-original"), ("result", "result-artifact")):
    head = ledger.register(head, source=identifier, kind=kind, content=artifacts[identifier])
windows = [[0, 1_000_000_000]]
artifacts["meter"] = ledger.meter_manifest(head, run="run-01",
    original="raw-meter", intervals=windows, finished_ns=1_000_000_000)
artifacts["receipt"] = ledger.execution_manifest(head, run="run-01", result="result")
for identifier, kind in (("meter", "meter-receipt"), ("receipt", "execution-receipt")):
    head = ledger.register(head, source=identifier, kind=kind, content=artifacts[identifier])
head = ledger.settle(head, run="run-01", outcome="settled", intervals=windows, finished_ns=1_000_000_000,
    meter="meter", original="raw-meter", receipt="receipt", result="result")
assert ledger.status(head)["available_seconds"] == 59
assert ledger.verify_run(head, run="run-01", authority=b"synthetic fixture",
    sources=artifacts)["scientific_acceptance"] is False
```

## 接入及检查责任

一个授权批次只建立一个共同数据库，由主 Dot 原子预留、签验和保管回执；不能为同一预算另开数据库。跨批次不复用预算、原始凭证或同时计量的通道，批次授权、通道全局归属、同一计量源的不同裁分及异常重放由独立复核负责。SQLite 只适用于一个支持本地文件锁的共享文件系统；不可向多个文件副本独立分派预算。执行器接收预留后还须主动限时、独立采集原件，本账本不替代平台强制限时。数据库损坏、外部回执失配、提交后回执丢失时停止新增写入，按正式异常处置恢复可信链，不能把内部最新摘要自行宣布为独立原件。原件未核实的已启动任务不得伪填零秒结算。

运行测试：`python -m unittest -v engineering.autonomous_research_test`。单模块工程测试不意味着远端 MQG 已运行；待独立复审后，后续集成可将本测试显式纳入对应必需检查，当前补丁不修改工作流或冻结科学规则。
