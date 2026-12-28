# 每案独立记录（分别采集，完成后合并）

## 协调员
- case_id / kind（HISTORICAL 或 PROSPECTIVE）/ stratum / source_basis
- archive（相对于 manifest）/ archive_sha256 / run_hash；由另一保管者登记 plan_hash、evidence_manifest_hash、trust.roles 与 trust.authorities。
- threshold_star_status: UNCALIBRATED
- minutes_shared: collect, form, verify, reconcile, approval（单位：整数人分钟；未知 null；已确认未耗时为0）

## 每名模型评审员（sessions 中以 ID 为键）
- actual_order: AB/BA；times: 按实际顺序记录两次完成时间（含时区）
- independent / prior_hidden / iri_hidden: 据实填 true/false；偏差登记，不假造合规
- minutes: old_score, new_score
- gate_pre: H（6项）, K（3项）, FS（4项）, V（对应 M4 共用 V04–V07，4项）；状态 -1/0/1，逐项理由、事实 ID、证据 ID 另附，gate_reason 填可追溯理由摘要。
- 旧、新目录原始评分及事实映射另按 M4 规范采集；不要填写 IRI 代替原始评分。

## 每名参照评审员（reference 数组，一人一记录）
- id / G1（A/B/C/D/E）/ reason / blind / cutoff / evidence_ids / signed_at / no_later_outcomes
- 保留各类授权的判断理由及未知事实；不可互看意见或评分。无意见则登记缺失与偏差，不编造票。

## P01 内容评审（p01_content 数组，一人一记录）
- id / verdict（DISTINGUISHABLE/BINARY_ONLY/INSUFFICIENT）/ reason / blind
- 另附各级实际事实判据、相邻级差异、与频率/损害/证据量的排除理由。

所有值由实际记录填写；此模板没有真实观测数据。
