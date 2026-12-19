# v0.3 review: headless boot and GUI buttons (`1421540..HEAD` on `staging`)

Reviewed 2026-12-20 by an independent Claude reviewer, read-only. Nothing was run against battlestation, the Pi or CT 194. What was done about each finding: `BUILD-REVIEW.md`. Line numbers refer to commit 86b1bc0.

## Verdict

The code is in good shape and I found no BLOCKER. The Pi flag and routes, the lab mapping and routes, the wrapper, `boot-mode`, `dashboard-gui`, the unit files, the sudoers line and the frontend all match the frozen design. The one exception is the `--dry-run` marker detail (finding 3).

- **Tests first:** each task has a test-only commit before its implementation commit. The tests fail on an exported copy of that commit, and no test file changed after its test commit. The three v0.2 test files changed only in the allowed ways.
- **Test results:** all five suites pass, shellcheck is clean, `tsc` is clean, and a fresh `vite build` gives a `dist/` identical to the committed one.
- **systemd:** the headless boot logic holds up. The condition is checked after `boot-mode` finishes, a skipped start is not a failure and doesn't restart, `IgnoreOnIsolate` and `RemainAfterExit` keep `boot-mode` from running again on Start GUI, and every failure path ends in a desktop boot.
- **Caddy guard:** the shape is correct. The named matcher inside `route` is scoped, and two `not` lines give NOT A AND NOT B. The README's adapt-JSON path matches my reading of Caddy's Caddyfile adapter, though I could not run `caddy adapt` either. If the path turns out wrong, the check stops before anything is installed.

The two MAJOR findings are both in Daniel's instructions, not in the code:

1. Every battlestation copy-paste block is bash, but Daniel's shell there is fish, so each one fails on paste.
2. The checklist tells Daniel to skip the wrapper update as "done, see the PR description", but there is no PR and no record that it was done.

Fix those two and the release can go to `main`.

## Findings

| # | file:line | Finding | Severity | Suggested fix |
|---|---|---|---|---|
| 1 | `deploy/battlestation/README.md:24`, `:58-60`, `:82`; `deploy/pi/README.md:80-88` | **The battlestation blocks are bash, but Daniel's shell there is fish** (`CLAUDE.md:92`; `deploy/lab/README.md:192` already says "type `bash` first … your shell is fish").<br>• fish has no heredocs, so `sudo bash -e <<'SETUP'` (root install) and `<<'UNDO'` (uninstall) fail to parse.<br>• `echo "exit $?"` in the sudo check is a fish parse error ("$? is not the exit status").<br>• The Pi README's verify block (`c() { … }`, `J=(…)`, `"${J[@]}"`) also runs on battlestation and fails the same way.<br>Nothing harmful runs, but every battlestation step of the checklist fails on first paste. | MAJOR | Put "open a terminal, type `bash` first" above each of these blocks, as `deploy/lab/README.md` step 7 does. Alternatively make the sudo check fish-safe (`…; echo exit $status`), but the heredoc blocks need bash anyway. |
| 2 | `deploy/pi/README.md:135`; `deploy/battlestation/README.md:67` | Checklist step 2 says the wrapper update is "done before the PR, see the PR description … Skip". No PR exists (work went straight to `staging`), and nothing in the repo shows that `~/.local/bin/ai-wrapper` was updated. If Daniel skips the step and nobody does it, `status` has no `gui`: the card never shows a desktop state or Start/Stop GUI, and the buttons can't be reached. | MAJOR | Make it a real step after step 1: "(Claude over Remote Control, or Daniel in bash) run block 2 of `deploy/battlestation/README.md`; expected `"gui": "active"`; send it back." Remove the PR reference. |
| 3 | `deploy/battlestation/boot-mode:22-24` | **Known deviation.** `--dry-run` skips the "always first removes a leftover marker" rule (design Artifact 2). The implemented behaviour is the better one: a dry run is run by hand after boot, when no marker should exist, and a dry run that deletes things surprises people. Nothing tests it either way. | MINOR | Keep the code. Add a design changelog line through the change procedure ("`--dry-run` never touches the marker, neither writes nor removes"). Add a test: leftover marker + `--dry-run` → marker still there. |
| 4 | `deploy/pi/caddy-lan-guard.py:23-29` | `HANDLER_ORDER` has `try_files, uri, rewrite`. Caddy's documented directive order (from memory, please check against caddyserver.com) is `redir, method, rewrite, uri, try_files, basic_auth, forward_auth, request_header, encode, …`. A file with `try_files` before `rewrite` would be called "already in Caddy's order" and copied into `route` in that order, which changes behaviour. No effect on the real Caddyfile (only `handle` and `reverse_proxy`), and unknown directives (`method`, `basic_auth`, `forward_auth`) are refused, which is safe. | MINOR | Fix the list order and add `method`, `basic_auth`, `forward_auth` in their places, or keep the list to the directives the real file uses and refuse everything else. |
| 5 | `deploy/battlestation/README.md:16` | `cd /mnt/Development/… && git checkout main && git pull --ff-only` runs in Daniel's dev checkout, which is on `staging` and shared with Claude sessions. It fails on a dirty tree and leaves the checkout on `main` afterwards. | MINOR | Use a throwaway worktree: `git -C /mnt/Development/Projects/Web/rpi-dashboard fetch origin main && git -C … worktree add /tmp/rpi-main origin/main`, run the block from `/tmp/rpi-main/deploy/battlestation`, then `git worktree remove /tmp/rpi-main`. |
| 6 | `docs/v0.3-tasks/README.md:18,22` (process) | **Known deviation:** direct commits to `staging` at the coordinator's request. That was allowed, but the two things the PR descriptions were meant to carry are now missing: the list mapping each TESTS item to its test, and each task's manual steps (which T5 was supposed to collect). Finding 2 is one result. | MINOR | Treat the mapping table below as the missing PR mapping. In future, when PRs are skipped, put that mapping in a commit message or `docs/v0.3-tasks/`. |
| 7 | `frontend/src/MachineCard.tsx:80-90` | Design 23 ("Power on + secondary Headless") and design 25 ("p53 never shows a secondary button"), plus "no secondary button while waiting", are decided inside `MachineCard`, not in pure logic. `node --test` only covers the `guiPart` half. These cases are checked only by the screenshot run (`results.txt` PASS 1 and 2). | MINOR | Optional: a pure `secondary(machineHeadless, online, waiting, part)` in `logic.ts` with a test. Otherwise accept screenshot coverage for these three cases. |
| 8 | `deploy/battlestation/plasmalogin-headless.conf:3`, `dashboard-gui:21` | If `boot-mode` ever hits its 9 s unit timeout, it ends up failed rather than active. A later Start GUI or `gui-on` then pulls it in again through the drop-in's `Wants=`, asking the Pi and adding up to 8 s. If a headless flag is pending at that moment (under 120 s), the marker is written and the desktop start is skipped. `dashboard-boot-done` is already active, so it won't clear the marker; a second Start GUI tap does. Very unlikely (the script itself always exits 0). | NIT | Accept, or also run `systemctl reset-failed dashboard-boot-mode.service` in `dashboard-gui start`. That isn't a fix: it changes the frozen command list, so it needs the change procedure. |
| 9 | `deploy/pi/README.md:85,91` | **Known deviation:** POST `/api/shutdown/xx` instead of `/api/shutdown/bs`. This is better than the design: an open guard answers 404 instead of shutting battlestation down, and the test still tells the two cases apart. | NIT | Keep it. One design changelog line. |
| 10 | `docs/v0.3-tasks/screenshots/*.png` | **Known deviation:** about 1.2 MB of PNGs committed, outside T4's DELIVERABLE (T4 said "attach them to the PR"). With no PR, the repo was the only place left for them. | NIT | Accept, or move them to the project files and keep only `results.txt`. |
| 11 | `deploy/pi/README.md:108` | The rollback line restores the backup and restarts Caddy but checks nothing. | NIT | Append `&& systemctl is-active caddy` and say "then reload the page on the phone". |
| 12 | `deploy/battlestation/README.md:46` | Run from `deploy/battlestation/`, `systemd-analyze verify dashboard-boot-*.service` probably loads the repo copies in the current folder, not the installed files (my best guess about how systemd-analyze resolves names). They are identical, so the result is the same. `\|\| true` hides a non-zero exit, which the expected-output text handles. | NIT | Use absolute paths: `/etc/systemd/system/dashboard-boot-mode.service /etc/systemd/system/dashboard-boot-done.service plasmalogin.service`. |
| 13 | `deploy/pi/caddy-lan-guard.py:183` | A site written as `https://dashboard.dakrist.dev` would be rewritten without the scheme, which changes Caddy's listeners. The real file has no scheme. | NIT | Keep the original address text in the output, or refuse addresses that have a scheme. |
| 14 | `deploy/pi/README.md:35` | The script re-indents everything with tabs, so `diff -u` shows every line as changed and the real change is hard to read. | NIT | Use `diff -uw` (ignores whitespace) in the install block. |

### Checked and found correct (not findings)

- **`boot-mode`:**
  - Quoting is correct, no `eval`, the body goes to python on stdin only, and the python check uses `is True` on a dict.
  - `-w '%{http_code}'` is written once, after the retries.
  - On HTTP 5xx, `--retry` retries; on a 4xx without `-f`, curl stops and the answer is desktop.
  - Missing curl or python gives desktop, and the trap removes the temp file.
- **`dashboard-gui`:** exact `case` match, `$# != 1` exits 2, `reset-failed` before isolate with its exit code ignored, and `exec` passes the isolate's exit code through.
- **Test hooks:** `DASHBOARD_BIN_DIR` is dropped by sudo's `env_reset`, and the NOPASSWD rule has no SETENV.
- **Sudoers install:** a `.new` file in `/etc/sudoers.d` is ignored by sudo (the name has a dot) until `visudo -cf` passes.
- **Unit files:** match the design text exactly, which the test checks by parsing the design.
- **Wrapper:** the gui query runs last, without `--user`, and any failure gives `unknown`. Only `gui start` and `gui stop` are accepted.
- **Pi backend:**
  - Body parsing doesn't use `request.json`.
  - Both 400s happen before any flag change.
  - The flag is set before the WoL packet and deleted if WoL raises.
  - The 415 guard covers `/api/boot`.
- **Lab:** 2 → "wrapper has no gui command", 1 → stderr (first 200 chars), 255 → `not_ready`, timeout → "timeout". The route regex gives a JSON 404 for any other verb.
- **Frontend:** `guiPart` and `guiRow` match the Artifact 3 D table, and the `wake_headless:`, `guistart:`, `guistop:` ids are as designed.
- **Caddy guard on the pasted file:** at site level `handle` already runs before `reverse_proxy`, so moving both into `route` in that order changes nothing.
- **Install block under `bash -e`:** no command in it reads stdin, so the heredoc script isn't consumed. If the restart fails, the backup goes back.

## Test results

| Suite | Result |
|---|---|
| `cd backend && DASHBOARD_ENV=dev .venv/bin/python -m unittest discover -s tests -t .` | 18 tests OK |
| `cd lab && .venv/bin/python -m unittest discover -s tests -t .` | 124 tests OK (21 s) |
| `python3 -m unittest discover -s deploy/battlestation/tests -t .` | 38 tests OK (v0.2 wrapper tests included) |
| `python3 -m unittest discover -s deploy/pi/tests -t .` | 13 tests OK |
| `cd frontend && node --test tests/*.test.ts` | 29 pass, 0 fail |
| `sh -n` on both scripts; `shellcheck -s sh` (installed) | clean |
| `tsc --noEmit -p frontend/tsconfig.json` | clean |
| `vite build` into a temp folder, compared with `diff -r` against `frontend/dist` | identical |

**Tests first:** I ran each test-only commit's tests on an exported copy of that commit.

| Commit | Task | Result at that commit |
|---|---|---|
| 97c704d | T1 | 2 errors (`bootflag` missing) |
| dcd76f0 | T3 | 4 failures, 29 errors |
| 024c98a | T2 | 45 failures, 9 errors |
| 95400c3 | T4 | the test file fails to import |
| 681a19b | T5 | 17 failures, 1 error |

`git diff <test-commit>..HEAD` on each of those test files is empty, so no test was weakened afterwards. The v0.2 test files changed only as allowed:
- `test_mock.py`: the SCENARIOS tuple.
- `test_status.py`: the key set.
- `test_wrapper.py`: the stub's `--value` branch and the `--user` filter.

**Files changed:** each implementation commit touches only its contract's DELIVERABLE files. The one exception is the screenshots (finding 10).

**`caddy adapt`:** not available in this session either. The install block runs it on the Pi before anything is installed.

## Design test cases → tests

| Design | Test |
|---|---|
| 1–4 | `backend/tests/test_bootflag.py` (plus exactly-at-TTL and independent keys) |
| 5–10 | `backend/tests/test_boot_api.py` (`# design N` comments; also flag set before WoL, monotonic clock, 415 on wake) |
| 11 | `test_boot_scripts.py::BootMode` (every listed body plus the 7 extra from T2, extra keys, exact curl arguments, temp file removed, curl or python3 missing) |
| 12 | `test_boot_scripts.py::DashboardGui` (call order, `reset-failed` failure ignored, exit code passed through, 9 rejected argument lists) |
| 13 | `test_wrapper_gui.py` (key order, gui query last, no `--user`, failure → `unknown`) |
| 14 | Install time only: battlestation README block 1 |
| 15–19 | `lab/tests/test_gui.py::GuiMapping`, `GuiRoute`, `WrapperClientGui` |
| 20 | `lab/tests/test_gui.py::MockGui` (desktop process during `deactivating` too) |
| 21–26 | `frontend/tests/gui.test.ts` (23 and 25 only at the `guiPart` level, see finding 7) |

Root files: `test_boot_scripts.py::RootFiles` compares them with the design text.
