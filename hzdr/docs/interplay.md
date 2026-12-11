# Interplay

How DAMNIT couples to the rest of the constellation: what it consumes, what it
owns, which shared fact binds it, and what a change breaks. DAMNIT is the
**consumer, reconciler and campaign builder** - the one place the events and the
campaign context meet.

## Where DAMNIT sits

| From | To | What crosses |
| --- | --- | --- |
| Kafka `draco.trigger` | DAMNIT | numbered shot triggers |
| Kafka `planet.watchdog.events` | DAMNIT | file and product events |
| labfrog-sqlite-tools | DAMNIT | the portable campaign export |
| DAMNIT | a campaign NeXus file | the canonical per-campaign view |
| DAMNIT | scicat_plugin | a registration request |

## The shared facts DAMNIT owns

| Shared fact | Authority in DAMNIT | Consumers bound by it |
| --- | --- | --- |
| Event envelope `hzdr-event-v1` | `HZDREventV1` | the shot authority, the DAQ File Watchdog, the ASAPO harness |
| Metadata keys and units | `METADATA_KEY_REGISTRY` | NeXus Design Studio, shot-aligner packs, DAQ File Watchdog parsers, labfrog-sqlite-tools |
| `NXhzdr_target` profile | the writer and the NXDL | NeXus Design Studio transcription, labfrog-sqlite-tools, the hub's prose |
| Target crosswalk | `target-ontology.md` | labfrog-sqlite-tools, NeXus Design Studio |
| SciCat campaign request | the builder | scicat_plugin's canonical fixture |

## What a change breaks

| If you change... | ...then these must follow | Because |
| --- | --- | --- |
| A required field in the event envelope | every producer's vendored `hzdr_event.py` and the fixtures; a new schema version | the envelope is byte-compared |
| A metadata key or its unit | the registry, the NXDL, the NeXus Design Studio profile, every handler that claims the key | the key is claimed in three repositories |
| The `NXhzdr_target` profile version | the writer, the NXDL, the NeXus Design Studio transcription, every registered prose mention | the version is mirrored in prose and pinned in YAML |
| The target crosswalk | labfrog-sqlite-tools, NeXus Design Studio | the crosswalk is shared |
| The SciCat request shape | scicat_plugin's fixture | the fixture is byte-identical |
| The vendored aligner packs | shot-aligner, the NeXus Design Studio consumers table | DAMNIT vendors the aligner's packs |

## The coupling styles

- **Runtime contract:** the event envelope, the SciCat request, the SQLite
  export - bytes on a wire or in a file.
- **Design-time pin:** the profile, the catalogue and the aligner packs - DAMNIT
  vendors a pinned copy.
- **Documentation mirror:** the pages here that restate a key, unit or version.

## Where the coupling is checked

The cross-repository checks live in the `HZDR_combo` hub: the `contract` group
holds the envelope and the join keys, the `ontology` group holds the registry,
the profile and the crosswalk, and `nexus` builds a real campaign and validates
it. Run them from a populated combo checkout after changing a contract or a
profile.

## Reading order

- **How the repositories work together:** [System overview](system-overview.md).
- **The data model:** [Architecture](architecture.md).
- **The event schema:** [Event schema](event-schema.md).
