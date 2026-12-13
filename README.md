![Hexastack Logo](docs/assets/static/logos/hexastack.png)

# Hexastack

> High-performance, modular Hexagonal Architecture & CQRS Framework for Python 3.12+.

[![Use this template](https://img.shields.io/badge/GitHub-Use%20this%20template-2ea44f?logo=github)](https://github.com/TheTrueSCU/hexastack-template/generate)
[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/TheTrueSCU/hexastack-template)
[![CI](https://github.com/TheTrueSCU/hexastack/actions/workflows/ci.yml/badge.svg)](https://github.com/TheTrueSCU/hexastack/actions/workflows/ci.yml)
[![Coverage](https://codecov.io/github/TheTrueSCU/hexastack/graph/badge.svg)](https://codecov.io/github/TheTrueSCU/hexastack)
[![PyPI: hexastack](https://img.shields.io/pypi/v/hexastack.svg)](https://pypi.org/project/hexastack/)
[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)

[![Powers Hexaqueue](https://img.shields.io/badge/powers-hexaqueue-blue.svg)](https://dopplereffect.us/hexaqueue/)
[![Powered by Hexaflow](https://img.shields.io/badge/powered%20by-hexaflow-0284c7.svg)](https://dopplereffect.us/hexaflow/)
[![Governed by Hexaqual](https://img.shields.io/badge/governed%20by-hexaqual-10b981.svg)](https://dopplereffect.us/hexaqual/)
[![Tested on Hexaqueue](https://img.shields.io/badge/tested%20on-hexaqueue-blue.svg)](https://dopplereffect.us/hexaqueue/)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)
[![Type checker: ty](https://img.shields.io/badge/type%20checker-ty-blueviolet.svg)](https://github.com/astral-sh/ty)

[![OpenSSF Scorecard](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fapi.scorecard.dev%2Fprojects%2Fgithub.com%2FTheTrueSCU%2Fhexastack&query=%24.score&label=OpenSSF%20Scorecard&color=blue)](https://securityscorecards.dev/viewer/?uri=github.com/TheTrueSCU/hexastack)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/14264/badge)](https://www.bestpractices.dev/projects/14264)
[![OpenSSF Best Practices: Progress](https://img.shields.io/cii/percentage/14264?label=OpenSSF%20Best%20Practices%3A%20Progress)](https://www.bestpractices.dev/projects/14264)
[![Accessibility: WCAG 2.1 AA](https://img.shields.io/badge/accessibility-WCAG%202.1%20AA-brightgreen.svg)](https://www.w3.org/WAI/WCAG21/quickref/?levels=aa)
[![Tested with: axe--core](https://img.shields.io/badge/tested%20with-axe--core-4353ff.svg?logo=deque)](https://github.com/dequelabs/axe-core)

> ⚡ **Powers [Hexaqueue](https://dopplereffect.us/hexaqueue/)** · 🌊 **Orchestration powered by [Hexaflow](https://dopplereffect.us/hexaflow/)** · 🛡️ **Quality & boundaries governed by [Hexaqual](https://dopplereffect.us/hexaqual/)**


---

## 1. Why Hexastack? (Engineering Rigor vs. "AI Slop")

In the era of AI-accelerated programming and vibe-coding, it is trivial to scaffold thousands of lines of code in minutes. Without structural discipline, unconstrained AI generation quickly devolves into **architectural rot**: monolithic files, tangled singletons, database models leaking into HTTP routes, and shallow tests that pass without actually asserting behavior.

Hexastack was designed from the ground up to **turn vibe-coding into an unfair superpower** by embedding automated, hardware-enforced guardrails that dictate the architecture for both humans and autonomous agents:

| Dimension | Typical "AI Slop" / Vibe-Coded Repos | What Hexastack Actually Has |
|---|---|---|
| **Architectural Boundaries** | Massive files, circular imports, domain models importing FastAPI `Request` or SQLAlchemy `Session`. | **Hardware-enforced by `import-linter` in pre-commit.** Domain code has **0** framework dependencies. If a domain entity imports Typer, FastAPI, or gRPC, the commit is physically blocked. |
| **Knowledge Graph & Architecture Auditing** | Guesswork across multi-repo dependencies; hidden cyclic couplings and broken imports between packages. | **Graphify Static AST Knowledge Graph & Zero-Cycle Auditing.** Maps thousands of symbol nodes across 18 packages, enabling instant cross-layer dependency queries (`graphify query`) and shortest path traces (`graphify path`). |
| **Dependency Injection** | Global variables, singleton decorators with module-level state, tangled lifecycles. | **True dynamic DI with `rodi` & single-pass visitor scanning.** Bootstrapping is explicit, composable, and swappable in unit tests without monkey-patching. |
| **Test Parity & Veracity** | Mocks asserting that mocks were called; 90% "line coverage" with zero branch assertions; orphaned test suites. | **Tiered testing with 100% test symmetry (`hexaqual parity test`), architecture test parity (`hexaqual parity architecture`), `ty` static typing, Hypothesis property fuzzing, Schemathesis ASGI contract tests, and `mutmut` mutation kill audits.** |
| **Multi-Transport Parity** | Manual boilerplate, copy-pasting DTOs, running `protoc` with 14 flags manually. | **Write once, dispatch everywhere.** A single `@command_handler` or `@query_handler` serves FastAPI REST, Typer CLI, Claude/Gemini MCP tools, and binary gRPC over HTTP/2 simultaneously. |
| **Observability & Caching** | Scattered `print()` calls or manual span passing across async coroutines. | **Ambient Context Engine & Declarative Caching.** Correlation IDs and OpenTelemetry traces propagate ambiently; `@cached_query` provides zero-latency in-memory / Redis cache hits with tag-group invalidation. |
| **Supply Chain & Production Scaffolding** | Outdated Dockerfiles running as `root`, hardcoded API keys. | **Golden-Path Scaffolding (`hexastack new/init`).** Emits multi-stage `uv` Dockerfiles, rootless execution (`appuser:10001`), `detect-secrets`, and `pip-audit` OSV vulnerability scanning out of the box. |

---

## 2. Architectural Philosophy

Hexastack is engineered around the principles of **Hexagonal Architecture (Ports and Adapters)** and **Command Query Responsibility Segregation (CQRS)** to build decoupled, maintainable, and highly testable Python systems.

```mermaid
graph TD
    subgraph DrivingAdapters ["Driving Adapters (Primary / Inbound)"]
        CLI["hexastack-cli (Typer + Rich)"]
        REST["hexastack-fastapi (FastAPI)"]
        GQL["hexastack-graphql (Strawberry GraphQL)"]
        GRPC["hexastack-grpc (gRPC / Protobuf)"]
        MCP["hexastack-mcp (Model Context Protocol)"]
    end

    subgraph CQRSExecution ["Application & CQRS Pipelines"]
        AI["hexastack-ai (LiteLLM, Instructor & PydanticAI)"]
        AUTH["hexastack-auth (RBAC & @authorize Middleware)"]
        BUS["hexastack-cqrs (Command, Query & Event Buses)"]
        EVENTS["hexastack-events (CloudEvents, Outbox & NATS JetStream)"]
        FLOW["hexastack-flow (Durable Workflows, Sagas & Checkpointing)"]
        MW["Middleware (Correlation, Auth, Tracing, Retry, UnitOfWork)"]
    end

    subgraph DomainKernel ["Domain Kernel & Ports"]
        CORE["hexastack-core (Domain, Ports, DI Container, Config & Registries)"]
    end

    subgraph DrivenAdapters ["Driven Adapters (Secondary / Outbound)"]
        DB["hexastack-db (SQLAlchemy Repositories, Unit of Work, Alembic)"]
        LOG["hexastack-logging (Loguru, Rich, Structlog, Sanitization)"]
        OTEL["hexastack-otel (OpenTelemetry Tracing & OTLP)"]
    end

    CLI --> BUS
    REST --> BUS
    GQL --> BUS
    MCP --> BUS
    GRPC --> BUS
    FLOW --> BUS
    BUS --> MW
    AUTH --> MW
    EVENTS --> BUS
    AI --> BUS
    MW --> CORE
    CORE -.-> DB
    CORE -.-> LOG
    CORE -.-> OTEL
```

### Core Tenets

1. **Dependency Inversion & Zero Framework Lock-In**:
   The domain and abstract ports in `hexastack-core` have zero third-party web or database framework dependencies. Core depends exclusively on `pydantic` (validation) and `rodi` (dependency injection). Frameworks (FastAPI, Typer, SQLAlchemy, Strawberry, Anthropic MCP, gRPC, Loguru, Huey) exist purely in the outer adapter layers.
2. **First-Class CQRS Segregation**:
   Mutating operations (Commands) and read-only operations (Queries) run on distinct pipelines. Commands traverse configurable middleware pipelines (telemetry, correlation ID propagation, retry policies, automatic transaction management) while Queries return optimized DTO projections.
3. **Multi-Tier Feature Flagging**:
   Standardized `FeatureFlagPort` and `EvaluationContext` with targeting for multi-tenancy, ambient `UserContext`, and dynamic runtime middleware/route toggling (`@feature_flag`, `require_feature`, `@feature_flag_route`, `@feature_flag_command`, `@feature_flag_field`).
4. **DI-Mediated Decoupling**:
   Packages interact through contracts in the DI container rather than tight, cross-package imports. For example, `hexastack-fastapi` provides session middleware by consuming a `sessionmaker` from DI without depending directly on `hexastack-db`.
5. **Three-Phase Deterministic Bootstrap**:
   Applications and extensions configure deterministically in 3 distinct phases:
   - **Phase 1: Config Registration** (`register_config`): Extensions register Pydantic configuration schemas under `[hexastack.<section>]`.
   - **Phase 2: Subsystem Assembly** (`configure`): Extensions configure runtime resources and register instances/factories into the DI container ordered by explicit priority (`order`).
   - **Phase 3: Reflective Module Scanning** (`scan_modules`): Single-pass reflective scanning discovers and binds handlers, routes, CLI commands, and MCP tools via declarative decorators.

---

## 2. Monorepo Package Catalog

```mermaid
graph TD
    Umbrella["hexastack (Umbrella & Diagnostics CLI)"]

    AI["hexastack-ai (LiteLLM, Instructor & PydanticAI)"]
    Auth["hexastack-auth (Security & RBAC)"]
    CLI["hexastack-cli (Typer CLI)"]
    Core["hexastack-core (Kernel)"]
    CQRS["hexastack-cqrs (Buses & Pipelines)"]
    DB["hexastack-db (Persistence & Migrations)"]
    Events["hexastack-events (CloudEvents, Outbox & NATS JetStream)"]
    FastAPI["hexastack-fastapi (REST API)"]
    Flags["hexastack-flags (OpenFeature Feature Flags)"]
    Flow["hexastack-flow (Durable Workflows & Sagas)"]
    GraphQL["hexastack-graphql (Strawberry GraphQL)"]
    GRPC["hexastack-grpc (gRPC / Protobuf)"]
    Logging["hexastack-logging (Telemetry)"]
    MCP["hexastack-mcp (Model Context Protocol)"]
    Otel["hexastack-otel (OpenTelemetry Tracing)"]
    Qual["hexastack-qual (CQRS/MCP/UI Quality Adapters)"]
    UI["hexastack-ui (NiceGUI DevTools)"]

    Umbrella --> Core
    Umbrella --> CQRS
    Umbrella --> Logging
    Umbrella -. optional .-> Events
    Umbrella -. optional .-> Auth
    Umbrella -. optional .-> Otel
    Umbrella -. optional .-> DB
    Umbrella -. optional .-> AI
    Umbrella -. optional .-> FastAPI
    Umbrella -. optional .-> Flags
    Umbrella -. optional .-> Flow
    Umbrella -. optional .-> GraphQL
    Umbrella -. optional .-> MCP
    Umbrella -. optional .-> GRPC
    Umbrella -. optional .-> Qual
    Umbrella -. optional .-> UI
    Umbrella -. optional .-> CLI

    CQRS --> Core
    Events --> Core
    Events --> CQRS
    Flags --> Core
    Flow --> Core
    Flow --> CQRS
    Flow -. optional .-> DB
    Flow -. optional .-> Events
    Logging --> Core
    Auth --> Core
    Auth --> CQRS
    Otel --> Core
    Otel --> CQRS
    DB --> Core
    AI --> Core
    AI --> CQRS
    FastAPI --> Core
    FastAPI --> CQRS
    GraphQL --> Core
    GraphQL --> CQRS
    GraphQL -. optional .-> FastAPI
    MCP --> Core
    MCP --> CQRS
    MCP -. optional .-> FastAPI
    GRPC --> Core
    GRPC --> CQRS
    Qual --> Core
    Qual --> CQRS
    UI --> Core
    UI --> CQRS
    UI -. optional .-> FastAPI
    CLI --> Core
    CLI --> CQRS
```

| Package | Description | Standalone Install | Scoped Umbrella Extra |
|---|---|---|---|
| [`hexastack`](packages/hexastack/README.md) | Umbrella distribution package and diagnostic demo CLI application | `pip install hexastack` | `hexastack[all]` |
| [`hexastack-ai`](packages/hexastack_ai/README.md) | Agnostic AI engine (LiteLLM, Instructor, PydanticAI) and CQRS agent tool reflection | `pip install hexastack-ai` | `hexastack[ai]` |
| [`hexastack-auth`](packages/hexastack_auth/README.md) | Security, RBAC, JWT tokens, PBKDF2 password hashing, and `@authorize` CQRS pipeline middleware | `pip install hexastack-auth` | `hexastack[auth]` |
| [`hexastack-cli`](packages/hexastack_cli/README.md) | CLI presentation layer with nested commands, command aliases, typo tolerance (`TyperSuggest`), and Rich output | `pip install hexastack-cli` | `hexastack[cli]` |
| [`hexastack-core`](packages/hexastack_core/README.md) | Core domain abstractions, ports, DI container (`rodi`), feature flags, testing & property fuzzing toolkit (`pytest-archon`, `hypothesis`), bootstrap engine | `pip install hexastack-core` | *(Included by default)* |
| [`hexastack-cqrs`](packages/hexastack_cqrs/README.md) | Synchronous & asynchronous command, query, and event buses with extensible middleware pipelines | `pip install hexastack-cqrs` | *(Included by default)* |
| [`hexastack-db`](packages/hexastack_db/README.md) | SQLAlchemy generic repositories, Unit of Work, declarative mixins, pgvector, and Alembic migrations | `pip install hexastack-db` | `hexastack[db]` |
| [`hexastack-events`](packages/hexastack_events/README.md) | CloudEvents 1.0 serialization, Transactional Outbox engine (Asyncio/Huey), NATS JetStream distributed event bus, and janus async-sync thread bridge | `pip install hexastack-events` | `hexastack[events]` |
| [`hexastack-fastapi`](packages/hexastack_fastapi/README.md) | FastAPI integration, automatic CQRS routing, exception handlers, and DB session middleware | `pip install hexastack-fastapi` | `hexastack[fastapi]` |
| [`hexastack-flags`](packages/hexastack_flags/README.md) | CNCF OpenFeature provider adapters (Flagd, In-Memory, Env) and enterprise feature toggling | `pip install hexastack-flags` | `hexastack[flags]` |
| [`hexastack-flow`](packages/hexastack_flow/README.md) | Hexagonal workflow engine integrating hexaflow with CQRS, DB checkpoints, DAG visualizers, and saga simulations | `pip install hexastack-flow` | `hexastack[flow]` |
| [`hexastack-graphql`](packages/hexastack_graphql/README.md) | Strawberry GraphQL adapter, CQRS context injection, schema registry, and FastAPI router | `pip install hexastack-graphql[fastapi]` | `hexastack[graphql]` |
| [`hexastack-grpc`](packages/hexastack_grpc/README.md) | High-performance gRPC presentation adapter, interceptors (correlation, logging, timing) | `pip install hexastack-grpc[reflection]` | `hexastack[grpc]` |
| [`hexastack-logging`](packages/hexastack_logging/README.md) | Structured JSON/console logging, PII sanitization, and Loguru / Rich / Structlog adapters | `pip install hexastack-logging` | *(Included by default)* |
| [`hexastack-mcp`](packages/hexastack_mcp/README.md) | Model Context Protocol adapter, AI agent CQRS tools, resources, prompts, and SSE transport | `pip install hexastack-mcp[fastapi]` | `hexastack[mcp]` |
| [`hexastack-otel`](packages/hexastack_otel/README.md) | OpenTelemetry distributed tracing, OTLP gRPC/HTTP export, and CQRS telemetry middleware | `pip install hexastack-otel` | `hexastack[otel]` |
| [`hexastack-qual`](packages/hexastack_qual/README.md) | Hexagonal quality, governance, and release engineering adapter integrating hexaqual with CQRS, MCP, UI, and Events | `pip install hexastack-qual` | `hexastack[qual]` |
| [`hexastack-ui`](packages/hexastack_ui/README.md) | Reactive NiceGUI DevTools console, live resource topology, interactive workflow simulator, and command dispatcher | `pip install hexastack-ui[all]` | `hexastack[ui]` |

![Hexastack Packages](docs/assets/static/logos/hexastack_packages.png)

---

## 3. Standard Package Anatomy

Every package in the monorepo adheres to a standardized architectural layout:

```
packages/hexastack_<name>/
├── pyproject.toml      # Packaging metadata, entry points, and scoped extras
├── README.md           # Package-specific documentation and relationship mapping
├── src/hexastack_<name>/
│   ├── __init__.py     # Explicit public API export surface
│   ├── adapters/       # Concrete driver implementations (SQLAlchemy, FastAPI, Typer)
│   ├── application/    # (Optional) Built-in handlers, services, and diagnostic queries
│   ├── domain/         # Pure domain models, value objects, exceptions (no I/O)
│   ├── infra/          # Bootstrappers, config schemas, middleware, registries, decorators
│   │   └── registries/ # Specialized type, schema, and metadata registries
│   └── ports/          # Abstract protocols / ABCs defining interface boundaries
└── tests/
    ├── architecture/   # pytest-archon test(s) to enforce architectual boundaries
    ├── properties/     # Property-based invariant fuzzing (e.g. CRUD repository contracts)
    └── unit/           # Fast, isolated unit test suite
```

---

## 4. Installation & Scoped Extras

Hexastack can be installed as individual micro-packages or via the scoped `hexastack` umbrella package:

```bash
# Minimal installation (core + cqrs + logging)
pip install hexastack

# Testing toolkit (Archon boundary checks, Hypothesis fuzzing, Schemathesis)
pip install "hexastack[testing]"

# CNCF OpenFeature flags (Flagd, Unleash, Flipt)
pip install "hexastack[flags]"

# CLI application development
pip install "hexastack[cli]"

# Web API development with FastAPI & Uvicorn
pip install "hexastack[web]"

# Database integration with SQLite/Postgres & Alembic migrations
pip install "hexastack[db]"

# Durable workflows & saga orchestration with hexaflow
pip install "hexastack[flow]"

# Complete ecosystem installation
pip install "hexastack[all]"
```

## 5. Quickstart: Build in 60 Seconds

### Option A: 1-Click GitHub Template (Zero Install)
The fastest path to evaluate Hexastack with zero local prerequisites:
- Click [**Use this template**](https://github.com/TheTrueSCU/hexastack-template/generate) on GitHub, or
- Create directly via GitHub CLI:
  ```bash
  gh repo create my-service --template TheTrueSCU/hexastack-template --public --clone
  ```
- Or launch immediately in your browser via [**GitHub Codespaces**](https://codespaces.new/TheTrueSCU/hexastack-template) with pre-wired Python 3.12, NiceGUI DevTools, and FastAPI.

### Option B: Interactive CLI Scaffolding
Scaffold customized microservices with your choice of transports, databases, and governance adapters:
```bash
# Interactive wizard
uvx hexastack init

# Or direct single-command golden path
uvx hexastack new web-api order-service --db sqlite --qual --agents --mutation
```

### Option C: Inline CQRS Example
Create a complete application in just a few lines using CQRS and the unified bootstrap engine:

```python
from dataclasses import dataclass
from hexastack_core.domain import Command, Query
from hexastack_core.infra.bootstrap import bootstrap
from hexastack_cqrs.infra.decorators import command_handler, query_handler
from hexastack_cqrs.ports.buses import CommandBusPort, QueryBusPort


# 1. Define Messages
@dataclass(frozen=True)
class RegisterUserCommand(Command):
    user_id: str
    email: str


@dataclass(frozen=True)
class GetUserQuery(Query):
    user_id: str


# 2. Define Handlers
@command_handler(RegisterUserCommand)
class RegisterUserHandler:
    def __call__(self, cmd: RegisterUserCommand) -> str:
        return f"User {cmd.user_id} registered ({cmd.email})"


@query_handler(GetUserQuery)
class GetUserHandler:
    def __call__(self, qry: GetUserQuery) -> dict:
        return {"id": qry.user_id, "status": "active"}


# 3. Bootstrap Application
runtime = bootstrap(packages_to_scan=[__name__])

cmd_bus = runtime.container.resolve(CommandBusPort)
query_bus = runtime.container.resolve(QueryBusPort)

print(
    cmd_bus.dispatch(RegisterUserCommand(user_id="u-123", email="user@hexastack.dev"))
)
print(query_bus.dispatch(GetUserQuery(user_id="u-123")))
```

---

## 6. 360° Quality & Rigor Matrix

Hexastack maintains a comprehensive quality hierarchy to ensure any project—whether handwritten or "vibe-coded" with AI—starts from a foundation of uncompromising rigor:

| Capability / Inspection | Engine / Tool | Pre-Commit | CI Gate | Provided / Scaffolded for Users |
| :--- | :--- | :---: | :---: | :--- |
| **Architecture-as-Code Invariants** | `pytest-archon` | — | ✅ | Abstract port checks & domain purity rules |
| **Cognitive Complexity Guard** | `complexipy` | ✅ | ✅ | Scaffolded in `[tool.complexipy]` (max 25 score cap) |
| **CPU Flamegraph Profiling** | `py-spy` | — | — | CLI command: `hexastack profile cpu --pid <PID>` |
| **Database Schema Drift Check** | `alembic check` | ✅ | ✅ | CLI command: `hexastack db check` |
| **Dead Code Elimination** | `vulture` | ✅ | ✅ | Scaffolded in `pyproject.toml` + `.pre-commit-config.yaml` |
| **Dependency Vulnerability Audit** | `pip-audit` | ✅ | ✅ | Scaffolded `pip-audit --local` pre-commit gate |
| **Duplicate Code Detection** | `cpd` / `jscpd` | ✅ | ✅ | Monorepo CI check + golden standards |
| **End-to-End Browser & UI Testing** | `playwright` | — | ✅ | Pre-configured headless browser & axe-core fixtures |
| **Golden Master Output Assertion** | `inline-snapshot` | — | ✅ | Diagnostic & JSON payload snapshot testing |
| **Hexagonal Boundary Enforcement** | `import-linter` | ✅ | ✅ | Auto-generated `.importlinter` contract rules |
| **Lint & Idiomatic Code Style** | `ruff` (UP/D/S/B/SIM) | ✅ | ✅ | Scaffolded in `pyproject.toml` + `.pre-commit-config.yaml` |
| **Load & Concurrency Benchmarking** | `locust` | — | — | CLI command: `hexastack load` + default `locustfile.py` |
| **Memory Allocation Flamegraph** | `memray` | — | — | CLI command: `hexastack profile memory --bin <FILE>` |
| **Mutation Testing** | `mutmut` | — | — | `hexaqual mutate run` suite |
| **Negative API Contract Fuzzing** | `schemathesis` | — | ✅ | OpenAPI negative payload fuzzing integration |
| **Property-Based Invariant Fuzzing** | `hypothesis` | — | ✅ | Scaffolded sample in `tests/hypothesis/` |
| **Protobuf Linting & Breaking Changes** | `buf` | — | ✅ | Scaffolded `buf.yaml` + CLI: `hexastack grpc lint/breaking` |
| **Public API Surface Integrity** | AST Visitor | ✅ | ✅ | `hexaqual statements check` (`__all__` integrity) |
| **Realistic Synthetic Test Data** | `faker` | — | ✅ | Pre-configured `faker` pytest fixture support |
| **Secret & Key Leak Prevention** | `detect-secrets` | ✅ | ✅ | Automated `.secrets.baseline` in pre-commit |
| **Statement & Branch Coverage** | `coverage.py` | — | ✅ | Pre-configured `fail_under = 90` threshold |
| **Strict Static Type Checking** | `ty` / `mypy` | ✅ | ✅ | Pre-configured in scaffolded `[dependency-groups]` |
| **Unit & Transport Integration** | `pytest` + `anyio` | — | ✅ | Golden-path test fixtures in `tests/conftest.py` |

```mermaid
mindmap
  root((Hexastack Fortified Pipeline))
    Code Hygiene & Static Analysis
      Dead Code (vulture)
      Duplicate Code (cpd)
      Cognitive Complexity (complexipy)
      Code Style & Upgrades (ruff UP/D/S)
      Strict Static Types (ty / mypy)
    Architectural Integrity
      Layer Hierarchy (import-linter)
      Pure Domain Purity (pytest-archon)
      Public API Integrity (AST visitor)
    Security & Supply Chain
      Hardcoded Secrets (detect-secrets)
      Private Key Leaks (detect-private-key)
      Dependency CVEs (pip-audit + OSV)
    Data & State Evolution
      ORM Schema Drift (alembic check)
      Database Invariants (hypothesis DB tests)
      Protobuf Compatibility (buf breaking)
    Behavioral & Functional Correctness
      Async Transports (pytest + anyio)
      Realistic Fixtures (faker)
      Payload Regressions (inline-snapshot)
      Negative Contract Fuzzing (schemathesis)
      Browser & E2E Testing (playwright)
    Test Suite Veracity
      Branch Coverage 90%+ (coverage.py)
      Mutation Testing (mutmut)
    Performance & Concurrency
      Load & Stress (locust)
      CPU Bottlenecks (py-spy flamegraphs)
      Memory Leaks (memray)
    Developer Ergonomics
      Zero-Config Scaffolding (hexastack new/init)
      Multi-Transport Dev Server (hexastack dev)
      Built-in DevTools Web UI (hexastack ui)
```

---

## 7. Monorepo Development & Quality Gates

### Fast Quality Checks & Linters

```bash
# Install all dependencies with uv
uv sync --all-extras

# Run full pre-commit pipeline (27 pre-commit hooks across Ruff, Ty, Detect-Secrets, Import-Linter, Hexaqual)
uv run pre-commit run --all-files

# Run full test suite with statement coverage (>90% gate)
uv run pytest

# Run static type checking with Ty
uv run ty check packages

# Validate hexagonal architecture import boundaries
uv run hexaqual deps linter
```

### Mutation Testing (`hexaqual mutate`)

Hexastack uses dual-engine mutation testing (`pytest-gremlins` and `mutmut`) via Hexaqual to ensure high test efficacy and verify that tests fail when code is mutated.

#### 1. Mutation Test Runner (`hexaqual mutate run`)

Run mutations across a specific subsystem or the whole monorepo:

```bash
# Run mutation tests against a specific package (e.g. db, auth, cqrs, core)
uv run hexaqual mutate run -p db
uv run hexaqual mutate run -p auth

# Run mutation tests against all packages sequentially
uv run hexaqual mutate run -a

# Clear package cache and re-run mutation tests from scratch
uv run hexaqual mutate run -p db -r
```

#### 2. Mutation Cache Inspector (`hexaqual mutate inspect`)

Analyze mutation results to identify remaining surviving mutants, hotspot files, and line-level details:

```bash
# Display high-level triage summary of surviving mutants
uv run hexaqual mutate inspect -s

# Display actionable critical surviving mutants for a package
uv run hexaqual mutate inspect -p db -act

# Correlate surviving mutants with .coverage to show covering test functions
uv run hexaqual mutate inspect -p db -act -c
```

### Selective Testing & Impact-Driven Test Runner (`hexaqual test`)

Hexastack features a direct, in-process workspace test runner backed by Hexaqual's automated dependency DAG resolver:

```bash
# Run full workspace unit & integration test suite
uv run hexaqual test run

# Run tests ONLY for packages affected by current git changeset (and their downstream dependents)
uv run hexaqual test run -A

# Target specific packages directly
uv run hexaqual test run -p fastapi -p core

# Run only deep property-based state machine fuzzing suites
uv run hexaqual test run -P

# Run only unit tests
uv run hexaqual test run -U
```

### Staged Fail-Fast CI Pipeline

The GitHub Actions workflow is orchestrated across 3 dependent fail-fast stages to optimize developer feedback speed and prevent broken releases:

```mermaid
graph TD
    subgraph Stage 1: Quality Gate & Governance [Fast Fail, ~15-25s]
        QG["1. Pre-Commit Quality Gate<br/>hexaqual sanity, pip-audit, vulture, jscpd"]
        BUF["2. Protobuf Governance<br/>buf lint, breaking change check"]
    end

    subgraph Stage 2: Verification & Diagrams [Needs: Stage 1]
        TEST["3. Unit & Integration Tests<br/>hexaqual test run with affected targeting"]
        DIAG["4. Architecture Diagrams<br/>hexaqual deps pydeps --check freshness check"]
    end

    subgraph Stage 3: Deep Fuzzing & Releases [Needs: Stage 2]
        FUZZ["5. Property Fuzzing State Machines<br/>hypothesis + schemathesis"]
        REL["6. Release & PyPI Publish<br/>(only runs after CI passes on main)"]
        DOCS["7. Deploy Documentation<br/>(only runs after CI passes on main)"]
    end

    QG --> TEST
    QG --> DIAG
    TEST --> FUZZ
    TEST -.->|Push to main & CI Success| REL
    TEST -.->|Push to main & CI Success| DOCS
```

### Deep Testing & Invariant Verification

Hexastack enforces testing rigor across 5 complementary verification layers:

```mermaid
mindmap
  root((Hexastack Verification Hierarchy))
    Deterministic Verification
      Unit & Integration (pytest + anyio)
      Golden Master Locks (inline-snapshot)
      Synthetic Fixtures (faker)
    Invariant & Property Verification
      Stateless Invariants (hypothesis properties)
      State Machine Invariants (hypothesis RuleBasedStateMachine)
    Negative & Security Fuzzing
      API Schema Negative Fuzzing (schemathesis asgi)
      Coverage-Guided Binary Fuzzing (atheris libfuzzer)
      ReDoS Vulnerability Auditing (hypothesis unicode)
```

| Engine | Primary Scope | Core Value |
| :--- | :--- | :--- |
| **`hypothesis`** | Algebraic properties & state machines | Proves outbox zero-loss & domain invariants under arbitrary concurrency. |
| **`schemathesis`** | ASGI API contract fuzzing | Guarantees zero unhandled 500 server crashes on malformed HTTP inputs. |
| **`inline-snapshot`** | JSON & SDL contract locks | Instant, immutable golden-master contract assertions. |
| **`faker`** | Synthetic test data generation | Eliminates hardcoded magic strings and fragile test coupling. |
| **`atheris`** | Coverage-guided binary fuzzing | Verifies 100% ReDoS immunity in PII sanitizers and regex engines. |

---

*Disambiguation: `TheTrueSCU/hexastack` (Apache-2.0) is an independent Python framework and is not affiliated with or endorsed by the [Hexastack](https://github.com/Hexastack) organization (`hexastack.com`, creators of Hexabot).*
