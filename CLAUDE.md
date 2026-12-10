# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Purpose
HZDR fork of DAMNIT-web: the **consumer and builder** at the end of the HZDR
data-management family. It ingests `hzdr-event-v1` events, matches them to
LabFrog shot records, builds the canonical per-campaign NeXus file + source
catalog, and serves them through a FastAPI/GraphQL API and a React frontend.
How the repos fit together: [hzdr/docs/system-overview.md](hzdr/docs/system-overview.md);
data model, campaign resolution and matching rules:
[hzdr/docs/architecture.md](hzdr/docs/architecture.md).

Pilot path: the shot authority on fwkt-webapps issues `shot_number` and
publishes Kafka `draco.trigger`; DAQ File Watchdogs publish
`planet.watchdog.events`; DAMNIT spools both, reconciles, builds NeXus and
registers it in SciCat. Only the authority's number is "the shot number";
LabFrog, Shotsheet and device numbers are counts. ASAPO (`consumer/asapo.py`)
is optional and outside the Kafka pilot.

`AGENTS.md` points here; this file is authoritative.

## Layout
A `uv` workspace for Python (`api/` member) plus a `pnpm` workspace for the
frontend (`frontend/apps/{app,demo,site}`). API: FastAPI + Strawberry GraphQL +
SQLAlchemy. Frontend: React/TypeScript with Vite.

## Commands

**API (Python, from `api/`):**
```
cd api
Copy-Item .env.test.example .env        # first time
.\scripts\damnit-api-dev.ps1            # dev server, reload on, localhost bind
.\scripts\damnit-api-deploy.ps1 -HostAddress 0.0.0.0 -Port 8000   # deploy-style
.\scripts\hzdr-dev.ps1                  # dev + HZDR provider setup, source smoke checks, optional frontend
```

**Frontend (from repo root):**
```
pnpm install
pnpm run dev:app          # Vite dev server at http://localhost:5173
# point it at the API via apps/app/.env or root .env:  VITE_API=http://127.0.0.1:8000
```

**Documentation screenshots** (disposable local package-emulator stack only;
`HZDR_CHROMIUM_EXECUTABLE` uses an installed Chromium):
```
uv run playwright install chromium  # one-time
uv run python hzdr/scripts/capture-screenshots.py
```

**Whole stack (API + frontend + local broker):**
```
pwsh hzdr/scripts/hzdr-launch.ps1            # or: bash hzdr/scripts/hzdr-launch.sh
pwsh hzdr/scripts/hzdr-launch.ps1 -? ; bash hzdr/scripts/hzdr-launch.sh --help
# flags: --no-api / --no-gui / --no-broker / --no-smoke / --validate-only / --init-config
```

**Tests:**
```
pwsh hzdr/scripts/test-all.ps1               # this repo + all sibling suites, with coverage maps
pwsh hzdr/scripts/test-all.ps1 -Repos damnit,planet-watchdog -WithAcceptance -NoCoverage
cd api && uv run pytest                 # API suite only
cd api && uv run pytest -k hzdr         # HZDR integration subset
cd api && uv run pytest tests/test_hzdr_spool.py::test_name   # single test
```

**Build the end products / utilities:**
```
uv run python api/scripts/hzdr-hdf5-builder.py --experiment-id <id> --campaign-timezone Europe/Berlin \
    --labfrog-sqlite <c>.sqlite --trigger-jsonl <triggers>.jsonl --output-nexus <c>.nxs
uv run python api/scripts/hzdr-container-worker.py --master <c>.nxs   # shot containers into <c's folder>/shots/ (or --output-root)
uv run python api/scripts/hzdr-compare-containers.py --damnit <campaign folder> --aligner <shot-aligner build>   # diff against shot-aligner's containers
uv run python api/scripts/hzdr-package-campaign.py --master <c>.nxs [--checksums] [--tar <c>.tar]   # PACKAGE.json + README + NDS verdict beside the master; copies nothing
uv run python api/scripts/hzdr-campaign-backfill.py [--apply]   # a campaign from shot-aligner's indexes: report, then index/rebuild/containers/compare
uv run python api/scripts/hzdr-evaluate-time-rule.py <shot-aligner>/shot_aligner/index/<date>.index.json --truth matched   # score the one-to-one time rule on a real shot day
uv run python api/scripts/hzdr-local-acceptance.py        # emulator events through Confirm Matches, no broker
uv run python api/scripts/hzdr-local-acceptance.py --real-topology   # the deployed flow rehearsed: unassigned triggers, export, schedule, multi-campaign build, a ruling
uv run python api/scripts/regen_hzdr_event_fixtures.py    # regenerate the canonical hzdr-event-v1 schema + sample fixtures
```

**Lint:** `cd api && uv run ruff check .` (Python); `pnpm run lint` / eslint (frontend); `pre-commit` is configured.
**API docs:** `uv run --group docs zensical build` in `api/` (`api/zensical.toml`).

## Architecture

### API (`api/src/damnit_api/`)
- `main.py` — FastAPI app. Its lifespan enters `consumer/bootstrap.py`'s
  `spool_lifespan`, which starts the enabled spool consumers and the builder
  auto-trigger. Fork-only wiring stays in `bootstrap.py` so `main.py` stays
  close to upstream's.
- `metadata/` — the HZDR integration:
  - `hzdr_event.py` — the canonical `HZDREventV1` model, authority for the
    cross-repo event contract (below), plus the metadata key registry and linter.
  - `hzdr_nexus.py` — builds the canonical NeXus bridge, matching/ranking,
    single-writer lock, atomic writes (`write_json_atomic`, `replace_with_retry`).
  - `hzdr_sources.py` — the `hzdr_sources.json` catalog: shots with
    `hdf5_path`, dataset listing/preview, review-level merge.
  - `hzdr_openpmd.py` — **preflight only, never a writer**: checks a reviewed
    NDS `OpenPMDProjectionPlan` against a canonical file, read-only, no
    `openpmd-api` dependency. Contract and path inventory:
    [hzdr/docs/plans/openpmd-projection-plan.md](hzdr/docs/plans/openpmd-projection-plan.md).
  - `hzdr_packs/` — diagnostic packs: one acquisition's files into one
    `NXdetector`, rewritten to h5py and held node-for-node to shot-aligner's
    references (`api/tests/fixtures/hzdr-reference/packs/`). **`hzdr_packs/vendor/`
    is shot-aligner code, vendored with LF line endings** (readers, pack
    manifests, NDS instrument catalogue, `mappings/`; pinned in `SOURCE.json`;
    ruff/pyright/pre-commit skip it). Fix it in shot-aligner and re-vendor
    with `hzdr/scripts/sync-hzdr-packs.{sh,ps1} --apply`; never edit in place.
  - `hzdr_containers.py` — per-shot containers
    `<campaign folder>/shots/<YYYYMMDD>_<shot_number:06d>.nxs`, written by
    `hzdr-container-worker.py` **outside the campaign lock** under its own
    `shots/.convert.lock`, rewritten only when the input fingerprint changes
    (`shots/.build-manifest.json`). The master links each container from its
    root (one relative `ExternalLink` per container) and indexes them in
    `/entry/shot_containers`. Exit `RELINK_EXIT` (3; 4 with a failure) asks
    the trigger for one more build. Orphaned containers go to `shots/.trash`
    (purged after 7 days). Design: [hzdr/docs/plans/container-writer.md](hzdr/docs/plans/container-writer.md).
  - `hzdr_aligner.py` — reads shot-aligner's day indexes (confirmed claims,
    Shotsheet backfill).
  - `scicat.py` — registers the campaign NeXus file in SciCat via the
    `scicat_plugin` HTTP boundary; best-effort post-step, never fails a build.
  - `services.py`, `routers.py`, `models.py`, `gql.py` — matcher/reconciler,
    REST + GraphQL, API models.
- `consumer/` — durable spool consumers (`spool.py` base, `asapo.py`,
  `kafka.py` with manual offset commit), one claim → write+fsync → ack → dedup
  loop. `builder_trigger.py` is **one global trigger** coalescing all
  consumers into one debounced builder run, never one per consumer, so the
  builder's lock and atomic publish are never contended.
  `campaign_builds.py` is multi-campaign mode.
- `contextfile/` — context-file machinery; HZDR additions `suggested.py`
  (starter `context.py`) and `assist.py` (Context Builder "Help me choose").
  Arguments read flat metadata keys, a `meta#a.b` path, or the registry key a
  legacy name maps to; `meta#shot_container` is the shot's container link name.
- `graphql/`, `runs/`, `_db/`, `auth/`, `shared/`, `_mymdc/` — upstream
  machinery. `shared/models.py` holds the shared field constraints,
  `shared/const.py` `DamnitType`. Outside local mode, upstream's
  `auth/permissions.py` `IsProposalMember` needs MyMdC membership; a user
  with no MyMdC client is a member of nothing.
- `metadata/models.py` `ProposalMeta`: **no Alembic migrations** — tables come
  from `SQLModel.metadata.create_all`; a new column needs the bootstrap script
  or a recreated DB in local dev.
- Upstream's `scripts/check-characters` runs in pre-commit and CI; fork-owned
  HZDR paths keep typographic punctuation and are marked `-check-characters`
  in `.gitattributes`.

### Frontend (`frontend/`)
`apps/app` (main UI), `apps/demo`, `apps/site`; `nginx/` for serving.
HZDR UI lives under `apps/app/src/hzdr/` (`pages/`, `components/`, `utils/`).
- `PrivacyPage` (`/privacy`): keep its "What we process" list in step with
  what the API stores.
- `ReviewMatchesPage` (`/review-matches`; `/link-shot-records` redirects) is
  where a person resolves what the builder will not guess: ambiguous and
  unmatched events, and `unassigned` shots (an experiment ruling).
- `ShotPage` keeps the selected shot in `?shot=`; fetches detail via
  `by-key/{shot_key}` when present, else `{shot_number}`.
- The campaign page stays DAMNIT's table of shots; cleanups go around the
  table, not into it. Labels for people live in `utils/format.ts`.
- Saved table views persist in `hzdr_sources.views.json` beside
  `hzdr_sources.json`, via `GET/POST/DELETE /metadata/hzdr/sources/{key}/views[/{id}]`.

### Configuration
Pydantic settings via `DW_API_*` env vars, `__` as nested delimiter. The
deployment template is `api/.env.production.example`; the settings classes
(`shared/hzdr_settings.py`) document every field. Non-obvious rules:
- The builder auto-trigger is one global block, `DW_API_HZDR_BUILDER__*`, not
  per-consumer flags. `ENABLED=true` needs `OUTPUT_NEXUS` or, in
  multi-campaign mode, `OUTPUT_ROOT` (+ `CURATED_ROOT`, `CAMPAIGNS`), which
  builds `<root>/<campaign>/<campaign>.nxs` with one shared catalog. Event and
  trigger inputs are derived from the running consumers' spool paths;
  `unassigned` events go to a shared `<spool>/_unassigned/` file every build
  reads. `CAMPAIGN_SCHEDULE` routes them by time; the export-record step keys
  on the authority's numbers only and never on typed LabFrog numbers
  (architecture.md §Campaign Resolution).
- `TIME_MATCH_AUTOASSIGN` (default `false`): time-based ranks only propose
  review candidates. `TIME_MATCH_ONE_TO_ONE` (default `false`): **keep it off
  for watchdog files**; raw instrument clocks run up to two minutes off and it
  mispairs them ([plan-time-rule-real-data.md](hzdr/docs/plans/plan-time-rule-real-data.md)).
- `ALIGNER_INDEX_DIR` / `ALIGNER_CAMPAIGNS` attach shot-aligner-confirmed
  files and build campaigns from its indexes
  ([plan-campaign-backfill.md](hzdr/docs/plans/plan-campaign-backfill.md));
  parsed days cache in `.aligner-cache/`.
- An unchanged campaign is not rewritten (`.<name>.nxs.build-stamp.json`);
  `--force` / `hzdr-rebuild.py --force` publishes anyway.
- `VALIDATION_PYTHON` (NDS's `.venv` python) runs
  `api/scripts/hzdr-nexus-validate.py` after builds; `CONTAINERS_ENABLED`
  starts the container worker around builds.
- `DW_API_HZDR_LASER__*` fills only gaps in `/entry/instrument/laser`
  (`damnit_source="config"`); a producer value always wins.
- `DW_API_METADATA__PATH_MAP` (`from=to` prefixes; malformed stops startup)
  is applied **at read time only** (API dataset listing/preview, Context
  Builder, data-product `reachable`) and by the container worker. The builder
  does not use it; nothing stored is rewritten.
- `DW_API_HZDR_SCICAT__*` is off by default. Structured JSON logging is on
  when `DW_API_DEBUG=false`.
- fwkt-webapps runs `hzdr/scripts/damnit-api-checkout.service.example` from
  `~/DAMNIT-web-hzdr` (settings in `api/.env`; update with `git pull --ff-only`,
  `uv sync --locked` in `api/`, restart). `damnit-api.service` is for an `/opt`
  install, not in use.

## Event schema contract (`hzdr-event-v1`)
`HZDREventV1` in `api/src/damnit_api/metadata/hzdr_event.py` is the
**authoritative** definition (`HZDR_EVENT_SCHEMA_VERSION = "hzdr-event-v1"`).
This table is its human-readable copy; update both together and regenerate
fixtures when the model changes.

**The top level is closed (`extra="forbid"`).** Only these keys may appear:

| Field | Type | Required | Constraint |
| --- | --- | --- | --- |
| `schema_version` | str | defaulted | must match `^hzdr-event-v1$` |
| `event_id` | str | yes\* | stable + deterministic; a publish retry must resend the same id |
| `experiment_id` | str | yes | canonical campaign id, or the sentinel `unassigned` (`UNASSIGNED_EXPERIMENT_ID`) when the producer does not know it |
| `shot_id` | str | yes | join key together with `experiment_id` |
| `shot_number` | int \| null | no (null) | issued only by the shot authority (planet-watchdog); a whole number (JSON integer >= 0; never a boolean, float or string); `null` is valid, not an error |
| `source` | str | yes | producer/source label |
| `kind` | str | yes | event kind, e.g. `draco.trigger` |
| `timestamp` | str | yes | UTC ISO-8601 |
| `transport` | str | yes | `kafka` / `asapo` / … |
| `payload_ref` | object | yes (may be `{}`) | traceability object; **open** (`extra="allow"`) |
| `values` | JSON \| null | no | small inline data only — see bounds below |
| `metadata` | object | no (`{}`) | free-form; consumers serialize the whole object to one JSON-text column |

\* `event_id` is required on the wire. `_normalize_event()` synthesizes one only when
loading a legacy file that omits it (`EVENT_REQUIRED_FIELDS` is the looser loaded-file set).

**Hard constraints**
- **No extra top-level fields.** The producer folds a legacy `trigger_role`
  into `metadata.trigger.role`; the normalizer keeps a `pop("trigger_role")`
  shim for older in-flight events.
- **Only the shot authority issues `shot_number`** (`planet-watchdog-shot-authority`
  on fwkt-webapps; `planet-watchdog/docs/SHOT_AUTHORITY.md`). Shotcounter
  counts and local counts are not shot numbers; they belong in `metadata`.
  `null` (no shot number) is expected, e.g. for an unattributed file event.
- **`values` is small data only:** ≤ `MAX_VALUES_ITEMS` (4096) leaf items
  **and** ≤ `MAX_VALUES_BYTES` (64 KiB) serialized (`check_values_size()`).
  Larger data goes by reference in `payload_ref`.
- **`payload_ref` is the traceability object, not `metadata`.** Set at least
  one field (`topic/partition/offset/uri/path/message_key/mongo_id/scicat_pid`).
- **Join key is `experiment_id + shot_id`.**

**Keeping copies in sync.** `regen_hzdr_event_fixtures.py` writes
`api/tests/fixtures/hzdr-event-v1.*`, vendored byte-identically into
`planet-watchdog/tests/fixtures/` and `shotcounter/tests/fixtures/` (the
latter only on its canonical-event branch). `hzdr_event.py` itself is vendored
into `planet-watchdog/watchdog_core/hzdr_event.py`. `hzdr/scripts/sync-hzdr-event.ps1`
checks the copies (`-Apply` fixes). Two more vendored sets come from
shot-aligner (`SHOT_ALIGNER_ROOT` overrides `../shot-aligner`; `--apply`/`-Apply`
re-vendors): `sync-hzdr-reference.{sh,ps1}` for `api/tests/fixtures/hzdr-reference/`
and `sync-hzdr-packs.{sh,ps1}` for `metadata/hzdr_packs/vendor/`.
`test-all.ps1` / `test-all.sh` run all three checks and stop on drift.

## Changelog and operations
Add an `hzdr/CHANGELOG.md` entry with each PR that changes behaviour.
`hzdr/docs/guides/operations.md` is the fwkt-webapps runbook (deploying,
rebuilding by hand, a build stuck in a CIFS write). Things to know:
- The auto-trigger rebuilds on export or event changes only, never on restart.
- Manual multi-campaign builds must name each campaign (`--campaign`) and pass
  `--campaign-timezone Europe/Berlin`.
- The deployed output root `/home/tippey/mnt/bigdata/HPLexp/nexus` is shared
  with shot-aligner's output: never delete it.

## Conventions and boundaries
- Local-first: prefer the local acceptance script and the harness broker. No
  real broker/Mongo/ASAPO calls unless the user explicitly changes scope.
- Do not read or print secrets, credentials, tokens, or auth files. Endpoints
  and tokens go in env-specific config, never in API code.
- **Builder invariants:** single writer per campaign and atomic publish of
  NeXus file + catalog. The lock (`hzdr_nexus.single_writer_lock`) records
  `host:pid:process-start`, reclaims a dead or reused PID on this host only
  (never by age), and never steals another host's lock; create/reclaim/release
  are serialized by a kernel lock on `<lock>.guard`. The container worker's
  lock also expires when another host stops refreshing it, and
  `WriterLock.refresh()` raises `LockLostError` after a takeover. Every writer
  must run the same lock code. Without kernel locks a stale lock is not
  reclaimed (remove it by hand). Renames over a published file go through
  `replace_with_retry` (Windows readers).
- `.ps1` and `.sh` launchers are kept in parallel; mind Windows/Linux
  differences and private GitLab dependencies.
- Root-level `scripts/` and other upstream-owned paths change only through
  upstream merges. HZDR material at the root lives under `hzdr/`; inside
  `api/`/`frontend/`, HZDR code keeps the `hzdr_`/`hzdr/` naming.
- Add characterization tests before risky refactors; make small patches. Fix
  React hook-dependency warnings properly rather than suppressing them.
- Git hosting: GitHub only (`ktippey-hzdr/DAMNIT-web-hzdr`; `upstream` =
  European-XFEL). Work on a branch, never push to `main`. Open PRs against the
  fork's `main` and **always pass `-R ktippey-hzdr/DAMNIT-web-hzdr`** to `gh`
  (without it a PR can land on upstream); merge with merge commits
  (`gh pr merge --merge`), so SHAs pinned in NDS and the combo stay reachable.
- HZDR keeps this fork: no upstream catch-up merges unless asked.
- Python through `uv` only (`uv sync --locked`, committed `uv.lock`); no
  global or `pip` installs.
- Collaborators' private details (names, unpublished results) stay out of this
  repo; describe their work generically.

## Decision ladder
1. Does this need to exist?
2. Can config (`DW_API_*` settings) or existing code solve it?
3. Can native Python/browser/stdlib solve it?
4. Can a tiny patch solve it?
5. Add tests/smoke checks first.
6. Only then refactor or add dependencies.

## Validation
- `cd api && uv run ruff check .` and `cd api && uv run pytest -k hzdr` for API/integration changes.
- `pwsh hzdr/scripts/test-all.ps1` before a cross-repo change (it runs the sibling conformance suites).
- `uv run python api/scripts/hzdr-local-acceptance.py` for an end-to-end check without a broker or sibling repos.
- NeXus output: `<nds>/.venv/bin/python api/scripts/hzdr-nexus-validate.py --master <c>.nxs` (or `HZDR_NDS_PYTHON=<that python> uv run pytest tests/test_hzdr_nexus_validate.py`); exit 1 on a master or container error.
- Frontend: `pnpm run dev:app` and verify in the browser; `pnpm run lint`.

## Schema constraints and current versions

The hub's alignment checker reads parts of this section: the registry table
rows, the bridge profile `Current value:` line and the `damnit-api` version
line. `api/tests/test_match_rank_docs.py` reads the first line under
"Match quality ranks". Keep their wording and format.

### Metadata key registry (binding, signed off 2026-07-02)

Rules for numeric `metadata.*` keys:
- **Bare keys, no unit suffix.** The unit per key is fixed in the table; the
  NeXus writer stamps it as `@units`, the SQLite export carries it in its
  `units` table. Superseded suffixed keys (`pulse_energy_j`, …) must not be
  used by new producers. The `properties` extras bag
  (`target-ontology.md` §4) keeps the `_unit` suffix.
- Code: `METADATA_KEY_REGISTRY`, `LEGACY_KEY_MAP`, `METADATA_KEY_VALUES`
  (string enums) and `lint_metadata_keys()` in `hzdr_event.py`, run on every
  normalized event. The linter **warns, never rejects** (legacy keys,
  off-vocabulary enum labels, unregistered `diagnostic.*` keys). The same
  polarization label in `DW_API_HZDR_LASER__POLARIZATION` is rejected.
- **Register a key here and in code before any producer emits it**; renaming
  one after the first producer emits it is a breaking change. New namespaces
  are change class `additive-metadata` and leave `hzdr-event-v1` unchanged.
- `simulation.*` (openPMD links, [hzdr/docs/openpmd-linking.md](hzdr/docs/openpmd-linking.md))
  is reserved and non-numeric: no rows, the linter ignores it.
- `metadata.producer.instance_id` and `metadata.instrument.id` are promoted to
  `/entry/source_events` columns (`""` when absent); other keys stay in
  `metadata_json`.
- `tps90_proton_energy` and `tps90_si11_energy` are separate keys because the
  species is the measurement. planet-watchdog's `simpleTPS_parser` claims
  neither: the species is only in the file name, not the header.
- `probe.delay` on any shot makes the build write the `/pump_probe` root entry
  (DAPHNE4NFDI laser pump-probe schema, [nexus-semantic-maps.md §6](hzdr/docs/nexus-semantic-maps.md));
  only `probe.type` `Optical Laser`, `Laser` and `UV Laser` give it a probe kind.

| Namespace | Key | Canonical unit |
| --- | --- | --- |
| `target.*` | `thickness` | nm |
| `target.*` | `diameter` | mm |
| `target.*` | `temperature` | °C (`degC`) |
| `target.*` | `gas_pressure` | bar |
| `laser.*` | `pulse_energy` | J |
| `laser.*` | `pulse_duration` | fs |
| `laser.*` | `wavelength` | nm |
| `laser.*` | `beam_pos_x` / `beam_pos_y` | mm |
| `laser.*` | `beam_waist_x` / `beam_waist_y` | um |
| `laser.*` | `repetition_rate` | Hz |
| `laser.*` | `polarization` | — (string enum: `LASER_POLARIZATION_VALUES`) |
| `laser.*` | `contrast_ratio` | — (dimensionless) |
| `laser.*` | `system` | — (string) |
| `laser.*` | `contrast_time` | ps |
| `laser.*` | `amplification_state` | — (string enum: `full`, `reduced`, `unamplified`) |
| `probe.*` | `source` / `type` | — (string) |
| `probe.*` | `wavelength` | nm |
| `probe.*` | `delay` / `delay_set` | ps |
| `sync.*` | `scheme` | — (string enum: `common oscillator`, `rf locked`, `trigger only`, `measured per event`) |
| `sync.*` | `delay_mechanism` | — (string enum: `optical delay line`, `electronic phase shift`, `bunch selection`, `pulse picking`, `trigger delay`) |
| `sync.*` | `time_zero` | ps |
| `sync.*` | `time_zero_method` / `time_zero_date` | — (string; ISO-8601 date) |
| `vacuum.*` | `chamber_pressure` | mbar |
| `vacuum.*` | `pre_shot_pressure` | mbar |
| `vacuum.*` | `rga_dominant_species` | — (string) |
| `run.*` | `facility`, `beamline`, `pi`, `start_utc`, `end_utc` | n/a (non-numeric) |
| `diagnostic.*` | `xray_counts` | counts |
| `diagnostic.*` | `detector_signal_mean` | — (arbitrary/dimensionless) |
| `diagnostic.*` | `alignment_score` | — (dimensionless, 0–1) |
| `diagnostic.*` | `tps90_proton_energy` | MeV |
| `diagnostic.*` | `tps90_si11_energy` | MeV |
| `diagnostic.*` | `radiation_dose` | uSv |
| `producer.*` | `instance_id` / `host` | — (string) |
| `instrument.*` | `id` | — (string or null; instrument-catalogue id) |
| `instrument.*` | `group` | — (string enum: `ions`, `electrons`) |
| `instrument.*` | `timing_role` | — (string enum: `on_shot`, `pre_shot`) |
| `instrument.*` | `format` | — (string; pack/format id) |
| `instrument.*` | `record_source` | — (string enum: `catalogue`, `catalogue+labfrog`, `watch_rule`, `none`) |
| `attribution.*` | `method` | — (string enum: `trigger_window`, `filename_counter`, `cadence`, `manual`) |
| `attribution.*` | `status` | — (string enum: `attributed`, `ambiguous`, `no_trigger`, `rescan`, `unregistered`) |
| `attribution.*` | `delta_s` | s |
| `attribution.*` | `candidates` | — (list of shot numbers) |
| `acquisition.*` | `time` | — (ISO-8601 UTC string) |
| `acquisition.*` | `time_source` | — (string enum: `filename`, `first_seen`, `mtime`, `none`) |
| `acquisition.*` | `laserdata_counter` | — (integer; LaserData's own row counter, provenance only, never a shot number) |

Rationale and HELPMI cross-walk:
[hzdr/docs/target-ontology.md §5](hzdr/docs/target-ontology.md#5-units-convention),
[hzdr/docs/standards-alignment.md §3.3/§3.5](hzdr/docs/standards-alignment.md#33-laser-parameters).

### NeXus bridge profile: `hzdr-canonical-shot-v8`

Stamped as `damnit_bridge_profile` on HDF5 root and `/entry/shots`. Current value: `"hzdr-canonical-shot-v8"`. **Bump it when the bridge table layout or a column's contract changes.**

What the profile versions added (detail in `hzdr/docs/architecture.md` and `hzdr/CHANGELOG.md`):
- v2 `/entry/shots/target_metadata_json`; v3 `/entry/source_events/producer_instance_id`;
  v4 `/entry/shots/experiment_id_source` (`labfrog` / `schedule` / `ruling` /
  `producer` / `unassigned` / `shotsheet`) and `/entry/source_events/instrument_id`.
- v5 `/entry/shots/labfrog_local_count`: LabFrog's Count, a user aid, **not an
  identifier**, never in place of `shot_number`, and deliberately not named
  `shot_number*`; `-1` where absent.
- v6 `/entry/shots/authority_shot_number`: the shot authority's number beside
  each shot (`-1` where none). A LabFrog-backed shot keeps LabFrog's own,
  possibly typed, number as `shot_number` and in its `shot_key`.
- v7 superseded LabFrog versions leave `/entry/shots` and `/entry/source_events`
  for `/entry/labfrog_history` (`NXcollection`, always written, with
  `superseded_by`); split by `hzdr_nexus.split_labfrog_history` inside
  `write_nexus_bridge`.
- v8 populated `fired_at`, `labfrog_date_time`, bridge `date_time` and
  synthetic LabFrog event timestamps carry offsets; older naive values are
  read in the campaign zone. Existing campaign files need a forced rebuild.

**Axes.** `/entry/shots/*` is the only shot-indexed group. `/entry/source_events` (event-indexed) and `/entry/data_products` (product-indexed) carry a `shot_key` column and must be *joined*, never zipped by position. `/entry/labfrog_history` is indexed by `history_index`, has no `shot_key`, and a history row is never a shot.

Additive views that leave the table columns unchanged: trigger-only rows
appended when a LabFrog NeXus file is preserved (`labfrog_shot_count` marks
the original prefix); `/entry/instrument/<instrument.id>` (`event_index` into
`/entry/source_events`; none for unregistered files); `/entry/shot_containers`.

### Match quality ranks (ascending, `hzdr_nexus.MATCH_RANK`)

`unmatched` (0) → `labfrog_only` (1) → `nearest_time` (2) → `time_one_to_one` (3) → `shot_number_time_window` (4) → `exact_day_shot_number_time_window` (5) → `aligner_confirmed` (6) → `shot_number` (7) → `exact_day_shot_number` (8) → `event_identity` (9) → `exact_transport_position` (10) → `exact_kafka_event_id` (11)

Higher rank wins when two matches compete for a shot; `_match_event_ranked`
tries them top down. The three time-based ranks (`_TIME_BASED_MATCH_QUALITIES`)
only propose review candidates unless `TIME_MATCH_AUTOASSIGN` is `true`, and
`shot_number` is used only while it is `false`. `time_one_to_one`
(`TIME_MATCH_ONE_TO_ONE`, `hzdr_nexus._pair_time_one_to_one`) and
`aligner_confirmed` (`ALIGNER_INDEX_DIR`, `hzdr_nexus._apply_aligner_claims`)
are off by default. `ambiguous` is a status, not a rank (`MATCH_RANK.get(q, 0)`).
Full order and reasoning: `hzdr/docs/architecture.md` §Matching.

### Review levels (ascending, `hzdr_nexus.REVIEW_LEVELS`)

`BASE` (matcher output, not stored) → `REVIEWED` (operator action) → `VERIFIED` (countersigned).
The highest decision per `event_id` wins when the `.review.jsonl` sidecar is merged at build time.

### API package version

`damnit-api` current: **`0.3.3`** (see `api/pyproject.toml`). Bump it when the public schema changes. `GET /config/version` reports it with the checkout's commit and `frontend_commit`; a frontend built with `VITE_DAMNIT_COMMIT` warns in its header when they differ, so an API-only pull needs no frontend rebuild.

## Keeping this file current

When a change makes anything in this file wrong (a path, command, branch,
authority or status), fix it in the same commit or merge request. Delete notes
that no longer hold instead of adding corrections beside them.
