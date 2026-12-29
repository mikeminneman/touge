# Silvergrass in the two pilot fields

The [combined installation](NAGAO_DRIVE.md) now uses all eight variants. Their native mesh bindings and placements passed offline readback. The following comparisons document the earlier studio study. The installed version still needs a drive for visibility, transitions and frame timing.

## Review the decision

Start with the [driver looking left](http://127.0.0.1:8711/susuki.html#pass), then look [straight ahead](http://127.0.0.1:8711/susuki.html#forward) and [back from the bank](http://127.0.0.1:8711/susuki.html#recovery). Twelve matched Unreal Engine 5.6.1 pairs keep the same 3,905 Minami transforms. At 11.369 km the bank camera sits 21 m left of the centreline. At a seated eye height of 1.33 m, the revised stems rise above the horizon and partly obscure the road. The driver can see over the cut shoulder. The flat studio ground exaggerates the bare strip near the road. The proxy omits the cabin, trees, cable and distant scenery. The sky and blue horizon are studio lighting.

| Distance from road edge | Original median | Revised median | Treatment |
| --- | ---: | ---: | --- |
| Through 4 m | 0.250 m | 0.228 m | 662 leaf-only patches |
| 4 to 6.8 m | 0.656 m | 0.702 m | Cut edge to emerging heads |
| From 6.8 m | 0.953 m | 1.475 m | 2,660 patches including 2,064 flowering |

Estimated heights use the top of the visible alpha mask in the near model on the local slope. The proposed 15–35 cm cut, 0.5–1 m transition and 1.3–1.7 m outer grass are artistic targets. The code retains natural variation and low forms at protected spots. In the outer band, median green leaf tips reach 1.040 m. The median head on flowering patches reaches 1.525 m. There are 259 patches at least 1.7 m high, with the tallest at 1.997 m. These are proposals for Japanese silvergrass. Neither species nor mowing height can be inferred from the local laser returns alone.

## Standing rule for exposed ground

Every bare spot needs a reason. Prefer measured cover. Use a deterministic, lower, leaf-only understory on compatible ground when raised support is absent, and record the inference. Leave unknown surfaces and unsupported habitats unresolved. Track legitimate gaps such as pavement, drains, rock, sightlines, cable equipment or explicit holds separately. Review the bare ground material even where a plant cannot fit. Keep terrain finish changes with the landscape team.

- Examine the [Minami low layer alone](http://127.0.0.1:8711/susuki.html?cover=minami&isolate=1#bend). Switch off **Isolate low cover** to use the original baseline. Eight Minami cameras repeat the full original RGB control and hidden background exactly across studies.
- Check the [Nagao bank at 100 m](http://127.0.0.1:8711/susuki.html?cover=nagao#shoulder) and [starting hollow](http://127.0.0.1:8711/susuki.html?cover=nagao#hollow). The original through-55 m hold remains. The upper bank and shoulders still show separated clumps and exposed ground. Private drive frames [4](http://127.0.0.1:8711/drive-frames.html?run=nagao-grass#4) and [6](http://127.0.0.1:8711/drive-frames.html?run=nagao-grass#6) prompted these checks. These study cameras use the surveyed grid. They do not reproduce each photo pose.
- Inspect the map below each comparison. Each 200 m strip extends 32 m beyond both road edges, sampled on a deterministic 0.6 m jittered grid in the horizontal plane. Curves stretch or compress the straightened display. Footprints use the existing 1.12 m scaled ground radius measured in each local plane. Masked leaves, occlusion, angle and LOD change the actual visible footprint. The sample counts cannot prove continuous pixel coverage.
- At Minami 1,414 samples within 4 m have a cable, opening or end-post clearance reason. Check the short ground treatment with barriers present. The busiest unresolved 10 m intervals on the right include Minami 11,270–11,290 and 11,310–11,320 m, and Nagao 110–120 m. The 55° steep mask denotes the current rock finish. It is not a geological observation.

| Pilot | Total samples | Original footprint | With low layer | Exclusions and holds | Fit unresolved | Spacing unresolved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Minami 11,200–11,400 m | 35,592 | 15,570 | 23,505 | 11,775 | 162 | 150 |
| Nagao 0–200 m | 35,524 | 17,771 | 22,502 | 12,873 | 55 | 94 |

Of 3,395 Minami additions, 1,008 have distributed raised returns. Of 2,695 Nagao additions, 1,169 have them. Remaining roots are procedural inferences from terrain and mapped habitat. Raised support requires a fitted ground plane with at least eight returns, under 0.16 m difference and 0.13 m RMS, at least 12 low returns across three or more quadrants, and spread above 0.08 m. Tests screen the final triangles, clearance, furnishings, aprons, drains, cables, open views and existing holds. All 97,440 low fan base endpoints lie 6–140 mm under the displayed surface. All 69,960 Fuji camera samples and 30,116 prior open Ashi rays pass for each final population, including 29/29 and 504/504 at guide 11,691 and 13,793 m looking −101°.

## Local reproduction and handoff

Requires the prior pinned Build 43 studio, original Minami and Nagao fields, their registered survey inputs, the local Unreal Engine 5.6.1 editor and the dashboard. Preserve proof folders. The commands below describe the original run in a fresh workspace with those inputs. The last step of each group stages results only on loopback. Rendering uses one editor at a time and four cores.

```powershell
uv run --frozen python -m integrations.susuki_height prepare build before after publish
uv run --frozen python -m integrations.sward v1 Nagao Minami
uv run --frozen python -m integrations.sward_export v1 assets prepare verify build before after review
```

The studio is under `.work/reviews/brush/minami-height/studio`. Map paths are `/Game/Minami/L_Minami` and `/Game/Minami/L_Mature`. The low layer uses separate copies in `.work/reviews/brush/sward/v1/{Minami,Nagao}/studio`. Each saved comparison checks HISM counts, every placement, collision disabled, material instancing, the three LOD triangle counts and a second capture with grass hidden. Drivers have 1.33 m eye height and sit 1.45 m left of the centreline. Off-road cameras use 1.33 or 1.50 m above local ground. Horizontal FOV is 81°. All 28 pairs have zero hidden-control pixels differing by more than three RGB levels.

All distances refer to timed metres unless marked guide. The B43 field register uses local east, north in metres and original survey Z, with no vertical correction. The review subtracts the registered origin Z, then the studio ENU anchor and reflects north to south before converting to centimetres. Stage transforms use east, survey Z, negative north. Keep the registered road lattice and all original non-pilot placements.

- The private handoff at `.work/reviews/brush/sward/v1/assets` contains three full mip chains, a manifest and eight meshes including the short Cover model. Seven variants use 120/56/24 triangles, and Cover uses 32/16/10. All share one original atlas. Each site's `studio/Study/native.json` holds proposed templates and transforms. Replace the original pilot groups by ID. Only Cover is additive. The combined totals are 7,300 and 8,678. Keep a distinct native mesh binding and derive bounds per variant. Do not reuse an old fixed top for the taller forms.
- Compare `verified.json`, `audit.json` and `samples.npz` in each pilot folder. Preserve all cockpit and recovery comparisons. The studio commands leave the game unchanged. Inspect culling, masked overdraw, transitions and frame cost during the combined drive before wider use.
- Existing inputs and attribution are unchanged. Processed by Touge from FY2019 Virtual Shizuoka via AIGID (CC BY 4.0), 現存植生図2024 (環境省生物多様性センター) and © OpenStreetMap contributors. See [data sources](../DATA_SOURCES.md). Keep private drives, survey files, generated assets and editor projects local.
