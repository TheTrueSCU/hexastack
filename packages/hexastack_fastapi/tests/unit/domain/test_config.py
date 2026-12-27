from hexastack_fastapi.domain.config import (
    ApiDocsMode,
    CorsConfig,
    HealthConfig,
    HexastackFastApiConfig,
    RateLimitConfig,
    RequestLoggingConfig,
    ZensicalDocsConfig,
)


def test_hexastack_fastapi_config_defaults():
    cfg = HexastackFastApiConfig()
    assert cfg.title == "Hexastack API"
    assert cfg.version == "0.1.0"
    assert cfg.api_docs_mode is ApiDocsMode.PUBLIC
    assert cfg.docs_url == "/docs"
    assert cfg.redoc_url == "/redoc"
    assert cfg.openapi_url == "/openapi.json"
    assert isinstance(cfg.cors, CorsConfig)
    assert isinstance(cfg.health, HealthConfig)
    assert isinstance(cfg.logging, RequestLoggingConfig)
    assert isinstance(cfg.ratelimit, RateLimitConfig)
    assert isinstance(cfg.zensical, ZensicalDocsConfig)

    disabled_cfg = HexastackFastApiConfig(
        api_docs_mode=ApiDocsMode.DISABLED,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    assert disabled_cfg.api_docs_mode is ApiDocsMode.DISABLED
    assert disabled_cfg.docs_url is None
    assert disabled_cfg.redoc_url is None
    assert disabled_cfg.openapi_url is None
