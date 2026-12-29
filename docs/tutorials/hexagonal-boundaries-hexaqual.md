# Enforcing Hexagonal Boundaries with Hexaqual (`hexastack` + `hexaqual`)

> Embed **Hexaqual** static checks, import-linter boundary contracts, pre-commit hooks, and shared pytest fixtures into a Hexastack service to block `domain/` → `adapter/` leaks automatically.

## 1. Install `hexaqual` in Dev Dependencies

```bash
uv add --dev "hexaqual[all]"
```

## 2. Configure Layer Contracts (`import-linter`)

Enforce the core hexagonal invariant — `domain/` has zero external/adapter imports, `ports/` defines ABCs, `adapters/` never imports `infra/`:

```toml
[tool.importlinter]
root_package = "my_service"

[[tool.importlinter.contracts]]
name = "Hexagonal layers"
type = "layers"
layers = [
    "my_service.infra",
    "my_service.adapters",
    "my_service.ports",
    "my_service.domain",
]
```

## 3. Run Hexaqual Gates Locally & in CI

```bash
# Run lint, typing, complexity, __all__ ordering, test parity, and pytest
uv run hexaqual sanity -a

# Verify hexagonal import boundaries and domain/ports Any-free contracts
uv run hexaqual deps linter
uv run hexaqual statements check-any
uv run hexaqual parity test
uv run hexaqual parity architecture
```

## 4. Reuse Shared Pytest Fixtures

Instead of re-implementing mock GitHub APIs or Actions environments, reuse Hexaqual's built-in `pytest11` plugin fixtures (`github_api`, `github_event`, `github_actions_env`). See the [**Hexaqual Pytest Fixtures Guide**](https://dopplereffect.us/hexaqual/pytest-fixtures/).

## 5. Wire Pre-Commit & Agent Guardrails

```bash
# Sync unified AI guardrails, rules, and workflows into .agents/
uv run hexaqual agents sync
```

## Related Guides

- [Hexaqual Governance Adapter (`hexastack-qual`)](../developer-guide/hexastack-qual.md)
- [Testing & Dual-Implementation Oracle Rigor](../developer-guide/testing.md)
- [Developer Tools](../developer-guide/tools.md)
