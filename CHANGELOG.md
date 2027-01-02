# CHANGELOG

## v0.19.0 (2027-01-01)

### Features
- **VCR Cassette Helpers & Nightly Live AI Check (`hexastack-core`, `#373`)**: Added `hexastack_core.testing.vcr`, `pytest-recording` integration, and `live_ai_nightly.yml`.

### Fixes
- **Lazy-Load `hexastack_core.testing` (`hexastack-core`, `#391`, `#392`)**: Added pure-stdlib `hexastack_core.utils.lazy_exports` (`resolve_lazy_export`, `get_lazy_dir`) and switched `hexastack_core/__init__.py` to PEP 562 lazy loading so production runtimes without `pytest` can import `hexastack_core` (unblocks `hexaqueue#509`).
- **Pin `.python-version` to `3.13` (`#392`)**: Ensures cluster workers resolve compatible Python ABI wheels (e.g. `atheris`, `connectorx`) instead of defaulting to CPython 3.15.
- **Security Bump (`#390`)**: Bumped `pyarrow` to `27.0.0` in root and `examples/todo-app` (`GHSA-9v8h-qqgm-4m35`).
- **Auditor & Fuzzing Fixes (`#381`, `#382`, `#383`)**: Added Atheris harnesses, Hypothesis properties, and CloudEventStruct JSON/MessagePack benchmarks.

### CI & Tooling
- Bumped `hexaqual[all]` to `>=0.23.0` and `.pre-commit-config.yaml` rev to `v0.23.0` (`870c102`).
- Adopted `prek` + umbrella hooks (`#389`) and `hexaqual v0.21.0` audit/triage workflows (`#374`).
- Relocated tools guide, added flow/qual guides, and joint tutorials (`#385`).
- Lockstep bump across all 18 workspace packages to `0.19.0`.

## v0.18.0 (2026-12-27)

### Features
- **Configurable OpenAPI/Swagger/ReDoc Exposure (`hexastack-fastapi`, `#362`, `#363`)**: Added `ApiDocsMode` (`public` | `auth` | `disabled`), nullable `{docs,redoc,openapi}_url`, `resolve_api_docs_urls()`, and `configure_api_docs()` (failing closed if `auth_dependency` is omitted in `auth` mode), plus optional `docs_auth_dependency` on `create_fastapi_app()`.

### CI & Tooling
- Standardized all Atheris fuzz harnesses in nightly `cflite_batch.yml` and removed PR workflow (`#360`).
- Bumped `hexaqual` to `0.20.0` (`#364`).
- Lockstep bump across all 18 workspace packages to `0.18.0`.

## v0.17.0 (2026-12-26)

### Features
- **Passkeys (WebAuthn/FIDO2) & TOTP 2FA (`hexastack-auth`, `#331`, `#358`)**: Added pure domain models (`WebAuthnCredential`, `PasskeyChallenge`, `TotpEnrollment`, `MfaRecoveryCode`), MFA/Passkey exception hierarchy, abstract ports (`ChallengeStorePort`, `CredentialRepositoryPort`, `PasskeyPort`, `TotpPort`, `TotpRepositoryPort`), thread-safe in-memory adapters with monotonic `sign_count` clone detection, zero-dependency RFC 6238/4226 `StdlibTotpAdapter` + optional `PyOtpAdapter` (`[totp]`), optional `PyWebAuthnAdapter` (`[webauthn]`), drop-in FastAPI `create_mfa_router()`, and 1:1 parity unit tests.
- **Typed `hexaqueue-client` Migration (`hexastack-flow`, `hexastack-events`, `#266`, `#356`)**: Migrated `hexastack-flow` and `hexastack-events` onto `hexaqueue-client==0.18.0` and bumped `hexaqueue` to `0.18.0`.

### Tooling & Ecosystem
- Bumped `hexaqual` to `0.18.0` (`#357`) and mirrored canonical `docs/ecosystem.md` (`#355`).
- Added `totp` and `webauthn` optional extras to `hexastack-auth` and umbrella `hexastack`.
- Lockstep bump across all 18 workspace packages to `0.17.0`.

## v0.16.0 (2026-12-25)

### Features
- **Columnar Data Contracts (`hexastack-db`, `#268`, `#352`)**: Added pure domain `DataContract`, `FieldContract`, `CompatibilityMode` (`STRICT` / `FORWARD` / `BACKWARD`), `SchemaChange`, `ContractDiff`, `check_contract_compatibility()`, `DataContractValidatorPort`, and `ColumnarContractValidator` (uses `optional_dependency("pandera.polars")` with a native vectorized Polars/Arrow fallback) plus `synthesize_polars_strategy()` and Hypothesis compatibility tests.
- **Typed `CloudEventStruct` Codecs (`hexastack-events`, `#268`, `#352`)**: Added frozen `CloudEventStruct` (`msgspec.Struct`) with schema-validated JSON and MessagePack encoders/decoders and `from_envelope()` / `to_envelope()`.
- **Distributed Analytics Bridge (`hexastack-db`, `#265`, `#353`)**: Added `DistributedAnalyticsAdapter(PolarsProjectionPort)` delegating SQL execution to `hexaqueue_executors.HexaqueueDuckDBExecutor` via `require_dependency`, with sync/async Polars, Arrow, and Parquet/Arrow IPC/JSON/CSV exports.
- **In-Step Workflow Fan-Out (`hexastack-flow`, `#266`, `#353`)**: Added `create_hexaqueue_executor()` and `fan_out_step()` via `require_dependency("hexaqueue_executors", ...)`.

### Packaging & Ecosystem
- Bumped `hexaqueue` from `0.16.1` to `0.17.0` (`#353`) and mirrored `docs/ecosystem.md` with `hexaqueue-executors`.
- Lockstep bump across all 18 workspace packages to `0.16.0`.

## v0.15.0 (2026-12-24)

### Features
- **Smart Composite Adapter & `ConflictPolicy` (`hexastack-core`, `#347`)**: Added `ConflictPolicy` (`REPLACE` | `RAISE` | `COMPOSITE`) in `hexastack_core.ports.container`, `Any`-free port-layer contracts in `hexastack_core.ports.composite` (built-in consolidators including `ignore_results`, `@consolidate(fn, *, execution=..., fail_fast=..., stop_when=...)`, `@single_adapter_only`, `CompositeConfigurationError`, copy-safe `register_consolidator`), flattening `CompositeAdapter` / `compose_adapters` with `SEQUENTIAL` / `SHORT_CIRCUIT` / `PARALLEL` dispatch, `MicroContainer` `on_conflict` support, ADR-021, developer guide, and per-port contract tests for `NotificationPort`, `LoggingPort`, `MetricsPort`, `ClockPort`, `UnitOfWorkPort`, and `AsyncUnitOfWorkPort`.
- **Generalized `switch_view_and_wait` E2E Helper (`hexastack-ui`, `#346`)**: Added `hexastack_ui.adapters.e2e.switch_view_and_wait` supporting `click_fn`, `narrator` + optional `caption`, or direct `.click()` fallback with retry-once-on-`AssertionError` semantics, and adopted it across `tests/e2e/`.

### Security, Testing & Tooling
- **Replace `orjson` in `examples/todo-app` (`#349`)**: Mirrored root `pyproject.toml` with `meteorjson[orjson]>=3.13.0,<4` and `exclude-dependencies = ["orjson"]`, clearing Dependabot alerts `#208`, `#211`, `#212`, and `#213` (and OpenSSF Scorecard `VulnerabilitiesID` `#224`).
- **Hermetic DuckDB Test (`hexastack-db`, `#350`)**: Added offline SQL-quoting unit test for `attach_sqlite` and graceful skip when the `sqlite_scanner` extension cannot be fetched.
- **Dependencies (`#348`)**: Bumped `hexaqual` from `0.17.0` to `0.17.1`.

### Packaging
- Lockstep bump across all 18 workspace packages to `0.15.0`.

## v0.14.4 (2026-12-17)

### Features & Security
- **GitHub Actions OIDC Support (`hexastack-auth`, `#322`)**: Added `GitHubActionsOidcAdapter` (extending `JwksOidcSecurityAdapter`), `GitHubActionsOidcClaims`, and async `fetch_github_actions_oidc_token` with fail-closed repository allowlisting and negative-control tests.
- **Supply-Chain & Tooling (`#333`, `#332`)**: Added 7-day `uv` & Dependabot cooldowns with internal `hexa*` exemptions and bumped `hexaqual>=0.14.5`.

### Packaging
- Lockstep bump across all 18 workspace packages to `0.14.4`.

## v0.14.3 (2026-12-16)

### Refactored & Logging
- **Unified `get_logger` DI Helper (`hexastack-core`)**: Added `hexastack_core.adapters.logging.get_logger` (`logger` / DI container `LoggingPort` / `StandardLogger` fallback) and migrated all 8 non-logging-internal `logging.getLogger` call sites across `hexastack_qual`, `hexastack_events`, `hexastack_grpc`, `hexastack_ai`, `hexastack_mcp`, and `hexastack_fastapi`.
- **Modularization & Test Hygiene (`hexastack-ui`, `hexastack-core`)**: Split `hexastack_ui.adapters.nicegui.devtools` into a cohesive subpackage (`<= 800` lines) with 1:1 test parity, promoted inline test doubles into `conftest.py` fixtures, and adopted `hexaqual>=0.14.4` (including `hexaqual-modularity.md`) and `hexaflow>=0.5.5`.

### Packaging
- Lockstep bump across all 18 workspace packages to `0.14.3`.

## v0.14.2 (2026-12-15)

### Features
- **Reusable Playwright E2E Helpers (`hexastack-ui`)**: Add `hexastack_ui.adapters.e2e` (`AXE_CORE_CDN_URL`, `run_axe_scan`, `wait_for_ui_settle`, `wait_for_responsive_grid_mode`, `assert_layout_geometry_invariants`, `assert_wcag_and_layout`) with post-settle responsive grid verification and 1:1 unit tests.

### Tooling & Packaging
- **Linting**: Enable Ruff `RUF013` (implicit `Optional`) and remove duplicate `hexastack-reanchoring.md` rule.
- **Packaging**: Lockstep bump across all 18 workspace packages to `0.14.2`.

## v0.14.1 (2026-12-14)

### Features
- **Configurable PWA Offline/Unreachable Fallback (`hexastack-ui`)**: Add configurable offline/unreachable fallback screen in `hexastack_ui` PWA service worker (`sw_offline.js`, `offline_fallback.js`, `pwa.py`, `#316` / `#327`).

### Security & Tooling
- **Dependencies**: Replace transitive `orjson==3.13.0` (`PYSEC-2026-4403..4406`) with Trail of Bits' patched `meteorjson[orjson]>=3.13.0,<4` compatibility shim and `exclude-dependencies = ["orjson"]` (`#327`).
- **CI**: Grant `permissions: { contents: read, id-token: write }` on cluster-connected jobs for Hexaqueue GitHub OIDC attribution (`#327`), and bump `TheTrueSCU/hexaqueue` action (`#314`).
- **Packaging**: Lockstep bump across all 18 workspace packages to `0.14.1`.

## v0.14.0 (2026-12-07)

### Features
- **Responsive NiceGUI Primitives & DevTools Audit (`hexastack-ui`)**: Add shared `create_responsive_table`, `mark_secondary_columns`, `build_mobile_card_slot`, `toolbar_row`, `action_group_row`, `render_kv_strip`, `configure_responsive_drawer`, `mount_static_assets`, `register_responsive_layout`, and `responsive_layout.js`, audit `devtools.py` / `devtools.css` for mobile wrapping and `wrap-cells`, and add a 4-breakpoint Playwright + `axe-core` WCAG 2.1 AA / WCAG 2.5.8 E2E matrix (`#311` / `#315`).
- **Opt-In Installable PWA Helper (`hexastack-ui`)**: Add `build_web_manifest`, `mount_pwa_assets`, `render_pwa_head_tags`, and network-only pass-through `static/sw.js` (`#312` / `#315`).

### Tooling & Packaging
- **CI**: Pass `--cov=packages --cov-fail-under=0` on `-A -U` pull-request runs (`#315`), and adopt unified `node24` `hexaqueue@a4a37e0` action + async `fuzz.yml` / `mutation_scheduled.yml` (`#307`, `#308`).
- **Packaging**: Lockstep bump across all 18 workspace packages to `0.14.0`.

## v0.13.2 (2026-12-04)

### Bug Fixes
- **Apprise Notification Adapter (`hexastack-events`)**: Omit `tag=` filter when dispatching to untagged ad-hoc `targets`, preventing Apprise `NOMATCH` delivery failures.

### Tooling & Packaging
- **Packaging**: Lockstep bump across all workspace packages to `0.13.2`.

## v0.13.1 (2026-12-04)

### Features
- **FastAPI 5xx Alerting (`hexastack-fastapi`)**: Add optional deduplicated `NotificationPort` alerting hook in `register_exception_handlers` and `create_fastapi_app` with non-blocking `BackgroundTask` dispatch, credential redaction, and per-route/exception cooldown deduplication (`#298` / `#301`).

### Tooling & Packaging
- **CI**: Let `hexaqual test run -A` scope coverage strictly to affected packages on pull requests (`#301`).
- **Packaging**: Lockstep bump across all workspace packages to `0.13.1`.

## v0.13.0 (2026-11-27)

### Features
- **Auth & OIDC (`hexastack-auth`, `hexastack`)**: Add OAuth2 PKCE (`S256`) helpers, OIDC discovery, `JwksOidcSecurityAdapter`, `require_bearer_token`, the optional `oidc` extra (`hexastack-auth[oidc]`), and DevTools reverse-proxy auth recipes (`#287` / `#292`).
- **Async Concurrency (`hexastack-core`)**: Add `to_async` and `@auto_async` concurrency utilities (`#272` / `#290`).

### Tooling, Documentation & Dependencies
- **Tooling & Dependencies**: Adopt `hexaqual` `v0.13.0` / `v0.13.1`, sync agent guardrails (`#288`, `#289`), and adopt `hexaqueue` `v0.12.2` (`#291`).
- **Documentation**: Fix accuracy issues across docs and package READMEs and synchronize the ecosystem doc (`#286`).
- **Packaging**: Lockstep bump across all 18 workspace packages to `0.13.0`.

## v0.12.0 (2026-11-25)

### Features & Architecture
* **Standardized `PresignedStoragePort` (#271)**:
  - Added hexagonal presigned URL port in `hexastack-core` with concrete S3, GCS, and OCI adapters for direct client object uploads and downloads.

### Ecosystem Upgrades & CI Reliability
* **Hexaqual v0.12.1 & Hexaqueue v0.12.1 Integration (#280, #284)**:
  - Upgraded `hexastack-qual` runtime dependency and workspace tooling to `hexaqual[all]>=0.12.1` (bringing AST-weighted LPT mutation slicing and OpenSSF/PR diagnostics) and upgraded `hexaqueue>=0.12.1` (all 14 subpackages lockstep-aligned).
  - Pinned CI workflows (`ci.yml`, `fuzz.yml`, `mutation_scheduled.yml`, `release.yml`) to `TheTrueSCU/hexaqual` `v0.12.1` and `TheTrueSCU/hexaqueue` `v0.12.1` SHAs with PR concurrency cancellation, explicit timeouts, `HEXAQUEUE_SESSION_ID_FILE` / `HEXAQUEUE_RUN_ID_FILE` tracking, and `.github/scripts/cancel_orphaned_workload.py` cleanup.
  - Added **Tested on Hexaqueue** cross-promotion badges across root `README.md` and all 18 package READMEs.
* **Fixes & Dependency Maintenance (#262, #263, #264, #273, #274, #277, #279, #281, #283)**:
  - Alphabetized `__all__` in `trip-booking` infra (`#263`) and updated GitHub Actions & workspace/example dependencies.
* **Unified Workspace Lockstep Versioning (v0.12.0)**: Synchronized `0.12.0` across all 18 subpackages with lockstep `>=0.12.0` core dependencies on the `hexastack` umbrella package.

## v0.11.3 (2026-11-10)

### Ecosystem Upgrades & CI Mutation Optimization
* **Hexaqueue v0.11.0 Integration & Immutable Action Pinning**:
  - Pinned `TheTrueSCU/hexaqueue` GitHub Actions across `ci.yml`, `fuzz.yml`, and `mutation_scheduled.yml` to immutable commit SHA (`df477a16f1051624f9518aa87b6d05a4c311217f # v0.11.0`).
  - Upgraded root dev dependency to `hexaqueue>=0.11.0`.
* **Hexaflow v0.5.3 Upgrade**:
  - Upgraded `hexastack-flow` workflow orchestration engine to `hexaflow>=0.5.3`.
* **Direct-Only Mutation Testing Scoping**:
  - Accelerated CI mutation testing with `--direct-only` mutation filters and cluster bursting.
* **Unified Workspace Lockstep Versioning (v0.11.3)**: Synchronized version bump across all 18 subpackages.

## v0.11.2 (2026-11-05)

### Highlights & Maintenance
* **Hexaqueue Cloud Bursting Upgrade**: Upgraded to `hexaqueue>=0.8.5` and action `v0.8.5`.
* **Unified Workspace Lockstep Versioning (v0.11.2)**: Synchronized version bump across all 18 subpackages.

## v0.11.1 (2026-11-05)

### Highlights & Maintenance
* **Hexaqueue Cloud Bursting Upgrade**: Upgraded to `hexaqueue>=0.8.4` and action `v0.8.4`.
* **Unified Workspace Lockstep Versioning (v0.11.1)**: Synchronized version bump across all 18 subpackages.

## v0.11.0 (2026-10-29)

### Highlights & Features
* **WASM & Embedded Edge Micro-Runtime Profile (ADR-016, Issue #81)**:
  - Added pure-Python zero-C-extension `MicroContainer` with singleton, transient, and scoped lifecycle resolution without compiled dependencies or `contextvars` requirements.
  - Added `EdgeExecutionProfile` and `detect_runtime()` in `hexastack-cqrs` for cooperative async runtime detection across CPython, Pyodide, WASI, and MicroPython.
  - Enabled identical Domain Entities, Commands, Queries, and Events to run unchanged across cloud servers and browser/embedded edge runtimes with <1MB footprint.
* **Interactive In-Docs Browser Sandboxes & Pyodide WASM (Issue #128)**:
  - Implemented Tier 1 instant (<1ms) client-side interactive terminal sandbox with pre-configured command chips and command-line execution embedded directly into Zensical documentation (`docs/developer-guide/sandbox-terminals.md`, `docs/tutorials/financial-ledger.md`).
  - Added dynamic in-browser Pyodide WebAssembly runtime loader (`https://cdn.jsdelivr.net/pyodide/v0.26.4/full/pyodide.js`) enabling live execution of Python 3.12 commands directly inside documentation pages.
  - Scaffolded Tier 2 Killercoda scenario playgrounds for CLI scaffolding (`sandboxes/killercoda/scaffolding-playground`) and double-entry financial ledger invariants (`sandboxes/killercoda/financial-ledger-playground`).
* **Universal Container Protocol Neutrality & Decoupling**:
  - Eliminated concrete `from rodi import Container` coupling across all presentation, orchestration, and tool adapters (`hexastack-cqrs`, `hexastack-ui`, `hexastack-fastapi`, `hexastack-grpc`, `hexastack-graphql`, `hexastack-mcp`, `hexastack-qual`), standardizing on `ContainerPort` and `create_container()` factory.
  - Seamlessly interoperates between `RodiContainer` in standard environments and `MicroContainer` in edge/WASM environments.
* **Hermetic Sentry Telemetry & Smart Filtering**:
  - Added monorepo-wide autouse test isolation fixture `_isolate_hermetic_sentry_environment` in root `conftest.py` and `hexastack-template` enforcing `SENTRY_DSN=""` across test suites.
  - Added `default_before_send` event filter in `hexastack-logging` automatically dropping simulated crash endpoints (`/sentry-crash`, `-crash` suffix routes) and synthetic test-tagged events (`test: true` in tags or extra metadata).
* **Multi-Repo Federation & Ecosystem Alignment**:
  - Federated cross-repo indexing across `thetruescu-hall` (`hexastack`, `hexastack-template`, `hexaqueue`, `hexaflow`, `hexaqual`) via `ivar`.
  - Upgraded `hexastack-template` with hermetic test isolation and verified 100% test parity.
  - Triage and merge of all open Dependabot PRs across actions and dependencies.
* **Unified Workspace Lockstep Versioning (v0.11.0)**: Synchronized version bump across all 18 subpackages (`hexastack`, `hexastack_ai`, `hexastack_auth`, `hexastack_cli`, `hexastack_core`, `hexastack_cqrs`, `hexastack_db`, `hexastack_events`, `hexastack_fastapi`, `hexastack_flags`, `hexastack_flow`, `hexastack_graphql`, `hexastack_grpc`, `hexastack_logging`, `hexastack_mcp`, `hexastack_otel`, `hexastack_qual`, `hexastack_ui`).

## v0.10.1 (2026-10-24)

### Highlights & Features
* **Python 3.12+ Universal Support Matrix**:
  - Broadened `requires-python` from `>=3.13` to `>=3.12` across root and all 18 workspace subpackages, officially supporting Python 3.12, 3.13, 3.14, and 3.15.
  - Added native multi-version testing orchestration matrix via `noxfile.py` with `uv` virtual environments (`venv_backend="uv"`).
  - Updated CI test matrix to run across Python 3.12 and 3.13.
  - Updated documentation badges, index, and quickstarts to Python 3.12+.
* **Decoupled Testing Engine (`hexaqual.adapters.testing`)**:
  - Eliminated circular dependencies across the `hexa-` family by relocating `CliNarrator`, `TerminalEvent`, and `render_cli_demo_video` to upstream `hexaqual.adapters.testing`.
* **Ecosystem Engine Synchronization (`hexaflow>=0.5.2`, `hexaqual>=0.9.7`)**:
  - Upgraded workflow DAG engine to `hexaflow>=0.5.2`.
  - Upgraded quality, boundary, and release engineering toolsuite to `hexaqual>=0.9.7`.
* **Security & Vulnerability Remediation**:
  - Upgraded dependencies resolving surfaced CVEs across `brotli>=1.2.1`, `filelock>=4.2.4`, and `setuptools>=84.2.1`.
* **Unified Workspace Lockstep Versioning (v0.10.1)**: Synchronized version bump across all 18 subpackages (`hexastack`, `hexastack_ai`, `hexastack_auth`, `hexastack_cli`, `hexastack_core`, `hexastack_cqrs`, `hexastack_db`, `hexastack_events`, `hexastack_fastapi`, `hexastack_flags`, `hexastack_flow`, `hexastack_graphql`, `hexastack_grpc`, `hexastack_logging`, `hexastack_mcp`, `hexastack_otel`, `hexastack_qual`, `hexastack_ui`).

## v0.10.0 (2026-10-22)

### Highlights & Features
* **Strict Hexagonal Boundary Purity & Infrastructure Decoupling (ADR-001)**:
  - Eliminated legacy backward-compatibility shims in `hexastack_db.infra` and `hexastack_logging.infra`.
  - Relocated pure ORM entities and database utilities (`HexastackBase`, `UuidPrimaryKeyMixin`, `TimestampMixin`, migration runners) strictly to `hexastack_db.utils.mixins` and `hexastack_db.utils.migrations`.
  - Relocated `LogSanitizer` strictly to `hexastack_logging.utils.sanitizer`.
  - Enforced zero `adapters -> infra` import violations across all 18 monorepo packages.
* **Decoupled DevTools Presentation Architecture (`hexastack-cqrs`, `hexastack-ui`)**:
  - Added `ExecutionPipelinePort` abstract port protocol in `hexastack_cqrs.ports.pipeline`.
  - Decoupled NiceGUI DevTools UI and command dispatcher from concrete `cqrs.infra` pipeline context.
  - Decoupled umbrella diagnostic entrypoints via `RuntimeDiagnostics` in `hexastack.application.diagnostics`.
* **Microbenchmarking Governance Tier (ADR-015)**:
  - Integrated `pytest-benchmark` governance harness across DB and Events packages to mathematically audit and prevent framework overhead regressions.
  - Added `hexastack perf` CLI command group.
* **Ecosystem Engine Synchronization (`hexaflow>=0.5.1`, `hexaqual>=0.9.6`)**:
  - Upgraded workflow engine to `hexaflow>=0.5.1` with support for time-travel rewind and step simulation fallbacks.
  - Upgraded governance and release toolchain to `hexaqual>=0.9.6`.
* **Security & Vulnerability Remediation**:
  - Fully remediated all surfaced dependency advisories across `certifi>=2026.10.19`, `gitpython>=3.2.1`, `opentelemetry-api>=1.45.1`, and `virtualenv>=21.14.12`.
* **Unified Workspace Lockstep Versioning (v0.10.0)**: Synchronized version bump across root workspace and all 18 subpackages (`hexastack`, `hexastack_ai`, `hexastack_auth`, `hexastack_cli`, `hexastack_core`, `hexastack_cqrs`, `hexastack_db`, `hexastack_events`, `hexastack_fastapi`, `hexastack_flags`, `hexastack_flow`, `hexastack_graphql`, `hexastack_grpc`, `hexastack_logging`, `hexastack_mcp`, `hexastack_otel`, `hexastack_qual`, `hexastack_ui`).

## v0.9.0 (2026-10-17)

### Highlights & Features
* **`TyperSuggest` CLI Typo Tolerance (`hexastack-cli`)**: Drop-in forgiving command line runner with Levenshtein-based suggestion fallback, interactive confirmation prompts, negative-number flag immunity, and non-interactive CI safety.
* **`CliNarrator.checkpoint_segment()` Sliced Demo Recording (`hexastack-cli`)**: Chapterized terminal recording generating sliced `.webm` videos and synchronized `.vtt` captions across workflow boundaries.
* **`Hexaflow v0.5.0` Integration (`hexastack-flow`)**: Step-aware execution middleware (`StepMiddlewarePort`), pluggable DAG visualizers (Mermaid, ASCII, Graphviz DOT) with critical path bottleneck detection, and deterministic in-memory dry-run saga simulations (`wf.simulate()`).
* **DevTools Visual Controls & Resource Topology (`hexastack-ui`)**: Real-time Mermaid DAG rendering with TD/LR orientation toggling, dynamic saga discovery, step highlighting, and live resource interconnect topology navigation across buses, endpoints, brokers, and storage ports.
* **End-to-End User Journeys (HS-03 – HS-07)**: Full verification and demonstration across resource topology navigation, dynamic feature flag hot-swapping, and NATS outbox sagas.
* **Tutorial Suite Meta-Orchestration**: Consolidated 7-Chapter To-Do tutorial journey into a declarative Hexaflow DAG with chapterized video demo embeds.
* **Unified Workspace Lockstep Versioning (v0.9.0)**: Synchronized version bump across root workspace and all 18 subpackages (`hexastack`, `hexastack_ai`, `hexastack_auth`, `hexastack_cli`, `hexastack_core`, `hexastack_cqrs`, `hexastack_db`, `hexastack_events`, `hexastack_fastapi`, `hexastack_flags`, `hexastack_flow`, `hexastack_graphql`, `hexastack_grpc`, `hexastack_logging`, `hexastack_mcp`, `hexastack_otel`, `hexastack_qual`, `hexastack_ui`).

## v0.8.0 (2026-10-07)

### Highlights & Features
* **Zero-Trust Dark Microservices (`hexastack-fastapi[ziti]`)**: Added `OpenZitiASGIAdapter` (`openziti>=0.8.0`) enabling FastAPI microservices to bind directly to OpenZiti zero-trust overlay networks with no listening TCP ports or exposed perimeter surfaces.
* **Dual-Implementation Oracle Rigor**: Established mathematical equivalence testing via Hypothesis state machines comparing production adapters against naive reference oracles ($f_{\text{prod}}(x) \equiv f_{\text{oracle}}(x)$) for `SqlAlchemyRepository`, `DiskCacheAdapter`, `SlidingWindowRateLimiter`, and `SqlAlchemyOutboxStorage`.
* **Deep Sentry Telemetry & Error Enrichment (`hexastack-logging[sentry]`, `hexastack-fastapi`, `hexastack-ui`)**: Native Sentry SDK integration across logging and web presentation, enriching unhandled 500 exceptions with correlation headers and tenant context, with real-time health and release telemetry visualized in NiceGUI DevTools.
* **Remote Execution Port & Zrok Sharing (`hexastack-core[ssh]`)**: Added `RemoteExecutionPort`, `AsyncSshAdapter` (`asyncssh>=2.15.0`), and `zrok` peer tunnel sharing for distributed worker execution.
* **Workflow & Governance Synchronization (`hexaflow>=0.4.1`, `hexaqual>=0.9.1`)**: Aligned workflow execution with `hexaflow>=0.4.1` (concurrent stage execution and strict step independence) and upgraded dev toolchain to `hexaqual[all]>=0.9.1`. Fully registered `hexastack-qual` (`qual`) into umbrella package re-exports (`hexastack/__init__.py`, `subpackages.py`), restoring 100% architectural boundary compliance.
* **Comprehensive Security & Audit Hardening**: Remediated 100% of OpenSSF Scorecard, CodeQL SAST, and Greptile audit findings, including fail-closed rate limiters, token validation hardening, and CI workflow run checkout isolation.
* **Unified Workspace Lockstep Versioning (v0.8.0)**: Synchronized version bump across root workspace and all 18 subpackages (`hexastack`, `hexastack_ai`, `hexastack_auth`, `hexastack_cli`, `hexastack_core`, `hexastack_cqrs`, `hexastack_db`, `hexastack_events`, `hexastack_fastapi`, `hexastack_flags`, `hexastack_flow`, `hexastack_graphql`, `hexastack_grpc`, `hexastack_logging`, `hexastack_mcp`, `hexastack_otel`, `hexastack_qual`, `hexastack_ui`).

## v0.7.0 (2026-09-30)

### Highlights & Features
* **Official GitHub Template Repository (`hexastack-template`)**: Launched official turnkey reference template repository ([`TheTrueSCU/hexastack-template`](https://github.com/TheTrueSCU/hexastack-template)) with 1-click GitHub template instantiation, zero-install GitHub Codespaces environment pre-configured with Python 3.13, NiceGUI DevTools, and FastAPI.
* **Scaffolding Modernization & Interactive Wizard**: Added interactive CLI wizard (`hexastack init`), automated `.devcontainer/devcontainer.json` scaffolding for zero-friction cloud development, and eliminated all operational functions and execution logic from package `__init__.py` files across the monorepo in favor of pure declarative exports.
* **Universal Agent Guardrails Synchronization**: Integrated `hexaqual>=0.5.1` with synchronized universal AI guardrails, test authoring rules, and pre-commit governance.
* **Unified Workspace Lockstep Versioning (v0.7.0)**: Synchronized version bump across root workspace and all 18 subpackages (`hexastack`, `hexastack_ai`, `hexastack_auth`, `hexastack_cli`, `hexastack_core`, `hexastack_cqrs`, `hexastack_db`, `hexastack_events`, `hexastack_fastapi`, `hexastack_flags`, `hexastack_flow`, `hexastack_graphql`, `hexastack_grpc`, `hexastack_logging`, `hexastack_mcp`, `hexastack_otel`, `hexastack_qual`, `hexastack_ui`).

## v0.6.0 (2026-09-16)

### Highlights & Features
* **Interactive Terminal UI (`hexastack-ui[textual]`)**: Fullscreen interactive terminal operational dashboard built on Textual (`TextualDevToolsApp`, `TextualDevToolsPresenter`, `mount_textual_dashboard`), providing rich live inspection of CQRS contracts, runtime feature flags, DI container bindings, and middleware chains without browser or JavaScript dependencies.
* **Packaging Modernization (`importlib.resources`)**: Migrated `hexastack-ui` (`devtools.py`) static asset discovery from `Path(__file__)` to PEP 451/616 compliant `importlib.resources.files()`, ensuring full zip-safe and isolated virtual environment compliance.
* **Turnkey CI Quality Gate via Hexaqual**: Modernized `.github/workflows/ci.yml` `quality-gate` job to use `TheTrueSCU/hexaqual@v0.4.0` turnkey composite action with automated `uv`, Python, and pre-commit caching.
* **CLI Output Formatting Alignment (`hexastack-cli`)**: Standardized `OutputFormat` enum (`auto`, `json`, `markdown`, `plain`, `rich`, `table`), `format_option()` factory, and `resolve_format()` pipe-detection in `hexastack-cli` alongside markdown presentation support in `RichTerminalPresenter`, fulfilling cross-ecosystem CLI alignment with `hexaqual` and `hexaqueue`.
* **Workflow Engine Upgrade (`hexaflow>=0.3.0`)**: Upgraded `hexastack-flow` dependency to `hexaflow>=0.3.0`, introducing dynamic step mapping (`@wf.map_step`), runtime collection fan-out, dependency inference, and Mermaid/ASCII DAG exporters.
* **Quality Suite Upgrade (`hexaqual>=0.4.0`)**: Upgraded workspace dev toolchain to `hexaqual[all]>=0.4.0`.
* **Unified Workspace Lockstep Versioning (v0.6.0)**: Synchronized version bump across root workspace and all 17 subpackages (`hexastack`, `hexastack_ai`, `hexastack_auth`, `hexastack_cli`, `hexastack_core`, `hexastack_cqrs`, `hexastack_db`, `hexastack_events`, `hexastack_fastapi`, `hexastack_flags`, `hexastack_flow`, `hexastack_graphql`, `hexastack_grpc`, `hexastack_logging`, `hexastack_mcp`, `hexastack_otel`, `hexastack_ui`).

## v0.5.0 (2026-09-14)

### Highlights & Features
* **Tooling Extraction & Modularization (`hexaqual`)**: Formally extracted internal `hexastack-tools` into the standalone [`hexaqual`](https://github.com/TheTrueSCU/hexaqual) quality, governance, and release engineering toolchain (`hexaqual[all]>=0.3.0`). Subsumed all legacy CLI entrypoints into unified, CQRS-dispatched commands (`hexaqual sanity`, `hexaqual parity`, `hexaqual mutate`, `hexaqual release`, `hexaqual gh`, `hexaqual statements`).
* **Workflow Engine Extraction & Integration (`hexaflow`)**: Extracted declarative DAG execution and orchestration primitives into the standalone [`hexaflow`](https://github.com/TheTrueSCU/hexaflow) engine (`hexaflow>=0.2.0`), powering `hexastack-flow` with durable saga orchestration, `TriggerRule.ALL_SUCCESS_OR_SKIPPED` skip propagation, and dynamic Typer CLI binding (`WorkflowCliBinder`).
* **Colocated Dynamic Fuzz Harnesses**: Relocated root fuzz harnesses into package test suites (`packages/hexastack_logging/tests/fuzz/test_fuzz_log_sanitizer.py` and `packages/hexastack_grpc/tests/fuzz/test_fuzz_proto_compiler.py`), supported by dynamic fuzz discovery in `hexaqual test fuzz`.
* **Full Architectural Test Parity**: Added dedicated hexagonal boundary tests (`test_hexagonal_boundaries.py`) across all 17 packages, including `hexastack_flow` and `hexastack_ui`, verified by `hexaqual parity architecture`.
* **Dynamic Package Boundary Verification**: Updated `tests/architecture/test_package_boundaries.py` with dynamic package discovery and validation across all workspace packages.
* **Unified Workspace Lockstep Versioning (v0.5.0)**: Synchronized version bump across root workspace and all 17 packages (`hexastack`, `hexastack_ai`, `hexastack_auth`, `hexastack_cli`, `hexastack_core`, `hexastack_cqrs`, `hexastack_db`, `hexastack_events`, `hexastack_fastapi`, `hexastack_flags`, `hexastack_flow`, `hexastack_graphql`, `hexastack_grpc`, `hexastack_logging`, `hexastack_mcp`, `hexastack_otel`, `hexastack_ui`).

## v0.4.0 (2026-09-10)

### Highlights & Features
* **Interactive DevTools & UI Presentation (`hexastack-ui`)**: Extracted NiceGUI reactive UI presentation primitives and the interactive DevTools dashboard from `hexastack-fastapi` into a dedicated presentation package (`hexastack-ui`) with standalone CSS styling and Biome code quality integration (Issue #100, PR #111).
* **Apache Kafka & Redpanda Event Bus (`hexastack-events`)**: Introduced high-throughput distributed event bus adapter supporting consumer group partition rebalancing, CloudEvents 1.0 framing, dead-letter routing, and graceful connection lifecycle management (Issue #75, PR #119).
* **AI Agent Long-Term Memory & Semantic CQRS Caching (`hexastack-ai`)**: Added vector database memory adapters (`VectorMemoryPort`, `AsyncVectorMemoryPort`, `InMemoryVectorMemoryAdapter`, `QdrantVectorMemoryAdapter`, and `PgVectorMemoryAdapter` bridge) alongside semantic CQRS query caching (`SemanticVectorCache`, `SemanticQueryCacheMiddleware`) with similarity thresholds, TTL expiration, and `hexastack[qdrant]` extra forwarding (Issue #78).
* **Command Aliases (`hs` / `HQ`)**: Added fast command-line aliases `hs` (equivalent to `hexastack`) and `HQ` (equivalent to `hexaqueue`) to streamline developer ergonomics.
* **Hypothesis Monorepo Profile**: Standardized monorepo test profile and headless subprocess isolation to ensure deterministic 92%+ coverage execution.
* **Static Asset Decoupling**: Extracted DevTools dashboard styling into standalone `devtools.css`, eliminating Python AST mutation noise.
* **Biome Code Quality Integration**: Added `biome-check` pre-commit hook targeting static CSS and web assets.

## v0.3.5 (2026-09-06)

### Security & Hardening
* **Zero-Dependency Native SQLite Cache (`hexastack-core`)**: Replaced `diskcache` with a native standard-library `sqlite3` and `json` serializer in `DiskCacheAdapter` and `AsyncDiskCacheAdapter`. Eliminates unsafe Python pickle deserialization vulnerability (CVE-2025-69872) and drops all external C/binary dependencies for disk-based caching.
* **Async File Lock Verification**: Hardened `AsyncFileLockAdapter.locked()` to query underlying filesystem lock state across concurrent worker threads.

### Developer Tooling & Diagrams (`hexastack-tools`)
* **GitHub Repository Diagnostics (`gh-repo`)**: Added `gh-repo` CLI tool to inspect GitHub repository visibility, actions permissions, branch protection environments, and configuration.
* **Pydeps Generation Fix**: Corrected keyword argument mapping in `pydeps-generate` (`output` / `format`) to write architecture SVGs directly into `docs/assets/pydeps/` without creating temporary or untracked `.svg` files in the repository root.

## v0.3.4 (2026-09-06)

### Tooling & Mutation Testing
* **Mutation Runner Cache Refresh**: Added `-r` / `--refresh` option to `mutmut-run` CLI to selectively purge cached mutants for a specific package or workspace before executing mutation testing runs.
* **Safe Mutation Rollback**: Hardened `_revert_bak_and_disk_mutations` in `hexastack-tools` to target only active mutated source files during test interruptions, safeguarding unstaged working tree changes.

### Bug Fixes & Tooling
* **CI & Parallel Test Execution**: Resolved `pytest-cov` / `pytest-xdist` conflict by decoupling dynamic coverage context from global configuration. Parallel test execution (`-n auto`) now runs across all workers cleanly without `DistCovError`.
* **Context-Aware Coverage**: Added `--with-context` option to `pytest-run` CLI to enable single-worker context recording (`--cov-context=test -n 0`) on demand for Test Impact Analysis (`pytest-impact`) and architectural boundary audits (`pytest-boundary-audit`).
* **Cognitive Complexity**: Refactored `show_file_mutants` in `hexastack-tools` (`mutmut.py`), reducing function complexity from 27 down to 8.

## v0.3.2 (2026-09-05)

### Bug Fixes & Improvements
* **Pydeps Generation**: Fixed empty file creation bug when invoking `pydeps` without a GUI display by setting `show=False, noshow=True`.
* **Mutmut Inspection Suite**: Added full unit test coverage and correlation verification for `show_file_mutants`, `show_summary`, and `--correlate-coverage`.

## v0.3.1 (2026-09-05)

### Highlights & Features
* **Test Impact Analysis (TIA)**: Added `pytest-impact` command to dynamically detect modified source lines from git diffs and execute only impacted test nodes.
* **Mutation-Coverage Correlation**: Added `--correlate-coverage` option to `mutmut-inspect` to map surviving mutant source lines directly to executing test functions.
* **Architectural Test Boundary Audit**: Added `pytest-boundary-audit` to ensure domain tests never inadvertently execute infrastructure/adapter layers.
* **Redundant Test Audit**: Added `pytest-redundancy-audit` to detect tests that contribute zero unique branch coverage across the suite.

## v0.3.0 (2026-09-04)

### Highlights & Features
* **HexaQueue Core Primitives**: Introduced partitioned streams and worker-leased task queue primitives in `hexastack-events` (Issue #74).
* **Hexagonal Boundary Enforcement**: Enforced pure hexagonal boundaries across all packages; migrated configurations to domain layer and decoupled adapter dependencies.
* **Universal Dependency & Extras Auditing**: Added `deps-audit` and `check-extras-parity` tools to enforce workspace-wide dependency integrity and umbrella package parity.
* **Workspace-Agnostic Developer Tooling**: Generalized `hexastack-tools` to discover packages dynamically in standalone single-package or multi-package monorepos (Issue #106).
* **Property-Based Fuzzing Suite**: Expanded Hypothesis property-based testing for `CircuitBreaker`, `StoragePort`, SSE/WebSocket bridges, and Prometheus metrics (Issue #99).

## v0.2.0 (2026-09-02)

### Highlights & Features
* **Distributed Event Bus & Messaging**: Added NATS JetStream adapter with durable consumer management, dead-letter queues, and `janus` async/sync queue bridge (Issue #25).
* **Distributed Coordination & HA**: Introduced `LeaderElectionPort` and `LockPort` distributed coordination primitives with Redis & Valkey implementations (Issue #59).
* **Rate Limiting & Protection**: Added `RateLimiterPort` and `slowapi`/`limits` integration for FastAPI route protection (Issue #58).
* **Two-Way CQRS Middleware**: Introduced `InOutMiddleware` template base class and migrated pipeline interceptors for bidirectional lifecycle wrapping (Issue #56).
* **Caching & Resilience**: Added Redis and Valkey `CachePort` & `AsyncCachePort` adapters (Issue #57), persistent `diskcache` L2 storage, and multi-process transactional outbox filelock (Issue #32).
* **Ultra-Fast Serialization & Retries**: Added `msgspec` JSON encoding/decoding and `stamina` exponential backoff resilience middleware (Issue #38).
* **Dogfooded Developer Tools (`hexastack-tools`)**: Added `gh-pr-examine`, `gh-code-scanning`, `codeql-scan`, `generate-usage-docs`, and automated monorepo release automation.

## v0.1.0 (2026-08-27)

### Highlights & Features
* **Modular Monorepo Architecture**: 15 cohesive, decoupled hexagonal architecture microservice packages (`core`, `cqrs`, `logging`, `fastapi`, `db`, `auth`, `events`, `ai`, `mcp`, `flags`, `graphql`, `grpc`, `otel`, `cli`, and `hexastack` umbrella).
* **Dual Execution Pipelines**: Pure sync and high-throughput `asyncio` execution flows across all ports and middleware with automatic sync/async bridging.
* **Pluggable Transports**: Built-in first-class adapters for FastAPI REST API, gRPC (Protobuf reflection), GraphQL (Strawberry), MCP AI Agent tools, and Event Buses (CloudEvents + Outbox).
* **Enterprise Security & Identity**: JWT & RBAC with OPA and OpenFGA policy evaluation, Argon2id password hashing, and SPIFFE/SPIRE workload attestation.
* **Multi-Backend Persistence**: Async SQLAlchemy 2.0 repository with transaction isolation, Unit of Work middleware, and in-memory vector embeddings with cosine similarity.
* **360° Quality & Verification Rigor**: 100% OpenSSF Best Practices Silver Badge, Hypothesis property-based fuzzing, 90%+ code coverage, import-linter boundary gates, mutation testing triage, and automated SPDX & CycloneDX SBOM generation.
