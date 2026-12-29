# The treeline from Nagao

[Start view](http://127.0.0.1:8711/pass.html?project=skyline&layer=stage&m=250&vs=12&yaw=15&pitch=4&clear=1&map=0) · [Reverse sightline](http://127.0.0.1:8711/pass.html?project=skyline&layer=stage&m=500&vs=12&yaw=180&pitch=4&clear=1&map=0) · [Projection check](http://127.0.0.1:8711/generated/projects/skyline/forest/crest.png)

## What the stationary view told us

An unnaturally level ridge ran across the right of the first full-stage capture. The far extension around Fuji was unrelated. A camera estimated from roadside landmarks put this crest roughly 250–275 m from the stationary car. The revised ground follows the FY2019 survey closely along that visible edge. In a strip 10 m either side of the projected ridge, 2,850 of 3,008 observed square metres also have returns consistent with upper canopy. Their absence made the bare ground the apparent skyline.

The first region in [the route register](../routes/skyline.grove.toml) covers 240 × 240 m. Use the Canopy toggle to isolate vegetation. A single opaque display mesh represents distant groups. The shape cannot show sky through individual branches, simulate wind or classify species. The 3,393 original tree references and additional near-bank planting are separate.

## How to reproduce it

1. Choose a distant, wooded area using permitted ground and aerial evidence. Record its JGD2011 Zone VIII bounds in metres and the hashes of every FY2019 LP Ground archive within an additional 6 m margin. Other roads require their own register. Use the [source review](../DATA_SOURCES.md) when selecting an area.
2. Include `-Grove -Ridge balanced -Foothills -Aprons` in a private [build](JUNCTIONS.md). The loader checks both archive digests. It merges the two crops onto a single 1 m lattice before calculating height over nearby ground. It rejects unsupported points and isolated clumps. The render pass retains one sample every 2 m, staggered across rows.
3. Check the distances and height residuals in `validation.grove`. This trial requires 110 m clearance from the road and rejects vertices where the regional surface disagrees with ground by more than 3 m. Some unselected areas differ by over 10 m. They remain a terrain issue. The compact patch has 6,631 vertices and 12,101 triangles. The nearest vertex is 115.06 m from the guide. All boundary vertices sink below the display ground. Three more probes on each edge check for visible gaps.
4. Use the projected crown comparison below. Set `$ir` to the prepared directory in the private job's paths file. A new view needs its own pose relative to the survey origin and its own review columns. Fit the camera from other landmarks before evaluating the ridge.

```powershell
& $uv run --frozen python scripts/check_grove.py $ir routes/skyline.grove.toml routes/skyline.grove.camera.json site/generated/projects/skyline/forest
```

The chart compares the projected edges of the actual triangles with the top of each supported 1 m cell over the same backdrop. It samples 501 columns in the 1920 × 1080 start frame. This is a same-survey test of the reduction in geometry. It excludes foreground occlusion, native trees, weather, lighting and the game's own level of detail. Camera calibration and the upper returns both carry uncertainty.

| Absolute vertical discrepancy | Median | 95th percentile | Maximum |
| --- | ---: | ---: | ---: |
| Ground only | 49.34 px | 69.44 px | 71.70 px |
| With distant crowns | 1.58 px | 6.31 px | 12.78 px |

The 512 px colour map samples the same Sentinel-2 scene as the background. Relative heights darken hollows, and a fixed seed varies small-scale brightness. There is one additional material and no new collision or changes to driving elevation. Compare the silhouette and any abrupt boundaries from either direction in motion.

Survey credit — 静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）, FY2019 LP Ground, processed by Touge, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Contains modified Copernicus Sentinel data 2023.

**Build 13 is a diagnostic control.** Although it improves the crest, the transition from the display terrain is too steep. The top-down texture stretches vertically across the nearest edge. Both the forward and reverse previews reveal a cliff-like band. The next trial will limit this transition by local canopy height, check visible steep faces and assess the colour separately.
