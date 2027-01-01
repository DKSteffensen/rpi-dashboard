# rpi-dashboard

Homelab control dashboard: shows whether P53 and Battlestation are online, and can wake (WoL) or shut them down.

## Current status

Frontend is React + Vite + TypeScript (`frontend/src/`), built into the committed `frontend/dist/`. Mock mode (`DASHBOARD_ENV=dev`), `GET /api/health` (returns `ok`, `env` and `commit`: the full hash from `git rev-parse HEAD`, read once at startup, `"unknown"` if that fails) and the background poller (`backend/poller.py`: in-memory cache, flap protection, burst mode after wake/shutdown) exist; `/api/status` only reads the cache and carries everything the UI needs (`name`, `ip`, `online`, `checked_at`), so the frontend renders its machine list from it, in the backend's order; `commands.MACHINES` is the only place machines are defined. The frontend polls every 5 s, every 2 s for 90 s after a successful wake/shutdown, with a single timer (`frontend/src/usePolling.ts`), and pauses while the tab is hidden. The header shows the age of the newest `checked_at` (measured against the server's `Date` header, counting up locally); the footer shows a stale warning when that age is over 60 s and the first 7 characters of the running commit (fetched once from `/api/health`, hidden when `unknown`). SQLite gets one row per machine at startup and then only on state transitions, written from the poller thread. Bottle binds to `127.0.0.1` and, outside dev, doesn't log requests (poller lines and errors still reach journald). POSTs without `Content-Type: application/json` get 415 (one `before_request` hook in `app.py`). Deploys are pull-based (`deploy/pull-deploy.sh` from systemd timers): the `staging` branch runs in mock mode on `p53/dashboard` (CT 194) and `main` runs in production on the Pi. `deploy.sh` is kept as a manual fallback.

v0.2 (AI panel) is built: `lab/` is a second Bottle app for CT 194 (`/api/lab/*`, mock unless `DASHBOARD_ENV=prod`), `deploy/battlestation/ai-wrapper` is the forced-command wrapper, and the frontend's single timer polls both the Pi and the lab; the UI is English. Lab units: `deploy/systemd/lab*.{service,timer}`; manual setup in `deploy/lab/README.md` and `deploy/battlestation/README.md`. Update this section when things change.

v0.3 (headless boot + GUI buttons) is built against `docs/v0.3-design.md`: the Pi keeps a 120 s in-memory boot flag (`backend/bootflag.py`) set by `POST /api/wake/<key>` with `{"mode": "headless"}` and claimed by battlestation at boot with `POST /api/boot/<key>`; `/api/status` carries `headless` per machine. On battlestation, `boot-mode` (run by `dashboard-boot-mode.service` before `plasmalogin`) asks the Pi and skips the display manager on a headless answer; `dashboard-gui start|stop` (allowed by one sudoers rule) starts or stops the desktop, and the wrapper reports `gui` in `status` and runs `gui start|stop`. The lab maps that to `gui` in `/api/lab/ai/status` and adds `POST /api/lab/gui/<start|stop>` (mock scenario `headless`). The battlestation card shows the desktop state and a secondary button (Headless / Start GUI / Stop GUI). The Pi's Caddy gets a LAN guard (`deploy/pi/caddy-lan-guard.py`): only Tailscale and loopback reach the sites, plus battlestation's boot claim on prod. Manual steps: `deploy/pi/README.md` "v0.3 deploy checklist". The Pi backend has tests now: `cd backend && DASHBOARD_ENV=dev .venv/bin/python -m unittest discover -s tests -t .`; battlestation scripts: `python3 -m unittest discover -s deploy/battlestation/tests -t .`; Caddy guard: `python3 -m unittest discover -s deploy/pi/tests -t .`.

Music apps (2027-01-01, `docs/v0.2-design.md` changelog): `ace-music` and `yue2-groove` are service rows like the others, plus readiness (`Warming up`), an Open link to the app's tailnet address and a two-tap Start while the other one runs (systemd stops it). Chatterbox has the same readiness and Open link (plain http on 8004, no conflicts). Ports and conflicts are in `lab/ai/config.py`, the readiness checks in `ai-wrapper` (`APPS`); the tailnet name comes from the wrapper at run time and must not be committed (the repo is public).

`commands.shutdown` must keep sending exactly `poweroff` to P53 and `sudo poweroff` to battlestation: the Pi's SSH key is being locked to those strings in `authorized_keys` on each machine, and `backend/tests/test_commands.py` pins them.

Lime redesign (2027-01-01, `docs/redesign-2027-01/`: `TASK.md`, `mockup.html`, `REVIEW.md`): frontend only. Two panels, Machines and AI core, with the same frame in every state; services grouped as Running and Stopped; one GPU part and one model part; a failed action shows in the row or part where it was tapped (error keys `machine:<id>`, `service:<unit>`, `model`). Where `docs/v0.2-design.md` and `docs/v0.3-design.md` describe looks or UI strings, `TASK.md` wins; their behaviour still holds. Frontend tests: `cd frontend && node --test tests/*.test.ts`.

## Next: v0.4 AI rules and "Free GPU"

v0.3 is built (see above). The next milestone is v0.4, AI rules and "Free GPU", per the plan doc's "Maturity-status" section; don't build it until its design is locked there. `docs/v0.2-design.md` and `docs/v0.3-design.md` stay frozen. The section below is the v0.2 background and still holds.

## Background: backend on CT 194 (decided 2026-12-16)

Scope, milestones (v0.2 AI panel basis → v0.3 headless boot → v0.4 AI rules and "Free GPU" → v0.5 laptop and P53 containers → v0.6 Beszel) and the reasons behind these decisions live in the plan doc "Dashboard – samlet overblik og brainstorm" (https://claude.ai/artifact/PJkBwGSEq2TTvGLDPoiicw). Don't build a milestone until its design is locked there.

v0.2 is locked (2026-12-16): build it against `docs/v0.2-design.md` (data model, modules and API, core logic, conventions). That file wins over this section where they differ, and it is frozen: if a task can't be done against it, stop and report.

- The Pi keeps status, WoL, shutdown and serving the frontend. Everything new is a second Bottle app in this repo that runs on CT 194 (`192.168.0.194`, 512 MB RAM, LAN only, no Tailscale).
- Caddy on the Pi sends `/api/lab/*` to CT 194. Modules live under it (`/api/lab/ai`, later `/api/lab/proxmox`). One Caddy rule, whatever the number of modules.
- Battlestation (`192.168.0.168`) is reached two ways: HTTP straight to the llama router on 8001, and SSH with a forced-command wrapper for everything else (`status`, `start <unit>`, `stop <unit>`, `logs <unit>`, `config`, `free <unit>`). Unit whitelist: `llama`, `comfyui@5070`, `comfyui@2070`, `chatterbox`, `ace-music`, `yue2-groove`. ComfyUI only listens on localhost/Tailscale (Chatterbox on all interfaces, port 8004), so the wrapper calls them locally. No agent runs on battlestation.
- Talk to the router through one thin module, so llama.cpp API changes touch one place. A model's GPU is the `--device` value in `status.args` from `GET /models`. Map GPUs by UUID, not index.
- Staging and prod share CT 194 as two Unix users. Only the prod user can read the SSH key; staging has no key and always runs a mock module (same pattern as `mock.py`).
- The Pi's poller decides whether battlestation is on; CT 194 decides whether its services run. Machine on but CT 194 can't reach it → the AI panel shows "Not ready".
- Prod on CT 194 gets its own `pull-deploy.sh` timer from `main`. Files that live on battlestation (wrapper, `authorized_keys` line, UFW rules) go in `deploy/battlestation/` and are installed by hand.
- UI: a base design grows with the features (no hexagon redesign planned); it has a sci-fi look, lime since 2027-01-01 (mockup: `docs/redesign-2027-01/mockup.html`). Phone first: 360×640, tap only. Lime = accent and one-tap actions (start, open, power on), ice blue = online/running/loaded, orange = in progress or a GPU over 90 % full, red = armed Confirm and errors only, grey = off. Two-tap buttons are neutral until armed. The colours are CSS variables named by role in `frontend/src/styles.css`.

## Roles

Daniel owns the project and makes the decisions. You write the code. Explain choices in plain language, state trade-offs, and ask before changing architecture, adding dependencies, or expanding scope.

## Environments

| | Development | Staging | Production |
|---|---|---|---|
| Machine | Battlestation (CachyOS, x86_64) or a cloud Claude session | `p53/dashboard`, CT 194, `192.168.0.194` (Ubuntu 24.04 LXC) | Raspberry Pi 1 Model B (ARMv6, 512 MB RAM, 8 GB microSD) |
| Branch | any | `staging` | `main` |
| Path | `/mnt/Development/Projects/Web/rpi-dashboard` | `/opt/dashboard/staging` (user `dashboard`) | `/home/dakrist/dashboard` |
| Python | 3.13 in a `uv` venv (system Python is 3.14, don't use it) | 3.13 in `backend/.venv` (uv) | 3.13.5, system `/usr/bin/python3` |
| Node | 24 LTS | none (dist is committed) | none (ARMv6 unsupported) |
| Machine commands | mocked (`DASHBOARD_ENV=dev`) | mocked (`DASHBOARD_ENV=dev`) | real |
| URL | `http://localhost:5173` (Vite) | `https://test.dashboard.dakrist.dev` (Tailscale only, via Caddy on the Pi) | `https://dashboard.dakrist.dev` (Tailscale only) |

Production: Caddy terminates HTTPS and proxies to Bottle on port 5000. systemd service `dashboard` runs `backend/app.py` as user `dakrist`. Single user, no auth: Tailscale is the access control.

## Stack

- Backend: Python 3.13, Bottle 0.13.4 (pinned), `sqlite3` from stdlib. No other runtime dependencies without Daniel's approval; the Pi can't build native extensions.
- Frontend: React + Vite + TypeScript. Built on Battlestation; `frontend/dist/` is committed because the Pi can't build.
- UI text, code, comments and commit messages in English (UI switched from Danish with v0.2).
- Dark theme (`#0b0e0a` background, lime accent), minimal and clean. No UI libraries unless approved.

## Layout

```
backend/
  app.py             # Bottle app: API routes + serves frontend/dist
  bootflag.py        # v0.3: in-memory headless boot flag (120 s)
  commands.py        # MACHINES config + probe / wake / shutdown (real)
  mock.py            # in-memory probe / wake / shutdown for DASHBOARD_ENV=dev
  poller.py          # background poller + status cache
  db.py              # SQLite status log
  dashboard.service  # reference copy of the systemd unit on the Pi
  requirements.txt
  tests/             # v0.3: boot flag and route tests
frontend/
  src/               # React + TS source
  dist/              # build output: committed, never edited by hand
lab/                 # CT 194 app (v0.2): /api/lab, see docs/v0.2-design.md
  app.py             # routes, JSON guard, status cache
  ai/                # config, status, wrapper_client, router_client, mock
  tests/
deploy/
  pull-deploy.sh
  systemd/           # dashboard-* (Pi + staging Pi app), lab-* (CT 194)
  lab/README.md      # manual setup on CT 194, Proxmox, Caddy
  battlestation/     # ai-wrapper, authorized_keys line, README (manual install)
                     # v0.3: boot-mode, dashboard-gui, dashboard-boot-{mode,done}.service,
                     #       plasmalogin-headless.conf, sudoers-dashboard-gui, tests/
  pi/                # v0.3: caddy-lan-guard.py + tests, README (LAN guard, v0.3 deploy checklist)
deploy.sh
```

Machine IDs are `p53` and `bs`, defined once in `commands.MACHINES`. Use these IDs everywhere (API paths, frontend, DB).

## Running locally

Backend (Daniel uses fish: `source .venv/bin/activate.fish`):

```bash
cd backend
uv venv --python 3.13 .venv
uv pip install -r requirements.txt
DASHBOARD_ENV=dev .venv/bin/python app.py
```

In dev the Bottle reloader is on: saving a backend `.py` file restarts the server (mock state resets). The poller only starts in the serving child process.

Frontend:

```bash
cd frontend
npm install
npm run dev   # Vite proxies /api -> http://127.0.0.1:5000
```

## Rules

- Never execute real machine commands from Battlestation: no `wakeonlan`, no `ssh` to homelab hosts, no `poweroff`, no `sudo`. Always start the backend with `DASHBOARD_ENV=dev`.
- In dev mode, `commands.py` swaps in `mock.py`: wake sets a machine online and shutdown sets it offline after a ~6 s simulated delay, nothing leaves the process.
- The Pi app is one process with threads (`ThreadingWSGIServer` in `backend/app.py`, like the lab), so a slow SSH shutdown doesn't freeze `/api/status` or the boot claim. State shared between requests needs a lock; wake and shutdown of the same machine run one at a time. The poller assumes that single process: under a multi-process server every worker would run its own poller and cache (duplicate pings and DB rows). Don't change the server without redesigning this.
- Minimize SD-card writes on the Pi. Never write to SQLite per request. One background thread polls status and only state *changes* are logged.
- Bottle binds to `127.0.0.1` by default (`DASHBOARD_HOST`/`DASHBOARD_PORT` override it). Apps on CT 194 (the staging Pi app, and lab from v0.2) bind `0.0.0.0` so Caddy on the Pi can reach them. On CT 194 an nftables table inside the container (`deploy/lab/README.md` step 2) lets only the Pi's LAN IP (`192.168.0.165`) reach the lab ports 5100-5101; there is no Proxmox firewall on CT 194. Outside dev no app logs requests (poller lines and errors still reach journald). Caddy is the only entry point.
- `index.html` is served with `Cache-Control: no-cache`; otherwise a phone can keep the old page and bundle after a deploy (seen 2027-01-01).
- POST endpoints reject requests without `Content-Type: application/json` (CSRF guard).
- Never edit `frontend/dist/` by hand. Rebuild it and commit it together with the source change that caused it.
- Changes to systemd units (`backend/dashboard.service`, `deploy/systemd/*`) and to `backend/requirements.txt` don't take effect via a pull. Tell Daniel they need a manual install.
- Push only to `staging`, never to `main`. Then open a pull request `staging` -> `main`. Daniel tests on the staging URL and merges; the merge is the production deploy.
- After Daniel merges a PR, fast-forward staging to origin/main and push it before starting new work.
- Every push to `staging` must pass the Definition of done first: it goes live on the staging URL within about a minute.

## Deploying

Normal path: pull-based.

- `deploy/pull-deploy.sh REPO_DIR BRANCH SERVICE HEALTH_URL EXPECTED_ENV` runs every minute from a systemd timer on the target. It checks the branch tip with `git ls-remote` (no disk writes when nothing changed), hard-resets to a new commit, restarts `SERVICE` (`sudo -n systemctl restart SERVICE`, needs a sudoers rule for exactly that), and smoke-tests `HEALTH_URL` for `ok: true`, the expected `env` and `commit` equal to the commit being deployed (so a restart that left the old process serving fails the test; after a rollback it expects the previous commit). On failure it resets to the previous commit, restarts again and records the bad commit in `.git/pull-deploy-bad` so it isn't retried until a newer commit arrives. Logs: `journalctl -u <timer's service>`.
- Units in `deploy/systemd/`: `dashboard-staging.service` + `dashboard-staging-pull.{service,timer}` on `p53/dashboard`, `dashboard-pull.{service,timer}` on the Pi.
- The working tree on a target belongs to the script: local edits there are discarded.

Manual fallback: `./deploy.sh` takes committed work on `main` to the Pi. It never commits anything itself. Steps:

1. Preflight: repo root, branch `main`, clean working tree (untracked files count), `npm`/`curl`/`jq`/`ssh` present.
2. `npm ci && npm run build` in `frontend/`. If `frontend/dist/` then differs from what is committed, it aborts: dist must be rebuilt and committed together with the source change.
3. Reads the Pi's current commit over ssh (the rollback target), then `git push origin main` (a no-op for merged work; new commits reach `main` only through a pull request).
4. On the Pi: `git pull --ff-only && sudo systemctl restart dashboard`, then checks the Pi's HEAD equals the pushed commit. Needs passwordless `sudo systemctl restart dashboard` for `dakrist` on the Pi.
5. Smoke test: polls `https://dashboard.dakrist.dev/api/health` for about 30 s. Passes only if `ok` is true and `env` is `"prod"`. On success it prints the deployed commit hash.

If anything fails after the push, it prints the previous commit hash and the exact rollback commands. There is no automatic rollback.

`./deploy.sh --dry-run` runs the preflight and the build for real and only prints the push/ssh/curl steps. Overrides: `PI_HOST` (default `dakrist@100.86.209.51`), `PI_DIR` (default `/home/dakrist/dashboard`).

## Definition of done

A change is done when:

1. `npm run build` passes (includes the TypeScript check)
2. The backend starts with `DASHBOARD_ENV=dev` and `GET /api/health` returns ok
3. The changed behaviour has been tried in the browser against mock mode
4. `frontend/dist/` is rebuilt and committed with the source change
5. You have summarized for Daniel what changed and anything he must do manually
