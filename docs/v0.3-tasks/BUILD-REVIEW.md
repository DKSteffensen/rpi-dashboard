# v0.3 build: independent review and what was done about it

The build of T1-T5 was reviewed on 2026-12-20 by a fresh Claude subagent with no access to the build conversation, read-only, from three angles (technical skeptic, quality gatekeeper, devil's advocate). Its full report is in `BUILD-REVIEWER-REPORT.md` next to this file, verbatim. Verdict: no BLOCKER; two MAJOR findings, both in Daniel's instructions, not in the code.

## Findings and outcome

| # | Finding | Severity | Outcome |
|---|---|---|---|
| 1 | Battlestation blocks are bash, Daniel's shell is fish | MAJOR | Fixed: "type `bash` first" at the top of the v0.3 section in `deploy/battlestation/README.md` and above the battlestation verify block in `deploy/pi/README.md` |
| 2 | Checklist said the wrapper update was done "see the PR description", with no record | MAJOR | Done: the wrapper was updated on battlestation on 2026-12-20 (output below); both READMEs now say so and how to spot an old wrapper |
| 3 | `--dry-run` doesn't remove a leftover marker (design: "always first removes") | MINOR | Code kept (a dry run touches nothing); test added (`test_dry_run_leaves_marker_alone`). The design changelog line needs Daniel's approval (change procedure): asked in the thread |
| 4 | `HANDLER_ORDER` had `try_files, uri, rewrite` | MINOR | Fixed to Caddy's documented order (`redir, method, rewrite, uri, try_files, basic_auth, forward_auth, request_header, encode, …`); test added |
| 5 | Install ran `git checkout main` in the shared dev checkout | MINOR | Fixed: a throwaway worktree at `/tmp/rpi-main`, removed afterwards |
| 6 | No per-task PRs, so no test mapping or manual-step list there | MINOR | Accepted (coordinator asked for direct pushes to `staging`). The mapping table is in the reviewer's report; manual steps are all in `deploy/pi/README.md` "v0.3 deploy checklist" |
| 7 | Design 23/25 and "no secondary while waiting" are decided in `MachineCard`, covered by the browser run only | MINOR | Accepted: `guiPart` covers the logic half, the browser run (`screenshots/results.txt`, steps 1, 2 and every p53 check) covers the rest |
| 8 | A `boot-mode` that hit its 9 s timeout could run again on Start GUI | NIT | Accepted: the script always exits 0 well within 9 s; a fix would change the frozen command list |
| 9 | Verify uses `POST /api/shutdown/xx` instead of `/bs` | NIT | Kept (an open guard answers 404 instead of shutting battlestation down). Design changelog line asked for together with 3 |
| 10 | Screenshots committed outside T4's deliverable | NIT | Accepted: with no PR, the repo is where Daniel can see them |
| 11 | Caddy rollback line checked nothing | NIT | Fixed: `&& systemctl is-active caddy`, plus "reload the page" |
| 12 | `systemd-analyze verify` by name may load the repo copies | NIT | Fixed: absolute paths of the installed units |
| 13 | `https://` site addresses would lose their scheme | NIT | Fixed: an address with a scheme is refused; test added |
| 14 | Tab re-indent makes `diff -u` show every line | NIT | Fixed: `diff -uw` |

## Wrapper update on battlestation (2026-12-20, Claude, no sudo)

The installed wrapper was identical to the v0.2 one in the repo; it was backed up to `~/.local/bin/ai-wrapper.bak-v02` and replaced.

```
$ SSH_ORIGINAL_COMMAND=status ~/.local/bin/ai-wrapper   (summarised)
['gpus', 'units', 'gui'] gui = active units = {'llama': 'inactive', 'comfyui@5070': 'inactive', 'comfyui@2070': 'inactive', 'chatterbox': 'inactive'} gpus = 2
$ SSH_ORIGINAL_COMMAND="gui reboot" ~/.local/bin/ai-wrapper
usage: status | start <unit> | stop <unit> | gui start | gui stop; units: llama, comfyui@5070, comfyui@2070, chatterbox
exit 2 (expect 2)
```

`gui start`/`gui stop` were not run: the sudoers rule and `dashboard-gui` aren't installed yet (Daniel's step 1 after the merge).

## Not verified in the build

- `caddy adapt`: no Caddy binary in the session (downloading one was blocked). The install block on the Pi runs it and the JSON check before anything is installed; if the check's path is wrong, it stops with nothing changed.
- `systemd-analyze verify` and the real boot: install-time checks on battlestation (design 14, checklist step 4).
