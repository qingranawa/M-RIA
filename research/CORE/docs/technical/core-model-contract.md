# 候选公共模型调用契约 v1.0.0

本接口是 v0.0.2 的本机研发工具，不替换已经冻结的参考引擎、研究配置或项目治理登记。输出明确是合成候选结果，不构成 G1 或 GJ-1 裁定、M05-E 授权、科学验收、研究启动或正式模型发布。

## 接口边界

`engineering.model_contract` 不依赖第三方库。调用者显式提供受信任的本地适配器和描述符；注册表不由 JSON 自动创建、不动态加载插件。同一模型 ID 和版本不能覆盖登记。模型自身仍负责校验其输入、证据和权限；本接口不能核实数据分类声明、提交签名、实际代码身份、组织授权或模型科学有效性。只允许传入已确认的合成数据。

- `contract_version` 指调用协议（本实现只支持 `1.0.0`），与研发版本、研究提案版本及模型版本分别管理。不存在隐式降级或同主版本自动兼容。新增版本应登记显式兼容或转换层，并保留旧回放。
- `model` 固定 `model_id`、`model_version` 和 40 位完整 `source_commit`。版本和提交须同时匹配；不得传分支名或推测替代实现。
- `dependencies` 是直接运行时适配器的钉扎列表，形状同 `model`。请求与实际登记必须一致；整个依赖图均须可解析，不允许缺失、冲突、重复或循环。若需复现传递依赖，随结果另存当次可信注册清单；响应的依赖字段仅列直接依赖。
- `payload` 和适配器输出均为 JSON 对象；重复字段、非有限数值和超出跨语言安全范围的整数会被拒绝。需精确回放的分数、权重和区间请由模型定义为字符串，不使用 JSON 浮点字段代替冻结的精确值。
- `data_classification` 目前仅接受 `synthetic`；统一包装返回 `status: SYNTHETIC_CANDIDATE_ONLY` 与 `authorized_for_real_use: false`。适配器不能用自身输出覆盖这两个外层字段。

## 用法

以下为合成回声适配器。重复字符是演示占位符，不能作为实际项目提交证据。

```python
from engineering.model_contract import ModelDescriptor, ModelPin, ModelRegistry, RunRequest

model = ModelPin("DEMO", "v0.0.2", "a" * 40)
registry = ModelRegistry()
registry.register(ModelDescriptor(model), lambda payload: {"echo": payload["example"]})
request = RunRequest.from_dict({
    "contract_version": "1.0.0",
    "data_classification": "synthetic",
    "model": model.to_dict(),
    "dependencies": [],
    "payload": {"example": "7/3"},
})
print(registry.evaluate(request))
```

运行测试：`python -B -m unittest engineering.model_contract_test`。测试覆盖精确钉扎、协议拒绝、载荷隔离、依赖图检查和合成输出边界。没有注册 IRRM、JIRRM 或 RICM 的正式实现，没有改变历史资料、科学规则或公开治理路径。
