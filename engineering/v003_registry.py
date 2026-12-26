"""CORE 本机候选调度；重用 v1 调用契约，不改变任何科学授权。"""
from __future__ import annotations

import copy
from dataclasses import dataclass
import json
import re

from engineering.model_contract import (
    CANDIDATE_STATUS,
    CONTRACT_VERSION,
    ContractError,
    ModelDescriptor,
    ModelPin,
    ModelRegistry,
    RunRequest,
)


PLAN_VERSION = "1.0.0"
_MAX_STAGES = 32
_MAX_BINDINGS = 64
_MAX_PATH_SEGMENTS = 16
_MAX_TEXT_SIZE = 1_048_576
_STAGE_ID = re.compile(r"[a-z][a-z0-9_-]{0,31}", re.ASCII)


def _fields(value, names, label):
    if type(value) is not dict or value.keys() != names:
        raise ContractError(f"{label}字段不符合组合调用契约")


def _stage_label(value):
    return type(value) is str and len(value) <= 32 and _STAGE_ID.fullmatch(value) is not None


def _field_name(value):
    if type(value) is not str or not 1 <= len(value) <= 128:
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _pairs_to_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("组合配置 JSON 不允许重复字段")
        result[key] = value
    return result


def _reject_constant(_):
    raise ContractError("组合配置 JSON 只允许有限数值")


@dataclass(frozen=True)
class _Binding:
    field: str
    upstream: str
    path: tuple[str | int, ...]


@dataclass(frozen=True)
class _Stage:
    label: str
    request: RunRequest
    bindings: tuple[_Binding, ...]


def _parse_stage(value):
    _fields(value, {"id", "request", "bindings"}, "步骤")
    label = value["id"]
    if not _stage_label(label):
        raise ContractError("步骤标识须为 1–32 位小写 ASCII 标识")
    request = RunRequest.from_dict(value["request"])
    bindings = value["bindings"]
    if type(bindings) is not dict or len(bindings) > _MAX_BINDINGS:
        raise ContractError("字段绑定须为不超过 64 项的对象")
    parsed = []
    literals = request.payload_copy()
    for field, source in bindings.items():
        if not _field_name(field) or field in literals:
            raise ContractError("字段绑定必须是有效新字段，不得覆盖字面载荷")
        _fields(source, {"stage", "path"}, "绑定")
        path = source["path"]
        if not _stage_label(source["stage"]) or type(path) is not list or len(path) > _MAX_PATH_SEGMENTS:
            raise ContractError("绑定源或路径无效")
        # 字符串对象字段与整数数组下标有不同语义；不转换、不接受布尔值。
        if any(not (_field_name(part) or (type(part) is int and 0 <= part < (1 << 53))) for part in path):
            raise ContractError("路径须由有限长度对象字段及非负数组下标组成")
        parsed.append(_Binding(field, source["stage"], tuple(path)))
    return _Stage(label, request, tuple(sorted(parsed, key=lambda binding: binding.field)))


def _evaluation_order(stages):
    labels = {stage.label for stage in stages}
    if len(labels) != len(stages):
        raise ContractError("不得重复登记组合步骤标识")
    deps = [frozenset(binding.upstream for binding in stage.bindings) for stage in stages]
    if any(not dependency <= labels for dependency in deps):
        raise ContractError("字段绑定引用不存在的步骤")
    done = set()
    pending = list(range(len(stages)))
    order = []
    while pending:
        index = next((item for item in pending if deps[item] <= done), None)
        if index is None:
            raise ContractError("字段绑定步骤出现循环")
        order.append(index)
        done.add(stages[index].label)
        pending.remove(index)
    return tuple(order)


@dataclass(frozen=True, init=False)
class PlanRequest:
    """不可变组合调用配置。每个步骤都是已解析的 v1 RunRequest。"""

    _stages: tuple[_Stage, ...]
    _order: tuple[int, ...]

    def __init__(self, value):
        _fields(value, {"plan_version", "data_classification", "stages"}, "组合配置")
        if type(value["plan_version"]) is not str or value["plan_version"] != PLAN_VERSION:
            raise ContractError(f"组合配置只接受版本 {PLAN_VERSION}")
        if type(value["data_classification"]) is not str or value["data_classification"] != "synthetic":
            raise ContractError("组合调用只允许明确声明的合成数据")
        raw_stages = value["stages"]
        if type(raw_stages) is not list or not 1 <= len(raw_stages) <= _MAX_STAGES:
            raise ContractError("组合配置需要 1–32 个步骤")
        stages = tuple(map(_parse_stage, raw_stages))
        order = _evaluation_order(stages)
        object.__setattr__(self, "_stages", stages)
        object.__setattr__(self, "_order", order)

    @classmethod
    def from_dict(cls, value):
        return cls(value)

    @classmethod
    def from_json(cls, text):
        if type(text) is not str or len(text) > _MAX_TEXT_SIZE:
            raise ContractError("组合配置须为未超过字符上限的 JSON 文本")
        try:
            value = json.loads(text, object_pairs_hook=_pairs_to_object, parse_constant=_reject_constant)
        except ContractError:
            raise
        except (ValueError, RecursionError):
            raise ContractError("组合配置不是有效或适度嵌套的 JSON 文本") from None
        return cls.from_dict(value)


    def to_dict(self) -> dict:
        """独立配置快照。包含合成载荷，不是审计记录。"""
        stages = []
        for stage in self._stages:
            stages.append({
                "id": stage.label,
                "request": {
                    "contract_version": CONTRACT_VERSION,
                    "data_classification": "synthetic",
                    "model": stage.request.model.to_dict(),
                    "dependencies": [dep.to_dict() for dep in stage.request.dependencies],
                    "payload": stage.request.payload_copy(),
                },
                "bindings": {
                    binding.field: {"stage": binding.upstream, "path": list(binding.path)}
                    for binding in stage.bindings
                },
            })
        return {"plan_version": PLAN_VERSION, "data_classification": "synthetic", "stages": stages}


class _Catalog(ModelRegistry):
    # 复用 v1 的精确解析及依赖图校验；预检不调用适配器。
    def load(self, model: ModelPin) -> ModelDescriptor:
        if type(model) is not ModelPin:
            raise ContractError("加载需要完整模型钉扎")
        descriptor, _ = self._resolve(model)
        return descriptor

    def catalog(self) -> tuple[ModelDescriptor, ...]:
        return tuple(self._registered[key][0] for key in sorted(self._registered))

    def preflight(self, request: RunRequest) -> ModelDescriptor:
        descriptor = self.load(request.model)
        if request.dependencies != descriptor.dependencies:
            raise ContractError("调用配置与实现声明的直接依赖不一致")
        self._validate_graph(descriptor)
        return descriptor

    def checked_dependency_pins(self, descriptor):
        # preflight 已确认依赖闭包没有冲突、缺失或循环。
        resolved = {}
        pending = list(descriptor.dependencies)
        while pending:
            pin = pending.pop()
            if pin.model_id not in resolved:
                resolved[pin.model_id] = pin
                pending.extend(self.load(pin).dependencies)
        return resolved


_ERROR_MESSAGES = {
    "REQUEST_REJECTED": "模型钉扎或依赖预检未通过",
    "BINDING_REJECTED": "上游输出不满足显式字段绑定",
    "BINDING_PIN_CONFLICT": "绑定来源与消费步骤声明的模型钉扎冲突",
    "ADAPTER_FAILED": "适配器调用失败或返回无效结果",
}


class DispatchError(ContractError):
    """仅保留公开状态和无载荷审计，不将第三方异常带给调用端。"""

    def __init__(self, code, audit):
        super().__init__(_ERROR_MESSAGES[code])
        self.code = code
        self._audit = copy.deepcopy(audit)

    @property
    def audit(self):
        return copy.deepcopy(self._audit)


def _record(audit, index, status, descriptor=None):
    event = {"sequence": len(audit) + 1, "stage_index": index, "status": status}
    if descriptor is not None:
        event["model"] = descriptor.model.to_dict()
    audit.append(event)


def _read_path(output, path):
    value = output
    for part in path:
        if type(part) is str and type(value) is dict and part in value:
            value = value[part]
        elif type(part) is int and type(value) is list and part < len(value):
            value = value[part]
        else:
            raise ContractError("上游输出路径与绑定不匹配")
    return value


class ModelDispatcher:
    """显式登记本地候选适配器，严格按完整钉扎调度。"""

    def __init__(self):
        self._registry = _Catalog()

    def register(self, descriptor: ModelDescriptor, adapter) -> None:
        self._registry.register(descriptor, adapter)

    def catalog(self) -> tuple[ModelDescriptor, ...]:
        return self._registry.catalog()

    def load(self, model: ModelPin) -> ModelDescriptor:
        return self._registry.load(model)

    def _preflight(self, request, audit, index):
        try:
            return self._registry.preflight(request)
        except ContractError:
            # 异常可能含未登记钉扎；出接口之前移除原文。
            pass
        _record(audit, index, "REQUEST_REJECTED")
        raise DispatchError("REQUEST_REJECTED", audit) from None

    def _evaluate(self, request, descriptor, audit, index):
        try:
            result = self._registry.evaluate(request)
        except Exception:
            # 适配器属于可信本机代码；不把其异常或输入输出写入审计。
            pass
        else:
            _record(audit, index, "PASS", descriptor)
            return result
        _record(audit, index, "ADAPTER_FAILED", descriptor)
        raise DispatchError("ADAPTER_FAILED", audit) from None

    def evaluate(self, request: RunRequest) -> dict:
        """兼容 v1 单次调用的结果包装；使用 execute 可取得审计。"""
        return self.execute(request)["result"]

    def execute(self, request: RunRequest) -> dict:
        if type(request) is not RunRequest:
            raise ContractError("单次调用需要先解析 RunRequest")
        audit = []
        descriptor = self._preflight(request, audit, 0)
        result = self._evaluate(request, descriptor, audit, 0)
        return {"result": result, "audit": audit}

    def _preflight_bindings(self, stages, descriptors, audit):
        sources = {stage.label: desc.model for stage, desc in zip(stages, descriptors)}
        for index, (stage, descriptor) in enumerate(zip(stages, descriptors)):
            if not stage.bindings:
                continue
            declared = self._registry.checked_dependency_pins(descriptor)
            for binding in stage.bindings:
                pin = sources[binding.upstream]
                if pin.model_id in declared and declared[pin.model_id] != pin:
                    _record(audit, index, "BINDING_PIN_CONFLICT", descriptor)
                    raise DispatchError("BINDING_PIN_CONFLICT", audit)

    @staticmethod
    def _bind(stage, outputs, descriptor, audit, index):
        original = stage.request
        if not stage.bindings:
            return original
        try:
            payload = original.payload_copy()
            for binding in stage.bindings:
                payload[binding.field] = _read_path(outputs[binding.upstream], binding.path)
            return RunRequest(CONTRACT_VERSION, "synthetic", original.model, original.dependencies, payload)
        except ContractError:
            pass
        _record(audit, index, "BINDING_REJECTED", descriptor)
        raise DispatchError("BINDING_REJECTED", audit) from None

    def execute_plan(self, request: PlanRequest) -> dict:
        if type(request) is not PlanRequest:
            raise ContractError("组合调用需要先解析 PlanRequest")
        audit = []
        descriptors = [self._preflight(stage.request, audit, index)
                       for index, stage in enumerate(request._stages)]
        self._preflight_bindings(request._stages, descriptors, audit)
        outputs, results = {}, []
        for index in request._order:
            stage, descriptor = request._stages[index], descriptors[index]
            call = self._bind(stage, outputs, descriptor, audit, index)
            result = self._evaluate(call, descriptor, audit, index)
            outputs[stage.label] = result["output"]
            results.append({"stage": stage.label, "result": result})
        return {
            "plan_version": PLAN_VERSION,
            "data_classification": "synthetic",
            "status": CANDIDATE_STATUS,
            "authorized_for_real_use": False,
            "results": results,
            "audit": audit,
        }
