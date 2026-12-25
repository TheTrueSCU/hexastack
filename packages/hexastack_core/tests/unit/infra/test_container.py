from __future__ import annotations

import abc

import pytest

from hexastack_core.infra.composite import (
    CompositeAdapter,
    concat_lists,
    consolidate,
    single_adapter_only,
)
from hexastack_core.infra.container import (
    AdapterAlreadyRegisteredError,
    CannotResolveException,
    ContainerException,
    MicroContainer,
)
from hexastack_core.ports.container import ConflictPolicy


class BaseService(abc.ABC):
    @abc.abstractmethod
    def work(self) -> str:
        """Abstract work method."""


class ConcreteService(BaseService):
    def work(self) -> str:
        return "done"


class DependentService:
    def __init__(self, service: BaseService) -> None:
        self.service = service


class ParameterlessService:
    def __init__(self) -> None:
        self.value = 42


class UnresolvableService:
    def __init__(self, missing_arg: int) -> None:
        self.missing_arg = missing_arg


def test_micro_container_add_instance():
    container = MicroContainer()
    instance = ConcreteService()

    chained = container.add_instance(instance, declared_class=BaseService)
    assert chained is container

    has_base = BaseService in container
    assert has_base is True

    has_concrete = ConcreteService in container
    assert has_concrete is True

    has_named = "BaseService" in container
    assert has_named is True

    resolved_base = container.resolve(BaseService)
    assert resolved_base is instance

    resolved_concrete = container.resolve(ConcreteService)
    assert resolved_concrete is instance

    resolved_get = container.get(BaseService)
    assert resolved_get is instance


def test_micro_container_add_singleton():
    container = MicroContainer()
    counter = 0

    def factory() -> ParameterlessService:
        nonlocal counter
        counter += 1
        return ParameterlessService()

    chained = container.add_singleton(ParameterlessService, factory)
    assert chained is container

    first = container.resolve(ParameterlessService)
    second = container.resolve(ParameterlessService)

    assert first is second
    assert counter == 1


def test_micro_container_add_transient():
    container = MicroContainer()
    counter = 0

    def factory() -> ParameterlessService:
        nonlocal counter
        counter += 1
        return ParameterlessService()

    chained = container.add_transient(ParameterlessService, factory)
    assert chained is container

    first = container.resolve(ParameterlessService)
    second = container.resolve(ParameterlessService)

    assert first is not second
    assert counter == 2


def test_micro_container_add_scoped():
    container = MicroContainer()
    container.add_scoped(ParameterlessService)

    first = container.resolve(ParameterlessService)
    second = container.resolve(ParameterlessService)

    assert first is second


def test_micro_container_factory_with_container():
    container = MicroContainer()
    container.add_instance(ConcreteService(), declared_class=BaseService)

    def dependent_factory(c: MicroContainer) -> DependentService:
        svc = c.resolve(BaseService)
        return DependentService(service=svc)

    container.add_singleton(DependentService, dependent_factory)

    resolved = container.resolve(DependentService)
    work_res = resolved.service.work()
    assert work_res == "done"


def test_micro_container_reflection_resolution():
    container = MicroContainer()
    container.add_instance(ConcreteService(), declared_class=BaseService)

    # Auto-resolve DependentService via constructor parameter inspect.signature
    dependent = container.resolve(DependentService)
    work_res = dependent.service.work()
    assert work_res == "done"

    # Parameterless class
    paramless = container.resolve(ParameterlessService)
    assert paramless.value == 42


def test_micro_container_register_protocol():
    container = MicroContainer()

    # Register with callable factory
    container.register(ParameterlessService, ParameterlessService)
    has_reg = ParameterlessService in container
    assert has_reg is True
    first = container.resolve(ParameterlessService)
    assert isinstance(first, ParameterlessService)

    # Register with type directly
    container.register(ConcreteService)
    has_concrete = ConcreteService in container
    assert has_concrete is True


def test_micro_container_build_provider():
    container = MicroContainer()
    provider = container.build_provider()
    assert provider is container


def test_micro_container_cannot_resolve_abstract():
    container = MicroContainer()

    with pytest.raises(CannotResolveException) as exc_info:
        container.resolve(BaseService)

    err_msg = str(exc_info.value)
    assert "BaseService" in err_msg
    assert isinstance(exc_info.value, ContainerException)


def test_micro_container_cannot_resolve_missing_unregistered():
    container = MicroContainer()

    with pytest.raises(CannotResolveException) as exc_info:
        container.resolve("NonExistentService")

    err_msg = str(exc_info.value)
    assert "NonExistentService" in err_msg


def test_micro_container_contains_false():
    container = MicroContainer()
    has_unknown = "UnknownKey" in container
    assert has_unknown is False


class _SinkPort(abc.ABC):
    @abc.abstractmethod
    @consolidate(concat_lists)
    def emit(self, value: str) -> list[str]:
        """Emit a value."""


class _SinkImpl(_SinkPort):
    def __init__(self, tag: str = "x") -> None:
        self.tag = tag

    def emit(self, value: str) -> list[str]:
        return [f"{self.tag}:{value}"]


@single_adapter_only
class _PrimaryDbPort:
    pass


def test_micro_container_conflict_policy_raise_and_replace() -> None:
    """Verify REPLACE overwrites by default and RAISE rejects duplicates."""
    container = MicroContainer()
    first = _SinkImpl("first")
    second = _SinkImpl("second")

    container.add_instance(first, declared_class=_SinkPort)
    with pytest.raises(AdapterAlreadyRegisteredError, match="_SinkPort"):
        container.add_instance(
            second,
            declared_class=_SinkPort,
            on_conflict=ConflictPolicy.RAISE,
        )

    # Default REPLACE still overwrites cleanly
    container.add_instance(second, declared_class=_SinkPort)
    resolved = container.resolve(_SinkPort)
    assert resolved is second


def test_micro_container_conflict_policy_composite_instances() -> None:
    """Verify COMPOSITE wraps and flattens multiple instance bindings in order."""
    container = MicroContainer()
    container.add_instance(_SinkImpl("a"), declared_class=_SinkPort)
    container.add_instance(
        _SinkImpl("b"),
        declared_class=_SinkPort,
        on_conflict=ConflictPolicy.COMPOSITE,
    )
    container.add_instance(
        _SinkImpl("c"),
        declared_class=_SinkPort,
        on_conflict=ConflictPolicy.COMPOSITE,
    )

    resolved = container.resolve(_SinkPort)
    assert isinstance(resolved, CompositeAdapter)
    assert len(resolved.adapters) == 3
    assert resolved.emit("go") == ["a:go", "b:go", "c:go"]


def test_micro_container_conflict_policy_composite_factories() -> None:
    """Verify COMPOSITE works across singleton, instance->factory, and factory->factory."""
    container = MicroContainer()
    container.add_singleton(_SinkPort, lambda: _SinkImpl("f1"))
    container.add_singleton(
        _SinkPort,
        lambda: _SinkImpl("f2"),
        on_conflict=ConflictPolicy.COMPOSITE,
    )
    resolved = container.resolve(_SinkPort)
    assert isinstance(resolved, CompositeAdapter)
    assert resolved.emit("ev") == ["f1:ev", "f2:ev"]

    container2 = MicroContainer()
    container2.add_instance(_SinkImpl("i1"), declared_class=_SinkPort)
    container2.add_transient(
        _SinkPort,
        lambda: _SinkImpl("t2"),
        on_conflict=ConflictPolicy.COMPOSITE,
    )
    resolved2 = container2.resolve(_SinkPort)
    assert isinstance(resolved2, CompositeAdapter)
    assert resolved2.emit("ev") == ["i1:ev", "t2:ev"]


def test_micro_container_single_adapter_only_forbids_composite() -> None:
    """Verify @single_adapter_only raises AdapterAlreadyRegisteredError even on COMPOSITE."""
    container = MicroContainer()
    container.add_instance(object(), declared_class=_PrimaryDbPort)

    with pytest.raises(AdapterAlreadyRegisteredError, match="single_adapter_only"):
        container.add_instance(
            object(),
            declared_class=_PrimaryDbPort,
            on_conflict=ConflictPolicy.COMPOSITE,
        )
