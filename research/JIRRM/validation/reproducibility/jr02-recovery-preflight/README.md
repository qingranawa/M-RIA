# JR02 历史异常处置候选预检

此离线程序处理固定的 [R-JR02-001 v0.3 送审方案](../../../proposals/R-JR02-001/v0.3/proposal.md) 及其独立基线建议；不代替既有资源核算器、有效治理决议、权限或独立科学评审。当前包明确旧账总量/余额未知，尚未生效异常处置，拟议额度未经精确锁定。历史 57,600 秒与 #163 限定批次 806/7,200 秒均不得自动转入新额度。

在目录中运行：

```sh
python -B validate_recovery_packet.py legacy-disposition.json
python -B -m unittest -v test_validate_recovery_packet
python -B -OO -m unittest -v test_validate_recovery_packet
```

也可传入由独立受控记录提供的锁定摘要 `--expected-sha256`；同目录自行计算的摘要只能检查内部字节一致性，不能证明签名、审批真实性、覆盖或实际时序。新预算及阶段准入的实际记录需另行核实，程序不会执行研究，输出 `new_research_authorized` 永远为 false；这不是生产强制门禁。JSON 以本次候选事实为准，若后来取得原始凭证须另存经审议记录和版本，不通过改候选事实回溯生效。

本次用候选实际 JSON 及隔离工程测试数据验证，未运行科学数据。正向证据只证明结构符合候选约束；负向覆盖 21 组字段变异及历史伪零、原件假恢复、预算合计不符、独立复核预留被挪用、重复字段、未知字段、错误摘要、过大载入、非法根类型、非有限 JSON 数值、伪造审批引用/错误时序。源对象和科学准入不改变。
