# Battlestation: AI wrapper for the lab on CT 194

The lab on CT 194 reaches battlestation two ways: HTTP to the llama router on port 8001, and SSH with a forced command (`ai-wrapper`) for unit status and start/stop. Nothing here arrives by a pull: every step is manual, as user `dakrist` unless marked (sudo).

Design: `docs/v0.2-design.md`, Artifact 2 "Wrapper on battlestation".

## Status (2026-12-17)

Done by Claude over Remote Control: step 1 (wrapper), step 5 (`--models-max 1`; `--no-models-autoload` was dropped 2026-12-17), step 6 (GPU order), step 7 (linger). sshd runs (step 4). **What is left is in `deploy/lab/README.md` Part B, steps 5 and 7, in run order with copy-paste blocks.** The steps below stay as the reference for a reinstall.

## v0.3: headless boot and GUI buttons

Design: `docs/v0.3-design.md`, Artifact 2 "Battlestation". These files make a power-on from the dashboard's **Headless** button skip the desktop, and let the dashboard start and stop the desktop. Any failure gives the normal desktop boot. Install them **after the staging → main merge**, from a throwaway copy of `main` (your dev checkout stays on its branch).

**Every block below is bash, and your shell is fish: open a terminal and type `bash` first.**

```bash
git -C /mnt/Development/Projects/Web/rpi-dashboard fetch origin main
git -C /mnt/Development/Projects/Web/rpi-dashboard worktree add --detach /tmp/rpi-main origin/main
```

### 1. Root files (sudo, Daniel)

One paste. It backs up anything it would overwrite (nothing is expected), installs the six files, checks the sudoers file with `visudo -cf` before it goes into `/etc/sudoers.d` (stops if the check fails), and reloads systemd. Nothing starts or stops now: the units only run at the next boot.

```bash
sudo bash -e <<'SETUP'
cd /tmp/rpi-main/deploy/battlestation
TS=$(date +%Y%m%d-%H%M%S)
for f in /usr/local/lib/dashboard/boot-mode /usr/local/sbin/dashboard-gui \
         /etc/systemd/system/dashboard-boot-mode.service /etc/systemd/system/dashboard-boot-done.service \
         /etc/systemd/system/plasmalogin.service.d/dashboard-headless.conf /etc/sudoers.d/dashboard-gui; do
  if [ -e "$f" ]; then cp -p "$f" "/root/$(basename "$f").bak-$TS"; echo "backup: /root/$(basename "$f").bak-$TS"; fi
done
install -d -o root -g root -m 755 /usr/local/lib/dashboard /etc/systemd/system/plasmalogin.service.d
install -o root -g root -m 755 boot-mode /usr/local/lib/dashboard/boot-mode
install -o root -g root -m 755 dashboard-gui /usr/local/sbin/dashboard-gui
install -o root -g root -m 644 dashboard-boot-mode.service dashboard-boot-done.service /etc/systemd/system/
install -o root -g root -m 644 plasmalogin-headless.conf /etc/systemd/system/plasmalogin.service.d/dashboard-headless.conf
# sudoers ignores file names with a dot, so the .new file is inert until the check passes.
install -o root -g root -m 440 sudoers-dashboard-gui /etc/sudoers.d/dashboard-gui.new
if visudo -cf /etc/sudoers.d/dashboard-gui.new; then
  mv /etc/sudoers.d/dashboard-gui.new /etc/sudoers.d/dashboard-gui
else
  rm -f /etc/sudoers.d/dashboard-gui.new; echo "visudo check FAILED: sudoers file not installed"; exit 1
fi
systemctl daemon-reload
echo "--- design test 14: systemd-analyze verify (expect no lines about the dashboard units)"
systemd-analyze verify /etc/systemd/system/dashboard-boot-mode.service /etc/systemd/system/dashboard-boot-done.service plasmalogin.service || true
echo "--- drop-in (expect the three lines Wants=, After=, ConditionPathExists=)"
systemctl cat plasmalogin.service | grep -A4 'dashboard-headless.conf'
echo "--- installed OK"
SETUP
```

Expected: `/etc/sudoers.d/dashboard-gui.new: parsed OK`, no `systemd-analyze` lines that name `dashboard-boot-*` or `dashboard-headless.conf` (lines about other units are older and not ours), the drop-in printed, and `installed OK` last.

Then the sudo check, **as yourself, not root** (`sudo -k` first forgets a cached password, so the test is honest):

```bash
sudo -k
sudo -n -l /usr/local/sbin/dashboard-gui start; echo "exit $?"
setsid -w sudo -n -l /usr/local/sbin/dashboard-gui start </dev/null; echo "exit $?"
```

Expected, twice: `/usr/local/sbin/dashboard-gui start` and `exit 0`, with no password prompt. The second line runs without a terminal, like the wrapper under sshd.

Send back: the output of both blocks.

Clean up the copy afterwards (not before: the install block reads from it): `git -C /mnt/Development/Projects/Web/rpi-dashboard worktree remove /tmp/rpi-main`.

### 2. Wrapper (no sudo)

Done by Claude on 2026-12-20, before the merge (the new wrapper only adds the `gui` key and the `gui` commands; the v0.2 lab ignores both). Repeat only for a reinstall:

```bash
cp ~/.local/bin/ai-wrapper ~/.local/bin/ai-wrapper.bak-v02
install -m 755 /tmp/rpi-main/deploy/battlestation/ai-wrapper ~/.local/bin/ai-wrapper
SSH_ORIGINAL_COMMAND=status ~/.local/bin/ai-wrapper | python3 -m json.tool | tail -3
```

Expected: the last lines show `"gui": "active"` while the desktop runs. Roll back: `cp ~/.local/bin/ai-wrapper.bak-v02 ~/.local/bin/ai-wrapper` (the lab then shows no GUI state, and the GUI buttons answer "wrapper has no gui command").

### Uninstall / roll back (sudo)

Every boot is a desktop boot again once the drop-in is gone:

```bash
sudo bash -e <<'UNDO'
rm -f /etc/systemd/system/plasmalogin.service.d/dashboard-headless.conf
rmdir /etc/systemd/system/plasmalogin.service.d 2>/dev/null || true
rm -f /etc/systemd/system/dashboard-boot-mode.service /etc/systemd/system/dashboard-boot-done.service
systemctl daemon-reload
rm -f /etc/sudoers.d/dashboard-gui /usr/local/sbin/dashboard-gui /usr/local/lib/dashboard/boot-mode
rm -f /run/dashboard-headless
echo "removed: next boot is a normal desktop boot"
UNDO
```

### If a headless boot leaves you without a desktop

The screen stays black on tty1 (the display manager owns it, even when it was skipped). Press Ctrl+Alt+F3, log in, and run `gui-on` or `sudo dashboard-gui start`. Or SSH in and run the same. Or from the dashboard: Shut down, then Power on (the normal button boots to the desktop).

### Notes

- `boot-mode --dry-run` (as root: `sudo /usr/local/lib/dashboard/boot-mode --dry-run`) asks the Pi and prints what it would decide, without touching the marker. It still uses up a pending headless flag on the Pi.
- The journal line of every boot: `journalctl -b -u dashboard-boot-mode` shows `boot-mode: headless` or `boot-mode: desktop (<reason>)`.

## Music apps and Chatterbox link: updated wrapper (no sudo)

Installed by Claude on 2027-01-01 (approved by Daniel), in two rounds: the music apps (the v0.3 wrapper is kept as `ai-wrapper.bak-v03`), then Chatterbox's readiness (`ai-wrapper.bak-music`). The new wrapper only adds units and keys, so it works with the older lab too and can be installed before the merge. For a reinstall, from a checkout of the repo:

```bash
cp ~/.local/bin/ai-wrapper ~/.local/bin/ai-wrapper.bak-$(date +%Y%m%d-%H%M)
install -m 755 deploy/battlestation/ai-wrapper ~/.local/bin/ai-wrapper
SSH_ORIGINAL_COMMAND=status ~/.local/bin/ai-wrapper | python3 -m json.tool | tail -14
```

Expected: `units` lists `ace-music` and `yue2-groove`, and `readiness` names each of `chatterbox`, `ace-music` and `yue2-groove` that is running. Roll back: `cp ~/.local/bin/ai-wrapper.bak-v03 ~/.local/bin/ai-wrapper` (the two rows then read UNKNOWN). The Open links need `tailscale serve` on ports 23765 and 7860 (`tailscale serve status`); Chatterbox needs no serve rule, only port 8004 open in the firewall.

## v0.2 steps


1. **(no sudo)** Install the wrapper:
   ```bash
   mkdir -p ~/.local/bin
   cp deploy/battlestation/ai-wrapper ~/.local/bin/ai-wrapper   # from a checkout of the repo
   chmod 755 ~/.local/bin/ai-wrapper
   SSH_ORIGINAL_COMMAND=status ~/.local/bin/ai-wrapper | python3 -m json.tool   # read-only check
   ```
2. **(no sudo)** Authorize CT 194's key. Take the public key printed in `deploy/lab/README.md` step 6 and append one line to `~/.ssh/authorized_keys` (the file already has another key: append, never overwrite), built from `authorized_keys.line` (replace the placeholder with the key):
   ```bash
   mkdir -p ~/.ssh && chmod 700 ~/.ssh
   echo 'restrict,from="192.168.0.194",command="/home/dakrist/.local/bin/ai-wrapper" ssh-ed25519 AAAA... lab@dashboard' >> ~/.ssh/authorized_keys
   chmod 600 ~/.ssh/authorized_keys
   ```
   `restrict` turns off port forwarding, PTY and agent forwarding, `from=` accepts the key only from CT 194, and `command=` means the key can run nothing but the wrapper.
3. **(sudo)** Check what sshd lets clients pass: `sudo sshd -T | grep -iE 'acceptenv|permituserenvironment'`. Expected: no `acceptenv` beyond the usual `LANG LC_*`, and `permituserenvironment no`. (The wrapper also ignores its `WRAPPER_*` test variables whenever it runs under sshd.)
4. **(sudo)** sshd must be running and enabled: `systemctl is-active sshd`; if not, `sudo systemctl enable --now sshd`.
5. **(no sudo)** `llama.service` (user unit) runs with `--models-max 1` in `ExecStart` and **without** `--no-models-autoload` (dropped 2026-12-17, see the design changelog): a request from Open WebUI or opencode loads a model on its own, and the panel is just the other way to load. To get the panel as the only loader again, add `--no-models-autoload` next to `--models-max 1`, then `systemctl --user daemon-reload && systemctl --user restart llama`. `llama` is not enabled at boot; the panel starts it.
6. **(no sudo)** GPU order: `~/AI/llama.cpp/build/bin/llama-server --list-devices` must list `CUDA0` as the RTX 5070 and `CUDA1` as the RTX 2070 SUPER, matching `cuda` in `lab/ai/config.py`. If it is the other way round, swap the two `cuda` values there (the model labels depend on it).
7. **(no sudo)** Linger: `loginctl show-user dakrist -p Linger` must say `Linger=yes` (it did on 2026-12-17). If not: `loginctl enable-linger dakrist`.
8. **(sudo)** Firewall: if UFW is active (`systemctl is-active ufw`), allow CT 194:
   ```bash
   sudo ufw allow from 192.168.0.194 to any port 22 proto tcp
   sudo ufw allow from 192.168.0.194 to any port 8001 proto tcp
   ```
9. **Checks from CT 194** (as root on CT 194, after `deploy/lab/README.md` step 6; user `lab` has no login shell):
   ```bash
   SSH="sudo -u lab -H ssh -i /home/lab/.ssh/id_ed25519 -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=/home/lab/.ssh/known_hosts_battlestation dakrist@192.168.0.168"
   $SSH status
   $SSH 'start nginx'; echo "exit $? (expect 2)"
   curl -m2 http://192.168.0.168:8001/models | head -c 200
   ```

Updating the wrapper later: repeat step 1. It is not deployed by the pull timers.
