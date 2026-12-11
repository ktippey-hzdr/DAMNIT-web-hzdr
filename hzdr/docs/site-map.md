# Site map

What DAMNIT's documentation contains, and where everything that is not in it
lives. DAMNIT has no published Pages site; the pages below are read in the
repository.

## What this documentation is

DAMNIT's own documentation: the system overview, the data model and matching
rules, the event schema, the NeXus profile and semantic maps, the target
ontology, and the integration roadmap.

It is **not**:

- the operator hub - deployment topology and access belong to `fwkt-webapps`;
- a producer's documentation - those stay in their repositories;
- a second authority for the event envelope or the metadata keys. The pages
  describe them; the code is the authority.

## The documentation, page by page

| Page | What it answers |
| --- | --- |
| [README](README.md) | The documentation index |
| [System overview](system-overview.md) | How the repositories work together |
| [Architecture](architecture.md) | The data model and matching rules |
| [Event schema](event-schema.md) | The `hzdr-event-v1` envelope |
| [NeXus semantic maps](nexus-semantic-maps.md) | The writer paths and the semantic maps |
| [`NXhzdr_target` profile](nxhzdr-target-profile.md) | The target application profile |
| [Target ontology](target-ontology.md) | The target crosswalk |
| [openPMD linking](openpmd-linking.md) | The openPMD projection |
| [Standards alignment](standards-alignment.md) | The HELPMI/NeXus crosswalk |
| [Integration roadmap](status/integration-roadmap.md) | Per-item status and remaining work |
| [Interplay](interplay.md) | How DAMNIT couples to the constellation |
| [Site map](site-map.md) | This page |

## Where everything else lives

| Location | Holds | In this documentation? |
| --- | --- | --- |
| `hzdr/docs/` | These pages | yes |
| `api/` | The API, the metadata registry and the NeXus writer | no - described in [Architecture](architecture.md) |
| `frontend/` | The web UI | no |
| `hzdr/nxdl/` | The NXDL application definition | no - described in [`NXhzdr_target` profile](nxhzdr-target-profile.md) |
| `hzdr/scripts/` | The contract sync and test workers | no |
| `HZDR_combo` hub | The cross-repository checks | no - [external][combo] |

## How the pages relate

| Page | Leads to |
| --- | --- |
| README | System overview, Architecture |
| System overview | Architecture, Event schema |
| Architecture | NeXus semantic maps, Target ontology |
| Interplay | the contracts and the producers bound by them |

## How the pages relate

The documentation is organised by kind. The diagram shows the reading order and
which page each other page leans on.

```mermaid
flowchart LR
    README["README<br>the index"]:::app
    SYS["System overview<br>how the repos work together"]:::app
    ARCH["Architecture<br>data model · matching"]:::app
    EV["Event schema<br>hzdr-event-v1"]:::app
    NEX["NeXus semantic maps<br>writer paths"]:::app
    PROF["NXhzdr_target profile"]:::app
    ONT["Target ontology<br>the crosswalk"]:::app
    ROAD["Integration roadmap<br>status"]:::app
    INT["Interplay<br>how it couples"]:::app

    README --> SYS
    README --> ARCH
    SYS --> ARCH
    SYS --> EV
    ARCH --> NEX
    ARCH --> ONT
    NEX --> PROF
    ONT --> PROF
    README --> ROAD
    README --> INT
    INT -.->|"the contracts"| EV

    classDef app fill:#d8f3ef,stroke:#0f766e,stroke-width:1.5px,color:#083f3a
```

## Which page answers which question

| Question | Page |
| --- | --- |
| How do the repositories work together? | [`system-overview.md`](system-overview.md) |
| What is the event envelope? | [`event-schema.md`](event-schema.md) |
| How are files matched to shots? | [`architecture.md`](architecture.md) |
| Where does a field go in NeXus? | [`nexus-semantic-maps.md`](nexus-semantic-maps.md) |
| What is the target profile? | [`nxhzdr-target-profile.md`](nxhzdr-target-profile.md) |
| How do target fields map? | [`target-ontology.md`](target-ontology.md) |
| What is still open? | [`status/integration-roadmap.md`](status/integration-roadmap.md) |
| What breaks if I change a contract? | [`interplay.md`](interplay.md) |

## The build's own stages

DAMNIT consumes, reconciles and builds. The diagram shows the stages and the
page that explains each one.

```mermaid
flowchart LR
    S1["consume<br>Kafka + SQLite export"]:::devtool
    S2["normalize<br>source events"]:::devtool
    S3["reconcile<br>resolve campaign · match shots"]:::devtool
    S4["build<br>campaign NeXus"]:::devtool
    S5["register<br>SciCat request"]:::devtool

    S1 --> S2 --> S3 --> S4 --> S5
    S2 -.->|"event-schema.md"| P1["the envelope"]:::app
    S3 -.->|"architecture.md"| P2["the matching rules"]:::app
    S4 -.->|"nexus-semantic-maps.md"| P3["the writer paths"]:::app

    classDef app fill:#d8f3ef,stroke:#0f766e,stroke-width:1.5px,color:#083f3a
    classDef devtool fill:#ffffff,stroke:#94a3b8,stroke-width:1.5px,stroke-dasharray:4 4,color:#475569
```

[combo]: https://codebase.helmholtz.cloud/fwk/fwkt/fwkt-data-management/infrastructure/hzdr-combo
