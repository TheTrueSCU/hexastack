"""Unit tests for pure-stdlib PEP 562 lazy export helpers."""

from __future__ import annotations

import subprocess
import sys

import pytest

from hexastack_core.utils.lazy_exports import get_lazy_dir, resolve_lazy_export


def test_resolve_lazy_export_module_and_cache() -> None:
    namespace: dict[str, object] = {}
    exports = {"json_mod": ("json", None)}

    loaded = resolve_lazy_export("json_mod", exports, "pkg.mod", namespace)

    assert loaded.__name__ == "json"
    assert namespace["json_mod"] is loaded


def test_resolve_lazy_export_attribute() -> None:
    namespace: dict[str, object] = {}
    exports = {"dumps_fn": ("json", "dumps")}

    loaded = resolve_lazy_export("dumps_fn", exports, "pkg.mod", namespace)

    assert callable(loaded)
    assert loaded({"a": 1}) == '{"a": 1}'
    assert namespace["dumps_fn"] is loaded


def test_resolve_lazy_export_missing_raises_attribute_error() -> None:
    namespace: dict[str, object] = {}

    with pytest.raises(
        AttributeError, match="module 'pkg.mod' has no attribute 'nope'"
    ):
        resolve_lazy_export("nope", {}, "pkg.mod", namespace)


def test_get_lazy_dir_merges_and_sorts() -> None:
    exports = {"zebra": ("z", None), "alpha": ("a", None)}
    namespace = {"middle": 1, "alpha": 2}

    result = get_lazy_dir(exports, namespace)

    assert result == ["alpha", "middle", "zebra"]


def test_import_hexastack_core_does_not_eagerly_import_testing_or_pytest() -> None:
    code = (
        "import sys, hexastack_core\n"
        "assert 'hexastack_core.testing' not in sys.modules\n"
        "assert 'pytest' not in sys.modules\n"
        "assert 'testing' in dir(hexastack_core)\n"
        "testing_mod = hexastack_core.testing\n"
        "assert testing_mod.__name__ == 'hexastack_core.testing'\n"
        "assert 'hexastack_core.testing' in sys.modules\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        check=False,
        capture_output=True,
        text=True,
    )

    assert proc.returncode == 0, proc.stderr
