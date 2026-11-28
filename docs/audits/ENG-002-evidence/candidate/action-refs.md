# 2026-11-28 官方上游只读查询

`git ls-remote https://github.com/actions/checkout.git refs/tags/v4`：初次独立查询 TLS 握手失败，退出 1；重试退出 0，输出 `11d5960a326750d5838078e36cf38b85af677262 refs/tags/v4`。

`git ls-remote https://github.com/actions/setup-python.git refs/tags/v5`：退出 0，输出 `a26af69be951a213d495a4c3e4e4022e16d87065 refs/tags/v5`。

`git ls-remote https://github.com/actions/upload-artifact.git refs/tags/v4`：退出 0，输出 `ea165f8d65b6e75b540449e92b4886f43607fa02 refs/tags/v4`。
