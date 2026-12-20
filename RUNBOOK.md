# Daniels køreplan

Det her er det eneste dokument, du skal følge, når en ny version skal i drift. Det står i den rækkefølge, du gør tingene, og der står kun det, du selv skal gøre. Claudes egne trin står ikke her.

- **Fast forløb** gælder hver version og ændrer sig sjældent.
- **Næste version** har de ekstra trin, der hører til netop den version. Claude fylder den ud, når versionen er bygget, og tømmer den igen, når den er i drift.
- De gamle maskine-dokumenter er opslagsværk (geninstallation, baggrund, fejlsøgning). Du skal ikke læse dem for at deploye: [Pi](deploy/pi/README.md), [CT 194 / lab](deploy/lab/README.md), [battlestation](deploy/battlestation/README.md).

Regler for blokkene:

- Hver kodeblok er én indsætning. Overskriften siger **hvor** (maskine) og **som hvem** (dig eller sudo/root).
- Din shell er fish. Blokke markeret **bash** kræver, at du skriver `bash` først (og `exit` bagefter). Enkelte linjer uden markering virker i fish.
- Under hver blok står hvad du skal se. Står der **Send tilbage**, så indsæt hele outputtet i tråden.

---

## Fast forløb

### Fase 1: Test på staging

Claude har pushet til `staging` og åbnet en PR `staging → main`. Staging kører i mock mode og styrer ingen rigtige maskiner, så du kan trykke på alt.

**1.1 Tjek at staging kører den nye kode** (battlestation eller en hvilken som helst maskine på Tailscale, fish er fint)

```bash
git ls-remote https://github.com/DKSteffensen/rpi-dashboard.git refs/heads/staging
curl -s https://test.dashboard.dakrist.dev/api/health; echo
curl -s https://test.dashboard.dakrist.dev/api/lab/health; echo
```

Forvent: `commit` i begge health-svar er den samme hash som linjen fra `git ls-remote`, og `env` er `"dev"`. Er den gammel, så vent et minut og prøv igen (timeren kører hvert minut). Footeren på siden viser også de første 7 tegn af committen.

**1.2 Test på telefonen:** åbn https://test.dashboard.dakrist.dev og følg testlisten under "Næste version → Staging-test".

**1.3 Svar i tråden:** hvad du så, og om noget så forkert ud. Først når staging er godkendt, går du videre.

### Fase 2: Merge til prod

Merge er det samme som prod-deploy: Pi'en og prod-lab'en henter `main` af sig selv inden for et minut.

**2.1 Merge PR'en** på GitHub (knappen "Merge pull request" på PR'en), eller fra battlestation:

```bash
gh pr merge <nr> --merge
```

**2.2 Tjek at prod kører den nye kode** (Tailscale, fish er fint). Vent et minut efter merge.

```bash
git ls-remote https://github.com/DKSteffensen/rpi-dashboard.git refs/heads/main
curl -s https://dashboard.dakrist.dev/api/health; echo
curl -s https://dashboard.dakrist.dev/api/lab/health; echo
```

Forvent: `commit` i begge svar er hashen fra `git ls-remote`, og `env` er `"prod"`.

Er den stadig gammel efter 3 minutter, har pull-deploy sandsynligvis afvist committen og rullet tilbage af sig selv. Se loggen og **send den tilbage**:

```bash
# Pi
journalctl -u dashboard-pull -n 40 --no-pager
# CT 194 (som root: pct enter 194)
journalctl -u lab-pull -n 40 --no-pager
```

**2.3 Kør de manuelle trin** under "Næste version → Efter merge", i den rækkefølge de står.

**2.4 Brug den:** test på telefonen på https://dashboard.dakrist.dev som beskrevet under "Næste version → Prod-test". Sig til i tråden, når den virker. Claude synkroniserer derefter `staging` med `main` og rydder "Næste version".

### Rollback

Brug det, hvis den nye version er i drift, men opfører sig forkert. (Fejler selve deployet, ruller pull-deploy tilbage af sig selv, se 2.2.)

**R.1 Rul koden tilbage:** gå til den mergede PR på GitHub og tryk **Revert**. Det laver en ny PR mod `main`; merge den. Pi og lab kører den gamle kode et minut senere. Tjek med blokken fra 2.2.

**R.2 Rul de manuelle trin tilbage:** kun hvis versionen havde trin under "Efter merge". Hvert af dem har sin egen rollback-blok under "Næste version → Rollback". Kør dem i omvendt rækkefølge.

**R.3 Sig til i tråden**, så Claude kan finde fejlen og lave en ny PR.

---

## Næste version

Ingen ventende trin. v0.3 er i drift (2026-12-20). Når v0.4 er bygget, fylder Claude afsnittene herunder ud.

### Staging-test

_(tom)_

### Efter merge

_(tom)_

### Prod-test

_(tom)_

### Rollback

_(tom)_

---

## Hvis noget går galt

- **Battlestation starter headless og du vil have skrivebordet:** Ctrl+Alt+F3, log ind, `gui-on` (eller `sudo dashboard-gui start`). Eller Shut down og Power on fra dashboardet.
- **Dashboardet svarer 403 på telefonen:** telefonen er ikke på Tailscale. Tænd Tailscale.
- **AI-panelet viser LAB UNREACHABLE:** se `journalctl -u lab -n 40 --no-pager` på CT 194 og send det tilbage.
