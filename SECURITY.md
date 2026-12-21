# 安全政策 | Security policy

M-RIA currently provides research candidates and reference tools, not a formally released, empirically validated model. There is no guaranteed support window or response SLA.

## 漏洞与敏感数据报告

请优先使用 GitHub 仓库 Security 页的私下漏洞报告功能（如已启用）：https://github.com/qingranawa/M-RIA/security

如果该功能不可用，请通过公开 Issue 仅请求维护者提供私下报告渠道，不披露漏洞细节、凭据、真实案件、个人信息、复现数据或可利用代码。收到私下渠道后，再提供受影响提交、最小构造复现、影响与建议修复。维护者应限制访问、确认影响并协调披露；未经授权不得测试真实组织或访问研究数据。

## Reporting

Use GitHub private vulnerability reporting if enabled. If unavailable, open an issue only to request a private contact channel; do not include sensitive details. Share affected commits, minimal synthetic reproduction steps, impact and possible remediation privately. Never submit credentials, personal data, real cases or blinded data. Do not test systems without authorization.

Suspected credential exposure should be treated as an incident: the credential owner should revoke or rotate affected credentials promptly and assess exposure. Removing a file from the latest commit alone does not remove it from Git history.

Scientific disagreements, methodological limitations and non-sensitive bugs may be reported publicly, clearly distinguished from security vulnerabilities. See [research data management](docs/data-management.md).
