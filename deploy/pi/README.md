# Pi: Caddy LAN guard (v0.3) and the v0.3 deploy checklist
> **Deploy-rækkefølge:** følg [RUNBOOK.md](../../RUNBOOK.md). Denne fil er opslagsværk (geninstallation og detaljer).


Design: `docs/v0.3-design.md`, Artifact 2 "Pi Caddy: LAN guard" and Artifact 4 "Deploy".

Today the whole dashboard answers anyone on the LAN who sends the right TLS name, shutdown and the lab actions included. v0.3 needs exactly one LAN path (battlestation's boot claim, `POST /api/boot/bs` from `192.168.0.168`, prod only), so the guard closes the rest. Tailscale (`100.64.0.0/10`, `fd7a:115c:a1e0::/48`) and loopback are untouched.

`caddy-lan-guard.py` rewrites `/etc/caddy/Caddyfile` into that shape: per site, `tls` stays outside and everything else goes into one `route { }` that starts with the guard. It refuses (exit 1, nothing written) on anything it doesn't expect: other sites, an `import`, a snippet, a `route` that already exists, a directive it doesn't know, or a guard that is already there. It was written against the Caddyfile Daniel pasted on 2026-12-19; its dry run on that file is at the end of this README.

The script reaches the Pi with the prod merge (`/home/dakrist/dashboard/deploy/pi/`), so the steps below run **after** the staging → main merge.

## 1. Precondition (no sudo)

```bash
ip -br addr show tailscale0
```

Expected: one line with a `100.x.y.z/32` address. If `tailscale0` is missing or has no `100.` address, Tailscale runs in userspace mode: **stop and send the output** (Caddy would see `127.0.0.1` for every Tailscale client, so the guard would let the LAN through).

## 2. Install (sudo, on the Pi)

One paste. It checks the precondition again, backs up the Caddyfile, writes the new file next to it, shows the diff, checks it with `caddy adapt` (syntax) and a small Python check (the guard is the first handler of both sites in the JSON Caddy builds), then installs it and restarts Caddy. If anything fails before the restart, the live file is untouched; if the restart fails, the backup goes back and Caddy restarts again.

```bash
sudo bash -e <<'SETUP'
F=/etc/caddy/Caddyfile
G=/home/dakrist/dashboard/deploy/pi/caddy-lan-guard.py
ip -br addr show tailscale0 | grep -q ' 100\.' || { echo "STOP: tailscale0 has no 100.x address. Nothing changed."; exit 1; }
TS=$(date +%Y%m%d-%H%M%S)
BAK=$F.bak-$TS
NEW=$F.new-$TS
JSON=$(mktemp)
trap 'rm -f "$NEW" "$JSON"' EXIT
cp -p "$F" "$BAK"
python3 "$G" "$F" "$NEW"
diff -uw "$F" "$NEW" || true   # -w: the script re-indents with tabs; this shows only the real change
caddy adapt --config "$NEW" --adapter caddyfile > "$JSON"
python3 - "$JSON" <<'PY'
import json, sys
cfg = json.load(open(sys.argv[1]))
want = {"dashboard.dakrist.dev", "test.dashboard.dakrist.dev"}
found = set()
for srv in cfg["apps"]["http"]["servers"].values():
    for r in srv.get("routes", []):
        hosts = {h for m in r.get("match", []) for h in m.get("host", [])} & want
        if not hosts:
            continue
        site = r["handle"][0]                    # the site's own subroute
        assert site["handler"] == "subroute", site["handler"]
        block = site["routes"][0]["handle"][0]   # our route { } block
        assert block["handler"] == "subroute", block["handler"]
        first = block["routes"][0]               # @lan_blocked -> respond 403
        h = first["handle"][0]
        assert h.get("handler") == "static_response" and str(h.get("status_code")) == "403", h
        assert first.get("match"), "guard has no matcher"
        found |= hosts
assert found == want, f"guard found only for {sorted(found)}"
print("adapt check OK: guard is the first handler in both sites")
PY
cat "$NEW" > "$F"   # keeps the file's owner and mode
if systemctl restart caddy && sleep 2 && systemctl is-active --quiet caddy; then
  echo "Caddy restarted with the LAN guard. Backup: $BAK"
else
  cp -p "$BAK" "$F"; systemctl restart caddy || true
  echo "FAILED: restored $BAK and restarted Caddy"; exit 1
fi
SETUP
```

Expected: the diff (each site's handlers move into `route { }` behind `@lan_blocked`), `adapt check OK: ...`, and `Caddy restarted with the LAN guard. Backup: /etc/caddy/Caddyfile.bak-<time>`.

If it stops at the adapt check with an `AssertionError` or `KeyError`, nothing was installed: send the output (the JSON layout Caddy emits on the Pi differs from what the check expects; Claude couldn't run `caddy adapt` while building this).

Send back: the whole output.

## 3. Verify

From **battlestation** over the LAN (no sudo; **type `bash` first**, the block is bash and your shell is fish). `--resolve` sends the request to the Pi's LAN IP instead of its Tailscale IP:

```bash
c() { curl -s -o /dev/null -w "%{http_code}  $*\n" --resolve dashboard.dakrist.dev:443:192.168.0.165 --resolve test.dashboard.dakrist.dev:443:192.168.0.165 "$@"; }
J=(-X POST -H 'Content-Type: application/json' -d '{}')
c https://dashboard.dakrist.dev/                         # 403
c https://dashboard.dakrist.dev/api/health               # 403
c https://dashboard.dakrist.dev/api/lab/health           # 403
c "${J[@]}" https://dashboard.dakrist.dev/api/shutdown/xx   # 403 (404 would mean the guard is open)
c https://test.dashboard.dakrist.dev/                    # 403
c "${J[@]}" https://test.dashboard.dakrist.dev/api/boot/bs  # 403 (staging has no exception)
c "${J[@]}" https://dashboard.dakrist.dev/api/boot/bs       # 200 (the one open path)
```

The design's list has `POST /api/shutdown/bs`; this uses the unknown machine `xx` instead, so a guard that doesn't work answers 404 and nothing is shut down.

From **CT 194** (root, `pct enter 194`):

```bash
curl -s -o /dev/null -w "%{http_code}\n" --resolve dashboard.dakrist.dev:443:192.168.0.165 -X POST -H 'Content-Type: application/json' -d '{}' https://dashboard.dakrist.dev/api/boot/bs   # 403
```

From the **phone** over Tailscale: https://dashboard.dakrist.dev loads, the machine rows update, and the AI section shows the panel (not LAB UNREACHABLE).

The pull-deploy health checks use `127.0.0.1:5000`/`5100` directly and are not affected.

Send back: the codes.

## 4. Roll back

```bash
sudo cp -p /etc/caddy/Caddyfile.bak-<time> /etc/caddy/Caddyfile && sudo systemctl restart caddy && sleep 2 && systemctl is-active caddy
```

`<time>` is in the backup name the install block printed. Expected: `active`; then reload the page on the phone.

---

# v0.3 deploy checklist

In run order. Steps marked **(Claude)** are done by Claude; skip them.

## Now (staging)

Nothing to install: the staging Pi app and the staging lab run in mock mode and update by themselves from `staging`.

1. Open https://test.dashboard.dakrist.dev on the phone. The staging Pi mock starts with both machines off: the Battlestation card shows **Power on** with **Headless** joined under it; P53 looks as before.
2. Tap **Headless**: the card shows `STARTING HEADLESS`, then `ONLINE` after ~6 s. With the default lab scenario it then shows `ONLINE · DESKTOP` and **Stop GUI**.
3. Tap **Stop GUI** twice (the first tap turns it into a red **Confirm**): `ONLINE · DESKTOP STOPPING` for a moment, then `ONLINE · HEADLESS` and **Start GUI**. Tap **Start GUI**: back to `ONLINE · DESKTOP`.
4. Optional, the headless scenario straight away (from battlestation, over Tailscale): `curl -s -XPOST -H 'Content-Type: application/json' -d '{"scenario":"headless"}' https://test.dashboard.dakrist.dev/api/lab/dev/mock` (back with `"default"`).

Send back: what you saw, and anything that looks off.

## After merge (prod)

After the merge the **Headless** button already shows, but until step 1 is done it does nothing special: battlestation boots to the desktop as always.

1. **Battlestation, root (Daniel):** `deploy/battlestation/README.md`, section "v0.3", step 1 (root files, `visudo -cf`, `daemon-reload`, design test 14 `systemd-analyze verify`, the drop-in) and the sudo check right after it (`sudo -n -l ...` prints the script path and `exit 0`, also under `setsid -w`). Send back both outputs.
2. **Battlestation, wrapper (Claude):** done on 2026-12-20, before the merge; the output is in `docs/v0.3-tasks/BUILD-REVIEW.md`. Skip. (If the card ever shows no desktop state while the lab panel works, the wrapper is the old one: `deploy/battlestation/README.md` v0.3 step 2.)
3. **Pi, root (Daniel):** this README, steps 1 (precondition), 2 (install) and 3 (verify). Then on battlestation: `sudo /usr/local/lib/dashboard/boot-mode --dry-run` prints `boot-mode: desktop (answer desktop) [dry run]` (the Pi answered over the LAN path and had no flag). Send back the outputs.
4. **End-to-end test (Daniel, phone):** Shut down battlestation; tap **Headless**; wait for `ONLINE · HEADLESS` (llama can be started and a model loaded; the 5070 shows no desktop VRAM); tap **Start GUI** and see `ONLINE · DESKTOP` (autologin, Moonlight works); **Stop GUI** (two taps) and see `ONLINE · HEADLESS` with llama still running; another time, Power on normally and see a normal desktop boot.
5. **Sunshine check (Daniel, after the first headless boot):** on battlestation, `systemctl --user status sunshine --no-pager | head -5` and `journalctl --user -u sunshine -b --no-pager | grep -c Started`. A count that keeps growing means Sunshine restarts in a loop while the desktop is off (known and accepted in the design; just report it).

If a headless boot leaves no desktop: Ctrl+Alt+F3, log in, `gui-on` (or `sudo dashboard-gui start`), or Shut down and Power on from the dashboard.

---

## Dry run on the pasted Caddyfile (2026-12-19)

`python3 deploy/pi/caddy-lan-guard.py --dry-run Caddyfile` printed:

```caddyfile
dashboard.dakrist.dev {
	tls {
		dns cloudflare {env.CF_API_TOKEN}
	}
	route {
		@lan_blocked {
			not remote_ip 100.64.0.0/10 fd7a:115c:a1e0::/48 127.0.0.1/8 ::1
			not {
				remote_ip 192.168.0.168
				method POST
				path /api/boot/bs
			}
		}
		respond @lan_blocked 403
		handle /api/lab/* {
			reverse_proxy 192.168.0.194:5100
		}
		reverse_proxy 127.0.0.1:5000
	}
}

test.dashboard.dakrist.dev {
	tls {
		dns cloudflare {env.CF_API_TOKEN}
	}
	route {
		@lan_blocked {
			not remote_ip 100.64.0.0/10 fd7a:115c:a1e0::/48 127.0.0.1/8 ::1
		}
		respond @lan_blocked 403
		handle /api/lab/* {
			reverse_proxy 192.168.0.194:5101
		}
		reverse_proxy 192.168.0.194:5000
	}
}
```

A second run on that output: `refused, nothing written: dashboard.dakrist.dev: already has @lan_blocked (guard installed?)`.
