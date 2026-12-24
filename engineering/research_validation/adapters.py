"""Trusted local bridges to existing CORE request/dispatch; no formulas or providers."""
from engineering.model_contract import CONTRACT_VERSION, ModelDescriptor, RunRequest
from engineering.v003_registry import ModelDispatcher, PlanRequest

from .design import FrameworkError, identifier
from .runner import Adapter


def core_adapter(adapter_id, revision, descriptor, dispatcher_factory):
    """Wrap a local pinned model; caller registers data-free, trusted fixture handlers."""
    if type(descriptor) is not ModelDescriptor or not callable(dispatcher_factory):
        raise FrameworkError("CORE bridge requires a model descriptor and local factory")

    def evaluate(unit):
        dispatcher = dispatcher_factory()
        if type(dispatcher) is not ModelDispatcher:
            raise FrameworkError("expected the local CORE ModelDispatcher")
        request = RunRequest(CONTRACT_VERSION, "synthetic", descriptor.model,
                             descriptor.dependencies, unit.payload)
        return dispatcher.execute(request)

    return Adapter(adapter_id, revision, evaluate)


def cross_model_adapter(adapter_id, revision, dispatcher_factory, plan_builder):
    """Dispatch an authorized fixture-only composition via the existing CORE contract."""
    if not callable(dispatcher_factory) or not callable(plan_builder):
        raise FrameworkError("cross-model bridge requires trusted local callables")

    def evaluate(unit):
        if unit.kind != "cross_model" or unit.lane is None:
            raise FrameworkError("expected an explicit cross-model fixture lane")
        dispatcher = dispatcher_factory()
        request = plan_builder(unit)
        if type(dispatcher) is not ModelDispatcher or type(request) is not PlanRequest:
            raise FrameworkError("cross-model bridge expects CORE dispatcher and parsed plan")
        return dispatcher.execute_plan(request)

    return Adapter(adapter_id, revision, evaluate)


def isolated_review_adapter(adapter_id, revision, reviewers):
    """Route a unit to exactly one preregistered local fixture callback, never peer outputs."""
    if (type(reviewers) is not dict or len(reviewers) < 2
            or not all(identifier(name) and callable(value) for name, value in reviewers.items())
            or len({id(value) for value in reviewers.values()}) != len(reviewers)):
        raise FrameworkError("reviewer fixture lanes must have distinct explicit local callbacks")
    review_routes = dict(reviewers)

    def evaluate(unit):
        if unit.kind != "ai_independent_review" or unit.lane not in review_routes:
            raise FrameworkError("unknown reviewer fixture lane")
        record = review_routes[unit.lane](unit)
        if type(record) is not dict:
            raise FrameworkError("review fixture callback must return a JSON object")
        return {"fixture_lane": unit.lane, "fixture_observation": record,
                "independence_attested": False, "real_review": False}

    return Adapter(adapter_id, revision, evaluate)
