# Independent reviewer's report (verbatim), 2026-12-19

Written by a fresh Claude subagent with no access to the planning conversation, read-only against the repo. What was done about each point is in `REVIEW.md` (the table under "Independent review", same numbers).

No contract changes a data type, API path or rule of the frozen design, so there are no design-change BLOCKERs. The first finding is a BLOCKER only because T2's acceptance cannot pass as written.

## TECHNICAL SKEPTIC

**1. BLOCKER: the battlestation test command fails as written.** Files: README.md test table and T2 ACCEPTANCE, `python3 -m unittest discover -s deploy/battlestation/tests -t .`.
- Run on a copy of `deploy/`, it fails with `ImportError: Start directory is not importable`, because that folder has no `__init__.py` and T2's DELIVERABLE doesn't allow adding one.
- Without `-t .` the 8 v0.2 tests pass; that is also the form the v0.2 test file's own docstring gives. The design's Artifact 4 repeats the `-t .` form.
- Fix: drop `-t .` (and note the design typo for the change procedure), or add `deploy/battlestation/tests/__init__.py` to T2's create list.

**2. MAJOR: the sudo tty check gives the wrong answer.** T2 SPEC and the design's Artifact 4 Deploy step 1: `sudo -n /usr/local/sbin/dashboard-gui bogus </dev/null; echo $?` prints 2.
- The sudoers rule allows only `start` and `stop`. `bogus` matches no rule and dakrist's sudo needs a password, so `sudo -n` refuses and prints **1**. The script never runs.
- `</dev/null` doesn't remove the controlling tty, so it wouldn't test `requiretty` anyway.
- Fix: `sudo -n -l /usr/local/sbin/dashboard-gui start; echo $?` (prints the path and 0); for the no-tty check `setsid -w sudo -n -l /usr/local/sbin/dashboard-gui start </dev/null`; fix the design text through the change procedure.

**3. MAJOR: T5's Caddy rewrite rules are wrong in two places.** "non-handler options (`tls`, `log`, `encode` …) stay outside … existing handlers unchanged and in their current order".
- `encode` is a handler directive, not a site option.
- At site level Caddy sorts handlers by directive order (and `handle` blocks by path specificity); inside `route` it runs them in the written order. "Current order" read as file text can change behaviour.
- Fix: remove `encode` from the outside list; emit handlers in Caddy's effective order and refuse if that differs from the file order, or if two handlers of the same directive have different matchers.

**4. MINOR: `caddy adapt` in the session will fail on the real file.** The real `tls { dns cloudflare … }` needs the cloudflare DNS module, which the stock binary lacks. Fix: a build with `dns.providers.cloudflare`, or adapt a copy with the `tls` blocks removed. (Named matcher inside `route` and nested `not`: believed valid, unverified; the adapt check settles it.)

**5. MINOR: T5's JSON check doesn't say where the guard sits.** In adapt output it is nested: server route (host matcher) → subroute → routes[0] → `route` subroute → routes[0], whose `handle[0]` is a `static_response` 403. Fix: spell out the path.

**6. MINOR: design test 10 crashes unless the poller cache is filled first.** `/api/status` reads `snap[key]`; the cache is empty until `start()`, so KeyError/500. Fix: `app.poller.poll_once()` in setUp, or patch `app.poller.snapshot`.

**7. MINOR: T1's "flag set before wake" test needs the private dict.** `claim()` deletes the entry and "nothing else reads the dict". Fix: name it (e.g. `bootflag._flags`) and let tests read it.

**8. MINOR: T4's state-line colours don't exist yet.** No `.machine-state.red`; `ActionButton` only knows `action` and `danger`. The amber disabled secondary button must be a plain `button.btn.busy`; say so. Everything else checked against the code holds (backend 404/415/400 handling; lab `_run`/`clear_cache`/JSON 404/mock internals; wrapper `BIN` hook and `child_env`; frontend `pi` from `usePolling`, `ai.tap` signature, Vite `/api/lab` proxy, type-only imports for node type stripping).

## QUALITY GATEKEEPER

**Coverage.** Design cases 1–10 are in T1, 11–13 in T2, 15–20 in T3, 21–26 in T4, each exactly once. Case 14 is an install-time check; T5's checklist should list it explicitly.

**9. MAJOR: T2 lacks the bodies that catch a lax python check.** Untested: `{"ok":false,"mode":"headless"}`, `{"mode":"headless"}`, `{"ok":1,"mode":"headless"}` (Python `1 == True`), `{"ok":"true",…}`, a JSON list, HTTP 200 with an empty body. A substring or `==` check would pass all current cases.

**10. MAJOR: the card's state lines are only checked by screenshots.** Nothing pins the gui → (state text, colour, secondary label, tone, two-tap) table; a swapped label or colour passes `node --test`. Fix: a pure `guiRow(gui)` in logic.ts returning `{line, tone, button}`, all five rows tested, MachineCard uses it.

**11. MINOR: T3's mock tests skip the desktop process during `deactivating`.** Assert it is present while deactivating and gone after.

**12. MINOR: T4 browser step 3 may be flaky.** Mock `activating` lasts 1.5 s, burst polling is every 2 s, so `ONLINE · DESKTOP STARTING` may never be seen.

**13. MINOR: T5's script may ship without tests**, for a script that rewrites a production config as root. Require one test file with a synthetic two-site fixture.

**14. MINOR: the 120 s TTL isn't tied to the monotonic clock in any route test.** Could be pinned by patching `app.time.monotonic`.

## DEVIL'S ADVOCATE

**15. MAJOR: CLAUDE.md contradicts the tasks until T5 updates it.** It still says "v0.3 AI rules and 'Free GPU' → v0.4 headless boot … Don't build a milestone until its design is locked" and names only `docs/v0.2-design.md` as frozen. A careful T1–T4 session may stop. Fix: update "Next" before T1; let T5 rewrite "Next" and the Layout for `deploy/battlestation/`.

**16. MAJOR: the frozen v0.2 changelog says no v0.2 tests change, but the contracts change three** (`test_mock` SCENARIOS, `test_status` key set, `test_wrapper` stub and `--user` filter), whose headers say "workers must not edit". Fix: a change-procedure line in the v0.2 changelog naming exactly these.

**17. MINOR: T5 has no way to collect the manual steps** from earlier task reports. Fix: read the merged PR descriptions.

**18. MINOR: branch, PR and merge roles are unclear** ("may share one PR" vs one session per task; who merges into staging).

**19. MINOR: T5 doesn't say where the guard script lives on the Pi** (`/home/dakrist/dashboard/deploy/pi/`, only after the prod merge).

**20. MINOR: rollout gap after the prod merge.** The Headless button exists before the battlestation units are installed; a tap then gives a normal desktop boot (safe but confusing). One line in the checklist.

**21. MINOR: T4 assumes Playwright is available.** True in a cloud session; maybe not on battlestation, and installing it would be a new dependency.

**22. MINOR: note that the `-t .` command came from the design**, so the next contract set doesn't repeat it.
