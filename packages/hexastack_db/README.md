![hexastack-db](../../docs/assets/static/logos/packages/hexastack_db.png)

# hexastack-db

> SQLAlchemy 2.0+ persistence layer, generic repositories, Unit of Work, declarative mixins, and Alembic migrations for Hexastack.

[![PyPI: hexastack-db](https://img.shields.io/pypi/v/hexastack-db.svg)](https://pypi.org/project/hexastack-db/)
[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![Coverage](https://codecov.io/github/TheTrueSCU/hexastack/graph/badge.svg?component=hexastack_db)](https://codecov.io/github/TheTrueSCU/hexastack)
[![Part of Hexastack](https://img.shields.io/badge/part%20of-hexastack-blueviolet.svg)](https://dopplereffect.us/hexastack/)
[![Governed by Hexaqual](https://img.shields.io/badge/governed%20by-hexaqual-10b981.svg)](https://dopplereffect.us/hexaqual/)
[![Tested on Hexaqueue](https://img.shields.io/badge/tested%20on-hexaqueue-blue.svg)](https://dopplereffect.us/hexaqueue/)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](../../LICENSE)

> Part of the [**Hexastack Framework**](https://dopplereffect.us/hexastack/) · Governed by [**Hexaqual**](https://dopplereffect.us/hexaqual/).
---

## 1. Overview & Capabilities

`hexastack-db` provides a robust, decoupled database layer supporting both synchronous and asynchronous workflows:

- **Generic Repositories**: `SqlAlchemyRepository[T, ID]` and `AsyncSqlAlchemyRepository[T, ID]` implementing `Repository[E, ID]` and `AsyncRepository[E, ID]`.
- **Unit of Work**: `SqlAlchemyUnitOfWork` and `AsyncSqlAlchemyUnitOfWork` providing contextual transaction boundaries (`commit()`, `rollback()`).
- **Declarative Base & Mixins**:
  - `HexastackBase`: Shared `DeclarativeBase` for unified metadata management across applications and migration autogen.
  - `UuidPrimaryKeyMixin`: Portable Python-side `uuid4()` stored as a 36-character string primary key.
  - `TimestampMixin`: Automatic UTC `created_at` and `updated_at` timestamps.
- **Alembic Migration Engine**: Programmatic migration execution (`upgrade`, `downgrade`, `revision`, `current`, `history`, `stamp`) and CLI integration without requiring manual `alembic.ini` authoring.
- **Auto Table Creation**: Schema discovery and `create_all()` execution on bootstrap via `register_metadata()`.
- **Columnar Data Contracts**: Declarative `DataContract` / `FieldContract` schema verification and compatibility diffing (`STRICT`, `FORWARD`, `BACKWARD`) via `ColumnarContractValidator` (uses `pandera.polars` via `optional_dependency()` when installed, with a native vectorized Polars/Arrow fallback) and Hypothesis strategy synthesis (`synthesize_polars_strategy`).

---

## 2. Package Anatomy & Key Components

```
hexastack_db/
├── domain/          # DatabaseError, EntityNotFoundError, UniqueConstraintViolationError
├── adapters/        # SqlAlchemyRepository, AsyncSqlAlchemyRepository, SqlAlchemyUnitOfWork, AsyncSqlAlchemyUnitOfWork
└── infra/
    ├── bootstrap.py # DatabaseBootstrapper (order=15)
    ├── config.py    # HexastackDatabaseConfig
    ├── engine.py    # Engine and sessionmaker factory functions
    ├── mixins.py    # HexastackBase, UuidPrimaryKeyMixin, TimestampMixin
    ├── migrations.py# Alembic migration helpers
    └── registries/  # metadata.py (register_metadata, get_registered_metadata)
```

### Key Exports

| Category | Exports |
|---|---|
| **Bootstrap** | `DatabaseBootstrapper` (order=15), `HexastackDatabaseConfig` |
| **Migrations** | `init_migrations`, `get_alembic_config`, `run_upgrade`, `run_downgrade`, `run_revision`, `run_current`, `run_history`, `stamp` |
| **Mixins & Base** | `HexastackBase`, `UuidPrimaryKeyMixin`, `TimestampMixin` |
| **Registries** | `register_metadata`, `get_registered_metadata`, `clear_metadata_registry` |
| **Data Contracts** | `DataContract`, `FieldContract`, `CompatibilityMode`, `check_contract_compatibility`, `DataContractValidatorPort`, `ColumnarContractValidator`, `synthesize_polars_strategy` |
| **Repositories** | `SqlAlchemyRepository`, `AsyncSqlAlchemyRepository` |
| **Unit of Work** | `SqlAlchemyUnitOfWork`, `AsyncSqlAlchemyUnitOfWork` |

---

## 3. Monorepo & Sibling Relationships

```mermaid
graph TD
    subgraph SiblingConsumers ["Sibling Consumers"]
        CQRS["hexastack-cqrs (UnitOfWorkMiddleware)"]
        FASTAPI["hexastack-fastapi (DbSessionMiddleware)"]
        CLI["hexastack (hexastack db <cmd>)"]
    end

    subgraph DatabasePackage ["hexastack-db"]
        BOOT["DatabaseBootstrapper (order=15)"]
        UOW["SqlAlchemyUnitOfWork / AsyncSqlAlchemyUnitOfWork"]
        ENG["Engine & sessionmaker"]
        MIGR["Alembic Migration Engine"]
    end

    subgraph CoreContracts ["hexastack-core"]
        UOW_PORT["UnitOfWorkPort"]
        REPO_PORT["RepositoryPort"]
    end

    BOOT --> UOW
    BOOT --> ENG
    UOW -->|implements| UOW_PORT

    CQRS -. consumes UnitOfWorkPort from DI .-> UOW
    FASTAPI -. consumes sessionmaker from DI .-> ENG
    CLI -. invokes migration helpers .-> MIGR
```

### Explicit Dependencies (Direct)
- `hexastack-core`: Core ports (`UnitOfWorkPort`, `Repository`), exception types, and DI container.
- `sqlalchemy>=2.0.38`: Core ORM and SQL toolkit.

### Implied / Behavioral Relationships (DI-Mediated)
- **Unit of Work Binding**: Binds `UnitOfWorkPort` into the DI container at `order=15` (before CQRS `order=20`), allowing `UnitOfWorkMiddleware` to manage transactions automatically.
- **Session Injection**: Injects `sessionmaker` / `async_sessionmaker` into DI, which `hexastack-fastapi` resolves in `DbSessionMiddleware` without requiring a direct package dependency.
- **Migration CLI Integration**: The `hexastack` umbrella package exposes CLI subcommands (`hexastack db init/migrate/revision/...`) backed by `hexastack_db.infra.migrations`.

### Optional Integrations (Extras)
- `[sqlite]`: Installs `aiosqlite>=0.20.0` for async SQLite support.
- `[postgresql]`: Installs `asyncpg>=0.30.0` and `psycopg[binary]>=3.2.0`.
- `[pgvector]`: Installs `pgvector>=0.3.0` and PostgreSQL drivers for VectorStorePort support.
- `[migrations]`: Installs `alembic>=1.13.0` for migration commands and autogeneration.
- `[all]`: Installs all drivers, pgvector, and Alembic.

---

## 4. Installation

```bash
# Standalone install with SQLite async support
pip install "hexastack-db[sqlite]"

# Standalone with PostgreSQL and Alembic migrations
pip install "hexastack-db[postgresql,migrations]"

# With PostgreSQL vector search (pgvector)
pip install "hexastack-db[pgvector]"

# Via umbrella package
pip install "hexastack[db]"
```

---

## 5. Configuration Reference

```toml
[hexastack.db]
# Global Settings
url = "sqlite:///app.db" # "postgresql+asyncpg://user:pass@localhost:5432/dbname"
async_mode = false # Set to true for async engine & sessions
auto_create_tables = false # Runs create_all() on registered metadata at bootstrap
echo = false # Enables raw SQLAlchemy SQL logging
pool_size = 5
max_overflow = 10
pool_timeout = 30
pool_recycle = 1800

# SQLite-Specific Dialect Settings
[hexastack.db.sqlite]
foreign_keys = true # PRAGMA foreign_keys = ON
journal_mode = "WAL" # PRAGMA journal_mode = WAL
busy_timeout_ms = 5000 # PRAGMA busy_timeout = 5000
synchronous = "NORMAL"

# PostgreSQL-Specific Dialect Settings
[hexastack.db.postgres]
search_path = "public"
ssl_mode = "require"
server_side_cursors = false

# PostgreSQL pgvector Configuration
[hexastack.db.vector]
enabled = false # Auto-binds VectorStorePort in DI container
table_name = "hexastack_vectors"
dimension = 1536
distance_strategy = "cosine" # "cosine", "l2", "inner_product"
index_type = "hnsw" # "hnsw", "ivfflat", "none"
m = 16
ef_construction = 64
```

---

## 6. Quickstart Example

```python
from sqlalchemy.orm import Mapped, mapped_column
from hexastack_core.infra.bootstrap import bootstrap
from hexastack_core.ports.unit_of_work import UnitOfWorkPort
from hexastack_db.utils.mixins import HexastackBase, UuidPrimaryKeyMixin, TimestampMixin
from hexastack_db.infra.registries.metadata import register_metadata
from hexastack_db.adapters.repository import SqlAlchemyRepository


# 1. Define Model
class UserRecord(UuidPrimaryKeyMixin, TimestampMixin, HexastackBase):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(unique=True)


register_metadata(HexastackBase.metadata)

# 2. Bootstrap using [hexastack.db] settings from TOML configuration
runtime = bootstrap(config_path="pyproject.toml")

# 3. Use Unit of Work and Repository
uow = runtime.container.resolve(UnitOfWorkPort)
with uow:
    repo = SqlAlchemyRepository(session=uow.session, model_cls=UserRecord)
    user = UserRecord(email="alice@hexastack.dev")
    repo.add(user)
    uow.commit()

print(f"Created user {user.id} at {user.created_at}")
```

---

## 7. Distributed Analytics via `hexaqueue-executors`

`DistributedAnalyticsAdapter` implements `PolarsProjectionPort` by delegating SQL queries to `hexaqueue_executors.HexaqueueDuckDBExecutor` (loaded lazily via `require_dependency`). CQRS query handlers stay unchanged whether running locally or across a Hexaqueue cluster:

```python
from hexastack_db.adapters import DistributedAnalyticsAdapter

adapter = DistributedAnalyticsAdapter(
    cluster_url="http://localhost:8000",
    sources=["part-0.parquet", "part-1.parquet"],
    partitions=2,
)

df = adapter.execute_polars("SELECT region, SUM(amount) AS total FROM read_parquet(?) GROUP BY region")
table = adapter.execute_arrow("SELECT region, SUM(amount) AS total FROM read_parquet(?) GROUP BY region")
export = adapter.export("SELECT region, SUM(amount) AS total FROM read_parquet(?) GROUP BY region", format="arrow_ipc")
```

Install the optional executor dependency alongside analytics extras:

```bash
pip install "hexastack-db[analytics]" "hexaqueue-executors[duckdb]"
```
