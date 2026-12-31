# Skyline roadside vegetation

The proposals use **eight related grass forms and three native ACR references**. They reproduce several silhouettes. The eleven bindings say nothing about local species counts. No custom bamboo, new material, collision or terrain edit is required. Keep historical roots and all manual exclusions. An unobserved gap stays unresolved until there is a reason to leave it open or evidence for a layer.

## The field

The [Minami sequence by Japan Riding, Food and Sightseeing](https://www.youtube.com/watch?v=CvvTgq8tEio&t=2203s) changes from a trimmed bank to straw and a narrow green margin in about three seconds. The [registered visual checks](FIELDMATCH.md) support four tones and structures. Keep the dark lower stems, green upper foliage, straw mat and low green lip distinct. The cameras do not line up precisely. The [Japanese survey notes](BRUSH_ECOLOGY.md) also distinguish exposed silvergrass, dense Hakone dwarf bamboo, windswept shrubs and shaded forest floor. The 24 recent driver views show isolated trees above a bare bank in 0–3, repeated tree spacings in 15 and 22, and wide open sightlines in 7, 11 and 20. Treat each separately.

| Requested layer or habitat | Intent and default visible tip above grade on level ground |
|---|---|
| mow | Cover only. About 12–13 cm. Upright unpadded top below 16 cm. Check again after rotation and fitting. |
| cut | Mostly low fans with short native tufts, up to 32 cm. Break up a straight cut line without covering drainage. |
| low | Ground layer about 18–38 cm. Let adjoining fans overlap. |
| understory | Leaf fans and stock Willow as a proxy for a low broadleaf shrub. About 21–58 cm. |
| middle, open grass | Flowering stands farther than 5.4 m beyond pavement. At full setback the central 80% are about 1.26–1.70 m. |
| middle, bamboo | HighGrass and Fringe in compact banks. About 0.97–1.49 m. They represent lower mass only. Taller canes and broad leaves are missing. |
| middle, windswept scrub | Mostly shrubs and unflowered fans, about 0.58–0.95 m. Retain upper growth where repeatedly observed. |
| middle, wood | Short woody groups, about 0.39–0.61 m. The ground layer continues beneath. |
| managed or unknown | Flag inferred and bound to cut height. Require independent support and permission. |

For comparable pilot samples use `integrations.growth_species.select_many(east, north, edge_m, habitat, layer=layers, height_m=targets, exposure=light, seed=42619)`. Omit height for the default distribution. All inputs broadcast, except the integer seed. EN is in local B43 metres, and edge distance is unsigned beyond pavement. The 15 Japanese MOE legends, six-digit codes and short groups can be mixed. Use exposure and shade in [0,1]. Two rotated fields (21 × 14 m and 6.5 × 4 m) group heights and form choices across tile edges. A millimetre root key supplies independent size and yaw. Season 0 removes seed heads. Use a small fraction in green season and compare 0.65–0.78 for autumn. A season setting alone cannot recolour the atlas.

## Unit meshes and limits

Dimensions are metres at scale one in the upright rest pose, relative to the pivot. The probe digest starts with `b23c1170`. Native radii include the full offset to the most distant box corner in plan. Grass fan radii cover every vertex at all three LODs. The tip column uses the original texture alpha for fans and the measured box top as a proxy for native meshes.

| Form | Radius | Bottom | Top | Leaf | Tip | Triangles by LOD |
|---|---:|---:|---:|---:|---:|---|
| Cover | 1.3574 | −0.100 | 1.050 | 0.847 | 0.847 | 32 / 16 / 10 |
| Cut | 1.4098 | −0.100 | 1.050 | 0.939 | 0.939 | 120 / 56 / 24 |
| Fringe | 1.4098 | −0.100 | 1.239 | 1.109 | 1.109 | 120 / 56 / 24 |
| Early | 1.4098 | −0.100 | 1.365 | 1.034 | 1.338 | 120 / 56 / 24 |
| Field | 1.4098 | −0.100 | 1.575 | 1.119 | 1.544 | 120 / 56 / 24 |
| Silver | 1.4098 | −0.100 | 1.806 | 1.185 | 1.770 | 120 / 56 / 24 |
| High | 1.4098 | −0.100 | 2.048 | 1.279 | 2.007 | 120 / 56 / 24 |
| Crest | 1.4098 | −0.100 | 2.289 | 1.383 | 2.244 | 120 / 56 / 24 |
| GrassTall | 0.5016 | −0.0405 | 0.3061 | — | 0.3061 | 97 |
| Willow | 0.6379 | −0.0369 | 0.5012 | — | 0.5012 | 54 |
| HighGrass | 1.3118 | −0.2386 | 1.3613 | — | 1.3613 | 27 |

Use the full-precision `PALETTE` for fitting. A returned choice has an existing template key, role, scales, yaw in radians from east toward south, and **already scaled** bounds above and below pivot. Apply the sink once. Native brushes use uniform scale, upright yaw and a 2 cm sink. Only fans can follow the terrain. Recompute the outer cylinder and contact on the real triangles after rotation. Never infer clearance from the target tip or assume all fans have a 1.05 m box. In the 21,782 historical plants the median local Cut tip was 64.5 cm and Cover 27.5 cm. A form name cannot define a mowing limit.

## Density, motion and render cost

Start with jittered candidate spacing near 0.55, 0.89 and 1.23 m moving out from the road. Filter by support, occupation and visibility before issuing any instance. Prioritize broad low mass and a few taller breaks in silhouette. Test on both sides, at a stopped driver's eye, off the road and through the 100–150 m fan cull band. Count connected exposed gaps separately from occupied root disks.

A local projection at 64 samples/m over 12 directions, alpha above 127/255, gives 0.822 m² visible for a unit Cover fan, falling to 0.660 at its last LOD. The other seven retain 88–91% of their near silhouettes. Summed two-sided card footprints before masking and overlap divided by union area range from 5.8 for Cover to 11.8 for Crest for one view per direction. These are geometry diagnostics. Mip filtering, lighting, occlusion, GPU costs and frame times require the drive. Keep the original bindings and motion settings. For a future wind test, move tips coherently with the stand, keep roots pinned, reduce sway under tree cover and recheck expanded bounds.

[Sucker Punch's GDC grass presentation](https://www.gdcvault.com/play/1027033/Advanced-Graphics-Summit-Procedural-Grass) and [their art direction for Tsushima](https://blog.playstation.com/2020/07/09/crafting-the-world-of-tsushima/) motivate a dominant form and coherent waves of seed heads. [Guerrilla's placement presentation](https://www.guerrilla-games.com/read/gpu-based-procedural-placement-in-horizon-zero-dawn) motivates local environmental masks and preserved road control. Here those decisions run offline. The stock engine draws existing instances. No GPU grass generation or dynamic wind system is assumed.

## Private review and replay

The two optional trials use the pinned 4.201 control, archived B43 local ENU frame, R1 civil exclusions, [existing sources and credits](../DATA_SOURCES.md) and original site register inside 30 m. JSONL rows use local east, absolute survey up and local south in metres, Stage IR quaternion XYZW and scale XYZ. Keep all private plans and ledgers outside Git.

* **Grove alternatives** use original stock tree bindings as shape proxies. Each candidate requires repeated 4–45 m class 1 returns in its own FY2019 metre cell, a fitted class 2 plane and neighbours with repeated middle and upper structure. A seven-metre neighbourhood crosses real tile boundaries. Exclude mapped open grassland. Exact TIN and twelve collar samples test contact. Root vertices and dynamic sway of stock assets remain unverified. The outer crown clears pavement by at least 5.01 m. Choose only one of `groves.jsonl` (3,000) or `groves-rich.jsonl` (8,400, including all 3,000). Across 209,083 supported samples including holds, the nominal crown proxy covered 43,174 before, 61,721 with Lean and 88,954 with Rich. These counts depend on sample density. Peak rolling 100 m added triangle counts were 134,340 and 276,908 using the most expensive LOD per tree.
* **Nagao start** keeps the legacy `brush.guard` warning for all 748 proposed roots. The 70 m hold was a visual review window. The archived 08MF7047 crop shows 36 left ground returns over 2.7 m below the fitted edge at +20.17 to +21.66 timed m, split 15 and 21 between flight strips 140 and 141. Their 2.09 m² plan hull expands to 6.64 m² for the 70 left points over 0.75 m below edge. These areas bound the samples only. The right side stays low beyond this slice. There is no evidence of continuity under the road. Keep +15 to +27 m clear on both sides, 4 m from the original 2,377 low returns, and 1.8 m around the plan hull joining the approach and low returns. Retain the 2 m event margin and 0.78 m verge. The grass-only proposal uses actual contact for every authored foot, distributed local survey returns and no city sites. The 695 left and 53 right patches remain a separate review exception. The ticket checks spacing against v2. Check any later combination again.

Run from the workspace root with the original local inputs. Use the respective module without `--verify` and with `--output` pointing at a fresh private directory for a new study. The start replay rebuilds the complete selection and compares the saved rows and per-site reasons. The grove replay checks both plans, including the Rich superset, against the registered terrain, protected openings, 69,960 Fuji eyes and 30,116 lake rays. Both include the −101° controls at guide 11,691 and 13,793 m.

```powershell
uv run --frozen pytest -q tests/test_growth_species.py tests/test_growth_species_groves.py tests/test_growth_species_start.py
uv run --frozen python -m integrations.growth_groves --verify
uv run --frozen python -m integrations.growth_start --verify
```

## Companion preview

`groves-companions.jsonl` adds **8,889** trees to **Rich only**. Both files are required. About three fifths are lower spreading thickets and a third are saplings. The second candidate within a surveyed metre gets an independent terrain fit, habitat lookup and station check. Positions shared by several candidates resolve before selection. Each new trunk has another trunk within 5.8 m. The number of Rich stems without a neighbour within 5 m falls from 486 to 75. The same 209,083 samples give 88,954 nominal footprint hits before and 115,686 after. Timing windows and all dispositions are in `groves-companions.json` and its sibling NumPy ledger.

Keep all **39 original start and 173 toll approach warnings**. Actual booth intervals, parking, openings, roads, surveyed depression, events, summit and lake stay protected. No tree was added to the Minami left strip at 11,250–11,275 m. Confirmed upper structure is sparse around both tolls. At 5,650–5,800 m the additional sample count is 146 trees and at 8,300–8,440 m it is 153. The maximum rolling 100 m cost of the two optional tree layers together is 501,122 triangles around guide 6,133 m at the most expensive LOD. Use the preview and measure the eventual drive separately.

Before combining with the v4 field, exclude **only newly proposed** grass centres within 0.45 m of companion trunks. The original v4 ticket has 5,545 such centres in middle, 62 in skirt and 1,933 in carpet. Recheck later tickets. No historical plant is removed. Reproduce the on-disk checks with `uv run --frozen python -m integrations.growth_groves_companions --verify`. A full rebuild uses the same command without `--verify` and with a fresh private `--output` directory.
