# Oda Room Backend

Backend for the Oda living room assistant: a Django REST Framework API backed exclusively by
Microsoft SQL Server. Read [CLAUDE.md](CLAUDE.md) and [docs/](docs/) for product scope,
architecture and the delivery backlog. Progress is tracked in [docs/PROGRESS.md](docs/PROGRESS.md).

> Status: S01 (bootstrap) merged; S04 (catalog models, admin, demo seed) implemented. The public
> catalog API is S05. The room assistant routes arrive in later slices (see
> [docs/08-DELIVERY.md](docs/08-DELIVERY.md)).

## Tested versions

| Component | Version |
|---|---|
| CPython | 3.12.10 (x64) |
| Django | 5.2.20 (5.2 LTS) |
| djangorestframework | 3.18.3 |
| mssql-django | 1.8.0 |
| pyodbc | 5.5.0 |
| django-environ | 0.14.0 |
| Microsoft ODBC Driver | 18 for SQL Server |
| SQL Server | target 2022 Developer; live connection not yet verified |
| Dev tools | pytest 9.2.0, pytest-django 4.14.0, pytest-cov 7.1.0, ruff 0.17.7, pip-tools 7.7.0 |
| Packaging (dev lock) | pip 26.3, setuptools 84.2.1, wheel 0.48.0 |

`mssql-django` is held below 2.0 on purpose: 2.0 makes `mssql-python` a hard dependency, a second
driver that is not part of the approved stack. 1.8.0 supports Django 5.2 with pyodbc only.

Exact transitive pins live in `requirements/base.txt` (runtime only) and `requirements/dev.txt`
(runtime + development tooling), compiled from the `.in` files with pip-tools 7.7.0.
`dev.txt` also pins the packaging tools pip-tools needs (`pip==26.3`, `setuptools`, `wheel`),
so a clean environment does not depend on preinstalled copies. Do not edit `.txt` files by hand.
Regenerate them with:

```powershell
.\.venv\Scripts\python.exe -m piptools compile --allow-unsafe --strip-extras requirements/base.in -o requirements/base.txt
.\.venv\Scripts\python.exe -m piptools compile --allow-unsafe --strip-extras requirements/dev.in -o requirements/dev.txt
```

`--allow-unsafe` is required: without it pip-tools omits pip and setuptools from the lock.

## Prerequisites (Windows)

- Python 3.12 x64. If `python` points to another version, call `py -3.12` explicitly.
- Git.
- SQL Server 2022 (Developer for local work), reachable over TCP or through SQL Browser for a
  named instance.
- Microsoft ODBC Driver 18 for SQL Server.

## Setup

PowerShell activation is not required. Call the venv interpreter directly:

```powershell
py -3.12 -m venv .venv
# Installs exactly the lock, including the pinned pip and setuptools (same as CI)
.\.venv\Scripts\python.exe -m pip install --no-deps -r requirements/dev.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -c "import pyodbc; print(pyodbc.drivers())"
Copy-Item .env.example .env   # only if .env does not exist yet; never overwrite it
```

Then fill in `.env` locally. Never commit it and never paste credentials into chats or issues.

## Database preparation (done by the database owner)

The application never creates logins or changes server configuration. Prepare these yourself:

1. An empty development database, for example `OdaDev`.
2. A login (or Windows identity) that can migrate `OdaDev`.
3. For integration tests, a **dedicated, disposable** test database. Its name must be exactly
   `test_<DB_NAME>` (for example `test_OdaDev`). Settings refuse to load otherwise, before any
   test database is created, so an unrelated or real database cannot be configured as the test
   target. Test runs create, migrate and drop it.
4. A separate **SQL login for integration tests** (`DB_TEST_USER` / `DB_TEST_PASSWORD`). It must
   differ from `DB_USER`. Give it only what the test run needs: permission to create a database
   (for example the `dbcreator` server role, or `CREATE ANY DATABASE`) so it can create, migrate
   and drop `test_<DB_NAME>`, and become owner of that database. Grant no access to `OdaDev` or any
   real data, and do not use `sysadmin` or other unrestricted administrative roles. Never reuse
   production credentials, and never point test settings at a server holding real user data.

### Development vs test credentials

| Purpose | Variables | Used by | Notes |
|---|---|---|---|
| Development | `DB_USER` / `DB_PASSWORD` | `config.settings.local` (runserver, migrate) | Both empty means Windows integrated auth |
| Integration tests | `DB_TEST_USER` / `DB_TEST_PASSWORD` | `config.settings.test` only | Required for `pytest -m sqlserver`; must differ from `DB_USER` |

Under test settings the development login is always removed. If the test login is missing,
integration tests stop with `ImproperlyConfigured` **before** the test database is provisioned;
there is no fallback to development credentials or to Windows auth. Partial test credentials (only
one of the two) fail at settings load. Unit tests need neither login and never connect.

Under `config.settings.test`, every database alias is pointed at `test_<DB_NAME>`, including
for management commands. So `manage.py ... --settings=config.settings.test` cannot reach
`DB_NAME` either.

## Environment variables

| Variable | Required | Notes |
|---|---|---|
| `DJANGO_SETTINGS_MODULE` | yes | `config.settings.local`, `config.settings.test` or `config.settings.production` |
| `DJANGO_SECRET_KEY` | yes | Long random value. Startup fails if blank. |
| `DJANGO_DEBUG` | no | Defaults to True in local, False elsewhere. Production refuses True. |
| `DJANGO_ALLOWED_HOSTS` | production | Comma-separated. Production refuses empty or `*`. |
| `DB_HOST` | yes | `localhost\SQLMAIN` for a named instance, or a host name. |
| `DB_PORT` | no | Leave empty for a named instance. Set only when you know the actual TCP port. |
| `DB_NAME` | yes | Development database. |
| `DB_TEST_NAME` | yes | Must be exactly `test_<DB_NAME>` (case-insensitive). Anything else fails at startup. |
| `DB_USER` / `DB_PASSWORD` | no | Development login. Both empty means Windows integrated auth (`Trusted_Connection=yes`). Both or neither. |
| `DB_TEST_USER` / `DB_TEST_PASSWORD` | integration tests | Isolated SQL login for `pytest -m sqlserver`. Both or neither. Must differ from `DB_USER`. Ignored by development settings. |
| `DB_DRIVER` | yes | `ODBC Driver 18 for SQL Server`. `manage.py check` fails if it is not installed. |
| `DB_TRUST_SERVER_CERTIFICATE` | no | Default False. True only for a local self-signed instance. Production refuses True. |
| `PRIVATE_MEDIA_ROOT`, `PHOTO_TTL_HOURS`, `ANALYSIS_TTL_HOURS`, `AI_*` | later | Reserved for upload, retention and AI slices. Not read yet. |

Connections always use `Encrypt=yes`. A named instance resolves through SQL Browser, so do not
assume port 1433.

## Run

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py migrate --plan     # inspect before applying
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

| Endpoint | Behavior |
|---|---|
| `GET /api/v1/health/live` | `200 {"status":"ok"}`, no dependency I/O |
| `GET /api/v1/health/ready` | `200 {"status":"ready"}` after `SELECT 1`, otherwise `503` with an English `message` and no internal details |

Readiness timing: login is bounded by `connection_timeout` (5 s) and the probe query by a
2-second, probe-only statement timeout (restored afterwards). No global query timeout is set, so
migrations and long operations are unaffected. If the driver reports a transient error,
mssql-django retries once after 1 s.

Routes have no trailing slash and are never redirected (`APPEND_SLASH = False`).

## Language policy

| Area | Language |
|---|---|
| System: Django Admin UI, field labels and help texts, buttons, validation messages, API error messages, logs, command output, code, comments, docs, database field names | **English**, `LANGUAGE_CODE = "en-us"`, Admin stays LTR |
| Catalog content: category names, product names, descriptions, colors and other customer-facing product text | **Arabic**, stored and returned exactly as entered |
| Internal identifiers: SKUs, slugs, furniture types, availability and style values, API JSON keys | **English** |

- Business logic uses only identifiers (UUIDs, slugs, SKUs, enum values), never display names.
- In Admin, Arabic content fields use `dir="auto"`, so each value is laid out by its first strong
  character without switching the interface to RTL. Product labels show the SKU first
  (`DEMO-SOFA-001 · كنبة …`), so mixed text keeps its visual order.
- The API (S05) uses English keys and error messages and returns catalog content unchanged.
- Customer-facing assistant text produced in later slices (summaries, recommendations,
  questions, warnings) is content, not system text, and stays Arabic.
- `Product.supplier` is an English identifier; Oda's own products use `oda`.
- No translation framework is used.

## Catalog read API (S05)

Public, read-only, no authentication. Slashless routes under `/api/v1`.

| Endpoint | Response |
|---|---|
| `GET /categories` | `200` array of active categories, ordered by name: `id`, `name`, `slug`, `productCount` (active products only) |
| `GET /products` | `200 {"count", "next", "previous", "results"}`; active products in active categories, ordered by SKU |
| `GET /products/{id}` | `200` product plus `categoryId` and `styles`; `404` when the ID is malformed, unknown, inactive or under an inactive category |

`/products` query parameters combine with AND; unknown parameters are ignored:

| Parameter | Rule | Invalid value |
|---|---|---|
| `category` | slug (`sofas`) or category UUID; a valid but unknown value returns an empty page | `400` |
| `maxPriceIls` | number >= 0, at most 2 decimal places; `priceIls <= maxPriceIls` | `400` |
| `page` | integer >= 1 (default 1) | `400`; beyond the last page `404` |
| `pageSize` | 1–50 (default 20) | `400` |

Product fields: `id` (string), `name`, `category` (category name), `description`, `imageUrl`
(string or null), `widthCm`, `depthCm`, `heightCm`, `priceIls`, `oldPriceIls` (number or null),
`colors` (array of strings), `availability` (`in_stock`, `made_to_order`, `out_of_stock`).
Prices are JSON numbers (`1850`, `1999.9`). Errors look like
`{"message": "Product not found.", "code": "not_found"}`; validation errors add
`"fields": {"maxPriceIls": ["..."]}`. No CORS headers are sent: the frontend must call through
a same-origin proxy (Vite `/api` → `http://127.0.0.1:8000`).

## Product catalog (S04)

The catalog (`apps/catalog`) is the only source of product names, prices, dimensions, colors and
availability. All of it is managed in Django Admin at `/admin/` (note the trailing slash):

```powershell
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

- **Stable identifiers.** Records use UUID primary keys. `Category.slug` and `Product.sku` are
  stable identifiers, read-only in Admin after creation. Names, descriptions, prices and
  everything else stay editable, and renaming never breaks relationships.
- **Colors and styles** are JSON lists (SQL Server `nvarchar(max)` with an `ISJSON` check). In
  Admin, enter colors as comma-separated text (`بيج، رمادي`) and pick styles with checkboxes.
- **Images** are public URLs only; leave the field empty to store NULL.
- **Deletion.** A category that still has products cannot be deleted (`PROTECT`). Deactivate it
  instead (`is_active`).
- **Integrity** is enforced by database CHECK constraints: dimensions > 0, price >= 0, old price
  empty or above price, valid availability, furniture type and seat count. `sku` and `slug` are
  unique; the OdaDev collation is case-insensitive, so they are unique ignoring case.

### Demo data

```powershell
.\.venv\Scripts\python.exe manage.py seed_catalog
```

- Creates 5 categories (`sofas`, `armchairs`, `tables`, `tv-units`, `storage`) and 4 products
  each (20 total). This is clearly marked demo data: SKUs start with `DEMO-`, descriptions end
  with "(بيانات تجريبية للعرض فقط)", and images are NULL. It does not represent real Oda stock.
- **Create-only and idempotent.** Records are matched by slug and SKU. Existing records,
  including edits made in Admin, are never updated or deleted, and unrelated records are
  untouched. Deleting a demo record and reseeding recreates only that record.
- **Production safety.** The command refuses to run with `DEBUG=False` unless you pass
  `--allow-non-debug`. Use that flag only for a disposable database, never production.

## Tests and quality checks

Test settings are selected per command, so nothing leaks into later `runserver` calls in the
same PowerShell session. Do not set `$env:DJANGO_SETTINGS_MODULE` for this.

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe manage.py check --settings=config.settings.test
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run --settings=config.settings.test
.\.venv\Scripts\python.exe -m pytest -q -m unit         # no database needed
.\.venv\Scripts\python.exe -m pytest -q -m sqlserver    # needs test_<DB_NAME> rights + DB_TEST_USER
```

pytest always runs with `config.settings.test`: `pyproject.toml` passes `--ds`, which outranks
any `DJANGO_SETTINGS_MODULE` left in the shell.

- `unit` tests never touch a database. When `.env` is absent, `config.settings.test` supplies
  placeholders pointing at a reserved `.invalid` host, so accidental DB access fails loudly. The
  engine is still SQL Server: there is no SQLite fallback anywhere.
- `sqlserver` tests create `DB_TEST_NAME` and apply migrations to it. Run them only against a
  disposable test database.
- Without a reachable server, `makemigrations --check` prints a connection warning while checking
  migration history. That warning is expected. The exit code still reflects missing migrations.

## Troubleshooting the connection

Diagnose each layer separately:

1. Driver: `python -c "import pyodbc; print(pyodbc.drivers())"` must list `DB_DRIVER`.
2. Reachability: the named instance needs SQL Browser running, or TCP enabled with a known port.
3. Certificate: a self-signed local instance needs `DB_TRUST_SERVER_CERTIFICATE=True` (local only).
4. Login: check the SQL login, or the Windows identity when `DB_USER` is empty.

## Continuous integration

`.github/workflows/backend.yml` runs on pushes to `feature/**` and on pull requests to `main`.
It installs ODBC Driver 18, installs exactly the lock with `--no-deps` (pinned pip, setuptools
and wheel included), then runs pip check, ruff, Django checks with `--settings=config.settings.test`,
the migration check and the unit tests. SQL Server integration in CI is slice S02.
