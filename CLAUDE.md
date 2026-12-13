# Oda | Living room assistant

Build the backend in small, tested, pushed increments. This is an implementation brief. No task is complete just because a document describes it. Explain progress in English, write identifiers, code comments and commit subjects in English. Language policy (see README "Language policy"): the system language (Admin UI, validation and API error messages, logs, docs) is English; catalog content and customer-facing assistant text are Arabic; identifiers, enum values and JSON keys are English.

## Start every session

1. Read this file, docs/PROGRESS.md, docs/08-DELIVERY.md and docs/09-GITHUB.md. Inspect the actual repository root, branch, remote, pending changes, CI and recent history. Respect existing user work and repository instructions. Never publish unrelated local files.
2. Read docs/01-PRODUCT.md and docs/02-ARCHITECTURE.md before changing code. Load the relevant numbered guide for each slice. Locate the live React client if present. For the wire contract compare docs/reference/TYPES.md, CLIENT.md and API_CONTRACT.md with live src/api/types.ts, client.ts, state.ts and screens. Live consumers govern compatibility. Examples illustrate shapes only. Record discrepancies and add regression tests.
3. Choose the first unfinished dependency-ready slice. State the goal and acceptance tests, then implement and verify it. Keep going through the backlog when instructed to build the whole system. If blocked, record evidence and continue independent tasks. Never fabricate a green check, model call, remote push, deployment or review.
4. Update PROGRESS with actual evidence, stage only the slice, inspect the diff, commit, push the authorized feature branch and verify the remote SHA. Do this BEFORE starting the next slice when remote access works. If offline, preserve separate local commits and record pending pushes. No batch commit at the end. No automatic merges, force pushes, destructive resets, repository creation or change of origin without specific authorization.

## Engineering boundaries

- Python 3.12, Django 5.2 LTS latest compatible patch, Django REST Framework APIView subclasses, Microsoft SQL Server via mssql-django and pyodbc. Verify supported releases and lock dependencies. Never silently fall back to SQLite, even in integration tests.
- Three layers inside domain apps. Thin HTTP views + explicit serializers → use-case services and pure domain rules → ORM models/selectors and external adapters. No ViewSets, generic CRUD abstraction or duplicated ORM repository. No HTTP in domain logic.
- Preserve the three synchronous POST routes without trailing slashes, camelCase JSON, repeated photos multipart key, numeric dimensions/prices, English error messages in a top-level message field, and string IDs. No wrapping success in data. No changes to the frontend unless explicitly requested. Document client gaps.
- Private uploads and scoped ownership from the first endpoint. No raw photos, prompts, tokens, secrets, database dumps or real user payloads in Git, tests or logs. External AI requires configured consent and credentials. Default to synthetic fixtures in automated tests.
- Vision extracts evidence. Python validates constraints, placements, totals and product IDs. Only catalog records supply commercial facts. Unknown positions stay uncertain. No invented before/after metrics. Never issue a purchase or mutate a store cart.
- Milestone checks and SQL Server tests live in docs/07-QUALITY.md. Deliver working source, migrations, seed command, tests, CI, API schema, runnable examples and operations notes, not just a plan.
