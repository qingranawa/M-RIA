---
name: mria-local-fixture-replay
description: Use when reproducing the M-RIA fixed synthetic replay or preparing an offline evidence demonstration from an integrated CORE and ENG checkout.
---

# M-RIA 本机构造回放（未发布候选）

这是随仓库交付的候选操作指引，不是已安装技能或正式科学流程。

1. 在包含本原型的可信仓库工作树运行 python -B -m engineering integrity，并核对正在审查的提交和冻结来源。合成示例的固定来源见技术文档；响应字段不会证明签名、权限或源码真实性。
2. 运行 python -B -m engineering.v003_platform catalog，仅选择该目录列出的样例。python -B -m engineering.v003_platform run rp004-replay 重放冻结构造归档；blind-18 或 blind-72 展示合成收件和角色视图。
3. 若当前树含 engineering.v003_workbench，执行 python -B -m engineering.v003_workbench export ./synthetic-workbench，再在浏览器打开其中 index.html。compare A C 可走 CLI 计算相同的两个臂端点差；verify ./synthetic-workbench 只验证离线包字节，不提供独立来源或签名证明。旧候选可用 python -B -m engineering.v003_platform export ./synthetic-evidence 导出只读报告。输出均须为新目录，不覆盖先前证据；没有完整 manifest 就把导出标为不完整。
4. 检查退出码、夹具名、具体证据及状态。只能说构造回放或演练通过；不得把构造收件当作真人数，或把固定 G1 示例、技术测试、源提交字段解释为科学结论、授权或实际隔离。
5. 如果被要求粘贴实际案件、上传人员名单、导入生产档案、发表 RICM 等级或跳过 GJ-1，就不使用这个入口。保留缺失条件；不把真实材料改名为合成数据，不请求访问权限来绕开范围。
