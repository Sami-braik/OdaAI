# 07 | Quality gates, automation and operations

## Tests to implement

| Suite | Cases and assertions |
|---|---|
| Pure domain | Numeric fixture in 06, four wall orientations, rotated footprints, touch vs overlap, rug exception, locked pieces, unknown positions, no-fit, deterministic tie breaks, all five goals |
| Contract | Three exact routes, no redirect, repeated file field, English error messages, Arabic catalog content preserved, string UUIDs, nullable images, numeric prices, empty lists, all enums and nested required fields. Build coherent fixtures from the reference snapshot. |
| SQL Server | Fresh migrations, Arabic Unicode and JSON round trip, decimal arithmetic, join order, constraints, owner isolation, admin CRUD, bounded catalog query counts, concurrent confirmation and expired lease |
| Upload | 0/1/8/9 files, invalid MIME/content, oversized image, metadata removal, partial batch rollback and cleanup, expired IDs and foreign cookie |
| AI | Fake provider success, conflicting evidence, refusal, malformed JSON, timeout, rejected detection, partial dimensions, invalid product ID. Never contact paid APIs in CI. |
| End to end | Guest A upload → create → confirm → retry with same digest. Guest B gets 404. Validate final plan against bounds and joint budget. Test origin denial and cookie persistence. |

Use pytest-django + DRF APIClient. Use transaction-aware tests with independent connections for races. Generate synthetic images in memory. Do not patch the ORM in integration tests. Use a real disposable SQL Server DB. For local unit tests without a DB run only explicitly marked pure tests and report remaining checks.

## Commands from repository root

```powershell
python -m pip check
python -m ruff check .
python -m ruff format --check .
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --plan
python -m pytest -q -m unit
python -m pytest -q --cov=apps --cov=integrations --cov-report=term-missing
python manage.py spectacular --file schema.yml --validate --fail-on-warn
```

Implement commands as the corresponding slice becomes available. Register markers. Run a production settings deploy check with safe test configuration before handoff. Never point tests or migrations at a live user database. Each feature includes relevant tests in its own commit.

## GitHub Actions

Create .github/workflows/backend.yml on the first executable slice. Trigger on feature pushes and pull_request to the base branch. Use read-only contents permission. Pin trusted actions and package locks. Run lint and pure tests separately from SQL integration. Provision an ephemeral SQL Server 2022 Linux service with accepted license, a per-run disposable strong password and a readiness query with timeout. Install Microsoft ODBC Driver 18 and native dependencies on the runner. Keep secrets masked. Never use production credentials or interpolate untrusted PR input in shell. Use fresh databases, migrate, run tests and validate schema. No SQLite fallback or silent skips. If CI environment cannot run SQL Server, report the red or pending check separately. Fix failures in follow-up commits.

## Delivery checklist

- README with exact tested versions, env table, Windows setup, DB permissions, seed, API examples, integration proxy, tests, cleanup, failure recovery and deployment notes.
- Generate OpenAPI and Postman collection with automatic ID capture, Origin header, cookie reuse and negative cases. Include an end-to-end script using synthetic images. Assert product identifiers refer to real fixture products.
- Production example with verified TLS, explicit hosts, secure cookies, protected private media, static assets and an appropriate WSGI/ASGI runner. Keep development server local. Plan migrations, backup, health checks and rollback before deployment. No live deployment by default.
- Schedule purge_expired via host scheduler. Provide dry-run, batched cleanup, failed-delete retries and orphan handling. Never purge active leases. Rate limit uploads and paid inference per guest and IP, back with shared cache in multi-worker deployments. Apply proxy request limits.
- Log request ID, status, elapsed time, fallback reason and aggregate usage. Never record raw notes, cookies, image bytes or provider payloads. Document timeout, no-results, unavailable AI and malformed-file behavior. Report live AI and real React integration separately from mocked tests.

References: [Django deployment checks](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/), [DRF exceptions](https://www.django-rest-framework.org/api-guide/exceptions/), [DRF parsers](https://www.django-rest-framework.org/api-guide/parsers/).
