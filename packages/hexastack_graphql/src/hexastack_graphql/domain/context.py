from dataclasses import dataclass, field

from strawberry.fastapi.context import BaseContext


@dataclass
class GraphQLContext(BaseContext):
    """Execution context injected into Strawberry GraphQL resolvers.

    Notes/Architectural Intent:
        Carries the rodi DI container and CQRS command/query buses into
        field resolvers, enabling clean dispatching from GraphQL queries
        and mutations. Inherits from Strawberry's BaseContext for full
        FastAPI router integration.
    """

    container: object | None = None
    command_bus: object | None = None
    query_bus: object | None = None
    request: object | None = None
    properties: dict[str, object] = field(default_factory=dict)


__all__ = [
    "GraphQLContext",
]
