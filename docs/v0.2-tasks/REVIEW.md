# Review note for the v0.2 task contracts

Not for workers. Records Claude's technical decisions and the independent critic review (2026-12-17).

## Decisions (Claude, technical)

- Tests are written before the code and verified against a throwaway reference implementation (not committed): 103 lab, 8 wrapper, 19 frontend tests pass against it. Reason: a worker can't edit a wrong test, so every test must be satisfiable first.
- Frontend logic is tested with Node's built-in `node --test` and type stripping. Reason: no new dependency (no vitest/jest); React rendering is checked in the browser instead.
- Pure logic (precedence, arming, labels) lives in `frontend/src/ai/logic.ts`, separate from React. Reason: it can be tested without a DOM.
- The battlestation wrapper is Python 3 (stdlib, `-I`), not bash. Reason: safer argument handling and JSON output; no shell anywhere.
- The wrapper reads `WRAPPER_BIN_DIR`/`WRAPPER_PROC_ROOT` for tests. Reason: test stubs; sshd's `restrict` keeps clients from setting them.
- Clients read env vars and config at call time; app.py keeps `wrapper`, `router`, `config` as module globals. Reason: tests can swap them without a framework.
- Mock transitions are evaluated lazily against `time.monotonic()`. Reason: no threads in the mock.
- Dev-only endpoint `POST /api/lab/dev/mock` (the design allowed an env var or an endpoint). Reason: scenarios can be switched on the staging URL without a restart.
- Wrapper reads all four unit states in one `systemctl show` call, with a 4.5 s overall budget. Reason: stays well inside the lab's 6 s status timeout.
- Action POST timeout 75 s (tuning parameter, was 40 s). Reason: a model swap can take up to 60 s at the router plus the status check before it.
- Default `LAB_HOST` is 127.0.0.1; CT 194 units set 0.0.0.0. Reason: CLAUDE.md's binding rule.
- The approved mockup is copied to `docs/v0.2-mockup.dc.html`. Reason: workers can't open claude.ai artifacts.

## Critic review (independent subagent)

Findings and what happened to them:

| # | Finding | Severity | Outcome |
|---|---|---|---|
| 1 | Action timeout 40 s shorter than a 60 s load | MAJOR | Raised to 75 s |
| 2 | Wrapper could exceed the 6 s status timeout | MAJOR | One systemctl call, 2 s per query, 4.5 s budget; persistence mode already on |
| 3 | Router reachability from CT 194 not in manual steps | MAJOR | UFW 8001 + curl test added to T6 README spec |
| 4 | Wrong-but-passing: llama check on service actions | MAJOR | Test added |
| 5 | Router client could raise on dropped connection / HTML body | MAJOR | Tests added, T3 requires broad catch, T5 wraps client calls |
| 6 | wrapper_client.start could raise on OSError | MAJOR | Test added |
| 7 | T9 worker can't open the mockup | MAJOR | Mockup copied into docs/ |
| 8 | T9 left visible strings and button states open | MAJOR | Strings and per-state buttons written into T9 from the mockup |
| 9 | Linger could drop out of manual steps | MAJOR | Check-then-enable step in T6 README spec (facts show it is on) |
| 10 | Minor test gaps (exit code, unload timeout, "not running" on load, body-check order, 405/500 JSON, timeout constants, LAB_MOCK_SCENARIO, systemctl show failure, DBUS env, UTC check) | MINOR | Tests added |
| 11 | Flaky mock timing at 50 ms | MINOR | 300 ms |
| 12 | T7 user setup (home dirs, uv, git access) | MINOR | Spelled out |
| 13 | TS type-stripping pitfalls | MINOR | Warned in T8 |
| 14 | Playwright source unclear | MINOR | Named in T9 |
| 15 | Who merges into staging | MINOR | Manager, after DoD (README) |
| 16 | Pi backend error strings still Danish | MINOR | backend/app.py strings in T9 scope |
| 17 | Waiters can stack SSH fetches after a clear | MINOR | Accepted: rare, at worst a short LAB UNREACHABLE flash |
| 18 | Logging untested | MINOR | Accepted: review-only |

## Design changes needed (change procedure)

Applied as the second CHANGED entry dated 2026-12-17 in `docs/v0.2-design.md` (approved by Daniel): router 404 on load, cache ownership in app.py, wrapper JSON shape and dev endpoint path, CHECKING while lab is unknown, model label, action error line, 75 s action timeout.
