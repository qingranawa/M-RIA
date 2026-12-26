# JR02 第一阶段资源对账交接

本页是行政对账工具的说明，不是新的研究裁定、正式台账、资源调整、技术复核或验收。JR02 第一阶段历史启动时间为 2026-12-06 07:17:33 UTC；已用与剩余时间仍未知，**不得续跑**。JR01 的限定范围验收、独立人类审阅要求及 M05-E、GJ-1、M6 和发布状态不变。

## 已核对的证据

| 来源 | 可核验结论 | 未决项 |
|---|---|---|
| [PR #14](https://github.com/qingranawa/M-RIA/pull/14) 与 [启动条件正式裁定](../../reviews/JR02启动条件修订正式裁定-2026-12-06.md) | 纯理论第一阶段获准；初始执行与 AI 技术复核合计 16 AI 等效小时；保留独立人类审阅 | 不证明资源耗用或正式验收 |
| [历史启动登记提交](https://github.com/qingranawa/M-RIA/commit/faaf4a0db2e30c007dccfc5a78748543cfd1e58d) | 启动事实及原始台账来源 | 启动时间不是开始计算全部活动分钟的替代证据 |
| [角色变更和更新后的工作分支台账](https://github.com/qingranawa/M-RIA/commit/1e70a12ac38fbc55b9ef00899d88d94a5adf30e3) | 2026-12-14 仅更换为两条独立 Dot 工作流；历史 Luna、Sol 与后续 Dot 活动仍共用原上限；未核实余额前只做行政对账 | Luna 已有起止外部界限，但窗口含等待和空档；Sol 曾复核和修订，不能以旧快照计为零；两条接续工作流也须核对覆盖与可计量活动 |

锁定的 [R-JR02-001 v0.1 §6](../../research/proposals/JR02/R-JR02-001/v0.1/proposal.md) 保持原字节：SHA-256 为 `6b0adf217312036e132cbb11ec302475fc19e93f552be6fefd9e12400af5e512`。不将历史研究分支的两笔提交整体并回当前开发分支，不用提交时间、会话创建至末轮的墙钟时长或字符串形式的研究状态抵充账据。

## 责任人可以直接使用的交接

1. 在获得批准的原始记录位置，分别找回 Luna 执行、Sol 技术复核、接续 Dot 执行、接续独立 Dot 技术复核及应计入的对账活动凭证；先区分任务、输入摘要、活动段、明确等待和空闲。没有分段证据时保持缺失，不能把整个历史会话区间直接记为活跃。
2. 活动时间缺失但有可核验任务活动边界时，按 §6 保守计量并标为估算；不同工作流并行分别记账，同一工作流的重复或重叠窗口先人工辨别，不能相加两次。已证实无活动也要有覆盖依据，不等于没有找到记录。
3. 私下建立清单，以秒精确保留分钟份额；记录任务、会话标识、输入摘要、活动起止、计量方法、引用及四类工作流覆盖依据。凭证和真实清单只交给授权人员，不进入公开仓库、PR、CI、日志或公开制品。工具只检查格式和计算，不读取凭证、不验证凭证真实性或覆盖声明。
4. 负责人核对原始依据、四类覆盖及截止后是否另有活动。只有可核验余额为正、拟开展的工作可在余量内完成，才据现行裁定判断是否续跑。若证据不可恢复、余额非正或拟投入超出余量，保持暂停，由清然审议补充资源；审批应明确额外上限、适用范围与历史实耗仍未知的处置，不得回填虚构用量或重置原总账。正式研究验收仍须独立人类实际审阅。

## 本地核对入口

```sh
python -I -S -B engineering/jr02_resource_reconciliation.py < private-manifest.json
python -m unittest engineering.jr02_resource_reconciliation_test
```

输入为 UTF-8 JSON，经标准输入读取；程序不访问网络、写文件或修改治理登记。下面仅为**合成重复演练模板**，不代表已发生的事件。顶层字段完整列出；活动字段见示例。

```json
{
  "format": "jr02-resource-v1",
  "purpose": "synthetic",
  "as_of_utc": "2030-01-02T00:00:00Z",
  "coverage_evidence": {
    "luna_execution": null,
    "sol_review": null,
    "dot_execution": null,
    "dot_review": null
  },
  "activities": [
    {
      "id": "synthetic-1",
      "workflow": "luna_execution",
      "session": "example-session",
      "task": "synthetic administrative fixture",
      "input_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
      "start_utc": "2026-12-06T08:00:00Z",
      "end_utc": "2026-12-06T08:02:00Z",
      "charged_seconds": 60,
      "method": "measured",
      "evidence": "synthetic-receipt"
    }
  ]
}
```

真实对账的 `purpose` 使用 `private_reconciliation`；任一工作流覆盖不能查实则保持 `null`。计量来源为实际活动时间时用 `measured`；仅有确定的活动任务窗口且需保守计量时，`conservative_upper_bound` 计整个已核验窗口，先把可分辨的空闲和工具等待切除，不能把未核验的互动墙钟写入。为避免假精确，小数秒不能记为精确整秒，若用整秒上界应按保守计量注明来源。

两种输入入口均按历史角色变更裁定核对活动区间：活动不得早于 2026-12-06 07:17:33 UTC；原 Luna、Sol 的区间最晚止于 2026-12-14 08:22:41 UTC，两条接续 Dot 工作流不得早于该时刻开始。区间按起点含、终点不含解释，允许交接点两侧相邻。身份或边界不符时整批退回，不输出候选余额。保全原件并交负责人核对归属或偏差；不得为通过形式核验而改标签、拆分不明区间或忽略异常耗用。

结果以源清单摘要绑定复算。部分材料只能形成录入小计，不能产出总耗用或余额；小计触及上限会单独标出。四条覆盖均有录入依据后也只给候选算术值和超限状态，不等同于实耗结算。输出 `authorizes_continuation` 始终为 `false`；退出码 0 只表示清单格式可计算，不代表授权，退出码 2 表示数据不合法。


## 分段凭证导入（v0.0.3 候选）

若保管人已经取到原始可计量记录，可用离线入口校验收据包并复算同一 16 小时总账：

```sh
python -B -m engineering.v003_jr02_evidence_import < private-evidence-pack.json
python -B -m unittest engineering.v003_jr02_evidence_import_test engineering.jr02_resource_reconciliation_test
```

包为 UTF-8 JSON，固定字段 `format: "jr02-evidence-pack-v1"`、`purpose`（`synthetic` 或 `private_reconciliation`）、`as_of_utc` 和 `receipts`。每个收据外层为 `{"sha256": "<收据原字节摘要>", "content_b64": "<同一字节的标准 Base64>"}`。先独立保全原始来源，再按下表转录收据，记录转录与原件之间的对应关系。原件不随包导入，不扫描设备或会话。

| 收据 `format` | 载荷字段 | `source.kind` |
|---|---|---|
| `jr02-activity-receipt-v1` | `activity`：上文活动字段，除 `evidence`（导入生成） | `activity_meter` 只对应 `measured`；`task_active_segment` 只对应 `conservative_upper_bound` |
| `jr02-coverage-receipt-v1` | `coverage`：`workflow`、与包一致的 `as_of_utc`、该工作流完整 `activity_ids` 数组 | `lane_audit`；空数组只能用于另有可核验的无活动覆盖证据 |

收据另须含与包一致的 `purpose` 和 `source`。后者仅含 `kind`、原件引用 `ref`、原件 `artifact_sha256` 及可定位的 `record_id`，不含记录原文。工具按原件摘要／引用与记录号拒收重复，验证四路覆盖恰好对应导入活动，并复用既有重叠、时界及额度校验。整个会话的墙钟、Git 时间和工具等待不能填作活动。未核实的工作流不提供覆盖收据。测试模块内的构造模板可直接以合成数据试跑；不向仓库提交真实包。

收据摘要一致只证明包内字节匹配，工具不验证外部原件、签发人、覆盖真实性或真实性质；`source_origin_verified` 和 `authorizes_continuation` 始终为 `false`。成功时输出算术候选及包摘要，不输出活动正文或来源标识；失败退出码为 2，不输出部分结果。每包最多 2 MiB、2048 份收据，每份最多 64 KiB。真实值仍由负责人复核原件、截止后的活动及可核验的正余额，不能以工具成功替代裁定。
