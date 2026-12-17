# Battlestation: AI wrapper for the lab on CT 194

The lab on CT 194 reaches battlestation two ways: HTTP to the llama router on port 8001, and SSH with a forced command (`ai-wrapper`) for unit status and start/stop. Nothing here arrives by a pull: every step is manual, as user `dakrist` unless marked (sudo).

Design: `docs/v0.2-design.md`, Artifact 2 "Wrapper on battlestation".

## Status (2026-12-17)

Done by Claude over Remote Control: step 1 (wrapper), step 5 (`--models-max 1`; `--no-models-autoload` was dropped 2026-12-17), step 6 (GPU order), step 7 (linger). sshd runs (step 4). **What is left is in `deploy/lab/README.md` Part B, steps 5 and 7, in run order with copy-paste blocks.** The steps below stay as the reference for a reinstall.

## Steps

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
