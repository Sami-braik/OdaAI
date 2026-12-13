# 04 | Persistence and concurrency

Use UUID primary keys, timezone-aware creation/expiry fields and explicit migrations. Client IDs such as f1 are scoped to an analysis. Keep them opaque and case-sensitive in Python. Do not treat them as database primary keys. Avoid SQL Server-specific collation surprises in unique lookups.

| Model | Required fields beyond ID | Integrity |
|---|---|---|
| Category | unique slug, Arabic name, description, active | PROTECT referenced categories |
| Product | category FK, unique sku, name, description, furniture_type, supplier, public image, width/depth/height cm, price and optional old price ILS, availability, styles, colors, active, optional seat_count | positive sizes, nonnegative prices, allowed availability, category+active index |
| RoomPhoto | owner_digest, private storage key, media type, byte length, created_at, expires_at | index owner+expiry, randomized storage key |
| RoomAnalysis | owner_digest, status, request snapshot, understanding, question binding map, normalized decisions, confirmation_hash, lease_token, lease_until, created/updated/expires timestamps | index owner+created and status+lease; hash includes canonical input |
| AnalysisPhoto | analysis FK, photo FK, ordinal | unique pairs and per-analysis ordinal. Same guest can reuse an unexpired upload |
| AnalysisResult | analysis OneToOne, validated result snapshot, engine_version, created_at | one result per analysis, immutable completed snapshot |

Use integer cm where integral, DecimalField(12,2) money. Serialize numeric values explicitly and check the rendered JSON. Store structured immutable snapshots in JSONField after verifying driver round trips including Arabic, nulls, booleans and arrays. Normalize Decimal/UUID before storage. Avoid JSON path filtering, bulk conditional JSON writes and constraints dependent on JSON internals. If support fails use a validated JSON text adapter with round-trip tests. Keep filterable keys relational. Use one safe deletion path per relation and test migrations on SQL Server. Cascade the join from analysis, protect referenced photos until links are removed. Expiry cleanup deletes results and joins before photo cleanup. File deletion must be retryable after database commit.

## State machine

1. Authorize all unique unexpired photo IDs for this guest. Create analysis and ordered links atomically in ANALYZING. Call the provider outside the transaction. Save validated understanding and transition to WAITING_CONFIRMATION. Recover transient provider failures with an honest fallback.
2. Validate decision references and normalize by ID. Derive a stable digest of the command. Claim WAITING_CONFIRMATION → GENERATING with a conditional UPDATE scoped by owner, status and ID. Only the worker updating one row owns the lease. Do not rely on untested locking behavior.
3. Compute outside the transaction. In a short atomic block conditionally match status and lease token, insert one result and set COMPLETED. Roll back both on failure. A stale worker cannot write after lease replacement. Recover expired leases using a guarded update. Keep retryable failures recoverable, record sanitized terminal FAILED states.
4. Same completed digest returns saved result. Different decisions on a completed analysis return 409 with an English error message instructing the client to create a new analysis. A still-active request gets 409 plus Retry-After. Unknown/expired/foreign analyses return indistinguishable 404s. Test simultaneous confirmation with separate database connections.

## Catalog fixture

Provide an idempotent seed_catalog command using stable SKUs and synthetic Arabic demo data. Suggested 5 categories × 4 products. Include varied footprints, colors, styles, prices, availability and one null image. Flag demo data, never imply real Oda stock. Prevent accidental production seed. Provide an import format and a dry-run validation report for real catalog data.
