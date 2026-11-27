# 每案独立记录（分别采集，完成后合并）

## 协调员
- case_id / kind（HISTORICAL 或 PROSPECTIVE）/ stratum / cluster_id / source_basis
- archive（相对于 manifest）/ archive_sha256 / run_hash；由另一保管者登记 plan_hash、evidence_manifest_hash、trust.roles 与 trust.authorities。
- threshold_star_status: UNCALIBRATED
- minutes_shared: collect, form, verify, reconcile, approval（单位：整数人分钟；未知 null；已确认未耗时为0）

## 每名模型评审员（sessions 中以 ID 为键）
- archive_order: M4 分配 AB/BA；archive_times: M4 的两个非降序时间槽，仅归档声明。双目录执行时填实际时间的排序结果，保持 archive_order 为原分配；old/new 的实际归属由独立提交日志记录。反序仍照实记录，不交换目录标签。仅执行一个目录时沿用有效目录对应的分配槽，另一槽占位。submissions: {old: {at,seq} 或 null, new: {at,seq} 或 null}；未执行目录 null，实际执行必须有事件。seq 为独立收件序号，缺失 null。
- independent / prior_hidden / iri_hidden: 据实填 true/false；偏差登记，不假造合规
- minutes: config_screen, old_score, new_score；未执行评分必须 null，实际评分缺失亦 null，但由 submissions 区分。
- gate_pre: H（6项）, K（3项）, FS（4项）, V（对应 M4 共用 V04–V07，4项）；状态 -1/0/1，逐项理由、事实 ID、证据 ID 另附，gate_reason 填可追溯理由摘要。
- 旧、新目录原始评分及事实映射另按 M4 规范采集；不要填写 IRI 代替原始评分。

## 每名参照评审员（reference 数组，一人一记录）
- id / G1（A/B/C/D/E）/ reason / blind / cutoff / evidence_ids / signed_at / no_later_outcomes
- 保留各类授权的判断理由及未知事实；不可互看意见或评分。无意见则登记缺失与偏差，不编造票。

## P01 内容评审（p01_content 数组，一人一记录）
- id / verdict（DISTINGUISHABLE/BINARY_ONLY/INSUFFICIENT）/ reason / blind / signed_at
- 另附各级实际事实判据、相邻级差异、与频率/损害/证据量的排除理由。

所有值由实际记录填写；此模板没有真实观测数据。

## 独立登记与流转
- enrolled: 原始已分配案件 case_id、kind、stratum、cluster_id；assignments 为完整原分配。flow[case_id]: status、reason、at、missing_reviewers；不得删去退组项。
- registry: allocation_hash、allocation_frozen_at、flow_hash、cases（仅 COMPLIANT 档案）。每案外部登记原有 pin 及 reconcile_started_at、unblind_at、seals、individual_seals；三个键 reference、p01_content、gate_pre；每个摘要记录 sha256、at、custodian，individual_seals 再按 reviewer ID 分开。具体结构参见构造示例。
- 逐人原始意见先独立提交，门槛复核前封存 gate_pre，全部意见解盲前封存。缺失或偏差登记，主分析不能默默剔除而不报告原分母。

## v0.3 独立提交登记及成本更正
- 每案 `submission_log` 保存独立保管者登记的 sha256、at、custodian；内容为逐人 archive_order/archive_times/submissions。保管者在 CASE_LOCK 前独立登记实际提交的顺序证据，不能事后按分配补写。
- 每案 `cost_history` 保存完整版本数组：version、previous、at、custodian、reason、payload={shared:minutes_shared,individual:{reviewer_id:minutes}}、sha256（除 sha256 自身的全部字段）。`cost_head` 为最新摘要。采集完成后独立登记；修改另建递增版本并保留旧记录和原因。见构造 registry 示例。
- 登记问题类型及关联簇必须在首个评分之前进入 allocation_hash；后续不同值需新批次。报告逐案顺序状态及成本版本。
