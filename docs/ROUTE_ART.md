# Roadside art review

[Visual] 4.VQ.033–044 · 29 December 2026 · dashboard only

**Use [Roadside + bank foot](http://127.0.0.1:8711/art-pass.html?m=5948&yaw=-16&pitch=-6&mode=route&split=21) as the first material feasibility check.** It keeps the existing face groups and uses 3.24 MiB of material inputs. The strongest overall view of Lake Ashi is [Balanced](http://127.0.0.1:8711/art-pass.html?m=11510&yaw=-39&pitch=-10&split=32&mode=balanced). It spends one additional atlas draw on eight slopes. Keep that choice separate until the lead can verify the material binding, visibility and cost on the game side. A third option, Detailed, gives better close-ups but exceeds the provisional artwork limit.

## Take a new pass through the process

Start with an existing generated project and its matching route file. Run from the repository root. The worked example uses the standalone Hakone crop.

```powershell
uv run --frozen python -m scripts.road_art hakone
```

1. Substitute the generated project ID. The command uses the registered guide, road and survey inputs from `data/processed`, inspects the original fitted edges, records overrides and checks the survey frame. All outputs stay in `.work/reviews/art-pass/<id>` and `site/generated/art-routes`. Existing unselected projects keep their current entries. A changed mesh, stored survey, geometry frame or note registration stops stale reuse.
2. Open [Road profiles](http://127.0.0.1:8711/art-routes.html?project=hakone&m=4112). Choose a station from the elevation chart or use the overhead, steep bank and coverage gap buttons. Each button finds an example within a high-density review interval. Inspect both sides and the position of the missing cells. Use the station link to keep the route and exact metre together.
3. Open [Surveyed banks](http://127.0.0.1:8711/art-strip.html?project=hakone&m=4112). Orbit, follow the road, switch banks, move the divider or show the weights. This is a material test on a neutral deck. The deck keeps the original vertices at float display precision. Both 12 m temporary strips use class 2 elevations by inverse distance weighting and share the original edge rows. The generator proves every original deck triangle and diagonal before using a compact layout. Height support farther than 5 m holds the strip. The selected rule cannot place a plant, assign a stone class or infer mowing.
4. Use **Omitted cells** on tight curves. A folded cell has an inverted or degenerate plan-view triangle. Both triangles stay out. The menu groups omissions no more than 5 guide metres apart on the same side and shows where to inspect the first unsafe setback. Never narrow an entire route to correct a bend. This is a temporary probe and does not report a hole in a packaged stage.
5. Set aside representative bends for tuning and different reaches for verification. Keep ambiguous stations, interpolated heights, drive notes and manual edits distinct. Record a question against that project's survey frame using [Section notes](SECTIONS.md). The private Hakone and Minami drafts in the two review folders are examples. No draft is installed as an override.
6. For a final surface, supply a separately reviewed adapter. Pin the final frame, mesh, layer order, geometry digest, road controls, placement footprints, sensitive zones and camera path. Recompute weights on those exact vertices. Check the silhouette against protected lake and summit views in both directions. Use the original material wherever evidence is absent or the replacement cannot be verified.

The ten-input replay on this machine is below. Omit `--reuse` for a first run or after updating inputs. The cache reader rechecks the recorded frame and file digests. On this computer use `.work/tools/uv.exe` if uv is outside PATH.

```powershell
uv run --frozen python -m scripts.road_art --reuse hakone minami nagao koji hakonepass ashinoko shakushi blackboards ridge-demo skyline
```

### Where the method transfers

| Project | Weighted vertices / tested | Held cells | First folded band starts |
| --- | ---: | ---: | ---: |
| Hakone pilot | 58,778 / 94,644 | 0 | — |
| Nagao | 32,729 / 53,790 | 0 | — |
| Kojiri | 252,349 / 435,468 | 20 | 6.5 m |
| Ashinoko | 185,618 / 307,670 | 115 | 4.5 m |
| Shakushi | 149,843 / 263,384 | 13 | 9 m |
| Minami | 144,734 / 274,296 | 113 | 6.5 m |
| Hakone Pass | 59,834 / 93,390 | 0 | — |

All 138,422 shared road contacts had zero new weight. The seven sections used 69,211 rows and 1,522,642 bank vertices. These full temporary buffers weigh 6,090,568 bytes as four channels before compression. The complete seven display meshes occupy 50,693,668 compressed bytes, fetched one route at a time. The ten projects cover 375 intervals and 37,253 profiles, including overlapping geography. Repeated generation returned the same register `ed310821a98b83a9…`.

The airborne reader supports the present Virtual Shizuoka FY2019 registration. Coordinates are projected east, north in EPSG:6676 metres, with original survey LAS Z in metres. Arrays on disk retain their declared origins. The temporary strip builder performs an explicit east, absolute height, south conversion and returns to local east, north, up. Ground is estimated on a shared absolute one-metre lattice with a deterministic owner for overlapping returns.

**Another region needs its own source adapter** if its licence, CRS, heights, grid or classification differ. The [Blackboards](http://127.0.0.1:8711/art-routes.html?project=blackboards) and ridge-demo GeoTIFF controls expose only the road section and recorded elevation reference. They never acquire a Japanese forest rule. A linked stage gets profiles first. Its final ground must be registered separately from the provisional strips. Only Skyline has this additional adapter here.

## What the complete Skyline review covers

The pinned 4.196 terrain has 14,006.401 guide metres, about 13,991.706 m travelled arc and 13,596.883 m timed. Use the guide coordinates in these links. The dashboard converts to timed kilometres independently. The preview uses the same fixed surface data for both panes. Sky, illumination, painted surfaces, buildings, brush and tree forms are browser approximations. The live package and vehicle are untouched. Staff and cars are omitted from the viewer.

| Check | Evidence and decision |
| --- | --- |
| [Mown bend](http://127.0.0.1:8711/art-pass.html?m=11510&yaw=-39&pitch=-10&mode=balanced&split=30) | At 4 m beyond the left edge, 50 of 50 stations over 11,490–11,540 m have repeated middle returns. Median outward slope is −2.6°. Retain the ground shape. Separate a living lip and seasonal straw from the standing cut stems and leafy face, which need vegetation review. The mowing width and season remain hypotheses. |
| [Lower bank](http://127.0.0.1:8711/art-pass.html?m=5948&yaw=-16&pitch=-6&mode=toe&split=22) | Surveyed grass strip at 5,947–5,968 m has 237 supported face centres. Mesh slope reaches 77.6°. Nearby planes give 32.8° at the 90th percentile. Try local shading with lower saturation and softened normals. No change to a physical edge. |
| [First cut](http://127.0.0.1:8711/art-pass.html?m=1199&yaw=-22&pitch=-5&mode=rim) and [second cut](http://127.0.0.1:8711/art-pass.html?m=6653&yaw=-22&pitch=-5&mode=rim) | Earlier approved smoothing reduced turns over 60° from 4,135 to 3,745. These two windows retained 77 and 49. The new material reaches 3,684 of 3,745 across the stage at full weight. It softens contrast but cannot remove a silhouette. Keep 4.VQ.028 open. |
| [Shakushi return](http://127.0.0.1:8711/art-pass.html?m=8570&yaw=150&pitch=-6&mode=roadside) | Between 8,510 and 8,570 m, 450 of 692 sampled cells retain a layered-cover discrepancy beyond a 5 m allowance around tree discs. Review windswept shrub groups and upper overhangs with the vegetation artist. Preserve the road review flag. |
| [Bamboo bank](http://127.0.0.1:8711/art-pass.html?m=11975&yaw=68&pitch=-12&mode=bamboo) | The historical mapped community and raised returns support a limited comparison. Excluding entire triangles touching unsuitable corners leaves 443 welded vertices and 1,099 faces from guide 11,926–12,022 m. A ground tile cannot replace the missing height or certify a species. |
| [Lake slope](http://127.0.0.1:8711/art-pass.html?m=12202&yaw=-66&pitch=0&mode=balanced&split=68) | More structure is visible across the slope. The straight near crest is a separate surface at another depth. Keep its openings and the nine held shrubs. |
| [Fuji](http://127.0.0.1:8711/art-pass.html?m=3675&yaw=30&pitch=3&mode=balanced), [first opening](http://127.0.0.1:8711/art-pass.html?m=11691&yaw=-101&pitch=-6&mode=balanced) and [last opening](http://127.0.0.1:8711/art-pass.html?m=13793&yaw=-101&pitch=-6&mode=balanced) | Keep the summit, two water openings and Deep Blue fixed. No change to geometry, plants or visibility volumes. Earlier sightline checks are applicable by identity. A new planting or mesh needs fresh tests. |

Survey processing counted 111,465,270 crop returns before ownership, 962,126 observed cells and 942,791 supported local planes. The stage census includes the endpoint plus one sample per guide metre at 0.75, 1.5, 2.5, 4, 6, 9, 12 and 16 m beyond each fitted edge. Of 224,128 addresses, 9,719 remain unknown, including 160 ambiguous addresses. Raised returns require at least three hits in a band. Buildings and poles can also produce them. All 25,560 flagged and 47 interpolated rows remain recorded among the 28,014 fitted rows.

The masks use welded XYZ positions. All 14,056 shared stone edges have opposite winding. There are 71,810 locked vertices. Exclusions cover the 27 contact footprints and four dependent table items plus the separate 334-face, 236.325 m² proposed lay-by. No selected face penetrates those buffers. The placement bytes match the lead's newer 4.198 brush review. Keep the 452 vegetation holds and the proposed lay-by independent.

## What changed on the distant slopes

A single replacement of the regional 2048 BC1 map costs no extra bytes. It remained too smooth at the nearer hills. The alternative uses 71 registered FY2019 airborne sheets, 1,117,055,899 returns and one-metre ownership across adjoining sheets. It excludes 13,025 out-of-sheet returns. The height map supports variation in the pattern, with no new canopy geometry.

The browser sweep used an 81° horizontal lens, 1.4 m eye, −1.45 m lateral offset, pitch −6°, headings 0° and ±27° every 25 m plus the end. It ranked visible areas with insufficient regional texture detail at 640 × 360 and within 600 m. The first nine-area chart replayed from 1,686 views. A proposed finish area had just 30.3% supported cover and produced streaks. Drop it. Rank the other areas by sustained and peak demand, with three larger and five smaller rectangles. The 512 chart adds 174,904 BC1 bytes. The 1024 chart adds 699,192.

The eight-area version reassigns 7,268 existing faces and verifies every original corner, normal, original UV and winding. The browser keeps both UV sets in a 281,048-byte chart and face register. It submits no additional terrain triangles. There are 443 shared source vertices at the partition. A native implementation could require extra vertices, binding and shader work. At the 954 boundaries, 33 samples per edge give a worst mean channel difference of 1.12 and peak of 6.35 at 512 level zero. Level three peaks at 23.40. Inspect filtered distance transitions before promotion. At least one area changed more than 250 luminance samples by four levels or more at 216 of 1,686 poses in Detailed. Representative horizontal texture variation at Lake Ashi rose from 0.30 to 3.57 levels with 512 and 4.42 with 1024. Greater variation alone does not demonstrate greater realism.

The bright green strip on the outer road terrain needed a separate change. A topology check proved the 7,587 original perimeter corners within 0.328 mm, including 242 single splits with worst deviation 0.539 mm from their parent line. Missing, reversed, ambiguous or displaced edges fail. A 24 m feather reaches full weight at 6,626 of the 7,829 corners while retaining local exclusions. Its nearest affected triangle corner lies 32.405 m from the guide. The separate distance blend samples the same regional colour on mixed ground and rock between 158 and 715 m. This changes the appearance of distant terrain, including background under protected sections. It never changes the road, paint, water or plants.

Across the two side headings, 1,124 matched camera pairs covered all 141 intervals. The Detailed pair changed at least 250 pixels by four or more channel levels in 1,084 views. The first and last intervals fell below this threshold. There were 96 poses with more than 2,500 under-resolved regional pixels on the unpatched part of the near vista. The untimed end, the left view near 9,050 m and the 13,800 m descent deserve another look. Preserve the finish hold while survey support is sparse.

### Distinguish a seam from a crest

The screen check found 187,070 opposing samples no more than three pixels apart. Of these, 36,619 differed in depth by at most 4 m or 2% of nearer range, whichever was larger. Among those pairs, mean absolute brightness step fell from 8.75 to 3.47 and the 95th percentile from 22 to 11 on a 0–255 scale with Balanced. The outer feather alone reached 3.98. Distant colour alone reached 5.39. This is a screening test. Depth can change quickly at grazing angles.

At different depths the 95th percentile rose from 42 to 49. Keep natural foreground silhouettes. For example all 266 opposing samples at guide 3,800 m right were on different depth layers. A strong near horizon against a pale ridge should not trigger a blanket smoothing rule.

The foot study changed 735 welded vertices on 1,815 incident triangles with a 10,072-byte optional file. A whole triangle is withheld if a corner fails registration, ground support or the local exclusion. It uses a separate 3,541,636-byte display attribute buffer shared by the comparison. In 52 views of the 5,935–5,985 m pilot, affected pixels above the weight threshold averaged 80.8 before and 67.9 with the combined finish. Vertical local contrast stayed around 2.5 levels. Its main benefit is suppressing the light green wedges. On the two reserved cuts only 4 of 74 and 12 of 54 views changed at least 250 qualifying pixels. Avoid generalising this as a geometric fix.

The lower-bank isolation check compares **Before** with **Bank foot** and **Roadside** with **Roadside + bank foot** in the same WebGL session. With planting hidden at 960 × 540 and an 81° lens, both pairs returned zero changed RGB pixels at 3,675, 10,960, 11,691, 12,202 and 13,793 m. At 5,948 m the two pairs changed 104,770 and 103,628 pixels respectively. The check requires a visible effect at the target and an exact match in the five other frames. It isolates this one finish. Event clearance still depends on the separate footprint test.

## Cost and decision

These are **local WebGL 2 measurements** on an i7-10875H with an NVIDIA RTX 3080 Laptop GPU, Windows, Chrome 159 via ANGLE D3D11, BC1 and 4× MSAA. The viewer holds the same mesh and A/B resources throughout. Each policy used three warmed repetitions of 32 frames at each of ten positions, 1280 × 720, base 81° FOV, 60 km/h simulated at 30 positions per second. The graphics timer uses EXT_disjoint_timer_query_webgl2. CPU submission and frame intervals are recorded separately. Starts were 245, 1,194, 3,667, 5,948, 6,653, 8,311, 11,495, 11,968, 12,194 and 13,780 guide metres. Timed paths include the tuned and reserved stretches. These timings describe short matched clips. Game frame times remain unmeasured.

| Finish | Material bytes | GPU mean / median ms | GPU p95 / max ms | Three p95s in ms | CPU submit p95 ms |
| --- | ---: | ---: | ---: | --- | ---: |
| Base | 0 | 6.57 / 6.07 | 12.72 / 19.11 | 12.07, 12.83, 13.22 | 7.31 |
| Roadside | 3,390,824 | 6.34 / 5.81 | 12.26 / 21.72 | 12.85, 10.69, 8.52 | 6.70 |
| Roadside + bank foot | 3,400,896 | 6.74 / 5.98 | 12.55 / 20.47 | 11.76, 12.96, 12.56 | 7.80 |
| Lightweight | 3,270,816 | 6.41 / 5.91 | 12.78 / 21.00 | 13.60, 11.38, 10.88 | 7.00 |
| Balanced | 3,401,888 | 6.41 / 5.84 | 12.07 / 19.63 | 12.07, 12.46, 11.66 | 7.10 |
| Detailed | 4,133,848 | 6.81 / 6.10 | 12.68 / 21.34 | 12.98, 13.04, 9.23 | 7.70 |

The proposed limits before testing were 3.25 MiB of material inputs, no extra draw or faces, under 16.7 ms GPU p95, less than 1 ms added GPU p95 and no repeated 33 ms spikes. No GPU draw reached 33 ms in 5,760 samples. Frame intervals were 17.1–17.2 ms p95. The spreads overlap. Do not infer a speedup. The dashboard permanently splits off the potential hill draw so all modes have identical submission statistics. The base here is a browser control. Compared with unsplit terrain, Lightweight, Balanced and Detailed would require a separate hill draw if built as proposed. Material bytes exclude the partition register, browser buffers, host materials, game headers and any native cost of binding them. Detailed exceeds the material ceiling. Balanced earns a separate visual trial only.

Texture payloads use full BC1 mip chains. The baseline stone stays shared. Living ground and straw use 512 maps in Roadside. Balanced keeps the 512 straw, uses 128 soil and adds the 512 woodland chart. Lightweight replaces the straw with a colour variation. The optional low bamboo trial uses a 256 tile. The brush, posts, road and water share identical base transforms in each view. A small plant-overdraw difference can occur between repeated captures.

The browser accounts for 97,207,435 geometry bytes, 17,225,157 texture bytes and 27,718,691 instance, shadow and proxy bytes. This excludes browser and driver overhead, framebuffers and retained JS objects. The matched submission median was 322,706 triangles and 63 draw calls. The 95th percentile was about 2.75 million triangles and 120 calls including the foliage and shadow views. At 13,780 m, grouping contiguous instances and testing visibility cut the warm draw count from 654 to 73. All ten paired controls without brush matched exactly. Eight with brush matched exactly. The other two included six one-level differences at the start and 38 changed pixels near Minami where even control repetition differed by 119 pixels.

### Delivery

The local viewer loads the registered raw files by default. [Compressed delivery](http://127.0.0.1:8711/art-pass.html?transport=deflate&mode=balanced) preserves every bit. The dashboard verifies the stored digest and the decoded source separately. Fourteen buffers contained 68,715,628 bytes. Plain deflate took 35,538,442 bytes. Predicting differences between successive bytes in each column before deflation reduced this to 24,560,905. Across the full viewer, checked payloads fell from 103,308,440 to 59,157,820 bytes. Median page-to-ready times were 1.545 and 1.811 seconds in three fresh browser contexts each with a warmed local server and OS cache. The first fresh browser start took 3.39 seconds in the renderer. Keep the raw path for this machine.

## Reproduce the pinned Skyline study locally

The second layer requires the existing private 4.196 terrain and civil control receipts, the B43 context, the protected footprint files, the vegetation clip and local survey sheets. The visible browser ID is `7171951259e27c59`. Source registrations live in [the ground recipe](../routes/skyline.art.toml), [bank rules](../routes/skyline.art-bank.toml), [lower-bank trial](../routes/skyline.art-toe.toml), [candidate windows](../routes/skyline.patch-art.toml) and [allocation rules](../routes/skyline.patch-balance.toml). The receipt SHA starts with `463e8759b3ed`, the final mesh with `461bc7a0866b`. Source pins and output digests fail closed. Updating the recipe requires a fresh review and new viewer registration.

```powershell
uv run --frozen python -m scripts.road_art skyline
uv run --frozen python -m scripts.art_clearance
uv run --frozen python -m integrations.art_review
uv run --frozen python -m scripts.art_pass
uv run --frozen python -m scripts.art_hills --heights
uv run --frozen python -m integrations.art_vista
uv run --frozen python -m integrations.art_patches
uv run --frozen python -m integrations.art_patches --balance
uv run --frozen python -m integrations.art_bank
uv run --frozen python -m integrations.art_toe
uv run --frozen python -m scripts.art_delivery
```

For browser checks use the local server on 127.0.0.1 port 8711, a local Playwright module and working WebGL 2. Set TOUGE_PLAYWRIGHT to its existing module path and TOUGE_BROWSER to the local Chrome executable if needed. Keep timers isolated. The log directory is `.work/reviews/art-pass/skyline/review`. The ranks below are proposals. They have no authority to edit a recipe.

```powershell
node scripts/inspect_art.mjs exposure review
uv run --frozen python -m integrations.art_patches --rank .work/reviews/art-pass/skyline/review/exposure.json
node scripts/inspect_art.mjs motion review
node scripts/inspect_art.mjs load review
uv run --frozen python -m scripts.art_metrics
node scripts/inspect_art.mjs contact review
node scripts/inspect_art.mjs charts review
node scripts/inspect_art.mjs banks review
node scripts/inspect_art.mjs isolation review
node scripts/inspect_art.mjs pairs review
node scripts/inspect_art.mjs culling review
node scripts/inspect_art.mjs sweep review
node scripts/inspect_art.mjs ui review
node scripts/inspect_profiles.mjs
uv run --frozen pytest -q
node --test site/dashboard.test.mjs site/width.test.mjs site/sections.test.mjs
node --test site/geotiff.test.mjs
node --test (Get-ChildItem -File site/*.test.mjs | Select-Object -ExpandProperty FullName)
```

The scoring mode checks the same sample count, camera starts, repeated work and timer validity. A browser without a reliable GPU timer cannot issue a timing report. On the Windows checkout, use `uv run --frozen python -m pytest` when running individual new Python test files so the repository root is on the module search path. The regular full README suite also works. Station drafts can be validated with `uv run --frozen touge notes --project hakone --check .work/reviews/art-pass/hakone/visual.sections.json` and the equivalent Minami paths.

The `pairs` command writes a local side-by-side sheet to `.work/reviews/art-pass/skyline/review/pairs.jpg`. The accompanying `pairs.json` contains the three exact cameras and links back to a movable divider. Both columns use the same planting proxies, 81° lens and 672 × 378 resolution. Each comparison is a browser render. Repeating the command in a second Chrome session on the same machine reproduced the sheet and the camera list byte for byte (SHA-256 prefixes `c330d5cc4cb49b7b` and `c537a423ddb8cb96`). All three links restored their saved views. Expect rendering variation across browsers and devices.

### Credits and confidence

- Virtual Shizuoka FY2019 LP and orthophoto context, Shizuoka Prefecture via AIGID, CC BY 4.0. Guide and lake © OpenStreetMap contributors, ODbL. Terrain via Mapzen. Contains modified Copernicus Sentinel data 2023. See [data sources](../DATA_SOURCES.md) for the source registrations and terms.
- The [field stills](http://127.0.0.1:8711/fieldmatch.html?study=stills#minami-3645) from [Japan Riding, Food and Sightseeing, Hakone – Ashinoko Skyline Ride](https://www.youtube.com/watch?v=CvvTgq8tEio&t=2205s), CC BY, guide the 36:43–46 mowing comparison. There is no verified pixel alignment to the studio cameras. The 36:45 straw sample was 92.1% uncertain in the mask. Never equate unclassified returns with bare soil. No video content was added to a material.
- 現存植生図2024, 環境省生物多様性センター, processed by Touge under the [source terms](https://www.biodic.go.jp/copyright/terms_of_service.html). The Hakone dwarf bamboo community, feature 2902898 code 250105, represents a broad 2002 survey. It supports a stylistic comparison. It does not identify any present-day plant. All leaf, soil, straw and stone tiles here are procedural.

### Next native check and rollback

4.VQ.045 should first establish whether a supported ground material can read the proposed per-vertex values and a second colour projection without changing contacts, native surface classes, texture limits or shadow behaviour. A browser shader is an artistic specification. It does not establish that the same binding is available in ACR.

For the lead's next approved drive use a matching car, camera, weather and time of day on both versions. Inspect the first cut at 1,199 m, the Fuji approach at 3,675 m, the left verge at 5,948 m, the close second cut at 6,653 m, the 11,510 m mowing reference and the lake opening at 12,202 m. Recheck 11,691 and 13,793 m looking left where safe. Record visible transitions, pop-in and frame times. Current 4.197 and 4.VQ.028 drive checks remain open.

Select **Before** or press 1 in the stage viewer for the unchanged control. Choose **Split** or **After** to restore the comparison. Regeneration creates versioned local outputs. Keep prior versions, private receipts and cached source files separate. There are no live hooks to roll back, and the road geometry, collision, vegetation and installed stage remain unchanged.
