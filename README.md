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
| google-genai | 3.12.0 (optional Gemini vision, S13) |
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
| `PRIVATE_MEDIA_ROOT` | no | Private photo directory, default `private_media` (relative to the repo root, git-ignored). Never served by URL. |
| `PHOTO_TTL_HOURS` / `ANALYSIS_TTL_HOURS` | no | Retention, default 24 each. Expired items are unreachable at once and deleted by `purge_expired`. |
| `PHOTO_MAX_FILE_BYTES` / `PHOTO_MAX_REQUEST_BYTES` / `PHOTO_MAX_PIXELS` | no | Defaults 8 MiB per file, 40 MiB per request, 24 megapixels per image. |
| `GUEST_COOKIE_TTL_HOURS` / `GUEST_COOKIE_SECURE` | no | Guest cookie lifetime (default 24, refreshed on each call) and Secure flag (default False; production forces True). |
| `GUEST_TRUSTED_ORIGINS` | no | Comma-separated Origins allowed to POST to the Room Assistant. Default `http://localhost:5173,http://127.0.0.1:5173`. Add LAN origins for phone testing. |
| `AI_ENABLED` / `AI_PROVIDER` / `AI_MODEL` / `GEMINI_API_KEY` | no | Optional Gemini vision (S13). Off unless `AI_ENABLED=True`, `AI_PROVIDER=gemini`, a model and a key are all set; no paid fallback. The key stays in the local `.env` only. |
| `AI_TIMEOUT_SECONDS` / `AI_MAX_IMAGES` / `AI_IMAGE_MAX_SIDE` / `AI_MAX_OUTPUT_TOKENS` | no | Defaults 30 s (one attempt, no retries), 3 photos per request, 1024 px longest side, 4096 output tokens. |
| `AI_GUEST_HOURLY_LIMIT` / `AI_DAILY_LIMIT` | no | Provider requests per guest per hour (default 5) and in total per day (default 200). Set to 0 to block all calls. |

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
- The API uses English keys and error messages and returns catalog content unchanged.
- Customer-facing assistant text (summaries, recommendations, questions, warnings) is content,
  not system text, and is Arabic.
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

## Room Assistant API (S07–S13)

Three synchronous, slashless `POST` routes under `/api/v1`, matching the live frontend
`src/api/types.ts`. Optional visual analysis (S13) runs once at creation, only when Gemini is
configured and the request carries `"aiConsent": true` (default false; current frontend never
sends it). It adds Arabic observations, detected items and up to 3 questions; it never changes
measurements, coordinates, prices or products. Without it the summary and warnings say why
(no consent, disabled, limit reached, or the provider failed). The confirm step runs a deterministic layout
engine (`apps/analyses/domain/layout.py`) on the confirmed information and
matches active catalog products (`apps/analyses/domain/matching.py`): every
suggestion is placed in the same proposed layout and the combined price stays
within the budget.

| Endpoint | Request | Success |
|---|---|---|
| `POST /uploads/photos` | `multipart/form-data`, field `photos` repeated 1–8 times | `201 {"photoIds": ["<uuid>", ...]}` in upload order |
| `POST /room-analyses` | JSON `RoomRequest` | `201` `Understanding` (`analysisId`, `summary`, `detectedItems` (always `[]` in rules mode), `questions`) |
| `POST /room-analyses/{analysisId}/confirm` | JSON `ConfirmRequest` | `200` `RoomResult` (proposedPlan with calculated item coordinates, currentPlan = room outline and openings only, comparison with unknown current values, up to 3 catalog `suggestions` drawn in the plan as `kind: "new"` items with `productId`, Arabic recommendations and warnings) |

**Guest ownership.** The first upload sets `oda_guest`: a signed random token, `HttpOnly`,
`SameSite=Lax`, `Path=/api/v1/`, 24 h, refreshed on each successful call. Only a keyed digest
is stored (`owner_digest`). Photos and analyses of another guest, expired ones and unknown ones
are indistinguishable: `400` for `photoIds`, `404` for an analysis.

**Origin check (CSRF defence).** Every Room Assistant `POST` must send an `Origin` listed in
`GUEST_TRUSTED_ORIGINS`; a missing, `null` or unknown Origin, or `Sec-Fetch-Site: cross-site`,
is `403`. Browsers send it automatically; Postman and curl must add it.

**Uploads.** The content decides the format (JPEG, PNG, WebP; names and declared types are
ignored). Each file is fully decoded, rotated upright from EXIF and re-encoded without metadata.
Empty, corrupted, truncated, animated, unsupported or oversized files reject the whole batch
before anything is written; if storing fails, files already written are removed. Files are saved
under random names in `PRIVATE_MEDIA_ROOT/photos/`; paths are never returned.

**Validation highlights.** Unknown keys, string booleans and string numbers are rejected.
Rectangle only; length and width 150–2000 cm; height null or 200–600; at least one door;
openings must fit their wall (top/bottom = `lengthCm`, left/right = `widthCm`) and must not
overlap on a wall (touching is fine); IDs unique per list; `dimsUnknown: true` requires both
sizes null, otherwise both > 0 (≤ 1000); budget null exactly when `noBudget`. Fractional
centimetres are accepted (the UI number inputs allow them).

**Questions** (stable IDs, Arabic text): `q-width-{id}` / `q-depth-{id}` for unknown sizes,
`q-wall-{id}` for pieces the user keeps in place, `q-window` when no window was entered,
`q-fixed-wall-{id}` for fixed elements without a wall, `q-height` when tall storage matters,
and one goal question (`q-seats`, `q-tv-wall` or `q-storage`). At most 12. Answers may be
omitted; numbers accept Arabic digits; choices must be one of the issued options.

**Confirm lifecycle.** `analyzing → waiting_confirmation → generating → completed` (or
`failed`). Claims and completion are conditional updates with a 30 s lease. The same
confirmation again returns the saved result; different answers on a completed analysis are
`409`; a confirmation in progress is `409` with `Retry-After: 2`.

Errors: `{"message", "code"}` plus `"fields"` with dotted paths for validation, e.g.
`{"message": "Invalid room.openings.0: The opening extends past the end of the bottom wall (490 cm > 450 cm).", "code": "invalid", "fields": {"room.openings.0": ["..."]}}`.
Other codes: `403` origin, `404` analysis, `409` conflict, `413` upload too large, `415` wrong
content type.

### Postman

1. Run `manage.py runserver 127.0.0.1:8000`. In Postman keep cookies enabled (default jar).
2. On every request add the header `Origin: http://localhost:5173`.
3. `POST http://127.0.0.1:8000/api/v1/uploads/photos`, Body → form-data, key `photos` (type
   File), add 1–8 rows with the same key. Save `photoIds` (Tests tab:
   `pm.environment.set("photoIds", JSON.stringify(pm.response.json().photoIds))`).
4. `POST /api/v1/room-analyses`, Body → raw JSON, a `RoomRequest` whose `photoIds` are the IDs
   above (e.g. `"photoIds": {{photoIds}}`). Save `analysisId`.
5. `POST /api/v1/room-analyses/{{analysisId}}/confirm` with
   `{"confirmations": [], "answers": [{"questionId": "q-width-f2", "value": "85"}]}` (use the
   question IDs returned in step 4). Repeat it to see the same result; change an answer to see `409`.
6. Clearing the cookie jar makes you a new guest: the same IDs then return `400`/`404`.

### Frontend

Set `VITE_USE_MOCK=false` and `VITE_API_BASE_URL=/api/v1` in the frontend `.env`, restart Vite,
and run Django on `127.0.0.1:8000` (the Vite proxy forwards `/api`). For a phone on the LAN, add
its page origin (e.g. `http://192.168.1.20:5173`) to `GUEST_TRUSTED_ORIGINS`.

### Manual Gemini check

`python manage.py vision_check --image path/to/demo-room.jpg` validates and shrinks one image and
prints what would be sent (dry run). Add `--send` to make exactly one real request with a
synthetic room description; nothing is stored. Use only a non-sensitive demo photo.

### Cleanup

```powershell
.\.venv\Scripts\python.exe manage.py purge_expired --dry-run
.\.venv\Scripts\python.exe manage.py purge_expired      # schedule hourly in a real deployment
```

Deletes expired analyses (links and results cascade), then expired photos no longer linked to a
live analysis, then their files after the commit; also orphaned files older than one hour.
Failed file deletions are reported and retried by the next run.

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
