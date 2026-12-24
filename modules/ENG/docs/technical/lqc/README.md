# MQG / LQC：语言质量检查研究候选

MQG（M-RIA Quality Gate，M-RIA 质量门禁体系）统摄各项 CI 质量门禁；LQC（Language Quality Check，语言质量检查）是本次研究的子检查。未来 GitHub Actions 显示名为 `MQG / LQC`，拟用工作流文件 `mqg-lqc.yml`。本分支未创建该工作流，也不重命名任何现行检查。

建议用确定性检查发现少量高可信、可定位的写作问题，其余交由编辑判断。v0.1.0 是留存的研究原型。v0.1.1 的第一阶段非阻断试点已获授权，观察代码随工程 PR 验收，工作流另行部署；现有分支保护与冻结科学协议保持不变。

| 交付 | 位置 |
| --- | --- |
| 现状、技术调研、工具选型 | [研究与选型](research.md) |
| 双语规则、保护条件和人工复核项 | [规则目录](rules.md) |
| 原文、派生样本及验证结果 | [样本](reference-set.jsonl) · [验证报告](validation.md) |
| 门禁策略、增量、基线、申诉 | [CI 与部署计划](ci-and-rollout.md) |
| 第一阶段切片、保护与验收 | [非阻断观察](shadow-pilot.md) |
| 可执行原型及回归测试 | [实现](../../../../../engineering/lqc/lqc.py) · [测试](../../../../../engineering/lqc/test_lqc.py) |

在仓库根目录使用 Python 3.10 及以上，原型不安装第三方依赖、不调用远程模型：

~~~sh
python -B -m unittest engineering.lqc.test_lqc engineering.lqc.test_shadow
python -B -m engineering.lqc verify-corpus modules/ENG/docs/technical/lqc/reference-set.jsonl
python -B -m engineering.lqc evaluate modules/ENG/docs/technical/lqc/reference-set.jsonl --split holdout
python -B -m engineering.lqc scan docs/ci/checks.md README.en.md
~~~

可用 `scan --since <40 位基线提交>` 从 Git 的共同祖先筛查变更文本，要求受跟踪工作树洁净。命中报告含路径、行号、Unicode 码点列号、规则版本、规则编号和建议。PASS 与 WARN 均退出 0；FAIL 退出 2，表示读取、范围或校验失败，不是对文档文风的强制判定。完整 CI 配置和豁免流程是待审方案。

原型属 Apache-2.0；项目原文样本及改编按 CC BY-SA 4.0。出处、许可和标签边界见[验证报告](validation.md)。
