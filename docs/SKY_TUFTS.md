# Grass tufts at driver height

**Use the [fine variant](http://127.0.0.1:8711/growth.html?ref=v9&mode=split&fineTufts=1&m=4800&yaw=-31&pitch=-7&fov=94) for close views.** Several shoots share a lean. Narrower blades arch and droop, the leafy form has short paired leaflets, and the tips catch less light. The mixed variant adds more opaque coverage but can look like bright radial rosettes. Both variants occupy the same spaces.

Open [the left bank at 4,800 m](http://127.0.0.1:8711/growth.html?ref=v9&mode=split&tufts=1&m=4800&yaw=-31&pitch=-7&fov=94) or [the approach at 5,750 m](http://127.0.0.1:8711/growth.html?ref=v9&mode=split&tufts=1&m=5750&yaw=-31&pitch=-7&fov=94). Compare **Mixed grass tufts** with **Fine grass** using the same parked view. At [5,250 m](http://127.0.0.1:8711/growth.html?ref=v9&mode=split&tufts=1&m=5250&yaw=-31&pitch=-7&fov=94) the old detail covers a few more bare pixels. At [Minami](http://127.0.0.1:8711/growth.html?ref=v9&mode=split&tufts=1&m=11250&yaw=-31&pitch=-7&fov=94) neither treatment can plant the empty areas between existing roots.

This is a local, opt-in geometry study. It leaves the original V7 plants and V9 review choices, deliberate reservations, unresolved survey holds, correction files, pavement and collision intact. Every extra blade is a procedural interpretation. The screen tests below measure driver visibility in this preview.

## How a patch is built

Sucker Punch describes generating individual blades with varying appearance and movement while limiting cost. [Eric Wohllaib, Procedural Grass in Ghost of Tsushima](https://www.gdcvault.com/play/1027033/Advanced-Graphics-Summit-Procedural-Grass). Ubisoft Mainz describes stable pattern positions across levels of detail, clump-driven orientation and wind. [Aaron Scherzinger, All Rays Lead to Rome, slides 79–83](https://media.gdcvault.com/gdc2026/Slides/Scherzinger_Aaron_AllRaysLeadToRome.pdf#page=82). These informed the grouping and distance choices. All geometry, masks and colours come from Touge.

The old strand pass places 104 narrow blades around the skirt's attachment points and fades between 6 and 12 m. The median skirt height scale is only 0.489. Its highest possible point before tilt is then about 9 cm above its own base plane origin. That leaves very little visible above a bank's existing leaf cards.

The [new pass](../site/sky-tufts.mjs) builds five small meshes once per option. The mixed version has 16–21 clumps per patch, the finer version 8–12 groups. A darker basal section, unequal lighting of the two sides, irregular height, green and dry colour biases and variation between roots give nearby clumps distinct edges. The existing plant shader supplies light, shadow reception, optional transmission and weather. The added geometry casts no separate shadow.

| Signed V7 source | Model ID | Eligible roots | Faces, mixed / fine | Fade finishes |
| --- | ---: | ---: | ---: | ---: |
| Skirt | 26 | 357,352 | 105 / 96 | 15–18 m |
| Leaf | 27 | 305,288 | 144 / 132 | 19–22 m |
| Straw | 28 | 51,662 | 88 / 96 | 15–18 m |
| Low cover | 0 | 134,110 | 116 / 120 | 19–22 m |
| Cut silvergrass | 2 | 136,183 | 116 / 120 | 19–22 m |

Each root fades over six metres. A fixed seed staggers neighbouring endpoints. The same local blades persist when the underlying fan changes detail. Filtering uses the normal frustum and root selection, with up to five instanced draws and no new texture. The additional triangle counts across 816 cameras were 45,802 at median, 62,766 at the 95th percentile and 74,014 maximum for mixed. Fine used 43,830, 60,063 and 70,992 respectively. Old detail contributed 29,640 at the median. Those counts include submitted geometry throughout its fade. They do not measure hardware frame time.

## Clearance and grounding

The existing root positions use local east, north, up metres. Model points start in east, south, up centimetres, are converted to metres, scaled and rotated, then reflected to local north. One continuous 3-D convex hull per original level-zero shape bounds every added face. The lower surface matters where a fan spreads beyond its buried attachment. An independent SciPy hull checks the actual float32 vertices and verifies that each connected component reaches the basal plane.

The browser limits extra blade motion to 14 mm times the smallest instance scale. This bounds the displacement in local authoring coordinates after undoing the nonuniform transform. Every movable corner retained at least 9.18 mm for mixed and 10.91 mm for fine of **local** hull margin at that bound. The feet remain fixed. All 3,938,380 unique per-instance foot queries reached the registered terrain surface and sat at least 8.50 mm below it. These sample points concern visual grounding. They establish neither the physical road shape nor the position of an individual real stem.

The original wind mask holds 2,288 of the five eligible species. A second camera check found nine more patches where mixed tufts could cover a previously exposed road sample. This affected four solid pixels and 12 additional samples during the fade. The fine geometry exposed two more contacts at 7,400 and 7,800 m. The additional holds apply to both versions and match nine cover plants and two leaf plants by model and float32 seed. Each pair must match exactly one V7 instance. The original plants remain visible. With these holds 984,595 patches qualify. Against the registered 270,506 open road rays, all 1,550 candidate ray and volume pairs separated at the swept face test. Existing lake and summit constraints are inherited through the original volume bounds.

## Driver measurements

The neutral CPU sweep uses 272 stations at 50 m intervals. Each has a forward view at 81° horizontal field of view and −4° pitch, plus left and right views at ±31° yaw, 94° field of view and −7° pitch. All use the browser's driver position at 1.40 m eye height and −1.45 m lateral offset. Frames are 640 × 360. A single centre sample represents each pixel. The baseline contains static geometry and original authored vegetation including V7, without stock proxy trees, optional thickets or later sector additions. The test uses the authored opacity masks at level zero. Lighting, animated wind, antialiasing and GPU texture filtering can change the appearance.

| Previously open ground within 22 m | Reference samples | Old skirt | Mixed tufts | Fine tufts |
| --- | ---: | ---: | ---: | ---: |
| All ground | 20,037,605 | 24,564 (0.123%) | 529,240 (2.64%) | 393,836 (1.97%) |
| At least 30 cm above local road tangent | 11,415,852 | 7,051 (0.062%) | 428,465 (3.75%) | 316,880 (2.78%) |
| Left view at 4,800 m, elevated ground | 27,983 | 13 | 7,824 | 5,004 |

The raised-ground subset is estimated from the grade under the driver extended along the local road direction. Repeated views count again. These are projected samples, independent of hectares, root density or survey confidence. The count excludes new blades drawn over previously visible vegetation and requires at least half opacity. Across 816 views, mixed covers more ground than old detail in 763 views, the same in 23 and less in 30. Fine covers more in 738 views, the same in 27 and less in 51. Fine leaves 23,471 of the old detail's samples exposed. The screen test also checks every added layer throughout its entire fade against slots 2, 6, 9, 10 and 11. No new contacts remained after the eleven holds. Intervening camera positions, other field-of-view settings and all possible wind poses have not been rasterized.

## Hardware image review

The first 24 paired hardware views showed the greatest benefit on the elevated left banks. At the right-facing Fuji opening at 5,400 m only 103 pixels changed by eight levels or more in any channel. The 15 three-way views under `grass1` showed why the smaller silhouette is preferable near the driver. In the same 1,002 × 564 frames, 376,224 mixed and 250,556 fine pixels changed by at least eight levels relative to the untreated image. At 32 levels the totals were 79,984 and 22,874. Across the union of changed pixels, the median of per-frame 95th-percentile luma was 66.7 untreated, 89.7 mixed and 72.8 fine. Fine therefore stays closer to the surrounding shade. This was especially apparent at 4,800, 4,850, 5,750, 7,150 and 8,340 m. The one-bend elbows and some dark card bases remain apparent in close-ups. The thin roadside patches and empty reservations need independent review. No camera from this hardware set lies at the two additional contact sites.

## Reproduce and adapt

The geometry tests rebuild original Touge models in memory. Full audits also require the private 4.201 growth preview, V7 audit, surface mesh and V9 road endpoints from [the wind registration](SKY_WIND.md). Use the project lockfile from the repository root.

```powershell
node --test site/sky-tufts.test.mjs
.work/tools/uv.exe run --frozen python -m pytest -q tests/test_sky_tufts.py
.work/tools/uv.exe run --frozen python -m integrations.sky_tufts
.work/tools/uv.exe run --frozen python -m integrations.sky_tufts_view --before
.work/tools/uv.exe run --frozen python -m integrations.sky_tufts_view
.work/tools/uv.exe run --frozen python -m integrations.sky_tufts --fine
.work/tools/uv.exe run --frozen python -m integrations.sky_tufts_view --fine --before
.work/tools/uv.exe run --frozen python -m integrations.sky_tufts_view --fine
.work/tools/uv.exe run --frozen python -m integrations.sky_tufts_pairs
```

Both studies write under the private `.work/skyline/lab/tufts/` directory, with a separate `fine/` folder for the alternate geometry. The first produces `proof.json`. Running the camera audit with `--before` reproduces each round of additional holds and stores the earlier camera results with a `before-` prefix. The next run writes the retained result in `views/frames.csv`, `views/contacts.csv` and `views/summary.json`. The proof and frames digests start with `c98a3bfa` and `6a07bbf2` for mixed, `cb9586cf` and `c84bbeb9` for fine. The final optional command requires the local hardware screen sets `faces3`, `faces3r`, `tuft2`, `grass1` and `aggregate1`. It records numeric comparisons and frame digests without saving copies of the images.

For a new road, rebuild the placements and all sight and terrain checks. For a new species, register its original shape and position fingerprint, choose the clump count and basal span, then check its actual three-dimensional volume, nonuniform motion allowance and buried feet. Recompute the mask from the new camera conflicts. Never carry over seed holds between registrations. Inspect moving and stationary shots for overly regular clumps and fading at the road edge before offering the alternative in a new viewer.
