# Hakone • material review 01

## Trial contract · 28 December 2026

All 4.VQ cards belong to [Visual]. Keep Pilot 04 (429.926 MiB) installed. Freeze its six files, receipt, report, prepared inputs and preview. Use the southbound road camera at 1.32 m, horizontal 80° field, −3° pitch offset, zero lateral shift. Fixed preview sun, shadows and haze. Distances below follow the timed midpoint in metres. Only tune against 0–153 m. Reserve 500–607 m, including the runoff, for a separate pass.

| Card | Observation, hypothesis and pass condition |
| --- | --- |
| 4.VQ.001 | [Two private drives](http://127.0.0.1:8711/stage.html?view=drives&shot=5) and [hood match](http://127.0.0.1:8711/stage.html?view=match&shot=5). Record the source identity and check the same twin summit against both descents. The HUD estimate is approximate. |
| 4.VQ.002 | [153 m](http://127.0.0.1:8711/stage.html?m=153). High confidence in a green cast, lower confidence in the lighting cause. Test a cool, subdued green midtone response on the existing satellite layer at 2048² and 1024². Reject a flat grey hollow, lost skyline, colour seams or shifts to near grass, water or road. Supply evidence to 4.29. |
| 4.VQ.006 | [Grid](http://127.0.0.1:8711/stage.html?m=0). Repeating bright grain likely comes from the block map. Reduce flecks, weather the foot and lighten coping. Compare 512² with 256² at 311 and 440 m. Reject lost holes/joints, new lines at panel ends or distracting bright trim. |
| 4.VQ.003 | [Markers](http://127.0.0.1:8711/stage.html?m=153). The 30 cm white boxes dominate cable supports. Compare slimmer silhouettes on the same axes in WebGL only. Reject vanishing edge cues. Carry dimensions and geometry warnings to 4.28 and 4.30. |
| 4.VQ.004 | Verify cooked textures and compare three warm passes each. Provisional ceilings versus Pilot 04 are +1 MiB packaged, no extra texture payload or geometry and no repeatable p95 regression over 10% or new visible hitch. Resolve ties in favour of smaller textures if they hold up in motion. |
| 4.VQ.005 | Match the in-game hood view, read bends and measure ACR separately. Requires coordinated install and drive with Mike and the main worker (4.24, 4.29). No automatic promotion. |

## Recommendation

**Keep Lean for the next controlled ACR comparison.** [Hold for original at the summit](http://127.0.0.1:8711/visual.html?set=v1&v=lean&m=153), [isolate the wall](http://127.0.0.1:8711/visual.html?set=v1&v=lean&m=0&layer=walls) or [ride from the last turn](http://127.0.0.1:8711/visual.html?set=v1&v=lean&m=500). Balanced is a useful detail check. I saw no reason at speed to spend another 2.13 MiB on it. Leave the default export and installation at Source until the drive.

### What the driver should see

| Layer and real reference | Target | Failure to watch for |
| --- | --- | --- |
| [G10★ドライバー downhill, 4:43–45](https://www.youtube.com/watch?v=t8QqWWLHZyM&t=283s) · leafy, broken cloud | Separate cool twin summit, olive near bank and paler last ridge. Retain some green in shadow and vary value across the face. | Mint-green pasture in Drive 04, stretched fields in 03 or purple everywhere. At [118 m](http://127.0.0.1:8711/visual.html?set=v1&v=lean&m=118) keep the cable silhouette legible against the dark slope. |
| [saso0000 downhill, 3:52–55](https://www.youtube.com/watch?v=ixwybNtUDGM&t=232s) · dry tan grasses, hazier sky | Low broken scrub and slim pale posts lead through the bend. The verge stays warmer than the twin peak. | Bare continuous green strip, regularly repeated crowns, scrub concealing an actual opening, a white slab as large as the supports. Compare [the 15 cm study](http://127.0.0.1:8711/visual.html?set=v1&v=lean&m=350&cm=15). |
| [Japan Drive+ uphill, 16:47–50](https://www.youtube.com/watch?v=0tRaf0sMR3g&t=1007s) · low morning sun, autumn colours | Subdued sloping diamond masonry, darker damp patches, lighter concrete cap and a narrow gutter. Right uphill corresponds to left downhill. | Sparkling aggregate, sharp repeated stamps, a bright border at each return or missing holes. Compare [311 m](http://127.0.0.1:8711/visual.html?set=v1&v=balanced&m=311) with [440 m](http://127.0.0.1:8711/visual.html?set=v1&v=lean&m=440). |
| [saso0000 at 3:52](https://www.youtube.com/watch?v=ixwybNtUDGM&t=232s) and [Japan Drive+ at 16:47](https://www.youtube.com/watch?v=0tRaf0sMR3g&t=1007s) | Worn warm centre marking, narrower off-white edge paint with a visible margin, grey pavement and a separate lip. | Pure uniform white stripes, vanishing width, or mistaking the gutter for a painted edge. Both packages retain original paint, asphalt and drainage. |

I viewed the recordings in the official muted player. These are Hakone Skyline sequences. The beam on adjacent Ashinoko is a poor guide to this cable run. Season is a visual impression. Camera roll, lens, light, exposure, survey position and capture date differ or are unknown. No player imagery was retained. The [source register](../DATA_SOURCES.md) includes credits and prior overcast and reverse views.

**Contains modified Copernicus Sentinel data 2023.** Survey © 静岡県 VIRTUAL SHIZUOKA FY2019 via AIGID (CC BY 4.0), relief USGS SRTM via Mapzen, lake © OpenStreetMap contributors (ODbL). The local WebGL comparison uses the prepared mesh before ACR overlap handling. The hood, engine shadows, native vegetation assets and post-processing are absent.

### Findings and handoff

- **4.VQ.001 / 002.** At 153 m timed (about 331.1 m survey), [Drive 04 frame 5 versus 03 frame 6](http://127.0.0.1:8711/stage.html?view=drives&shot=5) and [the approximate camera](http://127.0.0.1:8711/stage.html?view=match&shot=5) show a real change of material. ACR shadows are much deeper on the right. The original viewer's Slate and Violet presets at 15% both read better than green. Violet pushed the lit crest further toward mauve than the two descents. I chose a subtler blue-grey with a dusty cast. Only Slate and Violet share the same light and haze settings in the old viewer. The new three-way comparison keeps both fixed at Source.
- **4.VQ.006.** Lean leaves the holes and joints readable from the grid with less bright grain. Balanced resolves finer mortar when parked. Subtle repeated panels and the stepped upper edge remain visible at 311 m. The cap also colours the ends. I saw no new bright stripes at the returns. Neither pass changes panel geometry.
- **4.VQ.003.** At 350 m the original white boxes dominate the near edge. I prefer 15 cm for another test. At 10.8 cm the far posts become hard to distinguish from cable supports. The width control rescales only horizontal offsets about the original axes. All options keep the same 30 boxes, 360 submitted triangles and one preview draw. Neither trial adds a texture or changes a package. The pinned builder flagged ten post triangles deeper than its corridor limit at car height, deepest 0.30 m against a reported 0.23 m limit. Route this to the placement owner with 4.30. Reducing width alone would also change the builder's tolerance.
- **Worst view and next investigation, 4.VQ.007.** At [411 m](http://127.0.0.1:8711/visual.html?set=v1&v=lean&m=411) the near bank gives way to an abrupt dark right shoulder. There is a thin blue sliver. Its identity remains uncertain. High confidence in the visible contrast, low confidence in any single cause. The existing 60 m rim blend, baked illumination and the engine's own shadows are competing explanations. After 4.VQ.005 compare the rim in unlit and lit views at fixed exposure. Keep measured clearings open. Test sparse, seed-stable low clumps only behind supported spans once the terrain is accounted for. Require unchanged openings and readable wires, inspect leaf shimmer and report added instances, materials and cost. No new planting claims.
- **Reserved pass.** The 500 m bend remains readable against the cooler shoulder. The foreground rolls through the finish and the last ridge remains distinct at [607 m](http://127.0.0.1:8711/visual.html?set=v1&v=lean&m=607). The bright transition behind the cable and parallel kinks remain. The buried end near 361.88 m, seven openings and wire shapes stay with 4.24 and 4.28. The frozen HUD cannot locate a runoff screenshot. Moving samples showed no obvious new material pop. Frame sampling cannot rule out subpixel shimmer or certify the game.

### Why this transfers

Turn 10's [track art account](https://forza.net/en-GB/news/forza-motorsport-fujimi-kaido) informed the two-direction landmark review. We use the real road as the reference. Epic separates [atmospheric scattering](https://dev.epicgames.com/documentation/en-us/unreal-engine/sky-atmosphere-component-in-unreal-engine) and [physical material parameters](https://dev.epicgames.com/documentation/en-us/unreal-engine/physically-based-materials-in-unreal-engine). This trial changes diffuse colour only. A video pixel cannot specify albedo or roughness. For later foliage, follow [procedural point and seed control](https://dev.epicgames.com/documentation/en-us/unreal-engine/procedural-content-generation-overview-for-unreal-engine) and [cluster visibility guidance](https://dev.epicgames.com/documentation/en-us/unreal-engine/foliage-mode-in-unreal-engine). Validate batching and LOD transitions in the actual builder. We borrowed the repeatable camera approach from [AMD's profiling guide](https://gpuopen.com/learn/unreal-engine-performance-guide/).

The optional [ridge transform](../src/touge/visual.py) applies to green-dominant satellite midtones before blending with surveyed ground and inserting the lake mask. It retains 15% of the original channel deviations where the mask is strongest and cools the neutral component. The mask is a colour heuristic. It can affect green fields and miss trees. There is no baked camera distance or station rule. The [masonry treatment](../integrations/visual_masonry.py) suppresses bright flecks and adds mild vertical runoff with seed 7325. Both operate on uncompressed masters. Lean box-filters the completed square images before BC1 encoding. The full-size UV lattice, 128² coping and lake material remain shared between trials.

A material check used decoded RGB and BOX reduction to a common 1024² grid. On the 697,624 original texels with G−R ≥ 14, G−B ≥ 10 and 65 ≤ G ≤ 125, median G−R fell from 20 to 3 levels in both variants. Median channel range fell from 27 to 9 in Lean and 10 in Balanced. On 256² wall maps, the 99th percentile of encoded BT.709 weighted RGB fell from 111 to 99. These are texture statistics only. They do not predict the game render. Leave 4.29's material transfer and exposure test open.

## Cost and motion · 4.VQ.004

[Local receipts and per-file bytes](http://127.0.0.1:8711/generated/visual/v1/comparison.json) · Steam build 26756580 · ACR Map Generator `a956e485` · prepared by Touge from `e23cbfb` plus the [Visual] changes. Build IDs below are the first 16 hex digits of the actual stage UCAS SHA-256. All sizes use 1,048,576 bytes per MiB.

| Version and build | Six ACR files, measured MiB | Δ | Prepared folder MiB | Seven BC1 payloads MiB | WebGL alone MiB | Ridge / blocks, square px (levels) |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| [Pilot 04](http://127.0.0.1:8711/visual.html?set=v1&v=source&m=153) `a5f37f80214f890a` | 429.93 | — | 41.73 | 2.92 | 41.61 | 2048 (12) / 512 (10) |
| [Lean](http://127.0.0.1:8711/visual.html?set=v1&v=lean&m=153) `56faa46961ea437c` | 427.80 | −2.13 | 39.24 | 0.79 | 38.86 | 1024 (11) / 256 (9) |
| [Balanced](http://127.0.0.1:8711/visual.html?set=v1&v=balanced&m=153) `474e6e5b32f8969b` | 429.93 | 0 | 41.73 | 2.92 | 41.54 | 2048 (12) / 512 (10) |

- **Measured offline.** [The audit](../integrations/visual_cost.py) matches the full inline PF_DXT1 chains, with dimensions, level indices and compressed blocks, in the pinned builder's stage UCAS. Water is 256² (9 levels). Cable, cap, curb and support are 128² (8 each). Saving 2,228,728 bytes including container metadata is about half a percent of the package. A separate compressed download was never produced. The stage UCAS dominates, with the registry UCAS about 1.82 MiB. The builder reports 128.50 MiB visual and 75.57 MiB baked exports including host data. Do not add these to package size. Largest prepared files are the 23.60 MiB collision GLB and 6.38 MiB vista GLB.
- **Scaling estimate.** One atlas covers a 24.576 km square. The wall maps repeat. Extra texture bytes per kilometre are zero within the same coverage and palette. Recheck projection, ground sample size, clearings and batching before extending coverage. Geometry still grows with route length. All builds report 1,418,613 merged triangles, 302,999 surviving vista triangles, 19 material slots and 237 external references to 14 meshes including 235 trees from 13 templates. The 607,603 nominal decorative triangles are independent of actual visibility. ACR visible triangles, draws, load, system memory, VRAM, frame times and shader response are **unmeasured**. The BC1 column is a payload budget, not observed residency.
- **WebGL.** The viewer shares 11 meshes and adds two batches of seeded tree proxies, yielding 13 draws and 1,351,432 submitted triangles per full frame. No visibility count. The preview column counts the single-version index, binaries and decoded PNGs. The interactive page subsequently preloads alternate maps for switching. Assuming RGBA8 and full mipmaps, the seven preview textures alone would occupy about 23.33, 6.33 and 23.33 MiB respectively in isolation. This excludes buffers, shadows, multisampling, all alternate maps and driver overhead. No measured GPU memory.

### Timing evidence

Windows laptop, Core i7-10875H, 31.9 GiB usable system RAM, RTX 3080 Laptop installed, driver 32.0.16.2101. The exact GPU used by the in-app browser was not established. WebGL 2 with antialiasing and 4× texture filtering. First-view times run from navigation through the initial draw and two animation callbacks. The first Lean page opened in 861 ms, all maps ready at 1,198 ms. Cache state was uncontrolled. The table records three further navigations per version, rotating order, with caches available. A truly cold start is unknown.

[Run the test](http://127.0.0.1:8711/visual.html?set=v1&v=lean&m=153) with the tab visible. Original posts, fixed 1280 × 720 drawing buffer, all trees and cables, 30 warm-up frames before each run. Rotate Source, Lean, Balanced so each starts once. Draw every 2 m from 0 to 620 m inclusive. Time 311 consecutive requestAnimationFrame intervals per pass, distinct from the nominal 14 m/s Ride review. Use the middle value and nearest-rank p95. These are refresh-limited browser intervals. They cannot establish GPU headroom.

| WebGL version | Subsequent page starts, ms | First series p50 / p95 ms | Repeat series p95 by run, ms | Repeat pooled p50 / p95 ms | Worst each series, ms at m |
| --- | --- | --- | --- | --- | --- |
| Pilot 04 | 598, 472, 436 | 16.7 / 16.8 | 16.8, 17.3, 17.2 | 16.7 / 17.1 | 18.0 at 314, 19.2 at 242 |
| Lean | 342, 374, 349 | 16.7 / 16.8 | 16.8, 16.9, 17.3 | 16.7 / 17.0 | **283.3 at 460**, 18.0 at 96 |
| Balanced | 445, 431, 465 | 16.7 / 16.8 | 16.8, 17.1, 17.0 | 16.7 / 17.0 | 18.5 at 376, 17.9 at 606 |

Every pass had a 16.7 ms median. One of 5,598 intervals exceeded 50 ms. Export checks overlapped the first series. The hitch did not repeat after they ended. Its cause is unknown. Watch 440–480 m on the next drive. Neither texture variant demonstrates a frame-rate advantage.

## Reproduce and resume

Start on the shared `main` checkout. Keep the private build and drive folders. The ignored `.work/reviews/visual-01/` folder contains the frozen source, receipt, reports, the three manifests, draft and test logs. The two new dist directories live under the private builder's unique workspaces. Keep those directories with their manifests. Open [Milestone 4](http://127.0.0.1:8711/#m/4) and choose **[Visual] Ridge and masonry**. The review loads its own versioned geometry and textures. Ordinary stage regeneration cannot replace them.

From the repository root with [the private prerequisites](ACR.md), use PowerShell 7 and the frozen environment. Run the builder once per desired version. Use `source` for both switches to roll back or omit both. Each switch also works independently for isolating one material in the next drive. The comparison exporter expects three paired versions.

```powershell
$env:Path = "$((Resolve-Path .work/tools).Path);$env:Path"
uv sync --frozen
$mapping = "$env:LOCALAPPDATA/Touge/mappings/26756580"
$game = (Get-Content -Raw "$mapping.json" | ConvertFrom-Json).validated.game
foreach ($version in "lean","balanced") {
    pwsh -NoProfile -File scripts/build-stage.ps1 -Package -Ridge $version -Walls $version -Game $game -Usmap "$mapping.usmap" -Retoc .work/acr/bin/retoc.exe
    if ($LASTEXITCODE) { throw "Private build failed" }
}
```

For new builds, copy the matching `mesh.npz`, `width.json` and `scenery.geojson` into a fresh private review folder as in [Drive review](DRIVE_REVIEW.md). Save `source.json`, `lean.json` and `balanced.json` there. Each has three absolute paths. Set `prepared` to the job's `ir/TougeHakonePilot`, `source` to its private `acr/additive/dist` and `report` to the sibling `stage-tougehakonepilot.report.json`. Never put these paths into public data. The commands below replay the saved set. Choose an unused numeric version and update the demo link for a new review.

```powershell
$b = ".work/reviews/visual-01"
uv run --frozen python integrations/visual_cost.py "$b/lean.json"
uv run --frozen python integrations/visual_demo.py $b --out site/generated/visual/v2
uv run --frozen touge notes --project hakone --check "$b/sections-draft.json"
uv run --frozen pytest -q
node --test site/dashboard.test.mjs site/width.test.mjs site/sections.test.mjs site/visual.test.mjs
uv run --frozen python scripts/check_repeatability.py
uv run --frozen python scripts/check_repeatability.py --reverse
```

Open [the replay](http://127.0.0.1:8711/visual.html?set=v2&v=lean&m=153) after export. The exporter refuses an existing destination, a mixed frame, geometry differences, a missing mip or stale assets. Profile and verify the new version before claiming performance. For another road, review the satellite, wall inputs, camera range and landmark buttons first. The material functions contain no Hakone station rules. The comparison UI is curated for this pilot.

### Next coordinated drive · 4.VQ.005

1. With Mike and the main worker, verify the current receipt, preserve the installed baseline and agree on a private switch. Keep the same Peugeot, hood view, noon clear weather, exposure, FOV, 1920 × 1080 output and identical graphics settings. Record settings and build IDs. If practical, compare original, ridge-only Lean and both Lean maps. No marker or physics changes.
2. Capture the grid wall, 118–153 m crest, 311–350 m panel ends and buried terminal, 411 m right hollow, 440–480 m wall exit, 500 m bend and runoff by landmark. Check road cues, flicker, repeated grain, disappearing posts, clipped shadows and the seven existing openings. Keep geolocation and visibility separate.
3. Separate cold load from three warm repeat passes per build. Save median, p95, stalls over 50 ms and memory readings if available. Reject bend or cable loss, repeatable stalls or a p95 increase over 10%. Hand colour transfer to 4.29 and post clearance to 4.28 / 4.30. Keep 4.VQ.005 blocked until a coordinated comparison exists.
