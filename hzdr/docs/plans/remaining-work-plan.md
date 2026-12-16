# Remaining work plan

What is still open in DAMNIT's part of the pipeline. Deployment state is not
kept here: the HZDR combo's `integration-status.json` owns it, and the
[protocol status](../status/protocol-status.md) has the detail per source.

**Status (reviewed 2026-12-16):** active. The server side runs. What is open
needs a real DRACO shot, or is deferred. The item numbers are stable, because
other documents cite them; the June 2026 version of this page is in git history.

Status legend: ✅ closed · 🔴 needs the live deployment · ⬜ deferred.

## 1. Merge the `shotcounter` branch ✅ (superseded)

Not needed. Since 2026-10-02 the shot authority (in planet-watchdog) writes
`draco.trigger` and issues every shot number. The branch
`feature/hzdr-canonical-trigger-event` stays parked and must not run beside the
authority, or one shot arrives twice (ledger `I3`, `I4`).

## 2. DAQ File Watchdog on the instrument PCs 🔴

Owned by planet-watchdog and fwkt-webapps (ledger `I6`). For DAMNIT it is
closed when one real instrument file, published from a lab PC, arrives in the
spool and is attributed to its shot.

## 3. Restart and replay on the deployment broker 🔴 (go-live gate, ledger `I5`)

The consumer and the builder run on the host. The roundtrip tests
(`api/tests/test_hzdr_broker_roundtrip.py`, marker `integration_docker`) run
against a local broker:

1. `cd kafka-broker-docker && docker compose up -d`
2. `$env:KAFKA_TEST_BROKER="localhost:9092"; pwsh hzdr/scripts/test-all.ps1 -DockerTests`

Open: the captured pass on the deployment broker. Restart the consumer in the
middle of a stream and confirm that no acknowledged event is lost and no spool
line is written twice. The steps are in fwkt-webapps' pilot runbook.

Test triggers reached the spool on 2026-12-01 (shot numbers 1–800, campaign
`unassigned`). They show that triggers arrive. They do not close this gate, and
most of them are noise.

## 4. LaserData/ASAPO sidecar ⬜

Optional, and outside the Kafka pilot. The SDK consumer is implemented in
`asapo-for-hzdr-damnit` and in DAMNIT's `RealAsapoSpoolConsumer`; neither has
run against a real ASAPO broker.

## 5. Full `shot_key` adoption in table and review rows ⬜

The shot-detail fetch uses the `by-key/{shot_key}` route; table row selection
and the ambiguous-review action still use `shot_number`.

**Do:** add by-key PATCH and review API routes, then move the table state and
the review action to `shot_key`.

## 6. Versioned JSON Schema publication ⬜

`regen_hzdr_event_fixtures.py` already emits the JSON Schema. Publish
`hzdr-event-vN.schema.json` under a stable URL when a second schema version
exists, not before.

## Order

Items 2 and 3 wait for the first real DRACO shot. Items 4 to 6 have no date.
