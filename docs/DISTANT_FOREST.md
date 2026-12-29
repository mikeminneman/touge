# The treeline from Nagao

[Start view](http://127.0.0.1:8711/pass.html?project=skyline&layer=stage&m=250&vs=13&yaw=15&pitch=4&clear=1&map=0) · [Reverse sightline](http://127.0.0.1:8711/pass.html?project=skyline&layer=stage&m=500&vs=13&yaw=180&pitch=4&clear=1&map=0) · [Projection check](http://127.0.0.1:8711/generated/projects/skyline/forest/crest.png)

## What the stationary view told us

An unnaturally level ridge ran across the right of the first full-stage capture. The far extension around Fuji was unrelated. A camera estimated from roadside landmarks put this crest roughly 250–275 m from the stationary car. The revised ground follows the FY2019 survey closely along that visible edge. In a strip 10 m either side of the projected ridge, 2,850 of 3,008 observed square metres also have returns consistent with upper canopy. Their absence made the bare ground the apparent skyline.

The first region in [the route register](../routes/skyline.grove.toml) covers 240 × 240 m. Use the Canopy toggle to isolate vegetation. A single opaque display mesh represents distant groups. The shape cannot show sky through individual branches, simulate wind or classify species. The 3,393 original tree references and additional near-bank planting are separate.

## How to reproduce it

1. Choose a distant, wooded area using permitted ground and aerial evidence. Record its JGD2011 Zone VIII bounds in metres and the hashes of every FY2019 LP Ground archive within an additional 6 m margin. Other roads require their own register. Use the [source review](../DATA_SOURCES.md) when selecting an area.
2. Include `-Grove -Ridge balanced -Foothills -Aprons` in a private [build](JUNCTIONS.md). The loader checks both archive digests. It merges the two crops onto a single 1 m lattice before calculating height over nearby ground. It rejects unsupported points and isolated clumps. The render pass retains one sample every 2 m, staggered across rows.
3. Check the distances and height residuals in `validation.grove`. Build 14 requires 100 m clearance from the road and rejects vertices where the regional surface disagrees with ground by more than 3 m. Some unselected areas differ by over 10 m. They remain a terrain issue. The compact patch has 6,969 vertices and 12,775 triangles. The nearest vertex is 105.019 m from the guide. All boundary vertices sink below the display ground. Three more probes on each edge check for visible gaps.
4. Use the projected crown comparison below. Set `$ir` to the prepared directory in the private job's paths file. A new view needs its own pose relative to the survey origin and its own review columns. Fit the camera from other landmarks before evaluating the ridge.

```powershell
& $uv run --frozen python scripts/check_grove.py $ir routes/skyline.grove.toml routes/skyline.grove.camera.json site/generated/projects/skyline/forest
```

The chart compares the projected edges of the actual triangles with the top of each supported 1 m cell over the same backdrop. It samples 501 columns in the 1920 × 1080 start frame. This is a same-survey test of the reduction in geometry. It excludes foreground occlusion, native trees, weather, lighting and the game's own level of detail. Camera calibration and the upper returns both carry uncertainty.

| Absolute vertical discrepancy | Median | 95th percentile | Maximum |
| --- | ---: | ---: | ---: |
| Ground only | 49.34 px | 69.44 px | 71.70 px |
| Build 13 · uniform edge | 1.58 px | 6.31 px | 12.78 px |
| Build 14 · height-dependent edge | 1.95 px | 10.85 px | 17.76 px |

The 512 px colour map samples the same Sentinel-2 scene as the background. Relative heights darken hollows, and a fixed seed varies small-scale brightness. There is one additional material and no new collision or changes to driving elevation. Compare the silhouette and any abrupt boundaries from either direction in motion.

Survey credit — 静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）, FY2019 LP Ground, processed by Touge, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Contains modified Copernicus Sentinel data 2023.

## Why retain the less precise crest?

Build 13 had a convincing outline but a cliff-like wall of foliage below it. A top-down image stretched across nearly vertical triangles. To reproduce this control set `transition = "uniform"` and `clearance_m = 110` in a separate copy of the route configuration. That patch used 12,101 triangles.

The current `crown` mode spreads the outer transition according to tree height and the measured local variation. It retains upper heights in the interior. The change applies only to the distant canopy. It deliberately lowers some edge cells, especially at the right margin of this projection. The median cost is 0.37 pixels and the 95th percentile worsens by 4.54 pixels. Run the check in both directions and inspect the band below the crest before drawing a conclusion about appearance.

The colour study uses the same satellite overpass. Shading comes from tree height relative to surrounding crowns so that an uphill slope alone cannot produce a shadow. Deterministic variation follows map coordinates in metres. This is an artistic approximation of clumps and hollows. It gives no evidence about species or the positions of individual trunks.

### Private projection review

The technical artist checked the prepared triangles in a matched 501-column view. The visible area changes as the outer edge moves, so both the numerator and the denominator matter.

| Metric at the start | Build 13 | Build 14 |
| --- | ---: | ---: |
| Visible canopy pixels on faces steeper than 75° | 28,132 / 66,809 | 0 / 75,743 |
| Median vertical stretch in pixels per texel | 8.82 | 4.65 |
| 95th percentile stretch | 17.52 | 9.03 |

The minimum angular gap to the Fuji summit from the sampled sightlines that cross the grove was 6.277°. No new summit occlusions appeared in 13,997 sampled positions. A separate perimeter check found no exposed boundary among 54,786 samples. These checks concern the registered trial patch. Game lighting, mip selection, native tree coverage and motion can change what a driver sees.

## The bright band under the trees

The stationary Build 15 capture shows an apparently bare strip below the forest. In a camera fitted to the posts, an audit of 9,408 rays found 2,554 hitting the regional ground ahead of the displayed tree mass. Every hit had a valid upper return in the FY2019 canopy grid. The median supported height was 10.75 m. The median distance was 191.4 m from the camera, but the road bends back towards these trees. The original 105 m centreline exclusion hid some nearer trees.

Repeat from the root with the matching prepared directory in `$ir`. The crop uses the stored 1,920 × 1,080 camera and half-open pixel bounds. Change the camera and crop for another view.

```powershell
uv run --frozen python -m scripts.check_verge site/generated/projects/skyline/history/b15 $ir routes/skyline.grove.camera.json routes/skyline.grove.toml --box 1290 350 1486 446 --stride 2
```

This depth test covers the ground, regional terrain and combined tree crowns. It uses the nearest intersection at full precision, with perspective-correct sampling of the decoded diffuse texture. Small coordinate changes at the outline can change a few rays. Multiple rays can share one survey cell. The count does not indicate independent observations. Native trees, game lighting, shadows, mip selection and haze are absent.

Use `-CanopyShade` only alongside a registered `-Grove -Foothills -Ridge balanced -Relief refined` build. On this hillside the regional atlas covers approximately 7 m east by 18 m north per texel. Apply nine canopy support probes per texel in the reviewed grove bounds. Fade the response near the bounds and between 15 and 38 m from the regional rim. Exclude lake centres before writing the same BC1 image. The three colour multipliers are an artistic adjustment to the lighter material response in the noon capture. They do not estimate a surface colour from LiDAR. Inspect the public data credits and the local fitted view before applying this treatment elsewhere.

The optional `-Walls weathered` treatment uses the five original roadside slots for diamond block, coping, kerb, cable and post. The `compact` option halves their texture width and height. Both require all five registered roles. The default options retain their existing textures. See the [private comparison](http://127.0.0.1:8711/trackside.html?v=v2).

## Surveyed canopy detail

Build 18 changes only the regional and five roadside textures relative to Build 17. The same 2,554 fitted rays hit the same ground in the Nagao crop. The midpoint RGB of the sampled unlit terrain went from (84, 84, 68) to (55, 59, 37). Check daylight, fog, distant grass and the silhouette before accepting this treatment. The painted shade follows the supported crowns on this route. Time of day can change the apparent transition.

Build 19 adds `-GroveDetail` to the registered grove. Allocate more of the same 512 × 512 atlas to faces that subtend larger angles from the route. Keep the underlying 12,775 triangles. Reproject the texture using barycentric coordinates on the actual faces. The crown heights come from survey and the smaller branch shapes are procedural. Preserve the colour near the original low-frequency average, fill outside the islands and generate ten BC1 mip levels in 174,904 bytes. This cannot add gaps to the silhouette.

Compare the same two directions at guide 246 m and 404 m. Include Fuji and the road below the trees. Check for a moving speckle pattern and for a ragged edge when switching mip levels. A stationary screenshot cannot certify motion or frame time. Repeat the [shoulder check](TERRAIN_GUARD.md) independently if changing terrain in the same build.

### Motion trial

Select `-GroveDetail -LeafStrength 0.73` to lower only the high-frequency part of this texture from the Build 19 default of 0.93. The registration, silhouette and materials stay fixed. A software projection found fewer changes above two brightness codes between samples. Keep the profile choice explicit in the private build manifest. Motion in ACR still depends on its mip filtering, lighting, shadows and antialiasing. See the [bank and crown experiments](BANKS.md).
