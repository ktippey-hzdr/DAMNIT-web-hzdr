# Interplay

How DAMNIT couples to the rest of the constellation: what it consumes, what it
owns, which shared fact binds it, and what a change breaks. DAMNIT is the
**consumer, reconciler and campaign builder** - the one place the events and the
campaign context meet.

## Where DAMNIT sits

DAMNIT is the **consumer, reconciler and campaign builder** - the one place the
events and the campaign context meet. The diagram shows the whole constellation
so DAMNIT's place is visible.

```mermaid
flowchart LR
    subgraph CAPTURE ["Capture"]
        SC["shotcounter"]:::producer
        LF["LabFrog"]:::app
    end
    subgraph NUMBER ["Numbering"]
        AU["shot authority"]:::producer
    end
    subgraph EVENTS ["Events"]
        PW["DAQ File Watchdog"]:::producer
        KB[("Kafka<br>draco.trigger<br>planet.watchdog.events")]:::broker
        AH["asapo-for-hzdr-damnit<br>staging and replay"]:::devtool
    end
    subgraph BUILD ["Build"]
        LST["labfrog-sqlite-tools"]:::app
        DW["DAMNIT<br>reconcile · build · API · UI"]:::app
    end
    subgraph OUT ["Output"]
        NX[("campaign NeXus")]:::store
        SCP["scicat_plugin"]:::app
        SCI[("SciCat")]:::store
    end
    subgraph DESIGN ["Design time"]
        NDS["NeXus Design Studio"]:::devtool
        SA["shot-aligner<br>vendored packs"]:::devtool
    end

    SC -->|"ZMQ"| AU
    AU -->|"draco.trigger"| KB
    AU -.->|"shot number"| LF
    AU -.->|"shot number"| PW
    PW -->|"planet.watchdog.events"| KB
    LF -->|"SQLite export"| LST
    LST -->|"projection"| DW
    KB -->|"hzdr-event-v1"| DW
    AH -.->|"spool"| DW
    DW --> NX
    DW -->|"registration request"| SCP
    SCP --> SCI
    NDS -.->|"profiles · catalogue · keys"| DW
    SA -.->|"packs · mappings"| DW

    classDef app fill:#d8f3ef,stroke:#0f766e,stroke-width:1.5px,color:#083f3a
    classDef producer fill:#fff3bf,stroke:#b7791f,stroke-width:1.5px,color:#5f3700
    classDef store fill:#e8edf3,stroke:#64748b,stroke-width:1.5px,color:#1f2937
    classDef broker fill:#e7e0f2,stroke:#7e57c2,stroke-width:1.5px,color:#2f1b4d
    classDef devtool fill:#ffffff,stroke:#94a3b8,stroke-width:1.5px,stroke-dasharray:4 4,color:#475569
```

## What one campaign build goes through

The same flow as a sequence, so the order and the decision at each step are
explicit. This is what DAMNIT does for one campaign.

The participant boxes carry the role colours used throughout this page
(violet broker, teal application, slate store), and the shaded bands group the
steps into phases.

```mermaid
sequenceDiagram
    autonumber
    box rgb(231,224,242) Broker
        participant KB as Kafka
    end
    box rgb(216,243,239) Applications
        participant LST as sqlite-tools
        participant DW as DAMNIT
        participant SCP as scicat_plugin
    end
    box rgb(232,237,243) Stores
        participant SCI as SciCat
    end

    rect rgba(126,87,194,0.10)
    Note over KB,DW: take in the sources
    KB->>DW: draco.trigger + planet.watchdog.events
    LST->>DW: campaign projection
    DW->>DW: normalize source events
    end

    rect rgba(15,118,110,0.10)
    Note over DW: resolve and build
    DW->>DW: resolve the campaign (LabFrog record, schedule, ruling)
    DW->>DW: match files to shots
    DW->>DW: build the campaign NeXus (atomic publish)
    end

    rect rgba(100,116,139,0.10)
    Note over DW,SCI: register
    DW->>SCP: registration request (path + metadata)
    SCP->>SCI: dataset + origdatablock
    SCI-->>SCP: PID
    end
```

A trigger arrives with `unassigned` as its campaign; DAMNIT resolves it, first
match wins: the LabFrog record with that shot number, the campaign schedule, a
reviewer's ruling; otherwise it stays `unassigned`.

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
