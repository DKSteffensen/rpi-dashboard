# v0.2 task contracts (AI panel basis)

Built against `docs/v0.2-design.md` (frozen). Each task is one Claude Code session. The tests for each task are already in the repo and were written before any implementation; a worker never edits them.

## Order

```
T1 config + status ──┬─> T2 wrapper_client ─┐
                     ├─> T3 router_client ──┼─> T5 app ──> T7 deploy files
                     └─> T4 mock ───────────┘
T6 battlestation wrapper (independent)
T8 frontend logic (independent) ──> T9 frontend UI (needs T5 running in mock)
```

T1 first. T2, T3, T4, T6 and T8 can run in any order after it. T5 needs T1-T4. T9 needs T5 and T8. T7 last.

## Rules for every task

- Read `CLAUDE.md` and the task's CONTEXT list before starting. Nothing else in the repo is part of the task.
- Change only the files under DELIVERABLE. Never edit a test file, `frontend/src/ai/types.ts` or `docs/v0.2-design.md`.
- Escalation rule (from the design): *The design in `docs/v0.2-design.md` is frozen. If a task can't be done against it, stop and report what blocks you. Never change a data type, API path or rule to make a test pass.* The same holds for a test you believe is wrong: stop and report, don't work around it.
- Never run real machine commands (CLAUDE.md rules). Lab tests use fakes only.
- Branch: a `claude/...` branch, PR to `staging`. The manager (the Claude session that hands out the tasks) merges into `staging` only after the Definition of done in CLAUDE.md and in the design (Artifact 4) passes, because a merge into `staging` deploys. Tasks with no visible change (T1-T7) can be bundled in one PR.

## Test commands

| Area | Command (from repo root) |
|---|---|
| Lab (all) | `cd lab && .venv/bin/python -m unittest discover -s tests -t .` |
| Lab (one file) | `cd lab && .venv/bin/python -m unittest tests.test_status` |
| Battlestation wrapper | `python3 -m unittest discover -s deploy/battlestation/tests` |
| Frontend logic | `cd frontend && node --test tests/*.test.ts` (Node >= 22.18) |
| Frontend build | `cd frontend && npm run build` |

Lab venv: `cd lab && uv venv --python 3.13 .venv && uv pip install -r requirements.txt`.

## Facts from battlestation (read 2026-12-17)

- Battlestation user `dakrist` (uid 1000), linger already on (`Linger=yes`), CachyOS, sshd installed. nvidia persistence mode is on.
- `CUDA0` = RTX 5070, UUID `GPU-c42d91ad-2713-b5e2-5904-d44de7acb6cb`, 12227 MiB. `CUDA1` = RTX 2070 SUPER, UUID `GPU-dc53af34-a504-6eee-916e-fac78721653a`, 8192 MiB.
- ComfyUI 5070 runs on CUDA0, ComfyUI 2070 and Chatterbox on CUDA1.
- User units live in cgroups ending `.../user@1000.service/app.slice/<unit>.service`.
- Router: `POST /models/load` with an unknown id answers 404 `{"error":{"message":"File Not Found",...}}`; unload of a model that isn't running answers 400 "model is not running". Every preset carries `status.args` with `--device`, also when unloaded.
- `llama.service` already runs with `--host 0.0.0.0 --port 8001 --models-max 1`; `--no-models-autoload` is not set yet (manual step).
- UI reference: `docs/v0.2-mockup.dc.html` is a copy of the mockup Daniel approved (open it in a browser as plain HTML to read the layout, strings, colours and fonts; its script is a fake-data demo).
