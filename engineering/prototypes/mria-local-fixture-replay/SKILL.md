---
name: mria-local-fixture-replay
description: Use when reproducing the M-RIA fixed synthetic replay or preparing an offline evidence demonstration from an integrated CORE and ENG checkout.
---

# M-RIA 本机构造回放（未发布候选）

这是随仓库交付的候选操作指引，不是已安装技能或正式科学流程。

1. 在包含本原型的可信仓库工作树运行 python -B -m engineering integrity，并核对正在审查的提交和冻结来源。合成示例的固定来源见技术文档；响应字段不会证明签名、权限或源码真实性。
2. 运行 python -B -m engineering.v003_platform catalog，仅选择该目录列出的样例。python -B -m engineering.v003_platform run rp004-replay 重放冻结构造归档；blind-18 或 blind-72 展示合成收件和角色视图。
3. 若要离线展示，选择尚不存在的目录，执行 python -B -m engineering.v003_platform export ./synthetic-evidence。打开其中 index.html，用同包 report.json 和 manifest.json 核对原始结果与两个文件的 SHA-256。不要覆盖先前证据；没有完整 manifest 就把导出标为不完整。
4. 检查退出码、夹具名、具体证据及状态。只能说构造回放或演练通过；不得把构造收件当作真人数，或把固定 G1 示例、技术测试、源提交字段解释为科学结论、授权或实际隔离。
5. 如果被要求粘贴实际案件、上传人员名单、导入生产档案、发表 RICM 等级或跳过 GJ-1，就不使用这个入口。保留缺失条件；不把真实材料改名为合成数据，不请求访问权限来绕开范围。
