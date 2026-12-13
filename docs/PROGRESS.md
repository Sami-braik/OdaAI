# Execution ledger

Read git status, git log, remote refs and CI before resuming. Use docs/08-DELIVERY.md as the ordered backlog.

| Slice | State | Verified behavior and commands | Outstanding work |
|---|---|---|---|
| S00 | verified | 2026-12-12: standalone repo, origin `https://github.com/Sami-braik/OdaAI.git`. `git ls-remote origin` showed `main` and `feature/room-assistant-api` both at `76a9449` (documentation kit). All docs reviewed. | Repository visibility (docs recommend private) to be confirmed by owner. Repo name differs from suggested `oda-room-backend`; accepted. |
| S01 | verified | Commit `e8e98a6` (`build: bootstrap Django and SQL Server settings`) merged to `main` via PR #1 (merge `e765ebb`). GitHub Actions `backend` succeeded on the push (run 49025811715), the pull request (49026282631) and the merge on `feature/product-catalog` (49026687775), checked with `gh run list` on 2026-12-12. Owner reported the SQL Server connection verified and Django migrations applied to OdaDev. Earlier local evidence follows. | `pytest -m sqlserver` has still not run: no `DB_TEST_USER` is configured (see S04). Gap found during S04: management commands run with `--settings=config.settings.test` fall back to Windows integrated auth when no test login is configured (the pytest guard covers only test DB provisioning). A fix is proposed in the S04 report, pending owner approval. |
| S01 (history) | — | **Initial run, 2026-12-12:** local checks green, 36 unit tests passed. **After review corrections, 2026-12-12, clean scratch venv (Python 3.12.10, starting with pip 25.0.1 and no setuptools):** `pip install --no-deps -r requirements/dev.txt` succeeded; `pip check` clean; installed set equals the lock (26 pins incl. pip 26.3 and setuptools 84.2.1; none missing, mismatched or extra); `ruff check` passed; `ruff format --check` 41 files formatted; `manage.py check --settings=config.settings.test` no issues; `makemigrations --check --dry-run --settings=config.settings.test` no changes; `pytest -m unit`: 60 passed (test_settings 43, test_health 13, test_driver_check 4), 0 failed, 0 skipped, 2 deselected; coverage 87%. **After credential isolation (2026-12-12):** see the "Credential isolation" section below for results. `DB_TEST_NAME=Production` is rejected while loading settings, by both `manage.py` and pytest, before any test DB work. Workflow statically re-validated (no unpinned pip upgrade, `--settings` on every manage.py step). | Not yet verified: (1) a GitHub Actions run, since nothing has been pushed; (2) readiness 200 and the probe timeout against real SQL Server, plus the 2 `sqlserver` tests, which need `.env`, a disposable `test_<DB_NAME>` DB and an isolated `DB_TEST_USER` login prepared by the owner; (3) Linux install of the Windows-compiled lock (CI will prove it). Project `.venv` has pip 26.3.1 vs locked 26.3; the owner can resync with `pip install --no-deps -r requirements/dev.txt`. Not committed: Git operations are performed manually by the owner. |
| S02 | deferred (not done) | None. Deferred by the owner on 2026-12-12 to deliver the catalog first. | CI still has no SQL Server service, so migrations and the catalog constraints are verified only locally. Required before relying on CI for database behavior. |
| S03 | deferred (not done) | None. Deferred by the owner on 2026-12-12. | Guest cookie, Origin checks, ownership, the Arabic error envelope and throttles. Not needed by S04 (Admin uses Django's own session and CSRF). S05 needs only the error envelope, which will be raised before S05 starts. |
| S04 | implemented, local checks passed (SQL Server integration tests deferred, unverified) | 2026-12-12 on `feature/product-catalog`. SQL Server 16.0.1230.4 Developer; OdaDev compatibility level 160; collation `SQL_Latin1_General_CP1_CI_AS`; mssql-django 1.8.0 reports `supports_json_field=True`. `makemigrations catalog` → `0001_initial` (CreateModel ×2 only; T-SQL reviewed with `sqlmigrate`: no drop or alter of existing objects). `migrate --plan` showed only `catalog.0001_initial`; `migrate catalog` applied it to OdaDev (DB_NAME() verified). `sys.check_constraints` lists 16 CHECK constraints; the FK is `NO_ACTION`; unique indexes exist on sku and slug, plus `catalog_prod_cat_active_idx`. `seed_catalog` on OdaDev: run 1 created 5 categories and 20 products, run 2 created 0; all 20 products read back exactly as seeded (Arabic, JSON, Decimal, NULL images). `ruff check` and `ruff format --check` pass; `manage.py check` passes (local and test settings); `makemigrations --check --dry-run` (local) reports no changes. `pytest -m unit`: 130 passed, 0 failed, 0 skipped (catalog seed data 25, catalog validation 32, settings 56, health 13, driver check 4); coverage 86%. **Language correction (2026-12-13):** `pytest -m unit` 147 passed (17 new language-policy tests); a read-only Admin render against OdaDev passed 10 of 10 checks (English LTR, Arabic search, `dir="auto"`, Arabic colors, read-only SKU). **Finalization (2026-12-13):** `0002_supplier_oda_identifier` (no-op schema change plus a data step that moves only `DEMO-` products still on "أوضة" to "oda") was applied to OdaDev. Before/after snapshots: 20 SKUs, IDs and category links unchanged, suppliers now `oda`. Catalog verify: 5 categories × 4 products, 20/20 exact matches including Arabic content. Reseed created 0. `makemigrations --check` reports no changes, `migrate --plan` is empty, `manage.py check` is clean, ruff passes, `pytest -m unit` 151 passed. | **Deferred (owner decision, accelerated MVP):** `pytest -m sqlserver` (38 tests) is not run and unverified. The credential guard is kept; no tests run against OdaDev. Admin manual check pending owner. Not committed: Git is manual. |
| S05–S17 | pending | None | S05 (catalog reads) awaits owner approval after S04 review. |

Use pending / active / blocked / verified. Record real evidence only. Track push status separately. The current commit cannot contain its own SHA. Report it after push and record it in the next slice if useful. Do not produce bookkeeping-only commit loops.

## Environment and decisions

- Remote and default branch: origin `Sami-braik/OdaAI`, default `main`. Never store credentials here.
- Feature branches: `feature/room-assistant-api` (S01, merged via PR #1); `feature/product-catalog` (S04 onward).
- SQL Server verified 2026-12-12 with read-only queries: 16.0.1230.4 RTM Developer Edition (2022), OdaDev compatibility level 160, collation `SQL_Latin1_General_CP1_CI_AS`.
- Python 3.12.10 x64 via `py -3.12` (the machine default `python` is 3.14, so do not use it). Locks compiled with pip-tools 7.7.0 on Windows, using `--allow-unsafe`.
- Runtime pins: Django 5.2.20, djangorestframework 3.18.3, mssql-django 1.8.0, pyodbc 5.5.0, django-environ 0.14.0 (+ asgiref, sqlparse, pytz, tzdata).
- ODBC: Driver 17 and 18 installed locally; `DB_DRIVER` = Driver 18.
- SQL Server: local named instance `MSSQL$SQLMAIN`. Development connection to OdaDev works (Windows integrated auth). No isolated test login is configured yet.
- AI provider, consent, live call, catalog provenance and frontend smoke: unverified (later slices).

### Decisions (2026-12-12)

- **mssql-django 1.8.0 instead of 2.0.0.** 2.0.0 requires `mssql-python` as a hard dependency, a second driver outside the approved stack. 1.8.0 supports Django 5.2 and Python 3.12 with pyodbc only. Revisit when 2.x no longer forces it, or if 1.8 loses support.
- **Named instance support.** `DB_HOST=localhost\SQLMAIN` with empty `DB_PORT`. mssql-django then builds `SERVER=localhost\SQLMAIN`. Port 1433 is never assumed. Empty `DB_USER`/`DB_PASSWORD` selects Windows integrated auth.
- **Isolated test settings.** When env/.env values are absent, `config.settings.test` uses placeholders on a reserved `.invalid` host, so unit tests run without credentials or a DB. The engine stays `mssql`; there is no SQLite fallback.
- **Driver check** is a Django system check (tag `sqlserver`, ids `common.E001`–`E003`). It also rejects any non-SQL Server engine. It does not open a connection.
- **Health in `apps/common`** (`health.py` probe, `views.py` APIViews, `urls.py`). Readiness 503 returns `{"status","message"}` with an Arabic message. The uniform error envelope is S03.
- **`APPEND_SLASH = False`** globally, so slashless API routes are never redirected. Consequence: `/admin` without a trailing slash returns 404; use `/admin/`.
- **DRF defaults deny access** (no authentication classes, `IsAuthenticated`). Each view opts in explicitly; the health views use `AllowAny`.
- **drf-spectacular and Pillow not installed yet.** They will be added with the slices that use them (schema/S16 tooling, uploads/S06) to avoid premature dependencies.
- **CI in S01** runs lint, Django checks, the migration check and unit tests on ubuntu-24.04 with ODBC Driver 18. SQL Server service and real migrations are S02.

### Review corrections (2026-12-12)

- **Packaging pins.** Locks are compiled with `--allow-unsafe`. `dev.in` lists `pip>=26.2.2,<=26.3` (pip-tools 7.7.0 requires `>=26.2.2`; its `stable` extra caps at 26.3), `setuptools` and `wheel`, which resolve to pip 26.3, setuptools 84.2.1 and wheel 0.48.0. CI installs with `--no-deps` and no unpinned pip upgrade. Runtime `base.txt` is unchanged: no runtime package imports setuptools or pkg_resources. No other pin changed.
- **Test database safety.** `DB_TEST_NAME` must be exactly `test_<DB_NAME>` (case-insensitive) and must differ from `DB_NAME`; blank values are rejected. This is validated while settings load, before any test DB provisioning. `config.settings.test` also points every alias's `NAME` at the test DB (`isolate_test_databases`), so management commands run with test settings cannot reach `DB_NAME`. Dedicated test credentials are documented, not enforced; see the open question below.
- **Readiness query timeout.** mssql-django 1.8.0 supports `OPTIONS["query_timeout"]`, but only as a connection-wide pyodbc `Connection.timeout`, so it is not set globally (migrations stay unaffected). The probe sets `timeout = 2` s on the raw connection only around `SELECT 1` and restores the previous value in `finally`. Driver errors are mapped through `connection.wrap_database_errors`. Login is still bounded by `connection_timeout=5`.
- **Settings isolation.** The README and CI use `manage.py ... --settings=config.settings.test`; nothing sets `DJANGO_SETTINGS_MODULE` session-wide. `pyproject.toml` passes `--ds=config.settings.test` to pytest, which outranks a leftover shell variable.
- Owner approved (2026-12-12): pip 26.3 pin, strict `test_<DB_NAME>` naming, and separate integration test credentials.

### Credential isolation (2026-12-12)

- `DB_USER`/`DB_PASSWORD` stay the development login, used by `config.settings.local`. Empty means Windows integrated auth (preserved).
- `DB_TEST_USER`/`DB_TEST_PASSWORD` form the isolated SQL login for integration tests, read only by `config.settings.test`. Settings load rejects partial pairs, and a test user equal to `DB_USER` (case-insensitive).
- Test settings always drop the development credentials (`apply_test_credentials`). Without a test login, USER and PASSWORD are empty, and `tests/conftest.py` overrides `django_db_modify_db_settings`, which pytest-django resolves before `setup_databases()`. Integration tests therefore stop with `ImproperlyConfigured` before any test DB is provisioned. There is no fallback to development credentials or Windows auth.
- Consequence: real SQL Server integration tests require a SQL login. Windows integrated auth is supported for development only.
- Unit tests never request database access, so the guard never runs for them; they need no credentials.

### Catalog decisions (S04, 2026-12-12)

- Owner decisions: S04 before S05, with S02 and S03 deferred; both slug and UUID category filters in S05 (a valid unknown category returns 200 with empty results, an invalid value returns 400 with an English message); description in list and detail; JSONField for colors and styles, conditional on verification (verified above); image URLs only; two commits.
- Stable identifiers: UUID PKs (mssql-django stores `UUIDField` as `char(32)`), `Category.slug` and `Product.sku`. Both are read-only in Admin after creation; names stay editable. No code depends on display names.
- `colors` and `styles` are `JSONField(default=list)`, stored as `nvarchar(max)` with `ISJSON`. Lists are validated in Python (colors: unique, trimmed, non-empty, at most 12 of up to 40 characters; styles: unique `Style` values). No JSON lookups are used. Django stores non-ASCII as `\uXXXX` escapes in the raw column; values round-trip exactly.
- `image_url` is `URLField(null=True)` with a scoped `noqa: DJ001`. NULL is the single "no image" value for the `imageUrl: null` contract, and the Admin form stores empty input as NULL.
- `DateTimeField` maps to `datetimeoffset` because `USE_TZ=True`.
- `seed_catalog` is create-only (`get_or_create` by slug; insert by missing SKU, compared case-insensitively). It refuses to run unless `DEBUG=True` or `--allow-non-debug` is passed.
- Fields that later matching needs are stored now but not yet exposed: `furniture_type`, `supplier`, `styles`, `seat_count`, `is_active`.

### Language policy (owner decision, 2026-12-13)

- System language is English: `LANGUAGE_CODE = "en-us"`, Admin LTR, model labels and help texts, choice labels, validation and API error messages (the readiness 503 message is now English), logs, command output and docs.
- Catalog content stays Arabic (category and product names, descriptions, colors). Identifiers stay English: SKUs, slugs, enum values, JSON keys.
- Admin: Arabic content inputs use `dir="auto"`; `Product.__str__` is `SKU · name`, so mixed text keeps its order in LTR.
- `0001_initial` (uncommitted, already applied to OdaDev) was regenerated with English labels. The diff contains only labels and help texts; the T-SQL is the same statements, with only the FK index and FK constraint emitted in a different order. `makemigrations --check` reports no changes and `migrate --plan` shows nothing pending, so no database operation was needed.
- No English-only content change had ever been applied: OdaDev catalog content was verified unchanged (20 of 20 exact matches), and reseeding created 0.
- Docs updated: README "Language policy", CLAUDE.md, docs/04, 05, 06, 07 and 08 (references to Arabic error messages).
- Supplier (owner decision, 2026-12-13): stable English identifier `oda` (model default, seed, and the migration 0002 data step). Admin validates lowercase identifiers. Manually customized values are untouched.
- Test settings now force `Trusted_Connection=no`, so a management command run with `config.settings.test` and no test credentials fails with `Login failed for user ''` instead of connecting with the developer's Windows login.
- Customer-facing AI summaries, recommendations, questions and warnings are Arabic (owner confirmed).

## Resume report

- Last verified behavior: S04 local checks, OdaDev migrations 0001 and 0002, and seed idempotency (2026-12-13).
- Branch `feature/product-catalog`, HEAD `e765ebb` (same as origin). S04 changes are uncommitted, pending owner review.
- Failed checks: none. Deferred and unverified: `pytest -m sqlserver` (38 tests; needs an isolated test login). Pending: the GitHub Actions run for S04 (after push) and a manual Admin check by the owner.
- Next smallest useful action: owner commits `feat: add catalog models and admin`, then approves S05 (catalog reads with English error messages).
