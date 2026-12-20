# Lab on CT 194: manual setup
> **Deploy-rækkefølge:** følg [RUNBOOK.md](../../RUNBOOK.md). Denne fil er opslagsværk (geninstallation og detaljer).


The lab backend (`lab/`) runs on CT 194 (`p53/dashboard`, `192.168.0.194`, Ubuntu 24.04) next to the existing staging Pi app. Two users, two clones, two services:

| | Staging | Production |
|---|---|---|
| User | `lab-staging` | `lab` |
| Clone | `/opt/lab/staging` (branch `staging`) | `/opt/lab/prod` (branch `main`) |
| Service / port | `lab-staging` on 5101, mock mode | `lab` on 5100, real battlestation |
| Pull timer | `lab-staging-pull.timer` | `lab-pull.timer` |
| SSH key | none | `/home/lab/.ssh/id_ed25519` |

Units, sudoers rules and `requirements.txt` changes never arrive via a pull (CLAUDE.md rule): when one changes, repeat the matching step here.

Two parts, numbered in the order you run them: **Part A now** (staging, mock only), **Part B after merging the staging → main PR** (prod, real battlestation; before the merge `/opt/lab/prod/lab` doesn't exist on `main`). Each code block is one paste: it runs in its own `bash -e`, so the first failing command stops that block without closing your shell. CT 194 steps run as root (`pct enter 194` on the Proxmox host, or ssh as root).

# Part A: now (staging)

## 1. Staging lab on CT 194 (sudo)

```bash
bash -e <<'SETUP'
REPO=https://github.com/DKSteffensen/rpi-dashboard.git
# uv once for everyone (skip if `command -v uv` already prints a path)
command -v uv || curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin UV_NO_MODIFY_PATH=1 sh
useradd -m -s /usr/sbin/nologin lab-staging
install -d -o lab-staging -g lab-staging /opt/lab /opt/lab/staging
chown root:root /opt/lab && chmod 755 /opt/lab
sudo -u lab-staging git clone -b staging "$REPO" /opt/lab/staging
cd /opt/lab/staging/lab
sudo -u lab-staging -H uv venv --python 3.13 .venv
sudo -u lab-staging -H uv pip install --python .venv/bin/python -r requirements.txt
cp /opt/lab/staging/deploy/systemd/lab-staging.service /opt/lab/staging/deploy/systemd/lab-staging-pull.{service,timer} /etc/systemd/system/
echo 'lab-staging ALL=(root) NOPASSWD: /usr/bin/systemctl restart lab-staging' > /etc/sudoers.d/lab-staging
chmod 440 /etc/sudoers.d/lab-staging && visudo -cf /etc/sudoers.d/lab-staging
systemctl daemon-reload
systemctl enable --now lab-staging.service lab-staging-pull.timer
sleep 3; curl -s http://127.0.0.1:5101/api/lab/health; echo
SETUP
```

The repo is public, so the clones need no Git credentials (the same as the existing user `dashboard`).

## 2. Lock 5100-5101 to the Pi, inside CT 194 (sudo)

CT 194 has no Proxmox firewall (checked 2026-12-17: no `/etc/pve/firewall/194.fw`). Turning that on means `enable: 1` with an input policy of DROP for the whole CT, plus the datacenter firewall, which also governs the Proxmox host itself. So the lab ports are guarded inside the container instead, with one small nftables table that touches nothing but TCP 5100 and 5101: the Pi (`192.168.0.165`) and the container itself (pull-deploy's health check) get in, everyone else is dropped. SSH, 5000 and outbound traffic are unaffected, and the Proxmox host is not changed. `pct enter 194` on the host works whatever happens here.

Run as root on CT 194, any time (before the prod lab runs at the latest):

```bash
bash -e <<'SETUP'
command -v nft || (apt-get update && apt-get install -y nftables)
cat > /etc/nftables-lab.nft <<'NFT'
# Dashboard lab (deploy/lab/README.md step 2): only the Pi may reach the lab ports.
table inet lab_guard
delete table inet lab_guard
table inet lab_guard {
  chain input {
    type filter hook input priority 0; policy accept;
    iif "lo" accept
    tcp dport { 5100, 5101 } ip saddr 192.168.0.165 accept
    tcp dport { 5100, 5101 } drop
  }
}
NFT
nft -c -f /etc/nftables-lab.nft
nft -f /etc/nftables-lab.nft
# Load it at boot: nftables.service reads /etc/nftables.conf.
grep -q nftables-lab.nft /etc/nftables.conf || echo 'include "/etc/nftables-lab.nft"' >> /etc/nftables.conf
nft -c -f /etc/nftables.conf
systemctl enable nftables
nft list table inet lab_guard
SETUP
```

If `nft` answers "Operation not supported" or similar, stop and report it (the container may not be allowed to load firewall rules); nothing has changed then.

Checks: from the Pi, `curl -s -m3 http://192.168.0.194:5101/api/lab/health` answers; from your PC or phone on the LAN (not the Pi), `curl -m3 http://192.168.0.194:5101/api/lab/health` times out; `ssh` to CT 194 and the staging app on 5000 work as before. To undo: `nft delete table inet lab_guard`, then remove the `include` line from `/etc/nftables.conf`.

## 3. Pi: Caddy (sudo)

Do both sites now. Until the prod lab runs (Part B), the prod site answers `/api/lab/*` with 502, which the panel shows as LAB UNREACHABLE; the prod frontend has no AI panel before the merge anyway. Each site gets `handle /api/lab/* { reverse_proxy 192.168.0.194:<5100 prod | 5101 staging> }` as its first block (more specific than any `/api/*` handling, so it wins).

Run on the Pi. It makes a backup, inserts the two `handle` blocks right after each site's opening line (only if they aren't there yet), shows the change, checks the syntax with `caddy adapt`, and restarts Caddy; if anything fails it restores the backup and restarts again.

```bash
sudo bash -e <<'SETUP'
F=/etc/caddy/Caddyfile
BAK=$F.bak-$(date +%Y%m%d-%H%M%S)
cp -p "$F" "$BAK"
python3 - "$F" <<'PY'
import sys
path = sys.argv[1]
lines = open(path).read().split("\n")
sites = {"dashboard.dakrist.dev": 5100, "test.dashboard.dakrist.dev": 5101}
text = "\n".join(lines)
if "/api/lab/*" in text:
    print("Caddyfile already has /api/lab/*: nothing changed")
    sys.exit(0)
out, found = [], {}
for line in lines:
    out.append(line)
    s = line.strip()
    for site, port in sites.items():
        # top-level site line like "dashboard.dakrist.dev {" (also "https://...")
        if not line[:1].isspace() and s.endswith("{") and s[:-1].strip().split("://")[-1] == site:
            found[site] = found.get(site, 0) + 1
            out += ["\thandle /api/lab/* {", f"\t\treverse_proxy 192.168.0.194:{port}", "\t}"]
bad = [s for s in sites if found.get(s) != 1]
if bad:
    sys.exit(f"stopped, nothing changed: site line not found exactly once for {bad}")
open(path, "w").write("\n".join(out))
print("inserted /api/lab/* into both sites")
PY
diff -u "$BAK" "$F" || true
# `caddy validate` can't be used here: it provisions TLS and needs the Cloudflare token,
# which only the caddy service's environment has. `caddy adapt` checks the syntax only.
# The Pi's caddy.service has no reload, so it is restarted (a second or two of downtime;
# certificates are cached on disk).
if caddy adapt --config "$F" --adapter caddyfile >/dev/null && systemctl restart caddy && sleep 2 && systemctl is-active --quiet caddy; then
  echo "Caddy restarted. Backup: $BAK"
else
  cp -p "$BAK" "$F"; systemctl restart caddy || true
  echo "failed: restored $BAK and restarted Caddy"; exit 1
fi
SETUP
```

Roll back: `sudo cp -p /etc/caddy/Caddyfile.bak-<time> /etc/caddy/Caddyfile && sudo systemctl restart caddy` (the block prints the backup name).

## 4. Check staging (no sudo)

From the Pi:

```bash
curl -s http://192.168.0.194:5101/api/lab/health; echo   # env "dev"
curl -s https://test.dashboard.dakrist.dev/api/lab/ai/status | head -c 300; echo
```

Then open https://test.dashboard.dakrist.dev on the phone: the AI CORE section shows the mock panel. Logs: `journalctl -u lab-staging -u lab-staging-pull` on CT 194.

# Part B: after merging the staging → main PR (prod)

Run in this order. Each block is one paste; the end of each says what to send back.

## 5. Battlestation: firewall and sshd check (sudo)

First, because CT 194 needs SSH to battlestation in the next step. These lines work in fish too.

```bash
sudo ufw allow from 192.168.0.194 to any port 22 proto tcp
sudo ufw allow from 192.168.0.194 to any port 8001 proto tcp
sudo ufw status | grep 192.168.0.194
sudo sshd -T | grep -iE '^(acceptenv|permituserenvironment)'
```

Expected: two `ALLOW` lines for 22 and 8001 from 192.168.0.194, then `permituserenvironment no` (and at most an `acceptenv LANG LC_*` line). **Send the output back.**

## 6. CT 194, as root: prod lab + SSH key (sudo)

Creates user `lab`, clones `main`, installs the venv, units and sudoers rule, makes the SSH key and pins battlestation's host key. Safe to re-run.

```bash
bash -e <<'SETUP'
REPO=https://github.com/DKSteffensen/rpi-dashboard.git
EXPECTED=SHA256:u5B77iWiGDeU0ptwNjTcfH3SPv2F2mgNex5hSdMp8tw
id lab >/dev/null 2>&1 || useradd -m -s /usr/sbin/nologin lab
install -d -o lab -g lab /opt/lab/prod
[ -d /opt/lab/prod/.git ] || sudo -u lab git clone -b main "$REPO" /opt/lab/prod
cd /opt/lab/prod/lab
[ -x .venv/bin/python ] || sudo -u lab -H uv venv --python 3.13 .venv
sudo -u lab -H uv pip install --python .venv/bin/python -r requirements.txt
cp /opt/lab/prod/deploy/systemd/lab.service /opt/lab/prod/deploy/systemd/lab-pull.{service,timer} /etc/systemd/system/
echo 'lab ALL=(root) NOPASSWD: /usr/bin/systemctl restart lab' > /etc/sudoers.d/lab
chmod 440 /etc/sudoers.d/lab && visudo -cf /etc/sudoers.d/lab
sudo -u lab -H bash -c 'install -d -m 700 ~/.ssh; [ -f ~/.ssh/id_ed25519 ] || ssh-keygen -q -t ed25519 -N "" -C lab@dashboard -f ~/.ssh/id_ed25519; ssh-keyscan -t ed25519 192.168.0.168 2>/dev/null > ~/.ssh/known_hosts_battlestation'
if sudo -u lab -H ssh-keygen -lf /home/lab/.ssh/known_hosts_battlestation | grep -q "$EXPECTED"; then
  echo "HOST KEY OK"
else
  rm -f /home/lab/.ssh/known_hosts_battlestation
  echo "HOST KEY MISMATCH: stop and send this output"; exit 1
fi
echo "=== send this line back:"
cat /home/lab/.ssh/id_ed25519.pub
SETUP
```

Expected: `HOST KEY OK`, then one line starting `ssh-ed25519 AAAA` and ending `lab@dashboard`. **Send that line back** (it's a public key, safe to share).

## 7. Battlestation: authorize the key (no sudo)

Claude can do this one over Remote Control once you send the key. To do it yourself: open a terminal as `dakrist`, type `bash` first (these lines are bash, your shell is fish), put the line from step 6 between the quotes on the first line, and paste:

```bash
KEY='ssh-ed25519 AAAA... lab@dashboard'
cp -p ~/.ssh/authorized_keys ~/.ssh/authorized_keys.bak-$(date +%Y%m%d-%H%M%S)
grep -qF "$KEY" ~/.ssh/authorized_keys || echo "restrict,from=\"192.168.0.194\",command=\"/home/dakrist/.local/bin/ai-wrapper\" $KEY" >> ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys; tail -1 ~/.ssh/authorized_keys
exit
```

Expected: the last line shows `restrict,from="192.168.0.194",command="/home/dakrist/.local/bin/ai-wrapper" ssh-ed25519 AAAA... lab@dashboard`. The file already holds another key: this only appends (after a backup), and does nothing if the key is already there.

## 8. CT 194, as root: start prod and test (sudo)

```bash
systemctl daemon-reload
systemctl enable --now lab.service lab-pull.timer
sleep 3
curl -s http://127.0.0.1:5100/api/lab/health; echo
SSH="sudo -u lab -H ssh -i /home/lab/.ssh/id_ed25519 -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=/home/lab/.ssh/known_hosts_battlestation dakrist@192.168.0.168"
$SSH status | head -c 300; echo
$SSH 'start nginx'; echo "exit $? (expect 2)"
curl -s -m2 http://192.168.0.168:8001/models | head -c 200; echo
curl -s http://127.0.0.1:5100/api/lab/ai/status | head -c 300; echo
```

Expected: health with `"env": "prod"`; `status` prints JSON starting `{"gpus"`; `start nginx` prints a usage line and `exit 2`; `/models` prints JSON; the last line has `"reachable": true`. **Send the output back.** Then open https://dashboard.dakrist.dev on the phone: AI CORE shows the real GPUs and services. Logs: `journalctl -u lab -u lab-pull` on CT 194.
