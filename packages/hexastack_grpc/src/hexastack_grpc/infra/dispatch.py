import inspect
from collections.abc import AsyncIterable, Iterable
from typing import Any, cast

from hexastack_core.domain.command import Command
from hexastack_core.domain.query import Query
from hexastack_core.ports.container import ContainerPort
from hexastack_core.utils.inspection import extract_dto_fields
from hexastack_cqrs.ports.buses import CommandBusPort, QueryBusPort

__all__ = [
    "dispatch_rpc_bidirectional_stream",
    "dispatch_rpc_command",
    "dispatch_rpc_command_async",
    "dispatch_rpc_query",
    "dispatch_rpc_query_async",
    "dispatch_rpc_stream_query",
]


def dispatch_rpc_command[C: Command, R](
    request: Any,
    command_cls: type[C],
    container: ContainerPort,
    **extra_kwargs: Any,
) -> R:
    """Instantiate and dispatch a Command from a gRPC protobuf request.

    Notes/Architectural Intent:
        Bridges gRPC RPC handlers to CQRS CommandBusPort with automatic field mapping.

    Args:
        request: Incoming Protobuf request object.
        command_cls: Target Command DTO class.
        container: Active rodi DI Container.
        **extra_kwargs: Additional parameters overriding request fields.

    Returns:
        Command execution result.
    """
    fields = extract_dto_fields(request, command_cls)
    fields.update(extra_kwargs)
    command = command_cls(**fields)
    bus = container.resolve(CommandBusPort)
    return cast("R", bus.dispatch(command))


async def dispatch_rpc_command_async[C: Command, R](
    request: Any,
    command_cls: type[C],
    container: ContainerPort,
    **extra_kwargs: Any,
) -> R:
    """Asynchronously instantiate and dispatch a Command from a gRPC request."""
    fields = extract_dto_fields(request, command_cls)
    fields.update(extra_kwargs)
    command = command_cls(**fields)
    bus = container.resolve(CommandBusPort)
    res = bus.dispatch(command)
    if inspect.isawaitable(res):
        res = await res
    return cast("R", res)


def dispatch_rpc_query[Q: Query, R](
    request: Any,
    query_cls: type[Q],
    container: ContainerPort,
    **extra_kwargs: Any,
) -> R:
    """Instantiate and dispatch a Query from a gRPC protobuf request.

    Args:
        request: Incoming Protobuf request object.
        query_cls: Target Query DTO class.
        container: Active rodi DI Container.
        **extra_kwargs: Additional parameters overriding request fields.

    Returns:
        Query execution result.
    """
    fields = extract_dto_fields(request, query_cls)
    fields.update(extra_kwargs)
    query = query_cls(**fields)
    bus = container.resolve(QueryBusPort)
    return cast("R", bus.dispatch(query))


async def dispatch_rpc_query_async[Q: Query, R](
    request: Any,
    query_cls: type[Q],
    container: ContainerPort,
    **extra_kwargs: Any,
) -> R:
    """Asynchronously instantiate and dispatch a Query from a gRPC request."""
    fields = extract_dto_fields(request, query_cls)
    fields.update(extra_kwargs)
    query = query_cls(**fields)
    bus = container.resolve(QueryBusPort)
    res = bus.dispatch(query)
    if inspect.isawaitable(res):
        res = await res
    return cast("R", res)


async def dispatch_rpc_stream_query[Q: Query, R](
    request: Any,
    query_cls: type[Q],
    container: ContainerPort,
    **extra_kwargs: Any,
) -> Any:
    """Instantiate and execute a streaming query returning an async generator of responses.

    Args:
        request: Incoming Protobuf request object.
        query_cls: Target Query DTO class.
        container: Active rodi DI Container.
        **extra_kwargs: Additional parameters overriding request fields.

    Yields:
        Streamed items from the query handler.
    """
    fields = extract_dto_fields(request, query_cls)
    fields.update(extra_kwargs)
    query = query_cls(**fields)
    bus = container.resolve(QueryBusPort)
    res = bus.dispatch(query)

    if hasattr(res, "__aiter__"):
        async for chunk in cast("AsyncIterable[Any]", res):
            yield chunk
    elif hasattr(res, "__iter__"):
        for chunk in cast("Iterable[Any]", res):
            yield chunk
    else:
        yield res


async def dispatch_rpc_bidirectional_stream[C: Command, R](
    requests_iterator: Any,
    command_cls: type[C],
    container: ContainerPort,
    **extra_kwargs: Any,
) -> Any:
    """Stream incoming client requests into Command dispatches, yielding output responses.

    Args:
        requests_iterator: Async or sync iterable of incoming protobuf requests.
        command_cls: Target Command DTO class.
        container: Active rodi DI Container.
        **extra_kwargs: Additional parameters overriding request fields.

    Yields:
        Command execution results for each client request.
    """
    bus = container.resolve(CommandBusPort)
    if hasattr(requests_iterator, "__aiter__"):
        async for req in requests_iterator:
            fields = extract_dto_fields(req, command_cls)
            fields.update(extra_kwargs)
            cmd = command_cls(**fields)
            res = bus.dispatch(cmd)
            if inspect.isawaitable(res):
                res = await res
            yield res
    else:
        for req in requests_iterator:
            fields = extract_dto_fields(req, command_cls)
            fields.update(extra_kwargs)
            cmd = command_cls(**fields)
            res = bus.dispatch(cmd)
            if inspect.isawaitable(res):
                res = await res
            yield res
