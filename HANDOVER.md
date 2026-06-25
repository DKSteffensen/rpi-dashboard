# rpi-dashboard — Claude Code Handover

## Hvad er det her

Dashboard til homelab. Kører på en Raspberry Pi 1 Model B v1.2 (ARMv6, 512MB RAM). Tilgængeligt via `https://dashboard.dakrist.dev` (Tailscale only, Caddy reverse proxy → Bottle backend).

## Repo

`git@github.com:DKSteffensen/rpi-dashboard.git`

## Nuværende tilstand

Pipeline virker end-to-end: Bottle serverer statisk HTML via Caddy med Let's Encrypt cert. Lige nu er der kun en placeholder landingpage.

## Arkitektur

- **Backend:** Python + Bottle på Pi'en. Kører som systemd service (`dashboard.service`), port 5000. Caddy sidder foran og terminerer HTTPS (port 443).
- **Frontend:** React (Vite), bygges på battlestation (eller Legion), deployes som statisk build i `frontend/dist/`. Bottle serverer `dist/`. Pi'en har IKKE Node.js — al build sker andetsteds.
- **Database:** SQLite til status-logging (ikke oprettet endnu).

## Filstruktur (target)

```
rpi-dashboard/
├── backend/
│   ├── app.py              # Bottle backend + API routes + serves static build
│   ├── db.py               # SQLite setup + status logging
│   ├── commands.py         # WoL, SSH, ping wrappers
│   ├── dashboard.service   # systemd unit file
│   └── requirements.txt    # bottle
├── frontend/
│   ├── src/                # React source
│   ├── dist/               # build output, served af Bottle, COMMITTED to git
│   ├── package.json
│   └── vite.config.js
└── deploy.sh               # build + push + SSH pull + restart
```

## Opgaven: Byg v0.1

### Features

1. **Status-kort for to maskiner:**
   - **P53** (homelab server) — online/offline
   - **Battlestation** (desktop PC) — online/offline

2. **Knapper per maskine:**
   - **Wake** (WoL) — altid tilgængelig
   - **Shutdown** (SSH poweroff) — kun når maskinen er online

3. **Status-polling:** frontend poller backend API hvert ~5-10 sekunder

### Backend API endpoints

```
GET  /api/status          → { "p53": { "online": bool }, "battlestation": { "online": bool } }
POST /api/wake/p53        → sender WoL magic packet
POST /api/wake/bs         → sender WoL magic packet
POST /api/shutdown/p53    → SSH poweroff
POST /api/shutdown/bs     → SSH poweroff
```

### Kommandoer Pi'en kører (i commands.py)

**Status check (ping):**
```bash
ping -c1 -W2 192.168.0.199    # P53 (LAN IP)
ping -c1 -W2 192.168.0.168    # Battlestation (LAN IP)
```

**Wake-on-LAN:**
```bash
wakeonlan 98:FA:9B:D8:1C:27   # P53
wakeonlan 04:92:26:BE:4A:E3   # Battlestation
```

**Shutdown:**
```bash
ssh -o ConnectTimeout=5 root@192.168.0.199 'poweroff'              # P53
ssh -o ConnectTimeout=5 dakrist@192.168.0.168 'sudo poweroff'      # Battlestation
```

SSH keys er allerede sat op — Pi'en kan SSH til begge maskiner uden password.

### Frontend

- React + Vite
- Mørkt tema (dark mode default, `#0f1117` baggrund som i placeholder)
- 2 status-kort, ét per maskine, med online/offline indikator og knapper
- Pænt og simpelt — tænk minimal dashboard, ikke admin panel
- Polling: `fetch('/api/status')` hvert 5-10 sek
- Shutdown-knap bør have confirmation (den er destruktiv)

### Udviklings-workflow

1. Udvikl backend + frontend lokalt
2. `cd frontend && npm run build` → output i `frontend/dist/`
3. Commit og push (inkl. `dist/`)
4. På Pi: `cd ~/dashboard && git pull && sudo systemctl restart dashboard`

### Vigtige begrænsninger

- **Ingen Node.js på Pi'en** — frontend SKAL bygges før deploy
- **ARMv6** — kun Python, ingen tunge dependencies
- **Bottle, IKKE Flask/FastAPI** — allerede installeret og kørende
- **SQLite** — ingen server-process, bare `import sqlite3`
- **Én bruger** — ingen auth, ingen multi-user, Tailscale er adgangskontrol
- `frontend/dist/` committes til git (Pi kan ikke bygge)

### Stil-præferencer

- Dansk UI-sprog
- Mørkt tema
- Minimal, clean design
- Ingen unødvendige dependencies