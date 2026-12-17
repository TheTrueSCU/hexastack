"""Shared fake SDK module fixtures for hexastack_core storage adapter tests."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest


@pytest.fixture
def fake_boto3_factory() -> Callable[[dict[str, Any], Callable[[], Any]], type[Any]]:
    """Return a factory creating a FakeBoto3 module that records client kwargs."""

    def _make(captured: dict[str, Any], client_factory: Callable[[], Any]) -> type[Any]:
        class _FakeBoto3:
            @staticmethod
            def client(service_name: str, **kwargs: Any) -> Any:
                _ = service_name
                captured.update(kwargs)
                return client_factory()

        return _FakeBoto3

    return _make


@pytest.fixture
def fake_gcs_storage_factory() -> Callable[[dict[str, Any]], type[Any]]:
    """Return a factory creating a FakeStorageMod capturing GCS Client args."""

    def _make(captured: dict[str, Any]) -> type[Any]:
        class _FakeStorageMod:
            class Client:
                def __init__(
                    self, project: str | None = None, credentials: Any = None
                ) -> None:
                    captured["project"] = project
                    captured["credentials"] = credentials

        return _FakeStorageMod

    return _make


@pytest.fixture
def fake_oci_mod_factory() -> Callable[[dict[str, Any]], type[Any]]:
    """Return a factory creating a FakeOciMod capturing ObjectStorageClient args."""

    def _make(captured: dict[str, Any]) -> type[Any]:
        class _FakeOciMod:
            class object_storage:
                class ObjectStorageClient:
                    def __init__(
                        self, config: dict[str, Any], signer: Any = None
                    ) -> None:
                        captured["config"] = config
                        captured["signer"] = signer

        return _FakeOciMod

    return _make
