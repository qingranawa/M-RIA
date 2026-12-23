"""候选模型的本机调用契约；不实现科学规则或正式授权。"""
from dataclasses import dataclass, field
import json
import math
import re
from typing import Callable


CONTRACT_VERSION = "1.0.0"
CANDIDATE_STATUS = "SYNTHETIC_CANDIDATE_ONLY"
_MAX_JSON_DEPTH = 64
_MAX_SAFE_INT = (1 << 53) - 1
_PIN_KEYS = {"model_id", "model_version", "source_commit"}
_REQUEST_KEYS = {"contract_version", "data_classification", "model", "dependencies", "payload"}
_MODEL_ID = re.compile(r"[A-Z][A-Z0-9_-]{0,31}")
_MODEL_VERSION = re.compile(r"(?:v|Rev\.)?[0-9]+(?:\.[0-9]+){0,3}(?:[-+][A-Za-z0-9.-]+)?")
_SOURCE_COMMIT = re.compile(r"[0-9a-f]{40}")


class ContractError(ValueError):
    """不受支持的协议、配置、依赖或适配器输出。"""


def _object_keys(value, expected, label):
    if type(value) is not dict or value.keys() != expected:
        raise ContractError(f"{label} 必须为对象并准确包含字段：{', '.join(sorted(expected))}")


def _matches(pattern, text, max_length):
    return type(text) is str and len(text) <= max_length and pattern.fullmatch(text) is not None


def _unicode_string(value):
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ContractError("JSON 文字须为有效 Unicode") from exc
    return value


def _json_tree(value, depth=0):
    if depth > _MAX_JSON_DEPTH:
        raise ContractError("JSON 嵌套深度超出限制")
    value_type = type(value)
    if value is None or value_type is bool:
        return value
    if value_type is str:
        return _unicode_string(value)
    if value_type is int and -_MAX_SAFE_INT <= value <= _MAX_SAFE_INT:
        return value
    if value_type is float and math.isfinite(value):
        return value
    if value_type is list:
        return [_json_tree(item, depth + 1) for item in value]
    if value_type is dict and all(type(key) is str for key in value):
        return {_unicode_string(key): _json_tree(item, depth + 1) for key, item in value.items()}
    raise ContractError("仅接受有限、可跨语言交换的 JSON 值；精确大数请使用字符串")


def _json_object(value, label):
    if type(value) is not dict:
        raise ContractError(f"{label} 必须为 JSON 对象")
    return _json_tree(value)


def _decode_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ContractError("JSON 不允许重复字段")
        obj[key] = value
    return obj


def _reject_constant(_):
    raise ContractError("JSON 不允许 NaN 或 Infinity")


@dataclass(frozen=True)
class ModelPin:
    """运行时适配器标识、模型版本、完整 Git 提交标识；不证明提交来源。"""

    model_id: str
    model_version: str
    source_commit: str

    def __post_init__(self):
        if not _matches(_MODEL_ID, self.model_id, 32):
            raise ContractError("模型标识须为 1–32 个大写 ASCII 标识字符")
        if not _matches(_MODEL_VERSION, self.model_version, 64):
            raise ContractError("模型版本须为明确版本号")
        if not _matches(_SOURCE_COMMIT, self.source_commit, 40) or self.source_commit == "0" * 40:
            raise ContractError("来源须为 40 位非零小写十六进制 Git 提交")

    @classmethod
    def from_dict(cls, value):
        _object_keys(value, _PIN_KEYS, "模型钉扎")
        return cls(**value)

    def to_dict(self):
        return {name: getattr(self, name) for name in ("model_id", "model_version", "source_commit")}


def _validated_dependencies(model, dependencies):
    if type(dependencies) is not tuple or any(type(dep) is not ModelPin for dep in dependencies):
        raise ContractError("运行时依赖须为 ModelPin 元组")
    ids = {dep.model_id for dep in dependencies}
    if len(ids) != len(dependencies) or model.model_id in ids:
        raise ContractError("运行时依赖不得重复或直接依赖自身")
    return tuple(sorted(dependencies, key=lambda dep: dep.model_id))


@dataclass(frozen=True)
class ModelDescriptor:
    """由本地调用者登记的可调用实现及其直接运行时依赖。"""

    model: ModelPin
    dependencies: tuple[ModelPin, ...] = ()

    def __post_init__(self):
        if type(self.model) is not ModelPin:
            raise ContractError("描述符需要有效的模型钉扎")
        object.__setattr__(self, "dependencies", _validated_dependencies(self.model, self.dependencies))


@dataclass(frozen=True, init=False)
class RunRequest:
    """经过验证的配置；以不可变 JSON 保存模型自有输入。"""

    model: ModelPin
    dependencies: tuple[ModelPin, ...]
    _payload_json: str = field(repr=False)

    def __init__(self, contract_version, data_classification, model, dependencies, payload):
        if type(contract_version) is not str or contract_version != CONTRACT_VERSION:
            raise ContractError(f"未支持的调用契约版本，只接受 {CONTRACT_VERSION}")
        if type(data_classification) is not str or data_classification != "synthetic":
            raise ContractError("候选调用只允许明确声明的合成数据")
        desc = ModelDescriptor(model, dependencies)
        validated = _json_object(payload, "payload")
        object.__setattr__(self, "model", desc.model)
        object.__setattr__(self, "dependencies", desc.dependencies)
        object.__setattr__(self, "_payload_json", json.dumps(
            validated, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
        ))

    @classmethod
    def from_dict(cls, value):
        _object_keys(value, _REQUEST_KEYS, "调用配置")
        if type(value["dependencies"]) is not list:
            raise ContractError("dependencies 必须为 JSON 数组")
        return cls(
            value["contract_version"],
            value["data_classification"],
            ModelPin.from_dict(value["model"]),
            tuple(ModelPin.from_dict(dep) for dep in value["dependencies"]),
            value["payload"],
        )

    @classmethod
    def from_json(cls, text):
        if type(text) is not str:
            raise ContractError("调用配置必须为 JSON 文本")
        try:
            value = json.loads(text, object_pairs_hook=_decode_object, parse_constant=_reject_constant)
        except ContractError:
            raise
        except (ValueError, RecursionError) as exc:
            raise ContractError("调用配置不是有效或适度嵌套的 JSON 文本") from exc
        return cls.from_dict(value)

    def payload_copy(self):
        return json.loads(self._payload_json)


Adapter = Callable[[dict], dict]


class ModelRegistry:
    """进程内白名单：不扫描插件、不动态导入、不执行配置中的代码。"""

    def __init__(self):
        self._registered: dict[tuple[str, str], tuple[ModelDescriptor, Adapter]] = {}

    def register(self, descriptor: ModelDescriptor, adapter: Adapter) -> None:
        if type(descriptor) is not ModelDescriptor or not callable(adapter):
            raise ContractError("登记需要有效的模型描述符与本地适配器")
        key = descriptor.model.model_id, descriptor.model.model_version
        if key in self._registered:
            raise ContractError("同一模型版本已经登记，不得覆盖适配器")
        self._registered[key] = descriptor, adapter

    def _resolve(self, pin: ModelPin):
        registration = self._registered.get((pin.model_id, pin.model_version))
        if registration is None or registration[0].model != pin:
            raise ContractError(f"无精确匹配的实现钉扎：{pin.model_id} {pin.model_version}")
        return registration

    def _validate_graph(self, root: ModelDescriptor) -> None:
        by_id = {}
        active = set()
        checked = set()
        stack = [(root.model, False)]
        while stack:
            pin, expanded = stack.pop()
            if expanded:
                active.remove(pin)
                checked.add(pin)
                continue
            if by_id.setdefault(pin.model_id, pin) != pin:
                raise ContractError(f"运行时依赖版本冲突：{pin.model_id}")
            if pin in active:
                raise ContractError(f"运行时依赖出现循环：{pin.model_id}")
            if pin in checked:
                continue
            descriptor, _ = self._resolve(pin)
            active.add(pin)
            stack.append((pin, True))
            stack.extend((dep, False) for dep in reversed(descriptor.dependencies))

    def evaluate(self, request: RunRequest) -> dict:
        if type(request) is not RunRequest:
            raise ContractError("调用需要先解析和验证 RunRequest")
        descriptor, adapter = self._resolve(request.model)
        if request.dependencies != descriptor.dependencies:
            raise ContractError("调用配置与实现声明的直接依赖不一致")
        self._validate_graph(descriptor)
        result = _json_object(adapter(request.payload_copy()), "适配器输出")
        return {
            "contract_version": CONTRACT_VERSION,
            "data_classification": "synthetic",
            "model": request.model.to_dict(),
            "dependencies": [dep.to_dict() for dep in request.dependencies],
            "status": CANDIDATE_STATUS,
            "authorized_for_real_use": False,
            "output": result,
        }
