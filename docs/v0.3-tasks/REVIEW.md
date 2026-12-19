# Review note for the v0.3 task contracts

Not for the implementer. Records Claude's technical decisions on the contracts and the independent review (2026-12-19).

## Decisions (Claude, technical)

- Five tasks, one per machine or component (Pi, battlestation, lab, frontend, release), not v0.2's nine. Reason: Daniel asked for a lighter contract for Claude (Opus) as implementer; each machine's change is small and self-contained.
- The release work (Caddy guard, Daniel's checklist, CLAUDE.md) is its own task T5. Reason: it needs Daniel's real Caddyfile and only makes sense once T1-T4 are in, and keeping it out leaves the code tasks free of ops steps.
- The implementer writes the tests, as the first commit, before any code; assertions are never weakened after that, and the PR maps every design test case to a test. In v0.2 Claude pre-wrote the tests and checked them against a throwaway implementation. Reason: the design already pins all 26 cases with inputs and expected results, so writing them again here would mostly duplicate it; the first-commit rule and the PR mapping keep "tests decide, code follows". Accepted risk: a weak test written by the same session; the PR review checks the mapping.
- Three v0.2 test files may change, each in one named way only (lab SCENARIOS tuple, lab status key set, wrapper stub + `--user` filter). Reason: v0.3 extends exactly those contracts; anything else in them stays frozen.
- `frontend/src/ai/types.ts` gets `GuiState` and `gui` on `AiStatus`, nothing else. Reason: the frozen design adds that field.
- The approved mobile mockups are copied to `docs/v0.3-mockup/`. Reason: the implementer can't open project files.
- Battlestation scripts call only curl, python3 and systemctl through `DASHBOARD_BIN_DIR`; coreutils come from `PATH`. Reason: those three are what the design's tests stub; stubbing rm/mktemp adds nothing.
- The wrapper runs its new display-manager query last in the status budget. Reason: a slow query then costs only the GUI value, never the GPU data the AI panel needs.
- T2's tests parse the unit files and sudoers line out of `docs/v0.3-design.md`. Reason: the files and the frozen text can't drift apart.
- The Caddy guard is applied by a small script written against the real Caddyfile that Daniel pastes; Claude doesn't ssh to the Pi. Reason: CLAUDE.md forbids ssh to homelab hosts from dev, and the design says the exact file is produced from the real one.
- The secondary button is 40 px high, below v0.2's 44 px tap target. Reason: it is the design's number, from the layout Daniel approved.

## Independent review

Full report, verbatim: `REVIEWER-REPORT.md`. Fresh subagent with no access to this conversation, three perspectives (technical skeptic, quality gatekeeper, devil's advocate), read-only against the repo. It found no contract that changes a data type, API path or rule of the frozen design.

| # | Finding | Severity | Outcome |
|---|---|---|---|
| 1 | Battlestation test command with `-t .` fails: the tests folder has no `__init__.py` (the command comes from the design) | BLOCKER | T2 adds `tests/__init__.py`; command unchanged |
| 2 | Design's sudo check `dashboard-gui bogus` prints 1 (no rule allows it), not 2; `</dev/null` doesn't drop the tty | MAJOR | Design changed via change procedure: `sudo -n -l ... start` and `setsid -w` variant; T2 follows |
| 3 | T5 counted `encode` as a site option; `route` runs in written order, site level sorts | MAJOR | T5: every handler inside, written in Caddy's effective order, refuse when unsure |
| 4 | Stock Caddy can't adapt the real `tls { dns cloudflare }` | MINOR | T5: adapt a copy without `tls` or a cloudflare build |
| 5 | Guard's place in the adapt JSON not spelled out | MINOR | T5 names the path and says to confirm it on the fixture |
| 6 | Design test 10 hits an empty poller cache | MINOR | T1: patch `app.poller.snapshot` |
| 7 | "Flag set before wake" needs the private dict | MINOR | T1 names `bootflag._flags`, readable by tests only |
| 8 | No red state-line class; ActionButton has no amber tone | MINOR | T4 says what to add and to use a plain busy button |
| 9 | Lax JSON check in boot-mode would pass the tests | MAJOR | T2: seven more bodies that must give no marker, one with extra keys that must |
| 10 | Card table only checked by screenshots | MAJOR | T4: pure `guiRow()` in logic.ts, all five rows tested, card renders from it |
| 11 | Desktop process during `deactivating` untested | MINOR | T3 test added |
| 12 | `DESKTOP STARTING` may never be seen in the browser (1.5 s vs 2 s poll) | MINOR | T4 step 3 reworded; guiRow test covers it |
| 13 | Caddy script could ship without tests | MINOR | T5 requires a test file |
| 14 | Monotonic clock in routes not pinned | MINOR | T1 test added |
| 15 | CLAUDE.md still had the old milestone order and only the v0.2 design | MAJOR | Updated in this PR; T5 updates status and layout |
| 16 | v0.2 changelog said no v0.2 test changes; three do | MAJOR | v0.2 changelog line added via change procedure |
| 17 | T5 had no source for earlier tasks' manual steps | MINOR | Steps go in each PR description; T5 reads the merged PRs |
| 18 | Branch/PR/merge roles unclear | MINOR | One branch + PR per task; Claude merges into staging after DoD |
| 19 | Where the guard script lives on the Pi | MINOR | T5: `/home/dakrist/dashboard/deploy/pi/`, after the prod merge |
| 20 | Headless button exists before battlestation is installed | MINOR | One line in Daniel's checklist |
| 21 | Playwright may be missing on battlestation | MINOR | README: cloud session, or `npx playwright` without package.json |
| 22 | Note the `-t .` origin | MINOR | README line |

Design test 14 (`systemd-analyze verify`) stays an install-time check; T2's README block and T5's checklist both carry it.

## Design changes (change procedure)

Two CHANGED lines dated 2026-12-19, approval by Daniel pending: `docs/v0.3-design.md` (sudo check in Deploy step 1) and `docs/v0.2-design.md` (the three v0.2 test assertions v0.3 extends). Nothing else in either design changed.
