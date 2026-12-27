from fastapi.testclient import TestClient
from rodi import Container

from hexastack_core.adapters.logging.in_memory import InMemoryLogger
from hexastack_core.ports.logging import LoggingPort
from hexastack_fastapi.infra.app import create_fastapi_app
from hexastack_fastapi.infra.config import (
    CorsConfig,
    HexastackFastApiConfig,
)


def test_create_fastapi_app_defaults():
    container = Container()
    app = create_fastapi_app(container=container)

    assert app.title == "Hexastack API"
    assert app.state.container is container

    client = TestClient(app)
    res = client.get("/docs")
    assert res.status_code == 200

    # Default health check route should be mounted
    health_res = client.get("/health")
    assert health_res.status_code == 200


def test_create_fastapi_app_lifespan_logger_close():
    class ClosableLogger(InMemoryLogger):
        def __init__(self):
            super().__init__()
            self.closed = False

        def close(self):
            self.closed = True

    closable = ClosableLogger()
    container = Container()
    container.add_instance(closable, declared_class=LoggingPort)

    app = create_fastapi_app(container=container)

    with TestClient(app):
        assert closable.closed is False

    # After client exits, lifespan should close logger
    assert closable.closed is True


def test_create_fastapi_app_with_cors():
    cfg = HexastackFastApiConfig(
        title="Custom CORS App",
        cors=CorsConfig(enable=True, allow_origins=["https://myapp.com"]),
    )
    app = create_fastapi_app(config=cfg)

    @app.get("/hello")
    async def hello():
        return {"msg": "hello"}

    client = TestClient(app)
    res = client.options(
        "/hello",
        headers={
            "Origin": "https://myapp.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert res.status_code == 200
    assert res.headers.get("access-control-allow-origin") == "https://myapp.com"


def test_create_fastapi_app_api_docs_modes():
    import pytest
    from fastapi import Header, HTTPException

    from hexastack_fastapi.domain.config import ApiDocsMode

    disabled_app = create_fastapi_app(
        config=HexastackFastApiConfig(api_docs_mode=ApiDocsMode.DISABLED)
    )
    disabled_client = TestClient(disabled_app)
    for path in ("/docs", "/redoc", "/openapi.json"):
        resp = disabled_client.get(path)
        assert resp.status_code == 404

    with pytest.raises(ValueError, match="auth_dependency"):
        create_fastapi_app(
            config=HexastackFastApiConfig(api_docs_mode=ApiDocsMode.AUTH)
        )

    def _require_admin(x_admin: str | None = Header(default=None)) -> None:
        if x_admin != "yes":
            raise HTTPException(status_code=403, detail="Forbidden")

    auth_app = create_fastapi_app(
        config=HexastackFastApiConfig(api_docs_mode=ApiDocsMode.AUTH),
        docs_auth_dependency=_require_admin,
    )
    auth_client = TestClient(auth_app)
    denied = auth_client.get("/openapi.json")
    assert denied.status_code == 403
    allowed = auth_client.get("/openapi.json", headers={"X-Admin": "yes"})
    assert allowed.status_code == 200
