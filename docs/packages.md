# Monorepo Packages Catalog

> Hexastack is divided into specialized packages that can be installed individually or consumed as a unified framework via `hexastack[extras]`.

---

| Package | Purpose & Capabilities | PyPI Extras |
|---|---|---|
| [`hexastack`](https://pypi.org/project/hexastack/) | Umbrella distribution, diagnostic CLI, and project scaffolding engine (`hexastack new`). | `hexastack[all]` |
| [`hexastack-ai`](https://pypi.org/project/hexastack-ai/) | LLM integration adapters (LiteLLM, Instructor, PydanticAI), reflective agents, and external/local MCP client tool bridging. | `hexastack[ai]`, `hexastack[mcp]` |
| [`hexastack-auth`](https://pypi.org/project/hexastack-auth/) | JWT authentication, PBKDF2 hashing, and `@authorize` RBAC middleware. | `hexastack[auth]` |
| [`hexastack-cli`](https://pypi.org/project/hexastack-cli/) | Typer & Rich CLI presentation adapter with `CliNarrator` demo recording. | `hexastack[cli]` |
| [`hexastack-core`](https://pypi.org/project/hexastack-core/) | Kernel, `rodi` DI container, bootstrap lifecycle engine. | Core dependency |
| [`hexastack-cqrs`](https://pypi.org/project/hexastack-cqrs/) | In-memory Command, Query, and Event execution buses & middleware pipelines. | Core dependency |
| [`hexastack-db`](https://pypi.org/project/hexastack-db/) | SQLAlchemy 2.0 async/sync repositories, Unit of Work, and Alembic migrations. | `hexastack[db]`, `hexastack[sql]` |
| [`hexastack-events`](https://pypi.org/project/hexastack-events/) | CloudEvents 1.0 specifications and Transactional Outbox pattern engine. | `hexastack[events]` |
| [`hexastack-fastapi`](https://pypi.org/project/hexastack-fastapi/) | FastAPI routing decorators, session middleware, CQRS routing, and auth. | `hexastack[fastapi]` |
| [`hexastack-flags`](https://pypi.org/project/hexastack-flags/) | CNCF OpenFeature integration (Flagd, Unleash, Flipt providers). | `hexastack[flags]` |
| [`hexastack-flow`](https://pypi.org/project/hexastack-flow/) | Hexagonal workflow engine adapter integrating [`hexaflow`](https://dopplereffect.us/hexaflow/) with CQRS, DB, and Events. | `hexastack[flow]` |
| [`hexastack-graphql`](https://pypi.org/project/hexastack-graphql/) | Strawberry GraphQL presentation adapter over CQRS. | `hexastack[graphql]` |
| [`hexastack-grpc`](https://pypi.org/project/hexastack-grpc/) | Protobuf schema compilation, async gRPC server, and bidirectional streaming. | `hexastack[grpc]` |
| [`hexastack-logging`](https://pypi.org/project/hexastack-logging/) | Structured JSON logging, PII sanitization, and Logfire integration. | Core dependency |
| [`hexastack-mcp`](https://pypi.org/project/hexastack-mcp/) | Hardened Model Context Protocol (MCP) server, tool/resource/prompt registry, and SSE transport security. | `hexastack[mcp]` |
| [`hexastack-otel`](https://pypi.org/project/hexastack-otel/) | OpenTelemetry distributed tracing and OTLP exporters. | `hexastack[otel]` |
| [`hexastack-qual`](https://pypi.org/project/hexastack-qual/) | Hexagonal quality, governance, and release engineering adapter integrating [`hexaqual`](https://dopplereffect.us/hexaqual/) with CQRS, MCP, UI, and Events. | `hexastack[qual]` |
| [`hexastack-ui`](https://pypi.org/project/hexastack-ui/) | Interactive NiceGUI reactive DevTools console, command dispatcher, and telemetry visualizer. | `hexastack[ui]` |

*(Note: Quality, testing, and release engineering are powered by the standalone [`hexaqual`](https://github.com/TheTrueSCU/hexaqual) suite).*

---

## In-Depth Articles

!!! tip "Engineering Blog"
    [What Is Hexastack?](blog/index.md) — a full package tour with the CNCF integration
    story and the compliance motivations behind each architectural choice.

!!! tip "Engineering Blog"
    [Your FastAPI Service, Now AI-Native: LLM Agents + MCP](blog/index.md) —
    `hexastack-ai` and `hexastack-mcp` in practice: CQRS agent reflection, `@mcp_tool` decorators,
    and PydanticAI offline testing.

!!! tip "Engineering Blog"
    [Beyond `if os.getenv`: Feature Flags with OpenFeature](blog/index.md) —
    `hexastack-flags`, the `FeatureFlagPort`, and the CNCF OpenFeature provider factory.

!!! tip "Engineering Blog"
    [Logging and Tracing That Don't Fight Your Architecture](blog/index.md) —
    `hexastack-logging` and `hexastack-otel`: swappable backends behind `LoggingPort` and `TracingPort`,
    automatic CQRS pipeline tracing, and PII sanitization.
