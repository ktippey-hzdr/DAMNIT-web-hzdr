# Handoff

Updated: 2026-12-16, from the combo's `integration-status.json` and the host
report of 2026-12-03, not from a fresh look at the host. Earlier versions are
in git history.

## What is deployed on fwkt-webapps

The record is the combo's `integration-status.json` (DAMNIT: `I2`, `I5`, `I7`,
`I12`); the readable view is fwkt-webapps' deployment plan. In short:

- `damnit-api` runs `main` from the checkout `~/DAMNIT-web-hzdr`, with the Kafka
  spool consumer, the multi-campaign builder and the SciCat registration on.
  Every campaign is on bridge profile v7. A pull is not a deploy: restart the
  unit after `uv sync --locked`.
- **Test triggers reached the spool on 2026-12-01:** shot numbers 1–800,
  campaign `unassigned`. 1–788 are noise from a channel whose threshold was 0;
  789–800 look like the real shot line. No instrument file and no LabFrog
  record goes with them. The next shot is 801.
- No real DRACO shot has come through yet.

## A new beamtime (LabFrog Beamtime Setup)

Beamtime Setup is where a campaign is now prepared, one setup per campaign,
saved as revisions. Its **Outputs** include the form, one
`<PC>.watch_rules.json` per PC for the Share Dog, a `beamtime.toml` record for
hzdr-combo, and **the line for DAMNIT**: `DW_API_HZDR_BUILDER__CAMPAIGNS: add
<experiment_id>`. What to do with that line is in the operations guide,
[A new beamtime](../guides/operations.md#a-new-beamtime-from-labfrogs-beamtime-setup).
Its **Check connections** panel calls DAMNIT's `GET /config/health` when
LabFrog's `DAMNIT_API_URL` is set.

Trying Beamtime Setup with real data (LabFrog `plan.md` item 19: the watchdog
collection readable, `DAMNIT_API_URL`, `BEAMTIME_RULES_DIR`) is still open.
LabFrog was not ready in time for Helical coils 2026, so the next beamtime will
be the first one set up with it.

## Open

1. **SciCat duplicates.** New ones stopped with the content fingerprint (`I7`
   passed). The old replicates wait for a SciCat administrator: the service
   accounts may not delete them (`api/scripts/hzdr-scicat-duplicates.py`).
2. **The test triggers 789–800 stay ungrouped**, without a campaign (maintainer,
   2026-12-16). Keep it so when rebuilding: see the note on `--all-campaigns` in
   [Next on the server](../guides/next-on-server.md).
3. **The first real DRACO shot.** Then `uv run --no-sync poe
   check-shot-intake --restart-web` in `~/labfrog`. If nothing arrives, check
   the shotcounter → shot authority link (`tcp://172.31.4.53:2950`) first,
   not LabFrog.
4. Deployment-broker restart/replay evidence for DAMNIT (`I5`) and a real
   DAQ File Watchdog event in DAMNIT's spool (`I6`).
5. ASAPO/LaserData stays outside the Kafka pilot until asked.

## Safe local commands

From the DAMNIT repository root on Windows:

```powershell
.\hzdr\scripts\test-pilot-package.ps1 -NoCoverage
.\hzdr\scripts\hzdr-launch.ps1 -ValidateOnly
```

From `api`, the broker-free acceptance path is:

```powershell
uv run python scripts\hzdr-local-acceptance.py
```

Do not infer deployment health from the deterministic local tests.
