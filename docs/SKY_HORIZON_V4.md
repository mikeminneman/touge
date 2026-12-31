# Distant ground coverage in the local preview

V4 is an optional browser comparison for the combined Skyline stage. It adds visibility entries for existing signed terrain where the cropped regional mesh leaves the surveyed corridor open. It keeps every V3 face choice, original vertex, triangle winding, texture, material slot and near-range handoff. The registration contains no new geometry. Collision, asset placement, the game and deployment stay unchanged.

## What changed

A camera can see a narrow strip of sky through a distant hillside if the selected corridor faces end sooner than the regional faces begin. Checking only the skyline's highest elevation misses isolated openings below it. The [earlier study](SKY_HORIZON.md) covers V1 through V3.

For each of 2,993 additional positions the CPU sampler projects the registered V9 terrain in four directions. Within each horizontal sample it accumulates continuous vertical intervals covered by V3. It adds whole triangles from omitted areas wherever their projected interval is exposed. At a given 50 m camera band, the smallest selection unit is the existing 8 m face-centroid group. The worker includes one adjacent group on each side within the same packet. Group boundaries cannot wrap from one edge to the opposite edge. The 1,905 main positions use 2,048 horizontal samples per quadrant. A further 1,088 flank positions use 1,792. At the edge of a packed survey cell the worker keeps complete original triangles even when they span multiple cells.

The camera uses local east, north and up in metres, with the existing V9 origin. Timed distance and guide station are distinct. The preview resolves each timed distance to its guide position before selecting a band. Original near geometry covers the first 1,220 m, using the cached stream origin. The 1,220–1,260 m interval borrows ready near buffers for selected packets. Beyond 1,260 m the loader owns its distant buffers. An accurate *current* view is used for the request filter even while the near origin is held for up to 12 m.

### Evidence used for fitting

- Seed 6202601 gave 54 original V3 sky leaks in 18 cameras. An independent double-precision ray through each pixel hit genuine source terrain. Of the 54, 32 needed more faces in a selected tile and 22 needed a tile outside that camera band's selection. Regular sampling with an additional neighbouring band recovered 46. The final smaller study uses the regular observations in their own band plus direct ray evidence.
- The first comparison on seed 336475 gave 92 V3 leaks and 17 remaining leaks with both candidate widths. The 17 were confirmed by rays at 7,230.90 and 8,136.30 timed metres and added to the fit.
- All 71 rays are replayed as screen coordinates against the signed terrain. Each adds its nearest original group with the same one-cell buffer in the observed band and up to one neighbouring band in each direction. Both seeds are now training evidence. The worker rejects them for independent validation.

The final mask contains 12,464 additional band, tile and centroid-group combinations. It covers 263 unchanged V9 terrain packets, including five that V3 did not use. The sidecar is 485,141 bytes, with 10,332 camera-band to packet references and 4,724 distinct masks.

## Independent checks

Seed 284199 sampled 2,192 fresh poses and 818,835,213 terrain pixels at 982 × 552. This includes forward and reverse views, 512 inside-bend offsets, and 40 eight-frame groups that cross stream boundaries. Horizontal FOV ranges from 55° to 104°. An alternative with another whole ring of neighbouring cells had the same three residual sky pixels and added more triangles. The smaller candidate was retained.

| CPU measure | V3 | V4 |
| --- | ---: | ---: |
| Uncovered pixels with terrain in the full source | 44 | 3 |
| Views with uncovered pixels | 21 | 2 |
| Nearest source face missed | 946 | 877 |
| Views with a nearest-face miss | 60 | 44 |

V4 lost no previously covered V3 pixel and no previously retained nearest surface. A nearest-face miss can still show more distant ground. These counts concern settled terrain only, with no plants, structures, road overlays, browser depth quantization or live fetch delays. Triangles crossing the eye plane are excluded. A zero regression count cannot establish continuous coverage for every possible view.

A subsequent clean rebuild regenerated all four angular batches from source and produced the same sidecar byte for byte. Seed 4286166 then sampled 824,569,129 terrain pixels in another 2,192 poses. V3 missed 32 pixels in 22 views and V4 missed one pixel in one view. Nearest-face misses fell from 1,501 to 1,447 with no losses relative to V3. Across the two validation sets, 76 missing sky pixels fell to four in 4,384 poses. Both runs used the same mask.

| Timed metres | Heading offset | Pitch | FOV | Height above road | Right-positive lateral | Uncovered pixels |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 7,312.8662 | 173.10381° | 0.96494° | 87° | 0.59505 m | −2.27284 m | (732, 286), (733, 287) |
| 1,902.5730 | −28.06484° | 0.65018° | 81° | 1.44104 m | +3.33567 m | (877, 371) |
| 5,600.6646 | 59.52913° | −11.03752° | 55° | 2.19378 m | +0.25797 m | (377, 173) |

These coordinates start at zero in the upper left. For exact undamped poses see the generated `moving-284199/sample.requests.json` entries 731 and 1556 and `moving-4286166/sample.requests.json` entry 560. Rounding the camera or changing render resolution can change individual pixels. A separate double-precision intersection recovered all four omitted groups. In table order these are band 151, tile `1_-23` groups 64 and 33, band 43, tile `3_-25` group 133, and band 117, tile `7_-41` group 130. None was added to the fitted mask.

## Motion and request costs

Use `horizonV4(gl, meta, notify, fail)` from `site/sky-horizon-v4.mjs`. Continue to pass the cached near origin and supply the complete live view as the fourth argument to `far.update(stream.origin, view.guide, stream.active[0], view)`. The fifth constructor argument `{prewarm:false}` disables request filtering for a matched control. Without a view the loader requests the complete selected list.

The filter keeps original draw order. It prioritizes requests whose source bounds intersect the current frustum and adds 24° at each edge plus 16 m of plane padding. Previously loaded or running packets stay available until normal expiry. The independent near loader continues to own every borrowed packet. `report.horizonVisiblePending` counts currently visible distant source boxes waiting for data. `report.horizonDeferred` counts safely omitted off-screen requests. The existing pending and blocked fields also include in-flight prefetches. Track the two horizon counters, render timings and moving images together. Visible boxes can be occluded by nearer objects.

| Camera sequence | V3 packet MB | V4 unfiltered MB | V4 filtered MB | V4 mean / peak extra triangles |
| --- | ---: | ---: | ---: | ---: |
| 544 paired 94° | 387.77 | 474.47 | 262.79 | 48,278 / 473,274 |
| 272 forward 81° | 194.88 | 238.23 | 117.12 | 41,045 / 473,274 |
| 272 reverse 81° | 195.65 | 239.00 | 129.44 | 58,186 / 414,992 |
| 272 reverse 94° | 195.65 | 239.00 | 130.38 | 63,819 / 468,855 |

These are modelled sums of encoded packet bytes for ordered, fully settled views at 50 m steps. They exclude the manifest, near passes, disk or network cache effects and concurrent loads. Peak filtered requests at a single paired step were 39 packets. The 95th percentile was 14, compared with 13 in V3. Estimated V4 mean and peak paired draw calls are 22.6 and 239 versus the V3 peak of 232.

An abrupt turn can expose a packet before it arrives. Each quick pull below starts with a cold cache settled at one of the 544 initial headings. Angles are counterclockwise rotations about world up. Counts use conservative source bounds. The last two columns are separate maxima. They estimate pressure on the three concurrent fetches and cannot predict delay or FPS.

| Instant yaw change | Affected starting views | 95th percentile missing packets | Peak missing packets | Peak encoded MB |
| ---: | ---: | ---: | ---: | ---: |
| ±15° | 0 each | 0 | 0 | 0 |
| +30° | 24 | 0 | 24 | 5.04 |
| −30° | 41 | 2 | 17 | 5.21 |
| +45° | 49 | 4 | 72 | 13.91 |
| −45° | 77 | 12 | 56 | 14.08 |
| +90° | 151 | 30 | 97 | 20.01 |
| −90° | 164 | 38 | 92 | 17.94 |
| 180° | 260 | 60 | 97 | 20.20 |

Useful stress points include the final left-facing view at 13,550 m for a large turn and 2,600 m left for the opposite direction. Start with yaw −31°, pitch −7°, FOV 94°, lateral −1.45 m, height 1.4 m. Compare gated and ungated V4 under the same motion and wait for both near and far queues to settle before taking reference screenshots.

## Replay

Use the existing private V9 preview, V1 `original02`, V2 `depth02` and V3 `guard01` directories from the prior study. This requires the project Python environment, Node and its local .NET 10 SDK. The CPU worker uses two logical processors and creates a **fresh** folder under `.work/skyline/lab/sectors/b/horizon/`. A reused output name fails. No step installs or runs the game.

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
uv run --frozen python -m integrations.sky_horizon_v4 replay-v4 --seed 284199
uv run --frozen python -m integrations.sky_horizon_v4 replay-v4-check --reuse replay-v4 --seed 4286166
uv run --frozen pytest -q tests/test_sky_horizon_v4.py tests/test_sky_horizon_depth.py tests/test_sky_horizon.py
node --test site/sky-horizon-v4.test.mjs site/sky-horizon.test.mjs
node integrations/sky_horizon_v4_cost.mjs --check-packets
```

The first command reconstructs the samples and performs a fresh CPU comparison. The second replays only signed hit files after recomputing and validating every camera batch. In both cases the 71 fitting rays are intersected again. The output names are `fit-v4.json` and `lab-horizon-v4.json`. The browser sidecar SHA-256 is `bcf67fdd911e9f8d2c732afd420759ffa43fc0d7a5abc4199853b44817f089ba`. A different parent, camera registration, hit record or final mask stops generation. Keep all raw and derived packet data private.

The Node cost check reads the signed V9 index, guide and V3 and V4 sidecars from the local generated preview. With `--check-packets` it also validates every V3 group against V4, decodes each signed V4 source and applies every distinct mask on its actual terrain buffer. The registered check covered 263 source packets, 10,024 inherited references, all 10,332 references in V4 and 4,893 distinct packet and mask combinations. It emits JSON on standard output and never contacts the viewer server. The builder writes only to the study folder. Integration into the local dashboard is a separate step.
