# v0.3 task contracts (headless boot + Start/Stop GUI)

Built against `docs/v0.3-design.md` (frozen) on top of `docs/v0.2-design.md` (frozen). Written for Claude (Opus) as the implementer, so there are five tasks, one per machine or component, instead of many small ones. Each task is one Claude Code session.

## Order

```
T1 Pi backend ───────────────┐
T3 lab (CT 194) ─────────────┼─> T4 frontend ──> T5 release (Caddy guard, checklist, CLAUDE.md)
T2 battlestation (scripts) ──┘
```

T1, T2 and T3 are independent and can run in any order. T4 needs T1 and T3 (it is tried in the browser against both in mock mode). T5 comes last and needs all four merged into `staging`.

## Rules for every task

- Read `CLAUDE.md`, both design files and the task's CONTEXT list before starting.
- **Tests first.** The first commit of a task adds only its tests (each test names the design test case it covers, e.g. `# design 11`). Run them and see them fail because the feature is missing, not because of an error in the test. Later commits implement. After that first commit a test's assertions are never weakened or removed; if one turns out wrong, stop and report (escalation rule below). The PR description lists every case under TESTS and the test that covers it.
- Change only the files under DELIVERABLE. Existing v0.2 tests may be changed only where the task says so, and only in the way it says.
- Escalation rule (from the design): *The designs in `docs/v0.2-design.md` and `docs/v0.3-design.md` are frozen. If a task can't be done against them, stop and report what blocks you. Never change a data type, API path or rule to make a test pass.*
- Never run real machine commands (CLAUDE.md rules): no `wakeonlan`, `ssh` to homelab hosts, `sudo`, `systemctl` on a real system manager, `poweroff`. Battlestation script tests use stubs only.
- Branch: one `claude/...` branch and one PR to `staging` per task. Claude merges its PR into `staging` only after the Definition of done in CLAUDE.md and in the v0.3 design (Artifact 4) passes, because a merge into `staging` deploys. Daniel tests on the staging URL and merges `staging` -> `main` (CLAUDE.md).
- Report at the end: files changed, one paragraph on approach, the test output, the outputs the task's ACCEPTANCE asks for, and every manual step Daniel will need. Put that list in the PR description too: T5 collects them from the merged PRs.

## Test commands

| Area | Command (from repo root) |
|---|---|
| Pi backend (new in v0.3) | `cd backend && DASHBOARD_ENV=dev .venv/bin/python -m unittest discover -s tests -t .` |
| Lab | `cd lab && .venv/bin/python -m unittest discover -s tests -t .` |
| Battlestation scripts + wrapper | `python3 -m unittest discover -s deploy/battlestation/tests -t .` |
| Frontend logic | `cd frontend && node --test tests/*.test.ts` (Node >= 22.18) |
| Frontend build | `cd frontend && npm run build` |

The `-t .` in the battlestation command needs `deploy/battlestation/tests/__init__.py` (T2 adds it; v0.2 ran that folder without `-t .`).

Venvs: `cd backend && uv venv --python 3.13 .venv && uv pip install -r requirements.txt` (same in `lab/`).

## Facts the tasks rely on (read 2026-12-19, see the design's "Facts" list)

- The display manager is `plasmalogin.service` (alias `display-manager.service`). Not SDDM.
- Battlestation is `192.168.0.168`, the Pi's LAN IP is `192.168.0.165`, CT 194 is `192.168.0.194`. DNS for `dashboard.dakrist.dev` gives the Pi's Tailscale IP `100.86.209.51`.
- `/usr/bin/python3` exists on battlestation (the v0.2 wrapper runs on it). `sh` is POSIX `sh`.
- The Pi's Caddy: one Caddyfile at `/etc/caddy/Caddyfile`, two sites (prod `dashboard.dakrist.dev`, staging `test.dashboard.dakrist.dev`), each with `handle /api/lab/*` from v0.2. `caddy validate` can't run outside the service (needs the Cloudflare token), so syntax is checked with `caddy adapt`. `caddy.service` has no reload; it is restarted.
- Browser checks (T4) use the Playwright that cloud Claude Code sessions have pre-installed (`require('playwright')`). On battlestation, run T4 in a cloud session or use `npx playwright` without adding it to package.json.
- UI reference: `docs/v0.3-mockup/m-*.png` are the mobile mockups Daniel approved (360×640 at 2x). Only the battlestation machine card is new in them; the AI section in the pictures is filler and is not a spec.
