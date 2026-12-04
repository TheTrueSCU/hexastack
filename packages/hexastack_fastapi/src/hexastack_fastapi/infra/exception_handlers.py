import logging
import re
import threading
import time
from collections.abc import Callable
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.background import BackgroundTask

from hexastack_core.domain import HexastackError
from hexastack_core.infra.registries.exception import ExceptionRegistry
from hexastack_core.ports.logging import LoggingPort
from hexastack_core.ports.notification import NotificationPort, NotificationPriority
from hexastack_core.utils.context import get_correlation_id

_fallback_logger = logging.getLogger(__name__)
_SECRET_PATTERN = re.compile(
    r"(?i)\b(bearer\s+[a-z0-9._\-]+|(?:token|password|passwd|secret|api_key|apikey)\s*[=:]\s*[^\s,;]+)"
)
_MAX_DEDUP_ENTRIES = 1024

__all__ = [
    "register_exception_handlers",
]


def _infer_status_code(exc: HexastackError) -> int:
    """Infer HTTP status code from domain exception class name.

    Args:
        exc: Domain error instance.

    Returns:
        Standard HTTP status code matching error semantics.
    """
    exc_name = exc.__class__.__name__.lower()
    if "notfound" in exc_name:
        return 404
    if "conflict" in exc_name or "duplicate" in exc_name:
        return 409
    if any(k in exc_name for k in ("permission", "forbidden", "accessdenied")):
        return 403
    if any(
        k in exc_name
        for k in (
            "invalidcredential",
            "signature",
            "unauthenticated",
            "unauthorized",
            "webhook",
        )
    ):
        return 401
    if "validation" in exc_name:
        return 422
    return 400


def _resolve_logger(app: FastAPI, explicit: LoggingPort | None) -> LoggingPort | None:
    """Resolve LoggingPort from explicit argument or FastAPI application container.

    Args:
        app: Target FastAPI application.
        explicit: Optional explicitly supplied LoggingPort instance.

    Returns:
        Resolved LoggingPort or None.
    """
    if explicit is not None:
        return explicit
    container = getattr(app.state, "container", None)
    if container is not None and LoggingPort in container:
        return container.resolve(LoggingPort)
    return None


def _forward_to_sentry(
    request: Request,
    exc: Exception,
    correlation_id: str | None,
    active_logger: LoggingPort | None,
) -> None:
    """Forward unhandled exception context to Sentry SDK if installed and configured.

    Args:
        request: FastAPI HTTP request instance.
        exc: Unhandled exception.
        correlation_id: Optional correlation trace identifier.
        active_logger: Optional LoggingPort for diagnostic telemetry.
    """
    try:
        import sentry_sdk

        with sentry_sdk.push_scope() as scope:
            scope.set_tag("path", request.url.path)
            scope.set_tag("method", request.method)
            if correlation_id:
                scope.set_tag("correlation_id", correlation_id)
            sentry_sdk.capture_exception(exc)
    except Exception as sentry_exc:  # noqa: BLE001
        if active_logger is not None:
            active_logger.debug(f"Failed to forward exception to Sentry: {sentry_exc}")
        else:
            _fallback_logger.debug(
                "Failed to forward exception to Sentry: %s", sentry_exc
            )


def _resolve_notification_port(
    app: FastAPI, explicit: NotificationPort | None
) -> NotificationPort | None:
    """Resolve NotificationPort from explicit argument or FastAPI application container.

    Args:
        app: Target FastAPI application.
        explicit: Optional explicitly supplied NotificationPort instance.

    Returns:
        Resolved NotificationPort or None.
    """
    if explicit is not None:
        return explicit
    container = getattr(app.state, "container", None)
    if container is not None and NotificationPort in container:
        return container.resolve(NotificationPort)
    return None


def _sanitize_alert_message(message: str, max_length: int = 500) -> str:
    """Redact common credential tokens and bound length for notification bodies.

    Args:
        message: Raw exception message string.
        max_length: Maximum character length of the sanitized message.

    Returns:
        Sanitized and bounded message string.
    """
    cleaned = _SECRET_PATTERN.sub("[REDACTED]", message).strip()
    if len(cleaned) <= max_length:
        return cleaned
    return f"{cleaned[: max_length - 3]}..."


def _resolve_route_path(request: Request) -> str:
    """Return matched route template path when available, falling back to URL path."""
    route = request.scope.get("route")
    route_path = getattr(route, "path", None)
    if isinstance(route_path, str) and route_path:
        return route_path
    return request.url.path


class _AlertDeduplicator:
    """Thread-safe cooldown deduplicator for 5xx operational alerts."""

    def __init__(
        self,
        cooldown_seconds: float = 300.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._cooldown_seconds = max(0.0, cooldown_seconds)
        self._clock = clock
        self._lock = threading.Lock()
        self._last_sent: dict[tuple[str, str, int, str], float] = {}
        self._suppressed: dict[tuple[str, str, int, str], int] = {}

    def should_alert(self, key: tuple[str, str, int, str]) -> tuple[bool, int]:
        """Determine whether an alert for the given key should be emitted now.

        Args:
            key: Deduplication tuple ``(method, route, status_code, exc_type)``.

        Returns:
            Tuple of ``(emit, suppressed_since_last)``.
        """
        if self._cooldown_seconds <= 0.0:
            return True, 0

        now = self._clock()
        with self._lock:
            last = self._last_sent.get(key)
            if last is not None and (now - last) < self._cooldown_seconds:
                self._suppressed[key] = self._suppressed.get(key, 0) + 1
                return False, 0

            if len(self._last_sent) >= _MAX_DEDUP_ENTRIES:
                expired = [
                    k
                    for k, ts in self._last_sent.items()
                    if (now - ts) >= self._cooldown_seconds
                ]
                for k in expired:
                    self._last_sent.pop(k, None)
                    self._suppressed.pop(k, None)
                if len(self._last_sent) >= _MAX_DEDUP_ENTRIES:
                    oldest_key = min(self._last_sent, key=self._last_sent.__getitem__)
                    self._last_sent.pop(oldest_key, None)
                    self._suppressed.pop(oldest_key, None)

            self._last_sent[key] = now
            suppressed_count = self._suppressed.pop(key, 0)
            return True, suppressed_count


def _dispatch_5xx_alert(
    notifier: NotificationPort,
    title: str,
    body: str,
    targets: list[str] | None,
    active_logger: LoggingPort | None,
) -> None:
    """Invoke NotificationPort.notify safely without propagating delivery errors."""
    try:
        notifier.notify(
            title=title,
            body=body,
            priority=NotificationPriority.HIGH,
            tags=["5xx", "server"],
            targets=targets,
        )
    except Exception as notify_exc:  # noqa: BLE001
        if active_logger is not None:
            active_logger.debug(f"Failed to dispatch 5xx notification: {notify_exc}")
        else:
            _fallback_logger.debug(
                "Failed to dispatch 5xx notification: %s", notify_exc
            )


def _build_5xx_background_task(
    app: FastAPI,
    request: Request,
    exc: Exception,
    status_code: int,
    correlation_id: str | None,
    explicit_notifier: NotificationPort | None,
    deduplicator: _AlertDeduplicator,
    alert_targets: list[str] | None,
    active_logger: LoggingPort | None,
) -> BackgroundTask | None:
    """Build a non-blocking BackgroundTask for 5xx alerts when enabled and not deduplicated."""
    notifier = _resolve_notification_port(app, explicit_notifier)
    if notifier is None or status_code < 500:
        return None

    method = request.method
    route_path = _resolve_route_path(request)
    exc_type = exc.__class__.__name__
    should_emit, suppressed_count = deduplicator.should_alert(
        (method, route_path, status_code, exc_type)
    )
    if not should_emit:
        return None

    service_name = getattr(app, "title", None) or "Hexastack API"
    title = f"[{service_name}] {method} {route_path} -> {status_code}"
    sanitized_msg = _sanitize_alert_message(str(exc))
    body_lines = [
        f"Exception: {exc_type}",
        f"Message: {sanitized_msg}",
        f"Correlation ID: {correlation_id or 'none'}",
    ]
    if suppressed_count > 0:
        body_lines.append(f"Suppressed during cooldown: {suppressed_count}")
    body = "\n".join(body_lines)

    return BackgroundTask(
        _dispatch_5xx_alert,
        notifier,
        title,
        body,
        alert_targets,
        active_logger,
    )


def register_exception_handlers(
    app: FastAPI,
    exception_registry: ExceptionRegistry | None = None,
    logger: LoggingPort | None = None,
    notification_port: NotificationPort | None = None,
    alert_cooldown_seconds: float = 300.0,
    alert_targets: list[str] | None = None,
    alert_clock: Callable[[], float] = time.monotonic,
) -> None:
    """Register unified exception handlers translating domain errors into HTTP responses.

    Notes/Architectural Intent:
        Intercepts HexastackError domain exceptions and unhandled system errors.
        Maps domain errors to standardized HTTP status codes (400, 401, 403, 404, 409, 422),
        forwards unhandled 500 exceptions with correlation ID and request tags to Sentry if active,
        and dispatches deduplicated, non-blocking 5xx alerts via NotificationPort when configured.

    Args:
        app: Target FastAPI application instance.
        exception_registry: Optional ExceptionRegistry for custom exception mappings.
        logger: Optional LoggingPort instance to receive exception forwarding diagnostics.
        notification_port: Optional NotificationPort for real-time 5xx operational alerts.
        alert_cooldown_seconds: Deduplication window in seconds for identical 5xx alerts.
        alert_targets: Optional list of ad-hoc notification target URLs for 5xx alerts.
        alert_clock: Monotonic clock callable used for cooldown deduplication (primarily for testing).

    Returns:
        None.

    Raises:
        None.
    """
    deduplicator = _AlertDeduplicator(
        cooldown_seconds=alert_cooldown_seconds,
        clock=alert_clock,
    )

    @app.exception_handler(HexastackError)
    async def hexastack_error_handler(
        request: Request, exc: HexastackError
    ) -> JSONResponse:
        """Handle HexastackError subclasses with status code inference and correlation metadata."""
        if exception_registry is not None and type(exc) in exception_registry:
            mapped = exception_registry.handle(exc)
            if isinstance(mapped, dict) and "status_code" in mapped:
                status = mapped.pop("status_code")
                bg_task = None
                if isinstance(status, int) and status >= 500:
                    bg_task = _build_5xx_background_task(
                        app=app,
                        request=request,
                        exc=exc,
                        status_code=status,
                        correlation_id=get_correlation_id(),
                        explicit_notifier=notification_port,
                        deduplicator=deduplicator,
                        alert_targets=alert_targets,
                        active_logger=_resolve_logger(app, logger),
                    )
                return JSONResponse(
                    status_code=status, content=mapped, background=bg_task
                )
            return JSONResponse(status_code=400, content=mapped)

        status_code = _infer_status_code(exc)
        content: dict[str, Any] = {
            "error": str(exc),
            "error_type": exc.__class__.__name__,
            "correlation_id": get_correlation_id(),
        }
        return JSONResponse(status_code=status_code, content=content)

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        """Handle unhandled server exceptions, push context to Sentry if available, and return 500."""
        correlation_id = get_correlation_id()
        active_logger = _resolve_logger(app, logger)
        if active_logger is not None:
            active_logger.error(f"Unhandled server exception: {exc}", exc=exc)
        else:
            _fallback_logger.error("Unhandled server exception: %s", exc, exc_info=exc)
        _forward_to_sentry(request, exc, correlation_id, active_logger)
        bg_task = _build_5xx_background_task(
            app=app,
            request=request,
            exc=exc,
            status_code=500,
            correlation_id=correlation_id,
            explicit_notifier=notification_port,
            deduplicator=deduplicator,
            alert_targets=alert_targets,
            active_logger=active_logger,
        )

        content: dict[str, Any] = {
            "error": "Internal server error",
            "error_type": exc.__class__.__name__,
            "correlation_id": correlation_id,
        }
        return JSONResponse(status_code=500, content=content, background=bg_task)
