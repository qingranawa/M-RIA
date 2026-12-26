# 候选成果使用说明

使用 Python 3.11 标准库。解压成果包，在其根目录运行：

```sh
python -B results/workflows/synthetic_workflow.py new-output
```

输出目录必须不存在。该工作流运行固定的合成 IRRM 引擎示例、离线工作台目录、A/C 比较、导出及校验，不发起网络调用；生成的 HTML 可离线打开。不是实际案件评分流程。

所有模型、框架及科学规范文件均为既有源版本的派生只读副本。它们的科学状态不因工程可用性改变。原有许可证随包保留。

在完整源码检出且工作树干净时构建双轨发行的可用成果资产（构造验证模式）：

```sh
python -B -m engineering.release_assets build --version 0.0.4 --out /tmp/mria-construction-new
python -B -m engineering.release_assets verify --out /tmp/mria-construction-new
```

使用新的输出目录。以上命令只生成候选资产和外部校验清单，不创建 Tag、Release 或上传。完整源码轨由未来发行的 GitHub 自动 Source code ZIP/TAR 提供；该候选 ZIP 仅覆盖已登记实际成果及其依赖。

需要由授权签署者提供构造产物分离签名时，显式运行 `python -B -m engineering.release_assets sign --out <输出目录> --fingerprint <授权完整指纹>`；用 `verify-signature` 子命令替换 `sign` 验证。CI 与构建均不自动调用签名密钥。本机构造包验收不等同正式发行。
