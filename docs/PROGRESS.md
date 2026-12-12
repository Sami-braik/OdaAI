# Execution ledger

Read git status, git log, remote refs and CI before resuming. Use docs/08-DELIVERY.md as the ordered backlog.

| Slice | State | Verified behavior and commands | Outstanding work |
|---|---|---|---|
| S00 | verified | 2026-12-12: standalone repo, origin `https://github.com/Sami-braik/OdaAI.git`. `git ls-remote origin` showed `main` and `feature/room-assistant-api` both at `76a9449` (documentation kit). All docs reviewed. | Repository visibility (docs recommend private) to be confirmed by owner. Repo name differs from suggested `oda-room-backend`; accepted. |
| S01 | active (implemented, review corrections applied, not fully verified) | **Initial run, 2026-12-12:** local checks green, 36 unit tests passed. **After review corrections, 2026-12-12, clean scratch venv (Python 3.12.10, starting with pip 25.0.1 and no setuptools):** `pip install --no-deps -r requirements/dev.txt` succeeded; `pip check` clean; installed set equals the lock (26 pins incl. pip 26.3 and setuptools 84.2.1; none missing, mismatched or extra); `ruff check` passed; `ruff format --check` 41 files formatted; `manage.py check --settings=config.settings.test` no issues; `makemigrations --check --dry-run --settings=config.settings.test` no changes; `pytest -m unit`: 60 passed (test_settings 43, test_health 13, test_driver_check 4), 0 failed, 0 skipped, 2 deselected; coverage 87%. **After credential isolation (2026-12-12):** see the "Credential isolation" section below for results. `DB_TEST_NAME=Production` is rejected while loading settings, by both `manage.py` and pytest, before any test DB work. Workflow statically re-validated (no unpinned pip upgrade, `--settings` on every manage.py step). | Not yet verified: (1) a GitHub Actions run, since nothing has been pushed; (2) readiness 200 and the probe timeout against real SQL Server, plus the 2 `sqlserver` tests, which need `.env`, a disposable `test_<DB_NAME>` DB and an isolated `DB_TEST_USER` login prepared by the owner; (3) Linux install of the Windows-compiled lock (CI will prove it). Project `.venv` has pip 26.3.1 vs locked 26.3; the owner can resync with `pip install --no-deps -r requirements/dev.txt`. Not committed: Git operations are performed manually by the owner. |
| S02–S17 | pending | None | Expand one row per slice as work starts |

Use pending / active / blocked / verified. Record real evidence only. Track push status separately. The current commit cannot contain its own SHA. Report it after push and record it in the next slice if useful. Do not produce bookkeeping-only commit loops.

## Environment and decisions

- Remote and default branch: origin `Sami-braik/OdaAI`, default `main`. Never store credentials here.
- Feature branch: `feature/room-assistant-api`.
- Python 3.12.10 x64 via `py -3.12` (the machine default `python` is 3.14, so do not use it). Locks compiled with pip-tools 7.7.0 on Windows, using `--allow-unsafe`.
- Runtime pins: Django 5.2.20, djangorestframework 3.18.3, mssql-django 1.8.0, pyodbc 5.5.0, django-environ 0.14.0 (+ asgiref, sqlparse, pytz, tzdata).
- ODBC: Driver 17 and 18 installed locally; `DB_DRIVER` = Driver 18.
- SQL Server: local named instance `MSSQL$SQLMAIN` service observed running. Version, TCP/port, databases and logins are unverified. The connection has never been opened by this project.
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

## Resume report

- Last verified behavior: S01 local checks after the review corrections, run in a clean venv (2026-12-12).
- Local HEAD `76a9449`, remote HEAD `76a9449`. S01 changes are uncommitted in the working tree, pending owner review.
- Failed checks: none. Skipped or pending: GitHub Actions run, `pytest -m sqlserver` (2 tests), readiness against real SQL Server, `migrate --plan` (needs a DB connection).
- Blockers: `.env` and a disposable SQL Server test database must be prepared by the owner.
- Next smallest useful action: owner reviews and commits S01 (`build: bootstrap Django and SQL Server settings`), pushes, and confirms CI. Then configure `.env` and run `pytest -m sqlserver` before S02.
