# Missing sky ridges in Skyline

The V9 WebGL viewer draws the regional land in one persistent packet. The regional land has openings where the surveyed corridor takes over. At long bends the same corridor returns to view well beyond its normal 1,220 m draw limit. Sky can then show through under a peak. At the 2,550 m right camera, the closest terrain at pixel (625, 221) is in tile 5_-34. Its nearest bounding-box edge is 2,251 m away and the triangle itself is 2,326 m away. The same tile explains the gap visible from 4,000 m.

## Scope and replay

The optional horizon pass draws existing terrain faces from their original signed packets in the local preview only. It reuses the source UVs, material indices, winding, positions and normals. No vegetation, physics, scenery authoring or game files change. Keep the local V9 assets and the generated index out of Git.

```powershell
.work/tools/uv.exe run --frozen python -m integrations.sky_horizon replay01
.work/tools/uv.exe run --frozen python -m integrations.sky_horizon_probe replay01
.work/tools/uv.exe run --frozen python -m pytest -q tests/test_sky_horizon.py
node --test site/sky-horizon.test.mjs
```

Choose a fresh alphanumeric label. The private output is `.work/skyline/lab/sectors/b/horizon/<label>/`. Only `lab-horizon.json` is needed by the local viewer. The approved file measures 94,080 bytes with SHA-256 `cd2db6648a5e565c3fe3d6c6387f92b12b16574e1b8caecc4bbd60abfee5a2da`. Its packet references all point into the existing V9 data. Earlier binary experiments in the same workspace are separate.

## Selection and cost

The selection grid follows the registered **guide**, in metres. It samples the road centre every 50 m, raising the eye 1.4 m. Each direction uses terrain slopes in 200 m range bins and one-degree azimuth bins. Within each original corridor tile the upper vertex per 5 m cell provides a cheap estimate. The regional vertices supply potential occluders. The screen ignores the nearest two radial bins to each candidate, allows a slope margin of 0.004 and uses the lowest estimated obstruction in three adjacent azimuths. It considers points out to 5.6 km. A two-sample neighbourhood on each side widens the selection at turns. These estimates select whole tile sections. They do not modify the terrain.

At runtime the primary renderer owns all tiles through 1,220 m. The additional renderer borrows already loaded sections through 1,260 m, then loads referenced packets with three simultaneous requests at most. It uploads only slots 1, 2, 5, 7, 12, 13 and 14 and rejects parts outside the frustum. Both sides of a split should share the horizon setting. Skip the shadow pass. Switch the study off with `far.update(null)`, which releases the extra geometry while retaining the small index.

The V9 index selected 238 of 282 corridor tiles across the route. The offline Node readback matched 1,279,345 packed vertices and 1,603,921 faces to the parent after index rebasing. A CPU estimate over 544 sector cameras found median / 90th percentile / maximum incremental raw vertex and index bytes of 5.67 / 15.01 / 19.24 MB. After frustum checks this gave 0 / 73 / 208 extra draw calls and 0 / 192,984 / 535,449 triangles. These estimates exclude temporary packets, browser and driver allocation overhead. Moving performance requires profiling, especially on lower-memory devices.

## Check the evidence

The separate ray replay uses registered right-facing 982 × 552 views at 2,550, 2,700, 4,000, 4,300, 4,550, 4,600, 7,500 and 7,600 timed metres. All nine test pixels recover the closest ground surface at their original coordinates. Eight had no near or regional face. The ninth, (773, 185) at 7,500 m, had a regional surface behind the missing corridor. The hit at (650, 121) at 4,600 m lies behind a separate slot 31 object deliberately excluded from the distant pass. The receipt keeps both hits. This check omits plant occlusion and hardware sampling. It does not prove every exposed ridge, sun direction, alternate seat or elevated camera is continuous.

Use the near stream’s **last refreshed centre** when calling `far.update(stream.origin, view.guide, stream.active[0])`. This keeps the two passes on the same side of both distance cutoffs while a moving camera travels up to 12 m between near updates.

The replay also writes `protected.json`. All 69,960 Fuji and 30,649 lake sightlines clear every additional tile’s bounding box. This finite-segment test considers all 238 tiles independent of guide and azimuth. It expands each box by 30 cm in XYZ and treats anything at least 1,200 m from the eye as potentially added, retaining 20 m of allowance around the moving near cutoff. A failed test requires closer inspection of the original faces. Existing obstructions on the original route remain possible.
