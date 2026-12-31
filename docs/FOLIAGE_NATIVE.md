# Skyline native foliage trials

The registered parent is the six-file Detailed stage. Each trial starts from that same parent. A ticket selects complete, independent JSONL layers. An omitted layer leaves the other source poses unchanged. Keep the source survey, private game data, build outputs, mounts, verification files and user footage outside Git. Only the authoring code and portable tests belong in source control.

## Inputs and local replay

Use a Windows checkout with the existing locked environment, the registered Detailed archive and its private reverse conversion, the signed original placement reports, the pinned local map generator reader and compression runtime, local game mappings, retoc and the .NET 10 SDK. These private tools and content are not bundled. This workflow needs no editor session, game launch or network. It deliberately stops if parent, mapping, reader, model kit, existing IDs or tool pins differ. A new parent needs a new reviewed registration.

1. Keep the approved inputs under `.work`. Each line is one JSON array `[id, template, east, up, south, qx, qy, qz, qw, sx, sy, sz]`. Coordinates are Stage IR metres and up is the absolute LAS height. A normalized quaternion and positive non-mirrored scales operate in this same frame. The optional four trailing values are positive radius and height in metres, layer and role strings. The placement writer checks those fields but uses measured mesh bounds. It never fits heights or removes source warnings.
2. Prepare the reviewed ticket. Use a list under `layers` containing `name`, `file` and `sha256`, optionally `tile_m` and `cull_m`. Paths resolve from the repository root. Set `diagnostic_only` for synthetic placement tests. For the two original hedges add the approved `hedge_kit_sha256` at the top level and include both species. Every source ID must be unique across layers and earlier placements.
3. Pin the ticket independently. Select fresh output labels. Existing folders are never overwritten. Run these commands from the project root with PowerShell. The recorded v3 keys below are a local replay example. A new run has a new summary digest because the trial path and elapsed times change.

```powershell
$uv = '.work/tools/uv.exe'
$ticket = '.work/skyline/growth/v3/ticket.json'
$pin = 'f04e30b06f731acd9ec544a73973981807a4aaf5be4a436b2ba80b411c72acbe'
& $uv run --frozen --offline --no-sync python -B -m integrations.foliage_native grass03-replay $ticket $pin
$prior = '921ba752cfa06e9c6e3748165a353e0faa5abfbb72f00ff3a363b26eea1a582b'
& $uv run --frozen --offline --no-sync python -B -m integrations.foliage_native_audit grass03 $prior grass03-review
& $uv run --frozen --offline --no-sync python -B -m pytest -q tests/test_foliage_native.py tests/test_foliage_native_hedge.py
```

The second command audits the previously registered `grass03` package. For a new trial, select its name and independently reviewed summary digest. The build writes `.work/skyline/foliage-native/<trial>/` and the reverse reader writes `audit/<review>/` beneath the same root. The audit requires enough space for the reversed cell and its added kit. The private commands write only to fresh review locations.

## Placement and draw distances

Each layer uses independent square bins with side length 384 m by default. Bins use floor division, including negative positions. Within a bin, placements share a template, mesh, collision-free hierarchical instanced static mesh component and cull range. Batches split at 8,192 instances. The upstream tree selects leaf capacity from the measured LOD0 vertex count. Source IDs track the native permutation. The inherited 43 components remain in order. They include the 26,634 existing placements and the 31 rally control placements.

All distances in this table are metres. Values are the authored instance start and end cull distances. Material fade support, platform settings and camera behavior still require a drive. No material fade is guaranteed by the distance fields alone.

| Registered group | Start | End |
|---|---:|---:|
| Near and middle cover | 80 | 125 |
| Other near and middle Susuki | 100 | 150 |
| GrassTall / HighGrass | 85 / 110 | 130 / 165 |
| Near and middle willow | 120 | 175 |
| Original bamboo and coppice | 140 | 205 |
| Grove trees | 550 | 760 |
| Hillside trees | 800 | 1,100 |
| Hillside grass / willow | 165 / 175 | 240 / 250 |
| v3 infill | 72 | 108 |

The layer controls accept the classes `sward`, `ground`, `shrub`, `tree` and, with the approved hedge option, `hedge`. An explicit template overrides its class. The job stores the final integer centimetre ranges. The two original hedge meshes use 144, 56 and 16 triangles. All three texture chains and the two-sided, instancing-enabled parent material were checked in a private mounted view. Existing stock foliage is referenced in place.

## Archive and validation details

The gameplay cell contains a 338,010,178-byte visual export at zero-based index 882. To keep memory bounded the writer holds that export aside during actor editing. Packing streams back the exact original bytes and adjusts all following offsets. Registered single-body SHA-256 is `6eca761091cedaaf1a2e997f371670c8fd3dfdbd7441fbdd7d38edbba4df85e2`. Each pre-existing body must match except the precise owner list append. Creation dependencies, root attachment, object paths, collision-disabled flags and all existing package IDs are checked. A partial scratch conversion is never a usable stage.

- For stock and existing Susuki only, the cell changes and the remaining 252 chunks stay identical.
- Hedges add two meshes, one material instance and three textures. The cell and container header change. All 251 other chunks stay identical. Retoc sorts imported packages, moving 17 existing class or template indices. The validator remaps by package name, checks public export hashes and requires unchanged payloads. The new header must match the approved full-conversion graph. Retoc inventory pads 20-byte content tags with twelve zero bytes.
- The mounted reader resolves each new mesh and compares every placement against its source ID in the Stage frame. The independent reverse audit checks legacy header lengths and body digests for the cell and six additions. It rebuilds model boxes from the serialized matrices and measured mesh bounds. It also rejects unreachable nodes, overlapping children, transformed roots, missing leaves and wrong scale ranges.

| Offline trial | Added instances | Components | Cluster nodes | Six files, bytes |
|---|---:|---:|---:|---:|
| v2 hedge02 | 435,138 | 1,130 | 10,694 | 826,433,505 |
| v3 grass03 | 688,310 | 1,474 | 13,773 | 861,188,369 |

Both trials had a maximum mounted position deviation below 0.208 mm and a maximum reconstructed cluster bound difference below 0.176 mm. Those values quantify numeric serialization precision only. They say nothing about the geographic accuracy of inferred plants. The v3 reverse converter peaked near 1.03 GB working set on this laptop. These checks do not establish playability, GPU load or frame rate.

## Release ownership and rollback

Only a reviewed, non-diagnostic `dist` folder with exactly six independent files is eligible for a later switch. Never use `view`, `probe`, `scratch`, `back` or a linked mount as a deployment source. The release owner controls the switch. This workflow leaves the live mod directory and game installation alone.

Before a switch, verify the live six-file receipt with the read-only removal plan in `scripts.pilot_files`. Compare it to the prior signed distribution. Retain a new private backup with a byte copy of the live receipt at its root and independent single-link copies of the prior six under `dist`. Preserve earlier backups. Run `scripts.switch_skyline` without the apply flag to compare the source and candidate to the live inventory. It expects the backup receipt digest and candidate summary digest. The dry run alone does not check content warnings, diagnostic status, available disk or whether ACR is closed. The release owner verifies those separately. After any authorized switch, re-read the live receipt and six hashes and preview the reverse plan with `--rollback` alone. Actual rollback and any game session remain separate operations.
