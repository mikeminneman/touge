# Skyline tree crowns for the local viewer

## Review recommendation

Keep **Trim** as the moving-view candidate. Use **Fine** to look at individual nearby trees. The existing natural trees are the control. Neither a change to ACR nor a second source of planting positions follows from this study. The route product, stock assets, overrides, event masks, height field and planted roots stay untouched.

At timed 3430 m, camera 6 faces 33° right from 1.4 m above the road, lateral −1.45 m, pitch +2°, horizontal field of view 81°. The prominent tree on the right is parent packet `2f177a6c…` row 23, combined row 462, source model 21, procedural form 22. Its 18.875 m height and 3.654 m radius stretch vertical cards. The root lies below the frame about 23.74 m from the eye. Twenty-five summit rays touched its coarse envelope. Both padded hull tests cleared it. It was important to check that the proposed change could actually be seen here.

In the matched daylight and low-sun images in `.work/skyline/lab/crown6{,low}`, prefix 0 is control, 1 is V4, 2 is Fine and 3 is Taper. V4 exposes sharp folded peaks and rusty spokes from the old radial twig texture. Taper separates leaves better at the start, but leaves narrow vertical slivers in camera 6 and round bunches in 16. Fine gives a broken crown with light coming through the tips, more readable bark and lower forks. A stiff fork and an edge-on panel near the lower right remain visible. In 16 the lower pine branches are still quite level. The improvements in 0 and 6 were stronger than in 7. No change is expected where every tree is held or beyond the active range.

The working idea was to author and simplify branch components before assembling whole trees, informed by [Gilbert Sanders at GDC, Between Tech and Art](https://media.gdcvault.com/gdc2018/presentations/gilbert_sanders_between_tech_and.pdf). Unequal use of space around successive forks was informed by [Runions, Lane and Prusinkiewicz on crown growth](https://www.algorithmicbotany.org/papers/colonization.egwnp2007.pdf). The code uses seeded forks and an offline silhouette fit. It does not implement the paper's growth solver. No game meshes, textures, road footage or external art were sampled or traced. These are original procedural interpretations within the project's six broadleaf, conifer and light-barked proxy forms. They do not assert a botanical identification for any root.

## Geometry and texture contract

| Local module | Purpose | Natural main-pass slots |
| --- | --- | --- |
| `site/sky-canopy.mjs` | Frozen V4 branch scaffold, embedded original holds | 81–86 at LOD0 |
| `site/sky-canopy-fine.mjs` | Curved sprays and a separate leaf atlas, two more holds | 81–86 at LOD0 |
| `site/sky-canopy-taper.mjs` | Conservative fold on the original near branches with Fine leaves | 81–86 at LOD0 |
| `site/sky-canopy-trim.mjs` | Fine near and shared spray geometry at the next two levels | 81–86, 87–92, 93–98 |

Use `canopyTrim(shape,lod)` with shape 17 through 22 and level 0 through 2. `canopyTrimIndex(index,file,row)` accepts natural bins 51 through 68 and returns a zero-based alternative slot or −1. Its selectors use the complete packet filename and original zero-based row before culling or sorting. A held row, unrecognised packet, invalid row or unrecognised bin keeps its old model. The register is for the pinned V9 index only. The packet decoder checks model family and original row identity separately. Set the final argument of `makeBins` only for the three-level option. Material index is recovered as `51 + 3 * (slot % 6) + floor(slot / 6)`. Current culling, range, branch lighting and shadow selection remain with the renderer. Draw the same existing shadow proxies. Use the dedicated atlas at unit 7 only on remapped Fine, Trim or Taper draws. Retain the existing alpha threshold, noise and sampling controls. Keep wind off for the static proofs.

Vertex order is local horizontal X, horizontal Y, up, U, V, tone. Horizontal coordinates are in units of the recorded crown radius. Vertical coordinates are in units of height. The viewer uses local east, north, up in metres. Add the site origin's vertical ordinate for survey elevation checks. The branchlet texture fills the top-left nine 384 px tiles of a 1536 square canvas. The original bark row and shrub column are unchanged. `canopyLeafPixels()` returns straight RGBA with a clear five-pixel margin. `canopyAtlas()` places it on the project canvas. Premultiply once on upload and build mip levels. A second RGBA8 texture with a full mip chain costs about 12 MiB before driver overhead. There is no new sampler per leaf.

Fine retains the soil spurs, basal sprays and first two bole sections. The upper branches fork irregularly with lateral sprays, occasional descending tips and a broken leader. A shallow roll replaces V4's high central fold. Small blades and needles grow from staggered twig junctions. All new vertices stay within the original root cylinder. The buried tips stop at −0.007 of measured height. Each triangle stays within one atlas tile.

| Form | Original near | Fine and Trim near | Original middle | Trim middle | Far both |
| --- | ---: | ---: | ---: | ---: | ---: |
| 17 / 18 | 926 / 930 | 1102 / 1106 | 130 | 72 | 30 |
| 19 / 20 | 722 / 722 | 848 / 848 | 154 | 76 | 34 |
| 21 / 22 | 1000 / 1004 | 1094 / 1098 | 130 | 72 | 30 |

A first reduction to isolated Fine sheets improved the near handoff but created a larger jump at 172 m. The widest common panels fixed silhouette agreement while raising projected area by roughly 2.5 times. Both were set aside. Trim keeps 12 broad panels per broadleaf or 14 per conifer at the middle and far levels. Each corner blends three Fine spray points. Another 19 narrower panels appear only at the middle level. The original trunk at each distance remains intact. Broad panel scale is 0.74. A greedy offline selection fits unique projected coverage across 12 headings from 15° to 345° in 30° steps at width 1048. Validation uses headings offset by 15°. No individual placement or route camera enters the fitting target. Family medians of the measured radii and heights are used in both sets.

## Measurements

All route receipts are private in `.work/skyline/lab/canopy/`. The original viewer tree index starts `fb16ee2a`. Its 541 tree packets contain 52,761 records, including 3,433 original parent trees. Pin checks, binary readback and all exceptions use complete hashes. No exceptions rely on a truncated name.

* V4 `rows.json` starts `8c2ea0f8`. It retains 949 roots. Nonexclusive reasons were 59 road, 327 water and 620 summit. All registered low and raised road checks are independent of foliage opacity.
* Fine, Taper and Trim use `fine-screened/rows.json` starting `f04ce204`. They retain 951. See `fine-screened/holds.csv` for the full reasons. The additional summit grazes are packet `807f793b…` row 1 and `bda5d429…` row 33. Neither the middle nor far pair requires further exceptions. Taper stays inside the original near hull.
* The first screen tests every 40 m road window in plan against whole root radii with 55 mm clearance. The independent replay grouped 279,600 projected road targets into 2,801 plan hulls. Minimum clearance to switched envelopes was 0.877 m. Tests include 29,484 raised segments across six approaches through 55 m, 5,640 toll segments and 30,649 water and focus segments, with 250.1 mm padding on the latter.
* For 69,960 Fuji segments the coarse screen identified 44,334 possible pairs involving 710 trees. Both original and replacement convex hulls are tested in correctly scaled, rotated placement space. Plane offsets admit 250.1 mm horizontal and vertical clearance. Tests are conservative for either mesh, including transparent parts, for the registered segments only.
* `trim/bins.json` covers 18 stations and 544 left/right sweep views. All 541 packets go through the normal selection path. Main passes yielded 35,048 near, 154,799 intermediate and 1,415,641 far substitutions, 51,788 distinct rows. The other 22 eligible trees did not enter a tested view. All 16 floats matched in the replay. The 1,878,663 shadow and plain occurrences remained unchanged. There were 3,321 additional occupied bins over 562 views before separating layers. This audit excludes cache residency and GPU culling outside the selector.

### Isolated tree silhouettes

At each threshold compare the two levels at the same distance, 1.4 m eye, 81° horizontal field, median family dimensions and 12 directions per form. A 72-view average combines six forms equally. IoU means intersection over union of surviving tree pixels. The area step averages the absolute change divided by the more distant area. The last column counts the symmetric difference. More foliage can improve overlap while still changing more pixels. The approximate CPU sampler uses the nearest estimated mip, nearest texel and alpha at least 86/255, with no temporal smoothing.

| Width | Switch | Mean IoU control → Trim | Area step | Changed pixels |
| --- | --- | --- | --- | --- |
| 1002 | 65 m | .618 → .660 | .445 → .218 | 763 → 974 |
| 1002 | 172 m | .661 → .741 | .103 → .349 | 77 → 79 |
| 2150 | 65 m | .615 → .646 | .448 → .210 | 3505 → 4552 |
| 2150 | 172 m | .672 → .762 | .102 → .312 | 332 → 321 |

Fine near paired with the old middle alone fell to .440 IoU at 65 m in the 1002 test. Taper alone reached .624, but its tall form was less convincing. A larger area step at 172 m and increased changed pixels at 65 m remain moving-camera risks for Trim.

### Cost and viewing limits

Fine over the 18 original poses increased near triangles from 715,860 to 784,956. Estimated near fragments fell from 14.03 M to 13.81 M. In 20 daylight browser captures the full draw total changed from 11,910,192 to 11,991,698 triangles and 3,135 to 3,155 calls. Those browser totals are for Fine alone.

Trim CPU tests at cameras 6, 0, 16, 4, 10 and 15 use the original lenses, a 300 m tree cap and nearby terrain for depth. Across 3,951 tree occurrences the control uses 720,116 triangles, Trim 677,814. Tree pixel visits before depth and alpha rose from 15,010,974 to 16,401,498. Visible tree pixels grew from 533,451 to 581,574. Camera 10 increased projected visits 17.6% while 16 fell 3.1%. This is a fill-rate tradeoff. It excludes trees past 300 m, other vegetation, dynamic light, filtering, weather, shadow mismatch, alpha-to-coverage and multi-sampling. The CPU projections and frame totals do not establish frame time or an in-game drive result.

## Reproduce locally

Use repository root and the committed environment. The test fixtures use only procedural code. The camera and screening commands additionally require V9, archived survey, sightline inputs and the lossless browser export `atlas.png` of `foliageAtlas()` starting `00f2c31a`. The two broad explorations are optional and write only study outputs. The last command rebuilds a private copy of Trim, verifies the registered file and runs the mixed bin audit.

```powershell
uv run --frozen pytest -q tests/test_sky_canopy.py tests/test_sky_bamboo.py tests/test_sky_bamboo_sector.py
node --test site/dashboard.test.mjs site/width.test.mjs site/sections.test.mjs site/geotiff.test.mjs site/growth-atlas.test.mjs site/growth-model.test.mjs site/fuji-canopy.test.mjs
uv run --frozen python -m integrations.sky_canopy_guard
uv run --frozen python -m integrations.sky_canopy_bins
uv run --frozen python -m integrations.sky_canopy_proof
uv run --frozen python -m integrations.sky_canopy_fine
uv run --frozen python -m integrations.sky_canopy_transition
uv run --frozen python -m integrations.sky_canopy_taper
uv run --frozen python -m integrations.sky_canopy_bridge
uv run --frozen python -m integrations.sky_canopy_span
uv run --frozen python -m integrations.sky_canopy_range
uv run --frozen python -m integrations.sky_canopy_trim
uv run --frozen python -m integrations.sky_canopy_register
```


## Matched browser follow-up

The lead captured `.work/skyline/lab/trim1` with prefixes 0 for control, 1 for Fine and 2 for Trim. In 23 matched daylight views, the control drew 14,372,345 triangles, Fine 14,477,959 and Trim 14,184,927. Calls totalled 3,839, 3,861 and 3,961 respectively. Trim preserved the foreground detail at 0 and 6 and broke up some isolated distant bunches at 4. The protected foreground tree at the Fuji sightline was retained. The wider camera samples improve confidence in static art only. The projected-area penalty and 172 m area change still need a moving review. Keep this as an isolated viewer option.
