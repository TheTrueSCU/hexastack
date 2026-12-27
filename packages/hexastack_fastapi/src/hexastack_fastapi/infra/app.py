from collections.abc import Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from hexastack_core.infra.registries.exception import ExceptionRegistry
from hexastack_core.ports.container import ContainerPort
from hexastack_core.ports.logging import LoggingPort
from hexastack_core.ports.notification import NotificationPort
from hexastack_cqrs.infra.pipeline import ExecutionPipeline
from hexastack_fastapi.adapters.docs import (
    configure_api_docs,
    mount_zensical_docs,
    resolve_api_docs_urls,
)
from hexastack_fastapi.adapters.health import create_health_router
from hexastack_fastapi.adapters.metrics import create_metrics_router
from hexastack_fastapi.domain.config import ApiDocsMode
from hexastack_fastapi.infra.config import HexastackFastApiConfig
from hexastack_fastapi.infra.exception_handlers import (
    register_exception_handlers,
)
from hexastack_fastapi.infra.middleware.correlation import (
    CorrelationHttpMiddleware,
)
from hexastack_fastapi.infra.middleware.logging import (
    RequestLoggingHttpMiddleware,
)
from hexastack_fastapi.infra.middleware.metrics import (
    HttpMetricsMiddleware,
)

__all__ = [
    "create_fastapi_app",
]


def create_fastapi_app(
    config: HexastackFastApiConfig | None = None,
    container: ContainerPort | None = None,
    pipeline: ExecutionPipeline | None = None,
    exception_registry: ExceptionRegistry | None = None,
    notification_port: NotificationPort | None = None,
    alert_cooldown_seconds: float = 300.0,
    docs_auth_dependency: Callable[..., Any] | None = None,
) -> FastAPI:
    """Factory creating and configuring a FastAPI application integrated with Hexastack.

    Notes/Architectural Intent:
        Assembles FastAPI instance with OpenAPI documentation metadata, CORS middleware,
        Correlation ID ASGI middleware, access logging, health check probes, Zensical docs mounting,
        unified exception mapping, optional 5xx NotificationPort alerting, and DI container lifecycle management.

    Args:
        config: Optional HexastackFastApiConfig instance.
        container: Optional rodi Container instance.
        pipeline: Optional ExecutionPipeline instance.
        exception_registry: Optional ExceptionRegistry for domain error mapping.
        notification_port: Optional NotificationPort for real-time 5xx operational alerts.
        alert_cooldown_seconds: Deduplication window in seconds for identical 5xx alerts.
        docs_auth_dependency: Optional FastAPI dependency callable enforced on OpenAPI/docs
            routes when ``config.api_docs_mode == ApiDocsMode.AUTH``.

    Returns:
        Configured FastAPI application instance.

    Raises:
        ValueError: If ``config.api_docs_mode == ApiDocsMode.AUTH`` without ``docs_auth_dependency``.
    """
    cfg = config or HexastackFastApiConfig()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        # Teardown background resources
        if container is not None and LoggingPort in container:
            logger = container.resolve(LoggingPort)
            close_fn = getattr(logger, "close", None)
            if callable(close_fn):
                close_fn()

    docs_url, redoc_url, openapi_url = resolve_api_docs_urls(
        cfg.api_docs_mode,
        docs_url=cfg.docs_url,
        redoc_url=cfg.redoc_url,
        openapi_url=cfg.openapi_url,
    )
    app = FastAPI(
        title=cfg.title,
        version=cfg.version,
        description=cfg.description,
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
        lifespan=lifespan,
    )
    if cfg.api_docs_mode is ApiDocsMode.AUTH:
        configure_api_docs(
            app,
            mode=cfg.api_docs_mode,
            auth_dependency=docs_auth_dependency,
            docs_url=cfg.docs_url,
            redoc_url=cfg.redoc_url,
            openapi_url=cfg.openapi_url,
        )

    # Attach container and pipeline to application state
    if container is not None:
        app.state.container = container
    if pipeline is not None:
        app.state.pipeline = pipeline

    # Attach rate limiter if enabled
    if cfg.ratelimit.enable:
        try:
            from hexastack_fastapi.adapters.ratelimit import SlowapiRateLimiterAdapter

            rate_limiter = SlowapiRateLimiterAdapter(
                default_limits=cfg.ratelimit.default_limits,
                storage_uri=cfg.ratelimit.storage_uri,
            )
            app.state.rate_limiter = rate_limiter
            if container is not None:
                from hexastack_core.ports.ratelimit import RateLimiterPort

                container.add_instance(rate_limiter, declared_class=RateLimiterPort)
        except Exception:
            # Fall back to InMemoryRateLimiter if slowapi is not installed
            from hexastack_core.adapters.ratelimit import InMemoryRateLimiter
            from hexastack_core.ports.ratelimit import RateLimiterPort

            in_memory_limiter = InMemoryRateLimiter()
            app.state.rate_limiter = in_memory_limiter
            if container is not None:
                container.add_instance(
                    in_memory_limiter, declared_class=RateLimiterPort
                )

    # Attach CORS middleware if enabled
    if cfg.cors.enable:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cfg.cors.allow_origins,
            allow_credentials=cfg.cors.allow_credentials,
            allow_methods=cfg.cors.allow_methods,
            allow_headers=cfg.cors.allow_headers,
        )

    # Attach request logging middleware if enabled
    if cfg.logging.enable:
        app.add_middleware(
            RequestLoggingHttpMiddleware,
            config=cfg,
            container=container,
        )

    # Attach HTTP metrics middleware
    app.add_middleware(
        HttpMetricsMiddleware,
        config=cfg,
        container=container,
    )

    # Attach correlation middleware
    app.add_middleware(CorrelationHttpMiddleware, config=cfg)

    # Register unified exception handlers
    register_exception_handlers(
        app,
        exception_registry=exception_registry,
        notification_port=notification_port,
        alert_cooldown_seconds=alert_cooldown_seconds,
    )

    # Mount health and readiness endpoints if enabled
    if cfg.health.enable:
        health_router = create_health_router(container=container, config=cfg.health)
        app.include_router(health_router)

    # Mount metrics endpoint
    metrics_router = create_metrics_router(container=container)
    app.include_router(metrics_router)

    # Mount Zensical documentation site if enabled
    if cfg.zensical.enable:
        mount_zensical_docs(
            app=app,
            path=cfg.zensical.path,
            site_dir=cfg.zensical.site_dir,
        )

    return app
