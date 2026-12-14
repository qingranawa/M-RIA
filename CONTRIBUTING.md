# 参与研发

开始工作前阅读 [研发治理](docs/governance.md)、[工程指南](docs/architecture.md)、[模型与变量](docs/model.md) 和 [数据管理](docs/data-management.md)。规范变更通过新研究提案及独立审议完成，保留原始冻结文件和验收材料。

## 开发与提交

1. 核对当前分支和未提交的内容，在冻结目录之外完成工程变更。
2. 记录变更范围、运行环境、命令、原始输出和未验证事项。验收须核对实际结果。
3. 明确标记构造测试数据。提交前检查文件、日志和附件，确保不含真实案件、评审员身份、凭证或未解盲数据。
4. 使用 PR 模板说明规范影响、基线一致性、跨平台验证结果及独立审查要求。

工程验收、真实试评授权、实证验证和正式发布分别办理。

项目采用分域许可：软件源代码、参考计算引擎及测试和自动化工具适用 [Apache-2.0](LICENSE)，原创研究报告、模型规范、测量手册及项目文档适用 [CC BY-SA 4.0](LICENSE-CC-BY-SA-4.0)。贡献者提交材料时须确保有权按相应许可证授权；第三方材料须保留原有版权及许可声明。具体适用范围见 [README](README.md#许可证--licensing)。

分支归属、分级验收及提案编号见[模块化研发治理](docs/governance.md#模块化研发治理)。

运行 `python -m engineering governance` 和 `python -m unittest engineering.governance_test` 检查治理结构；校验边界和例外程序见[治理检查说明](engineering/GOVERNANCE.md)。
