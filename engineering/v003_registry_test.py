"""CORE 组合调度的公开入口回归，全部输入为合成夹具。"""
import importlib
import importlib.util
import json
import unittest

from engineering.model_contract import CONTRACT_VERSION, ContractError, ModelDescriptor, ModelPin, RunRequest


def pin(name="DEMO", version="1.0.0", commit="a"):
    return ModelPin(name, version, commit * 40)


def request(model, payload=None, dependencies=()):
    return {
        "contract_version": CONTRACT_VERSION,
        "data_classification": "synthetic",
        "model": model.to_dict(),
        "dependencies": [dep.to_dict() for dep in dependencies],
        "payload": {} if payload is None else payload,
    }


def stage(label, call, bindings=None):
    return {"id": label, "request": call, "bindings": {} if bindings is None else bindings}


def plan(*stages):
    return {"plan_version": "1.0.0", "data_classification": "synthetic", "stages": list(stages)}


class DispatcherTest(unittest.TestCase):
    def setUp(self):
        module = "engineering.v003_registry"
        self.assertIsNotNone(importlib.util.find_spec(module), "缺少 CORE 组合调度实现")
        self.api = importlib.import_module(module)
        self.dispatch = self.api.ModelDispatcher()

    def test_exact_loader_keeps_multiple_versions_without_fallback(self):
        v1, v2 = pin(), pin(version="2.0.0", commit="b")
        for expected, result in ((v2, 2), (v1, 1)):
            self.dispatch.register(ModelDescriptor(expected), lambda payload, value=result: {"version": value})
        self.assertEqual([desc.model for desc in self.dispatch.catalog()], [v1, v2])
        self.assertEqual(self.dispatch.load(v2), ModelDescriptor(v2))
        self.assertEqual(self.dispatch.evaluate(RunRequest.from_dict(request(v2)))["output"], {"version": 2})
        with self.assertRaises(ContractError):
            self.dispatch.load(pin(version="2.0.0", commit="a"))
        with self.assertRaises(ContractError):
            self.dispatch.load(pin(version="3.0.0"))
        with self.assertRaises(ContractError):
            self.dispatch.register(ModelDescriptor(v1), lambda payload: {})

    def test_single_run_preserves_v1_envelope_and_reports_safe_audit(self):
        model = pin()
        self.dispatch.register(ModelDescriptor(model), lambda payload: {"response": payload["secret"]})
        call = RunRequest.from_dict(request(model, {"secret": "fixture-body-not-audit"}))
        dispatched = self.dispatch.execute(call)
        self.assertEqual(dispatched["result"], self.dispatch.evaluate(call))
        self.assertEqual(dispatched["result"]["output"], {"response": "fixture-body-not-audit"})
        self.assertFalse(dispatched["result"]["authorized_for_real_use"])
        self.assertEqual(dispatched["audit"], [
            {"sequence": 1, "stage_index": 0, "model": model.to_dict(), "status": "PASS"},
        ])
        self.assertNotIn("fixture-body-not-audit", json.dumps(dispatched["audit"]))

    def test_plan_uses_topological_order_and_explicit_json_binding(self):
        source, target = pin("SOURCE"), pin("TARGET", commit="c")
        self.dispatch.register(ModelDescriptor(source), lambda payload: {"nested": [{"value": payload["v"]}]})
        self.dispatch.register(ModelDescriptor(target, (source,)), lambda payload: {"received": payload["take"]})
        config = plan(
            stage("consume", request(target, dependencies=(source,)), {"take": {"stage": "produce", "path": ["nested", 0, "value"]}}),
            stage("produce", request(source, {"v": "7/3"})),
        )
        supplied = self.api.PlanRequest.from_json(json.dumps(config))
        output = self.dispatch.execute_plan(supplied)
        self.assertEqual([r["stage"] for r in output["results"]], ["produce", "consume"])
        self.assertEqual(output["results"][1]["result"]["output"], {"received": "7/3"})
        self.assertEqual([event["stage_index"] for event in output["audit"]], [1, 0])
        self.assertEqual([event["sequence"] for event in output["audit"]], [1, 2])
        self.assertEqual(output["status"], "SYNTHETIC_CANDIDATE_ONLY")
        self.assertFalse(output["authorized_for_real_use"])

    def test_configuration_roundtrip_serializes_independent_pinned_copy(self):
        model = pin()
        self.dispatch.register(ModelDescriptor(model), lambda payload: payload)
        value = self.api.PlanRequest.from_dict(plan(stage("a", request(model, {"number": "7/3"}))))
        encoded = json.dumps(value.to_dict())
        self.assertEqual(self.dispatch.execute_plan(self.api.PlanRequest.from_json(encoded)),
                         self.dispatch.execute_plan(value))
        copy = value.to_dict()
        copy["stages"][0]["request"]["payload"]["number"] = "not-original"
        self.assertEqual(value.to_dict()["stages"][0]["request"]["payload"]["number"], "7/3")

    def test_dependency_is_validated_but_never_implicitly_executed(self):
        source, target = pin("SOURCE"), pin("TARGET")
        called = []
        self.dispatch.register(ModelDescriptor(source), lambda payload: (called.append("source"), {})[1])
        self.dispatch.register(ModelDescriptor(target, (source,)), lambda payload: (called.append("target"), {})[1])
        value = self.api.PlanRequest.from_dict(plan(stage("target", request(target, dependencies=(source,)))))
        self.dispatch.execute_plan(value)
        self.assertEqual(called, ["target"])

    def test_dispatch_preflights_entire_plan_before_calling_any_adapter(self):
        first, missing, later = pin("FIRST"), pin("MISSING"), pin("LATER")
        invoked = []
        self.dispatch.register(ModelDescriptor(first), lambda payload: (invoked.append(True), {})[1])
        self.dispatch.register(ModelDescriptor(later, (missing,)), lambda payload: {})
        parsed = self.api.PlanRequest.from_dict(plan(
            stage("first", request(first)), stage("second", request(later, dependencies=(missing,))),
        ))
        with self.assertRaises(self.api.DispatchError) as error:
            self.dispatch.execute_plan(parsed)
        self.assertEqual(error.exception.code, "REQUEST_REJECTED")
        self.assertEqual(error.exception.audit, [{"sequence": 1, "stage_index": 1, "status": "REQUEST_REJECTED"}])
        self.assertEqual(invoked, [])

    def test_dependency_direct_pin_cycle_and_cross_version_conflict(self):
        a, b = pin("A"), pin("B")
        self.dispatch.register(ModelDescriptor(a, (b,)), lambda payload: {})
        self.dispatch.register(ModelDescriptor(b, (a,)), lambda payload: {})
        with self.assertRaises(self.api.DispatchError):
            self.dispatch.execute(RunRequest.from_dict(request(a, dependencies=(b,))))
        left, right, root = pin("LEFT"), pin("RIGHT"), pin("ROOT")
        v1, v2 = pin("DEP"), pin("DEP", "2.0.0", "b")
        for desc in (ModelDescriptor(v1), ModelDescriptor(v2), ModelDescriptor(left, (v1,)),
                     ModelDescriptor(right, (v2,)), ModelDescriptor(root, (left, right))):
            self.dispatch.register(desc, lambda payload: {})
        with self.assertRaises(self.api.DispatchError):
            self.dispatch.execute(RunRequest.from_dict(request(root, dependencies=(left, right))))
        with self.assertRaises(self.api.DispatchError):
            self.dispatch.execute(RunRequest.from_dict(request(root, dependencies=(left,))))

    def test_bound_output_cannot_disagree_with_registered_dependency_pin(self):
        v1 = pin("SOURCE")
        for drift in (pin("SOURCE", "2.0.0", "b"), pin("SOURCE", "1.0.0", "b")):
            for transitive in (False, True):
                with self.subTest(drift=drift, transitive=transitive):
                    dispatcher = self.api.ModelDispatcher()
                    called = []
                    def adapter(payload):
                        called.append(True)
                        return {"value": 2}
                    consumer, middle = pin("CONSUMER"), pin("MIDDLE")
                    # Same-version wrong-commit stage cannot be registered at all.
                    dispatcher.register(ModelDescriptor(v1), adapter)
                    if drift.model_version != v1.model_version:
                        dispatcher.register(ModelDescriptor(drift), adapter)
                    dispatcher.register(ModelDescriptor(middle, (v1,)), adapter)
                    declared = (middle,) if transitive else (v1,)
                    dispatcher.register(ModelDescriptor(consumer, declared), adapter)
                    config = plan(stage("source", request(drift)),
                                  stage("consumer", request(consumer, dependencies=declared),
                                        {"value": {"stage": "source", "path": ["value"]}}))
                    with self.assertRaises(self.api.DispatchError) as error:
                        dispatcher.execute_plan(self.api.PlanRequest.from_dict(config))
                    expected = "BINDING_PIN_CONFLICT" if drift.model_version != v1.model_version else "REQUEST_REJECTED"
                    self.assertEqual(error.exception.code, expected)
                    self.assertEqual(error.exception.audit[0]["status"], expected)
                    self.assertEqual(called, [])

    def test_explicit_comparison_of_independent_versions_remains_supported(self):
        v1, v2, comparison = pin("SOURCE"), pin("SOURCE", "2.0.0", "b"), pin("COMPARE")
        self.dispatch.register(ModelDescriptor(v1), lambda payload: {"value": 1})
        self.dispatch.register(ModelDescriptor(v2), lambda payload: {"value": 2})
        self.dispatch.register(ModelDescriptor(comparison), lambda payload: {"pair": [payload["left"], payload["right"]]})
        config = plan(
            stage("a", request(v1)), stage("b", request(v2)),
            stage("compare", request(comparison), {
                "left": {"stage": "a", "path": ["value"]},
                "right": {"stage": "b", "path": ["value"]},
            }),
        )
        result = self.dispatch.execute_plan(self.api.PlanRequest.from_dict(config))
        self.assertEqual(result["results"][-1]["result"]["output"], {"pair": [1, 2]})

    def test_plan_rejects_unknown_cycle_duplicate_and_overwriting_bindings(self):
        source = pin()
        call = request(source)
        def binding(stage_id):
            return {"key": {"stage": stage_id, "path": []}}
        examples = [
            plan(),
            plan(stage("x", call), stage("x", call)),
            plan(stage("x", call, binding("absent"))),
            plan(stage("x", call, binding("x"))),
            plan(stage("x", call, binding("y")), stage("y", call, binding("x"))),
            plan(stage("x", request(source, {"key": 1}), binding("y")), stage("y", call)),
            plan(stage("x", call, {"key": {"stage": "y", "path": [True]}}), stage("y", call)),
            plan(stage("x", call, {"key": {"stage": "y", "path": [-1]}}), stage("y", call)),
        ]
        for example in examples:
            with self.subTest(example=example), self.assertRaises(ContractError):
                self.api.PlanRequest.from_dict(example)

    def test_plan_rejects_unrecognized_versions_real_data_duplicate_json_and_code_selectors(self):
        example = plan(stage("x", request(pin())))
        for bad in ({**example, "plan_version": "1.0.1"},
                    {**example, "data_classification": "real"},
                    {**example, "plugin": "module:function"},
                    plan(stage("x", {**request(pin()), "contract_version": "1.0.1"})),
                    plan(stage("x", {**request(pin()), "data_classification": "real"}))):
            with self.subTest(bad=bad), self.assertRaises(ContractError):
                self.api.PlanRequest.from_dict(bad)
        raw = json.dumps(example).replace('"plan_version":', '"plan_version": "1.0.0", "plan_version":', 1)
        with self.assertRaises(ContractError):
            self.api.PlanRequest.from_json(raw)

    def test_mutating_config_and_adapter_arguments_cannot_modify_a_prior_result(self):
        a, b = pin("A"), pin("B")
        self.dispatch.register(ModelDescriptor(a), lambda payload: {"a": payload["a"]})
        def mutate(payload):
            payload["bound"]["a"].append(42)
            return payload
        self.dispatch.register(ModelDescriptor(b), mutate)
        raw = plan(stage("first", request(a, {"a": [1]})),
                   stage("second", request(b), {"bound": {"stage": "first", "path": []}}))
        value = self.api.PlanRequest.from_dict(raw)
        raw["stages"][0]["request"]["payload"]["a"].append(12)
        result = self.dispatch.execute_plan(value)
        self.assertEqual(result["results"][0]["result"]["output"], {"a": [1]})
        self.assertEqual(result["results"][1]["result"]["output"], {"bound": {"a": [1, 42]}})
        result["results"][0]["result"]["output"]["a"].append(99)
        self.assertEqual(self.dispatch.execute_plan(value)["results"][0]["result"]["output"], {"a": [1]})

    def test_failed_binding_stops_following_adapter_and_keeps_sanitized_audit(self):
        a, b = pin("A"), pin("B")
        self.dispatch.register(ModelDescriptor(a), lambda payload: {"secret-field": "secret-value"})
        calls = []
        self.dispatch.register(ModelDescriptor(b), lambda payload: (calls.append(payload), {})[1])
        value = self.api.PlanRequest.from_dict(plan(
            stage("custom-stage-name", request(a)),
            stage("later", request(b), {"input": {"stage": "custom-stage-name", "path": ["missing-private-key"]}}),
        ))
        with self.assertRaises(self.api.DispatchError) as error:
            self.dispatch.execute_plan(value)
        self.assertEqual(error.exception.code, "BINDING_REJECTED")
        self.assertEqual([item["status"] for item in error.exception.audit], ["PASS", "BINDING_REJECTED"])
        self.assertEqual(calls, [])
        diagnostic = str(error.exception) + json.dumps(error.exception.audit)
        for raw in ("secret-value", "secret-field", "missing-private-key", "custom-stage-name"):
            self.assertNotIn(raw, diagnostic)

    def test_adapter_error_or_invalid_output_is_sanitized(self):
        first, second = pin("A"), pin("B")
        def rejected(payload):
            raise ValueError(payload["secret"])
        self.dispatch.register(ModelDescriptor(first), rejected)
        self.dispatch.register(ModelDescriptor(second), lambda payload: {"invalid": float("nan")})
        for model in (first, second):
            with self.assertRaises(self.api.DispatchError) as error:
                self.dispatch.execute(RunRequest.from_dict(request(model, {"secret": "RAW-PAYLOAD"})))
            self.assertEqual(error.exception.code, "ADAPTER_FAILED")
            self.assertNotIn("RAW-PAYLOAD", repr(error.exception) + json.dumps(error.exception.audit))
            self.assertTrue(error.exception.__suppress_context__)
            copy = error.exception.audit
            copy[0]["status"] = "PASS"
            self.assertEqual(error.exception.audit[0]["status"], "ADAPTER_FAILED")

    def test_unvalidated_input_and_oversized_plan_are_rejected(self):
        call = request(pin())
        with self.assertRaises(ContractError):
            self.dispatch.execute(call)
        with self.assertRaises(ContractError):
            self.dispatch.execute_plan(plan(stage("a", call)))
        with self.assertRaises(ContractError):
            self.api.PlanRequest.from_dict(plan(*(stage(f"s{i}", call) for i in range(33))))
        with self.assertRaises(ContractError):
            self.api.PlanRequest.from_json(" " * 1_048_577)
