# Local database operations

This guide targets the existing PostgreSQL 16 `db` service in
[docker-compose.yml](../docker-compose.yml). Run the examples in **Bash inside
WSL/Linux**, starting at the repository root. They are not PowerShell commands.
Use the existing `backend/.venv`; no activation is required.

This is a runbook, not an instruction to execute every section. Service startup,
package installation, migrations, seeding, backup creation, restore and disposable
database cleanup have different effects. Execute only the operation authorized for
the intended local environment. Nothing here resets the development database.

## 1. Prerequisites and configuration

Required: Docker Engine with Compose, Python 3.12 with venv support, this checkout's
migration and seed files, and the pinned backend dependencies. For a **new machine
only**, after approving installation, use:

```bash
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt
backend/.venv/bin/python -m pip check
```

Skip environment creation/install on an already configured machine. Do not replace
an existing environment or upgrade dependencies just to run this guide.

Create a root `.env` from [.env.example](../.env.example) only if it does not already
exist. Edit it privately; do not overwrite an existing file. Configure:

| Variable | Purpose |
| --- | --- |
| `POSTGRES_PASSWORD` | Local PostgreSQL password used by Compose initialization. |
| `DATABASE_URL` | SQLAlchemy `postgresql+psycopg` URL for the same local credentials, database `restropilot`, host `127.0.0.1`, port `5432`. URL-encode special characters in credential components. |
| `OPENAI_API_KEY` | Optional; not needed for database operations or the health endpoint. |

The configured database and user are both `restropilot`. The named volume key is
`postgres_data`; Compose determines its actual project-prefixed volume name.
The published port is bound to localhost only.

Settings load the root `.env`; process environment variables take precedence.
Do not export an unrelated `DATABASE_URL` while working on development. Never
print the URL, enable shell tracing (`set -x`), paste passwords into command lines,
or share expanded Compose configuration. Keep `.env` and backups out of Git.

Changing `POSTGRES_PASSWORD` in `.env` does not change a password in an already
initialized PostgreSQL volume. Do not delete the volume to fix an authentication
mismatch. See the [PostgreSQL image initialization documentation](https://hub.docker.com/_/postgres).

## 2. Start and check the existing service

From the repository root:

```bash
docker --version
docker compose version
docker compose ps --all db
```

If the existing container is stopped, start it:

```bash
docker compose start db
```

On a new machine with no container, the following creates the service and persistent
volume and may download the image. Use it only for an authorized first setup:

```bash
docker compose up -d db
```

Check readiness; wait for `healthy` before continuing:

```bash
docker compose ps db
docker compose exec -T db pg_isready -U restropilot -d restropilot
```

Readiness is not proof that the application's TCP credentials work. The next check
uses application settings and a real connection. Container-side commands in this
guide use the image's local Unix-socket authentication. If that configuration has
changed and they fail, investigate it; do not relax authentication or expose a port.

## 3. Verify the application target and current state

Run this from `backend/`. It reads metadata, revision and row counts only and prints
no credentials. A new, unmigrated database may have no tables or revision yet.

```bash
.venv/bin/python -B - <<'PY'
import sys
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from app.core.config import get_settings
from app.models import Base

engine = None
try:
    url = make_url(get_settings().database_url)
    assert url.drivername == "postgresql+psycopg"
    assert url.host in {"localhost", "127.0.0.1", "::1"}
    assert (url.port or 5432) == 5432 and url.database == "restropilot"
    engine = create_engine(url, connect_args={"connect_timeout": 5}, hide_parameters=True)
    with engine.connect() as connection:
        inspector = inspect(connection)
        tables = set(inspector.get_table_names())
        unexpected = tables - set(Base.metadata.tables) - {"alembic_version"}
        assert not unexpected, "Unexpected public tables; stop and investigate"
        revisions = list(connection.execute(text("SELECT version_num FROM alembic_version")).scalars()) if "alembic_version" in tables else []
        print("Local application connection: successful")
        print("Revision:", revisions or "base/no revision")
        for table in Base.metadata.sorted_tables:
            if table.name in tables:
                count = connection.scalar(text(f'SELECT count(*) FROM "{table.name}"'))
                print(table.name, count)
            else:
                print(table.name, "absent")
except Exception as exc:
    print("Preflight stopped:", type(exc).__name__)
    sys.exit(1)
finally:
    if engine is not None:
        engine.dispose()
PY
```

Also inspect the migration files and graph from `backend/`:

```bash
.venv/bin/python -B -m alembic heads
.venv/bin/python -B -m alembic history
.venv/bin/python -B -m alembic current
```

`current` connects to the database. At this checkpoint the single head is
`21719c1643d3`. Stop on a conflicting revision, missing migration file, unexpected
tables, or partial application schema. Do not use `stamp`, regenerate the initial
migration, or manually add/drop tables to hide a mismatch. Command failures may
include connection details; sanitize output before sharing it.

## 4. Initialize an authorized empty development database

Only after target verification confirms base/no revision and no application tables,
review the [initial migration](../backend/alembic/versions/21719c1643d3_create_initial_schema.py)
and run from `backend/`:

```bash
.venv/bin/python -B -m alembic upgrade head
.venv/bin/python -B -m alembic current
../.venv/bin/python -B -m app.seed_takeaway
```

**Default dataset: the replayed takeaway history.** It loads 2 restaurants and
33,055 orders ending Sat 2026-12-05; prerequisites, counts and checks are in
[SEEDING.md](../backend/SEEDING.md#replayed-takeaway-history-default-local-dataset).
It needs empty tables, so use a fresh database. `scripts/setup_takeaway_demo.py` does
all of this, plus the ML outputs, in one command.

The rest of this section describes the older synthetic seed, which is now the
backend test fixture. Load it by hand only to reproduce a backend test locally
(`.venv/bin/python -B -m app.seed`, twice). Expected: the current head revision,
21 synthetic records inserted on the first seed, and no changes on the repeat. If already at the expected head, do not reset
anything; verify the existing schema/data and seed only when demo insertion is
intended. The seed refuses partial, altered or unrelated data.

Expected current demo counts:

| Table | Rows |
| --- | ---: |
| restaurants | 1 |
| users | 1 |
| menu_items | 2 |
| ingredients | 3 |
| recipe_items | 4 |
| inventory | 3 |
| orders | 2 |
| order_items | 3 |
| expenses | 2 |

`alembic_version` has one revision row in addition to these 21 application records.
Verify keys, checks, uniqueness, nullability, defaults and numeric precision against
[the schema reference](database-schema.md). All links must stay within the same
restaurant. Each seeded order has items; the completed order totals USD 27.00 and
the two expenses total USD 115.50. These are demo checks, not implemented reporting
APIs. See [seed behavior and tests](../backend/SEEDING.md).

## 5. Back up the development database

Use the PostgreSQL 16 client inside the existing container. For a comparison with
recorded row counts, pause application writers first and record the revision/counts
using section 3. Keep backups outside the repository with private permissions.
This creates a custom-format archive of the database, including schema, data,
sequence state and Alembic revision. It is not a cluster/role or `.env` backup.
[PostgreSQL 16 pg_dump reference](https://www.postgresql.org/docs/16/app-pgdump.html).

Run from the repository root. The subshell stops on errors and refuses to overwrite
an existing output file:

```bash
(
    set -euo pipefail
    set -o noclobber
    umask 077
    backup_dir="$HOME/.local/share/restropilot/backups"
    mkdir -p "$backup_dir"
    backup_file="$backup_dir/restropilot_$(date -u +%Y%m%dT%H%M%S)_${RANDOM}.dump"
    docker compose exec -T db pg_dump -U restropilot -d restropilot --format=custom > "$backup_file"
    test -s "$backup_file"
    docker compose exec -T db pg_restore --list < "$backup_file" > /dev/null
    sha256sum "$backup_file" > "${backup_file}.sha256"
    printf 'Archive created: %s\n' "$backup_file"
)
```

If this fails, treat any resulting file as incomplete; do not restore it. Listing
an archive and checking its checksum are integrity checks, not proof of recoverability.
Restore into an isolated database before calling a backup verified. Use only trusted
project backups, since restored SQL can execute database code.

## 6. Verify a backup by restoring into a new disposable database

This procedure never restores over `restropilot`. Do not run Alembic or seed first:
the archive already contains the schema and data. From the repository root, provide
the absolute path to a successful backup from section 5:

```bash
(
    set -euo pipefail
    read -r -p 'Absolute backup path: ' backup_file
    test -f "$backup_file"
    sha256sum -c "${backup_file}.sha256"
    restore_db="restropilot_restore_$(backend/.venv/bin/python -B -c 'import uuid; print(uuid.uuid4().hex[:12])')"
    [[ "$restore_db" =~ ^restropilot_restore_[a-f0-9]{12}$ ]]
    docker compose exec -T db createdb -U restropilot --maintenance-db=postgres --template=template0 "$restore_db"
    # Install cleanup only after this invocation successfully created the target.
    trap 'docker compose exec -T db dropdb -U restropilot --maintenance-db=postgres "$restore_db"' EXIT
    docker compose exec -T db pg_restore -U restropilot --dbname="$restore_db" --single-transaction --exit-on-error --no-owner --no-privileges < "$backup_file"
    docker compose exec -T db psql -X -U restropilot -d "$restore_db" -v ON_ERROR_STOP=1 -c 'SELECT version_num FROM alembic_version;' -c '\dt public.*'
    printf 'Disposable restore target: %s\n' "$restore_db"
    read -r -p 'Inspect schema/data in a second terminal, then press Enter to remove this disposable database: ' _review_done
)
```

While paused, use the displayed disposable name with container-side `psql` to check
exact counts and linked records against the source/backup checkpoint. For example,
`SELECT count(*) FROM restaurants;` should match the recorded source count. Inspect
keys/defaults/types with `\d+ public.restaurants` and the other eight tables. For the
current demo, use the counts and values in section 4. Later backups may contain more
data or a different revision; compare with their recorded source state instead.
Only then record restore verification as passed.

`--no-owner --no-privileges` makes this a local schema/data restore test rather than
an ownership/permissions recovery test. `--single-transaction` rolls back a failed
restore. Neither `--clean` nor `--create` is used, so the archive cannot select or
replace the original database through those options.
[PostgreSQL 16 pg_restore reference](https://www.postgresql.org/docs/16/app-pgrestore.html).

Cleanup targets only the new database created by this invocation. If cleanup fails
because a connection remains open, close that connection and investigate; do not
force-drop other databases. Restoring or replacing development itself requires a
separate approved recovery plan and is intentionally not provided here.

## 7. Recreate the demo from migrations plus seed, preserving development

A clean rebuild proves code-based reproducibility; it does not restore later user
changes. This example creates a new database, uses a process-only URL override,
verifies the revision/counts and repeat-seed behavior, then removes its own target.
The existing `.env`, development data and persistent Docker volume are untouched.
Run from the repository root:

```bash
(
    set -euo pipefail
    scratch_db="restropilot_rebuild_$(backend/.venv/bin/python -B -c 'import uuid; print(uuid.uuid4().hex[:12])')"
    [[ "$scratch_db" =~ ^restropilot_rebuild_[a-f0-9]{12}$ ]]
    export RESTROPILOT_SCRATCH_DB="$scratch_db"
    docker compose exec -T db createdb -U restropilot --maintenance-db=postgres --template=template0 "$scratch_db"
    trap 'docker compose exec -T db dropdb -U restropilot --maintenance-db=postgres "$scratch_db"' EXIT
    (
        cd backend
        .venv/bin/python -B - <<'PY'
import os
import re
import subprocess
import sys
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from app.core.config import get_settings
from app.models import Base

engine = None
try:
    name = os.environ["RESTROPILOT_SCRATCH_DB"]
    assert re.fullmatch(r"restropilot_rebuild_[a-f0-9]{12}", name)
    source = make_url(get_settings().database_url)
    assert source.drivername == "postgresql+psycopg"
    assert source.host in {"localhost", "127.0.0.1", "::1"}
    assert (source.port or 5432) == 5432 and source.database == "restropilot"
    target = source.set(database=name)
    env = dict(os.environ)
    env["DATABASE_URL"] = target.render_as_string(hide_password=False)
    env["PGCONNECT_TIMEOUT"] = "5"
    engine = create_engine(target, connect_args={"connect_timeout": 5}, hide_parameters=True)
    with engine.connect() as connection:
        assert not inspect(connection).get_table_names()
    for module, args in [("alembic", ["upgrade", "head"]), ("app.seed", [])]:
        result = subprocess.run([sys.executable, "-B", "-m", module, *args], env=env, capture_output=True, text=True, timeout=60)
        if result.returncode:
            raise RuntimeError("Command failed; inspect locally without sharing secrets")
    def snapshot():
        with engine.connect() as connection:
            assert set(inspect(connection).get_table_names()) == set(Base.metadata.tables) | {"alembic_version"}
            assert list(connection.execute(text("SELECT version_num FROM alembic_version")).scalars()) == ["21719c1643d3"]
            return {table.name: list(connection.execute(table.select().order_by(table.c.id)).tuples()) for table in Base.metadata.sorted_tables}
    before = snapshot()
    expected = {"restaurants": 1, "users": 1, "menu_items": 2, "ingredients": 3, "recipe_items": 4, "inventory": 3, "orders": 2, "order_items": 3, "expenses": 2}
    assert {table: len(rows) for table, rows in before.items()} == expected
    repeat = subprocess.run([sys.executable, "-B", "-m", "app.seed"], env=env, capture_output=True, text=True, timeout=60)
    assert repeat.returncode == 0 and snapshot() == before
    print("Rebuild passed: revision 21719c1643d3; nine tables; 21 records; repeat unchanged.")
except Exception as exc:
    print("Rebuild stopped:", type(exc).__name__)
    sys.exit(1)
finally:
    if engine is not None:
        engine.dispose()
PY
    )
)
```

For full reproducibility evidence, also compare the schema with
[database-schema.md](database-schema.md) and the linked values with the development
checkpoint. Generated IDs can differ; compare records by their meaning and parent
links. Record the result before closing the task. Do not use `docker compose down -v`,
volume deletion or `alembic downgrade base` as a substitute for a safe rebuild.

## 8. Tests, shutdown and troubleshooting

From `backend/`, the health test is database-free:

```bash
.venv/bin/python -B -m pytest -p no:cacheprovider tests/test_health.py -v
```

The full suite uses `RESTROPILOT_TEST_DATABASE_URL` for seed tests. It must point to
a separate local `restropilot_seed_test_<suffix>` database with the migration applied
and empty application tables. Do not seed that test database beforehand and do not
point it at development. Without this variable the six seed tests skip. Follow the
[test guide](../backend/SEEDING.md); skipped tests are not passing integration tests.

To stop the service without deleting its data, from the repository root:

```bash
docker compose stop db
```

- **Docker unavailable:** restore Docker/WSL availability; do not reset the volume.
- **Port occupied:** identify the service using port 5432 before changing configuration.
- **Authentication error:** check root `.env`, URL encoding and the initialized
  volume's credentials privately. A healthy container alone does not prove login.
- **Revision/schema mismatch:** stop and inspect history/models; do not stamp or regenerate.
- **Seed refuses existing data:** preserve it. Use a new disposable demo database.
- **Backup/restore error:** keep development unchanged; an archive is unverified
  until an isolated restore and data comparison pass.

## Verification record

**Local backup/restore verification: passed (2026-09-20 UTC).**

The recovery test used the existing local PostgreSQL 16 service and the development
database at revision `21719c1643d3`. A read-only preflight confirmed exactly the 21
unchanged synthetic seed records across nine application tables, with no additional
user schemas, tables, views, foreign tables or large objects. The application TCP
connection and Compose commands were confirmed to reach the same PostgreSQL server.

| Check | Verified result |
| --- | --- |
| Backup | Custom-format archive created outside the repository; nonempty, readable with `pg_restore --list`, and SHA-256 verification passed. |
| Restore | Archive restored into a newly created empty disposable database using `--single-transaction --exit-on-error --no-owner --no-privileges`. No migrations or seed were applied to the restore target. |
| Revision and tables | `21719c1643d3`; all nine application tables plus `alembic_version` recovered. |
| Schema | Column types, numeric precision, nullability, defaults, primary/foreign keys, uniqueness, check constraints and indexes matched semantically. |
| Data | Every field value and ID in all 21 application records matched the source. |
| Sequences | Definitions and `last_value` / `is_called` states matched for all nine ID sequences. |
| Preservation | Development revision, schema, rows and sequence state were unchanged; repository files were unchanged by the recovery test. |
| Cleanup | Disposable restore databases were removed; absence of the final verification target was checked. The backup and checksum were retained. |

### PostgreSQL check-expression normalization

The first schema comparison detected different text for `ck_orders_status`:
PostgreSQL represented the source as a cast of the entire allowed-value array to
`text[]`, and the restored version as casts of each array element to `text`.

This was investigated rather than ignored. Both expressions were evaluated with
`open`, `completed`, `cancelled`, invalid values, case/whitespace variants, an empty
string and `NULL`. Results matched. A `NULL` predicate result does not permit a
null stored status because the column separately has `NOT NULL`. After accounting
only for this verified expression equivalence, all other schema metadata matched.
No constraint, model or migration was changed to make the comparison pass.

### Retained local artifact

The verified archive is stored outside Git under the WSL user's backup directory:

- Directory: `$HOME/.local/share/restropilot/backups/`.
- Archive: `restropilot_20260920T064107_2bfbc711193d.dump`.
- Checksum: the same filename with `.sha256` appended.
- Archive size: 29,751 bytes; archive permissions: `0600`.

This is a historical verification record, not a guarantee that the local artifact
still exists or that a later database state is backed up. Check archive availability
and checksum before reuse. Do not copy the archive or credentials into the repository.

### Scope of the result

This proves local schema/data/sequence recovery for the tested synthetic checkpoint.
It does not test cluster roles, ownership or ACL recovery, production recovery,
point-in-time recovery, or restoration over an existing populated database. It does
not establish CI, review/merge completion, API integration or the team milestone.

The separate migrations-plus-seed workflow and repeatability were also previously
verified in disposable databases. This documentation update records those completed
checks; it did not rerun database operations or application tests.
