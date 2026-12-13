# 08 | Incremental backlog

Execute in order where possible. Each row is a small observable outcome. Split further when useful. Include tests with each feature. At each boundary run relevant checks, update PROGRESS, make a focused commit, push that commit and verify its SHA on the same feature branch. Do not wait for the entire backend. Stop dependent changes when an invariant fails, repair it first. Save independent local work if remote access is unavailable.

| ID | Suggested commit | Evidence required |
|---|---|---|
| S00 | docs: add Oda backend implementation brief | Standalone repository, reviewed docs, correct remote and feature branch |
| S01 | build: bootstrap Django and SQL Server settings | Lock files, .gitignore, env template, installed driver check, settings import, liveness/readiness, initial CI |
| S02 | ci: exercise migrations on SQL Server | Clean real DB migration and Arabic round trip in CI, no SQLite |
| S03 | feat: standardize guest access and API errors | Cookie and Origin tests, private owner scope, English error envelope, throttles |
| S04 | feat: add catalog models and admin | Migrations, DB checks, admin filters and repeatable seed |
| S05 | feat: expose category and product reads | List/detail/filter/pagination, exact numeric product projection |
| S06 | feat: accept private room photos | Multipart flow, validation, owner isolation and storage cleanup tests |
| S07 | feat: persist room requests and validate constraints | Analysis tables, ordered links, nested serializers, SQL tests |
| S08 | feat: return rule-based room understanding | Real create endpoint, evidence bindings and fallback summary |
| S09 | feat: apply confirmations and persist results | Safe partial RoomResult with warnings, retries, race tests and three-route smoke |
| S10 | feat: enforce geometry and door constraints | Pure numeric regressions and uncertain-anchor cases |
| S11 | feat: generate and score before and after plans | Integrate engine into confirm, reproducible outputs and honest comparisons |
| S12 | feat: match a jointly affordable catalog selection | Budget, stock, exclusions, fit, product links and no-match path |
| S13 | feat: integrate structured multimodal understanding | Configurable real and fake adapters, validation, timeout, privacy gates |
| S14 | feat: explain verified layout recommendations in Arabic | Grounded explanation and deterministic fallback, rejected evidence tests |
| S15 | feat: expire private analysis data safely | Dry-run and scheduled purge documentation, storage failure recovery |
| S16 | test: verify the complete guest journey | Schema, Postman, synthetic smoke, cross-owner and retry coverage |
| S17 | docs: publish setup and integration runbook | Clean install rehearsal, CI evidence, real vs simulated checks and unresolved gaps |

At S09 a contract-complete rules-only response is a temporary milestone. Do not label the product complete before real layout and matching are integrated. Live model verification and browser acceptance need authorized inputs and the external frontend. Clearly separate pending external verification from implemented work.
