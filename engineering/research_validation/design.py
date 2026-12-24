"""Deterministic engineering-fixture plans, with no model-specific rules."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
import re


class FrameworkError(ValueError):
    """Invalid plan, integrity failure or unsupported fixture operation."""


CONFIG_FORMAT = "MRIA-VALIDATION-CONFIG/1"
SCOPE = "engineering-fixture"
PARTITIONS = ("calibration", "validation")
MAX_ITEM_BYTES = 1_048_576
MAX_UNITS = 1_000_000
_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,95}", re.ASCII)
_SHA = re.compile(r"[0-9a-f]{64}", re.ASCII)
_LEVEL_KINDS = {"monte_carlo", "boundary", "global_sensitivity", "parameter_search"}
KINDS = (
    "monte_carlo", "boundary", "global_sensitivity", "ai_independent_review",
    "adversarial_counterexample", "missing_evidence", "parameter_search", "cross_model",
)


def identifier(value):
    return type(value) is str and _ID.fullmatch(value) is not None


def sha_text(value):
    return type(value) is str and _SHA.fullmatch(value) is not None


def _validate_json(value, depth=0):
    if depth > 32:
        raise FrameworkError("JSON structure is too deep")
    if value is None or type(value) is bool:
        return
    if type(value) is int and -(1 << 63) <= value < (1 << 63):
        return
    if type(value) is float and math.isfinite(value):
        return
    if type(value) is str:
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            raise FrameworkError("invalid Unicode in JSON") from None
        return
    if type(value) is list and len(value) <= 100_000:
        for item in value:
            _validate_json(item, depth + 1)
        return
    if type(value) is dict and len(value) <= 10_000:
        for key, item in value.items():
            if type(key) is not str:
                raise FrameworkError("JSON keys must be strings")
            _validate_json(key, depth + 1)
            _validate_json(item, depth + 1)
        return
    raise FrameworkError("unsupported JSON type or numeric range")


def canonical(value):
    _validate_json(value)
    data = json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("ascii")
    if len(data) > MAX_ITEM_BYTES:
        raise FrameworkError("JSON item exceeds byte limit")
    return data


def digest(data):
    return hashlib.sha256(data).hexdigest()


def _pairs(items):
    result = {}
    for name, value in items:
        if name in result:
            raise FrameworkError("duplicate JSON key")
        result[name] = value
    return result


def _invalid_constant(_):
    raise FrameworkError("non-finite JSON number")


def parse(data):
    if len(data) > MAX_ITEM_BYTES:
        raise FrameworkError("JSON item exceeds byte limit")
    try:
        result = json.loads(data.decode("utf-8"), object_pairs_hook=_pairs,
                            parse_constant=_invalid_constant)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, OverflowError):
        raise FrameworkError("invalid JSON item") from None
    _validate_json(result)
    return result


def fields(value, expected, label):
    if type(value) is not dict or set(value) != expected:
        raise FrameworkError(f"invalid {label} fields")


def integer(value, lo, hi, label):
    if type(value) is not int or not lo <= value <= hi:
        raise FrameworkError(f"invalid {label}: expected {lo}..{hi}")
    return value


def _names(entries, label, *, lo=1, hi=1024):
    if (type(entries) is not list or not lo <= len(entries) <= hi
            or not all(identifier(item) for item in entries)
            or len(set(entries)) != len(entries)):
        raise FrameworkError(f"invalid or duplicate {label}")
    return len(entries)


def validate_config(value):
    canonical(value)
    fields(value, {"format", "scope", "experiment_id", "kind", "seed", "adapter", "design"},
           "config")
    if value["format"] != CONFIG_FORMAT or value["scope"] != SCOPE:
        raise FrameworkError("only engineering-fixture config v1 is supported")
    if not identifier(value["experiment_id"]) or value["kind"] not in KINDS:
        raise FrameworkError("invalid experiment id or kind")
    integer(value["seed"], 0, (1 << 63) - 1, "seed")
    adapter = value["adapter"]
    fields(adapter, {"id", "revision"}, "adapter pin")
    if not all(identifier(item) for item in adapter.values()):
        raise FrameworkError("invalid adapter pin")
    kind, design = value["kind"], value["design"]
    if kind in _LEVEL_KINDS:
        fields(design, {"levels", "draws"} if kind == "monte_carlo" else {"levels"}, "design")
        levels = design["levels"]
        if type(levels) is not dict or not 1 <= len(levels) <= 32:
            raise FrameworkError("design levels need 1..32 named factors")
        for key, choices in levels.items():
            if (not identifier(key) or type(choices) is not list or not 2 <= len(choices) <= 128
                    or any(type(choice) in (dict, list) for choice in choices)
                    or len(set(map(canonical, choices))) != len(choices)):
                raise FrameworkError("invalid factor levels")
        if kind == "monte_carlo":
            return integer(design["draws"], 1, MAX_UNITS, "draws")
        if kind == "boundary":
            return 2 * len(levels)
        return integer(math.prod(map(len, levels.values())), 1, MAX_UNITS, "grid cardinality")
    if kind == "ai_independent_review":
        fields(design, {"reviewers"}, "design")
        return _names(design["reviewers"], "reviewer lanes", lo=2, hi=32)
    if kind == "cross_model":
        fields(design, {"scenarios"}, "design")
        return _names(design["scenarios"], "cross-model lanes")
    key = "variants" if kind == "adversarial_counterexample" else "masks"
    fields(design, {key}, "design")
    variations = design[key]
    if type(variations) is not list or not 1 <= len(variations) <= 1024:
        raise FrameworkError("invalid fixture variation count")
    for variation in variations:
        if key == "variants":
            if (type(variation) is not dict or not 1 <= len(variation) <= 32
                    or not all(identifier(field) for field in variation)):
                raise FrameworkError("invalid counterexample fixture overrides")
        else:
            _names(variation, "evidence mask fields", hi=32)
    identities = [canonical(sorted(row) if key == "masks" else row) for row in variations]
    if len(set(identities)) != len(identities):
        raise FrameworkError("duplicate fixture variation")
    return len(variations)


def _choice(seed_hex, factor, size):
    # Rejection sampling in a fixed SHA-256 domain, independent of Python's RNG version.
    maximum = (1 << 256) - ((1 << 256) % size)
    nonce = 0
    while True:
        value = int(digest(canonical([seed_hex, factor, nonce])), 16)
        if value < maximum:
            return value % size
        nonce += 1


@dataclass(frozen=True)
class Unit:
    ordinal: int
    case_id: str
    partition: str
    kind: str
    lane: str | None
    seed_sha256: str
    payload: dict

    def commitment(self):
        return digest(canonical({
            "ordinal": self.ordinal, "case_id": self.case_id, "partition": self.partition,
            "kind": self.kind, "lane": self.lane, "seed_sha256": self.seed_sha256,
            "payload": self.payload,
        }))


def make_unit(config, role, case, index, variations, seed_domain):
    case_id, data = case
    payload = parse(data)
    j = index % variations
    kind, design = config["kind"], config["design"]
    seed = digest(canonical([CONFIG_FORMAT, seed_domain, config["experiment_id"], config["seed"],
                             kind, role, case_id, j]))
    lane = None
    if kind in _LEVEL_KINDS:
        factors = sorted(design["levels"].items())
        if kind == "monte_carlo":
            for key, levels in factors:
                payload[key] = levels[_choice(seed, key, len(levels))]
        elif kind == "boundary":
            # All other factors use their preregistered baseline (first level).
            key, endpoints = factors[j // 2]
            payload.update({factor: levels[0] for factor, levels in factors})
            payload[key] = endpoints[-1 if j % 2 else 0]
            lane = key
        else:
            # Mixed-radix decoding avoids materializing a Cartesian product.
            for key, levels in reversed(factors):
                j, value = divmod(j, len(levels))
                payload[key] = levels[value]
    elif kind == "ai_independent_review":
        lane = design["reviewers"][j]
    elif kind == "cross_model":
        lane = design["scenarios"][j]
    elif kind == "adversarial_counterexample":
        # Caller receives a deep JSON snapshot; mutable variants never alias the lock.
        payload.update(parse(canonical(design["variants"][j])))
    elif kind == "missing_evidence":
        for field in design["masks"][j]:
            if field not in payload:
                raise FrameworkError("evidence mask refers to absent fixture field")
            del payload[field]
    return Unit(index, case_id, role, kind, lane, seed, payload)
