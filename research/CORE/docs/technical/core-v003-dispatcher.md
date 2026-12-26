# CORE v0.0.3 本机候选调度

本接口复用 [公共模型调用契约 v1.0.0](core-model-contract.md) 的模型钉扎、请求与结果包装。不改变旧 API、冻结引擎、评分判据和正式研究授权；不自带任何模型登记。请只在已确认是合成数据的环境使用。

## 从登记到调用

- `register(ModelDescriptor, adapter)` 显式登记可信本地 Python 可调用对象。注册表不扫描或动态导入插件，也不按配置字段选模块、命令、URL 或文件。
- `catalog()` 返回已登记的描述符，不返回函数。相同模型可并存多个明确版本；`load(ModelPin)` 须精确匹配 ID、版本、完整来源提交。版本字符串没有范围、同主版本回退或默认最新版语义；接口不核验提交签名或适配器实际身份。
- `evaluate(RunRequest)` 保留 v1 单次计算结果包装。需要审计的调用方用 `execute(RunRequest)` 取得 `result` 和 `audit`。登记声明的直接依赖和请求必须完全一致，传递依赖须完整、无环、无版本冲突。登记依赖只用于验证，不会替模型自动运行依赖。
- 结果的外层 `SYNTHETIC_CANDIDATE_ONLY`、`authorized_for_real_use: false` 不受适配器输出影响。不注册未经授权的 IRRM、JIRRM、RICM 正式实现，不可以通过自填 `synthetic` 实质引入真实资料。

## 显式组合配置

组合协议 `plan_version: "1.0.0"` 独立于模型版本与底层 `contract_version`。当前只支持这两个协议各自的确切版本，不能以互换版本或猜测转换替代后续显式迁移。调用者可以通过 `PlanRequest.from_dict` 或 `PlanRequest.from_json` 解析。本机可信调用者可使用 `to_dict()` 取得独立配置副本以留存或回放；其中含载荷，**不是审计记录**。

组合包含 1–32 个步骤。每步是独立 v1 请求和 `bindings` 字典，由显式绑定建立数据流。以源步骤的 `output` 为起点读取对象字段或数组下标；空路径表示整个上游输出。路径不求值、不能访问包装层字段和审计。绑定不能覆盖字面载荷字段，每步至多 64 项，路径至多 16 段。JSON 文本入口限 1,048,576 字符，拒绝重复键和非有限数值。没有网络接口。

全部步骤的钉扎与依赖在调用前预检。按拓扑顺序执行，多个步骤同时可运行时按声明顺序选择。来源步骤配置中的版本与提交决定具体上游实现。如果绑定来源的模型 ID 出现在消费步骤的直接或传递依赖钉扎中，其完整钉扎必须相同，否则在任何适配器执行前返回 `BINDING_PIN_CONFLICT`。没有同 ID 依赖声明的独立版本可显式对照；组合不会静默替换版本。组合的结果按实际执行顺序返回。失败不返回部分业务结果；如果可信适配器自行写外部状态，调度器不会回滚这些副作用，适配器应是纯函数。

审计只记录序号、输入列表中的零基步骤下标、状态，以及已匹配登记的模型钉扎。失败以 `DispatchError.code` 和 `DispatchError.audit` 提供稳定状态，不能包含配置字面字段、载荷、模型输出或原始适配器错误。无签名、权限鉴别、研究裁定或安全日志存储功能。

## 运行示例

示例中的重复字母是占位钉扎，不是项目提交证据。

```python
from engineering.model_contract import CONTRACT_VERSION, ModelDescriptor, ModelPin
from engineering.v003_registry import PLAN_VERSION, ModelDispatcher, PlanRequest

extractor = ModelPin("DEMO_EXTRACT", "1.0.0", "a" * 40)
reporter = ModelPin("DEMO_REPORT", "1.0.0", "b" * 40)
dispatcher = ModelDispatcher()
dispatcher.register(ModelDescriptor(extractor), lambda payload: {"measure": payload["value"]})
dispatcher.register(
    ModelDescriptor(reporter, (extractor,)),
    lambda payload: {"report": payload["observed"]},
)

def request(model, payload, dependencies=()):
    return {
        "contract_version": CONTRACT_VERSION,
        "data_classification": "synthetic",
        "model": model.to_dict(),
        "dependencies": [item.to_dict() for item in dependencies],
        "payload": payload,
    }

plan = PlanRequest.from_dict({
    "plan_version": PLAN_VERSION,
    "data_classification": "synthetic",
    "stages": [
        {"id": "report", "request": request(reporter, {}, (extractor,)),
         "bindings": {"observed": {"stage": "extract", "path": ["measure"]}}},
        {"id": "extract", "request": request(extractor, {"value": "7/3"}), "bindings": {}},
    ],
})
result = dispatcher.execute_plan(plan)
assert result["results"][-1]["result"]["output"] == {"report": "7/3"}
assert result["authorized_for_real_use"] is False
```

专项命令：`python -B -m unittest -v engineering.v003_registry_test engineering.model_contract_test`。组合测试同时验证版本精确匹配、配置回放、调用顺序、显式依赖、字段隔离、全阶段预检、循环/错配拒绝及审计不回显。
