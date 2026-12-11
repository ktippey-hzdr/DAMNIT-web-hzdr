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

[combo]: https://codebase.helmholtz.cloud/fwk/fwkt/fwkt-data-management/infrastructure/hzdr-combo
