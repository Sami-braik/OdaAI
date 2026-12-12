# Execution ledger

Initial state: documentation only. No code, remote or completed tests are implied. Read git status, git log, remote refs and CI before resuming. Use docs/08-DELIVERY.md as the ordered backlog. Start at S00 or S01 if the documentation was already pushed.

| Slice | State | Verified behavior and commands | Outstanding work |
|---|---|---|---|
| S00 | pending | Inspect local and remote history | Confirm destination and branch |
| S01–S17 | pending | None | Expand one row per slice as work starts |

Use pending / active / blocked / verified. Record real evidence only. Track push status separately. The current commit cannot contain its own SHA. Report it after push and record it in the next slice if useful. Do not produce bookkeeping-only commit loops.

## Environment and decisions

- Remote and default branch: verify using Git. Never store credentials here.
- Feature branch: feature/room-assistant-api unless the repo specifies another.
- SQL Server version, ODBC driver, Python and dependency lock: unverified.
- AI provider, consent, live call, catalog provenance and frontend smoke: unverified.
- Record date, alternatives, rationale and consequences of deviations here.

## Resume report

Last verified behavior, local HEAD and remote HEAD, failed or skipped checks with reason, unsent commits, current blockers, next smallest useful action.
