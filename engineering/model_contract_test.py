"""候选跨模块接口：合成数据、回放及负向测试。"""
import json
import unittest

from engineering import model_contract as c


def pin(name="IRRM", version="v0.4", letter="a"):
    return c.ModelPin(name, version, letter * 40)


def request(model, dependencies=(), **overrides):
    return {
        "contract_version": "1.0.0",
        "data_classification": "synthetic",
        "model": model.to_dict(),
        "dependencies": [dep.to_dict() for dep in dependencies],
        "payload": {"label": "合成", "input": {"value": "70/1"}},
        **overrides,
    }


class ModelContractTest(unittest.TestCase):
    def setUp(self):
        self.model = pin()
        self.engine = pin("ENG", "0.0.2", "b")
        self.registry = c.ModelRegistry()
        self.calls = []

        def evaluate(payload):
            self.calls.append(payload)
            return {"echo": payload["input"]["value"], "status": "candidate"}

        self.registry.register(c.ModelDescriptor(self.engine), lambda _: {})
        self.registry.register(c.ModelDescriptor(self.model, (self.engine,)), evaluate)

    def test_registered_adapter_replays_exact_pins_without_authorization(self):
        raw = request(self.model, (self.engine,))
        actual = self.registry.evaluate(c.RunRequest.from_json(json.dumps(raw)))
        self.assertEqual(
            actual,
            {key: raw[key] for key in ("contract_version", "data_classification", "model", "dependencies")}
            | {"status": "SYNTHETIC_CANDIDATE_ONLY", "authorized_for_real_use": False,
               "output": {"echo": "70/1", "status": "candidate"}},
        )
        self.assertEqual(len(self.calls), 1)

    def test_config_requires_exact_supported_wire_version(self):
        for version in ("1.1.0", "2.0.0", "v1.0.0", 1, True, None):
            with self.subTest(version=version), self.assertRaises(c.ContractError):
                c.RunRequest.from_dict(request(self.model, (self.engine,), contract_version=version))
        self.assertEqual(self.calls, [])

    def test_config_rejects_missing_extra_repeat_and_real_classification(self):
        raw = request(self.model, (self.engine,))
        invalid = [raw | {"approve": True}, {k: v for k, v in raw.items() if k != "dependencies"},
                   raw | {"data_classification": "real"}]
        for item in invalid:
            with self.subTest(item=item), self.assertRaises(c.ContractError):
                c.RunRequest.from_dict(item)
        repeat = json.dumps(raw).replace('"synthetic"', '"synthetic", "data_classification": "synthetic"')
        with self.assertRaises(c.ContractError):
            c.RunRequest.from_json(repeat)
        self.assertEqual(self.calls, [])

    def test_registry_rejects_unregistered_version_and_mismatched_source(self):
        for model in (pin(version="v0.5"), pin(letter="c"), pin("JIRRM")):
            with self.subTest(model=model), self.assertRaises(c.ContractError):
                self.registry.evaluate(c.RunRequest.from_dict(request(model, (self.engine,))))
        self.assertEqual(self.calls, [])

    def test_drift_and_duplicate_dependency_rejected(self):
        for deps in ((), (pin("ENG", "0.0.3", "b"),), (pin("ENG", "0.0.2", "c"),),
                     (self.engine, self.engine), (self.model,)):
            with self.subTest(deps=deps), self.assertRaises(c.ContractError):
                self.registry.evaluate(c.RunRequest.from_dict(request(self.model, deps)))
        self.assertEqual(self.calls, [])

    def test_duplicate_registration_cannot_replace_adapter(self):
        with self.assertRaises(c.ContractError):
            self.registry.register(c.ModelDescriptor(self.model), lambda _: {"modified": True})
        self.assertEqual(self.registry.evaluate(c.RunRequest.from_dict(request(self.model, (self.engine,))))
                         ["output"]["status"], "candidate")

    def test_missing_and_conflicting_transitive_dependencies_rejected_before_adapter(self):
        root, middle, leaf, drift = pin("IRRM"), pin("ENG"), pin("CORE"), pin("CORE", "1.1.0")
        registry = c.ModelRegistry()
        registry.register(c.ModelDescriptor(root, (middle, leaf)), self.calls.append)
        registry.register(c.ModelDescriptor(middle, (drift,)), lambda _: {})
        registry.register(c.ModelDescriptor(leaf), lambda _: {})
        req = c.RunRequest.from_dict(request(root, (middle, leaf)))
        with self.assertRaises(c.ContractError):
            registry.evaluate(req)
        registry.register(c.ModelDescriptor(drift), lambda _: {})
        with self.assertRaises(c.ContractError):
            registry.evaluate(req)
        self.assertEqual(self.calls, [])

    def test_dependency_cycle_rejected(self):
        left, right = pin("ENG"), pin("CORE")
        registry = c.ModelRegistry()
        registry.register(c.ModelDescriptor(left, (right,)), self.calls.append)
        registry.register(c.ModelDescriptor(right, (left,)), self.calls.append)
        with self.assertRaises(c.ContractError):
            registry.evaluate(c.RunRequest.from_dict(request(left, (right,))))
        self.assertEqual(self.calls, [])

    def test_model_pin_rejects_bad_shape_and_empty_revision(self):
        for value in ("0" * 40, "a" * 39, "A" * 40, "1" * 64, "HEAD", "main"):
            with self.subTest(revision=value), self.assertRaises(c.ContractError):
                c.ModelPin("IRRM", "v0.4", value)
        for model in ("", "eng/core", "irrm", " IRRM", 1):
            with self.subTest(model=model), self.assertRaises(c.ContractError):
                c.ModelPin(model, "v0.4", "a" * 40)

    def test_isolation_and_json_type_validation(self):
        source = request(self.model, (self.engine,))
        parsed = c.RunRequest.from_dict(source)
        source["payload"]["input"]["value"] = "modified"
        copied = parsed.payload_copy()
        copied["input"]["value"] = "modified too"
        output = self.registry.evaluate(parsed)
        self.assertEqual(output["output"]["echo"], "70/1")
        for payload in ([], {"invalid": float("inf")}, {"invalid": {"bad": object()}},
                        {"number": 2 ** 53}, {"bad": "\ud800"}, {1: "non-string key"}):
            with self.subTest(payload=payload), self.assertRaises(c.ContractError):
                c.RunRequest.from_dict(request(self.model, (self.engine,), payload=payload))

    def test_invalid_adapter_output_cannot_pass_as_a_result(self):
        registry = c.ModelRegistry()
        registry.register(c.ModelDescriptor(self.model), lambda _: {"value": float("nan")})
        with self.assertRaises(c.ContractError):
            registry.evaluate(c.RunRequest.from_dict(request(self.model)))

    def test_deep_payload_and_nan_literals_rejected(self):
        partial = '"payload": {"nested": VALUE}'
        raw = json.dumps(request(self.model, (self.engine,))).split('"payload"', 1)[0]
        for value in ("NaN", "1e800", "[" * 1200 + "0" + "]" * 1200):
            with self.subTest(value=value[:10]), self.assertRaises(c.ContractError):
                c.RunRequest.from_json(raw + partial.replace("VALUE", value) + "}")


if __name__ == "__main__":
    unittest.main()
