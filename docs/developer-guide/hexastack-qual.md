# Hexaqual Governance Adapter (`hexastack-qual`)

> Embed [**Hexaqual**](https://dopplereffect.us/hexaqual/) sanity checks, AST audits, MCP tools, and NiceGUI quality panels directly into Hexastack applications.

## Installation

```bash
uv add "hexastack[qual]"
# or directly:
uv add hexastack-qual
```

## Integration Surfaces

- **CQRS Execution Pipeline**: Trigger sanity checks, statement formatting, and mutant audits via typed `Command` and `Query` objects with full OpenTelemetry tracing and structured logging.
- **Model Context Protocol (MCP)**: Expose `@mcp_tool` and `@mcp_resource` endpoints so AI assistants can inspect complexity, test parity, and mutation resilience.
- **DevTools Console Panel**: Mount a reactive NiceGUI panel in `/devtools` displaying live quality gauges and remediation actions.
- **Quality Events**: Publish `QualityGateFailedEvent` and `CriticalMutantSurvivingEvent` over `hexastack-events` to NATS or Apprise notification sinks.

## CLI Verification Baseline

For local development and CI enforcement without mounting the runtime adapter, run Hexaqual directly:

```bash
# Fast scoped gate for a single package
uv run hexaqual sanity -p hexastack_core

# Workspace-wide static, boundary, and parity checks
uv run hexaqual sanity -a --skip-tests
```

See the [Enforcing Hexagonal Boundaries with Hexaqual](../tutorials/hexagonal-boundaries-hexaqual.md) tutorial and the [Hexaqual Documentation](https://dopplereffect.us/hexaqual/).
