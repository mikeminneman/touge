# Where does Fuji appear on the connected road?

[Ride the Build 19 approaches](http://127.0.0.1:8711/fuji-drive.html?view=N6200) · [Inspect the three-eye visibility test](FUJI_DRIVE.md)

[Look north](http://127.0.0.1:8711/fuji.html?view=0&plants=3&split=.32) · [Southbound glimpse](http://127.0.0.1:8711/fuji.html?view=2&plants=3&split=0) · [Next bend](http://127.0.0.1:8711/fuji.html?view=3&plants=3&split=0) · [Shakushi](http://127.0.0.1:8711/fuji.html?view=11&plants=3&split=0) · [Snow comparison](http://127.0.0.1:8711/fuji.html?view=4&compare=snow&fov=35&pitch=6&split=.5&air=.45)

**Keep Refined for the next controlled drive.** The strongest moving views are looking north. In the normal southbound direction expect a short glimpse on the right, often screened by terrain, roadside growth or weather. The 3,200 m side view is useful for inspecting the mountain but requires deliberately turning the camera. Keep that difference visible. A permanent postcard view from the driving line would give the wrong impression.

## What the comparison measures

4.VQ.010–011 use 13,996.76 m of road midpoint including the approaches. Subtract 249.94 m for the forward clock. The timed route covers 13,596.88 m. Review at a 1.32 m eye height, 80° horizontal lens and −3° pitch. Reverse uses the same path. The start comparison uses a separate approximate bonnet view. All generated camera positions and sight tests use metres.

The original terrain ended before Fuji. The extension samples the same USGS elevation source as the existing hills. It preserves the triangulated survey edge, regional core and road. The summit check uses GSI's Kengamine point at E 20,674.43 m, N −70,886.67 m in JGD2011 Japan Plane Rectangular CS VIII (EPSG:6676), elevation 3,776 m above sea level.

The highest mesh vertex is **3,753.63 m** at E 20,654.82 m, N −70,907.17 m, 28.37 m southwest of the GSI point. The original Build 9 study (version 6) records this same vertex in Lean, Dense and Refined. The [relief builder](../src/touge/visual_relief.py) records the highest sampled vertex in `peak_enh_m`. Sampling the [Mapzen source](../src/touge/horizon.py) bilinearly at the exact GSI coordinates gives **3,740.73 m**. The [later comparison](WORLDDEM.md) verifies the source tiles and keeps those two measurements separate. Resolution and vertical references limit the comparison. No peak was artificially lifted and no road height was changed.

| Initial 5 m survey, 2,800 eyes per direction | Summit in frame | Also clears terrain | Also clears proxy crowns | Also no ambiguous class 1 returns near the ray |
| --- | ---: | ---: | ---: | ---: |
| South | 41 | 28 | 16 | 1 |
| North | 1,354 | 722 | 612 | 321 |

This screening used the original connected control before the new foothills. The last column flags unclassified returns within 0.65 m. Each row is a count of sample positions. Neither atmospheric visibility nor the visibility of snow lower on the cone follows directly from these counts. Repeat the check after changing local scenery. [Planting](PLANTING.md) describes the separate obstruction test.

## Geometry and colour

Compare the skyline against a denser sample of the same elevation field. In seven 1920 × 1080 cameras, 6,911 columns exposed the extension. This measures how much shape is lost during meshing. It cannot measure absolute geographical error. Triangle and byte columns below use the later Build 9 foothill control. The pixel test used the earlier registered extension.

| Extent and sampling | Prepared vista triangles | Estimated extra unmerged bytes | Vertical silhouette error p95 / worst, pixels |
| --- | ---: | ---: | ---: |
| Original | 355,493 | 0 | 139.2 / 201.25 |
| Lean | 375,341 | 1,198,870 | 7.88 / 12.08 |
| Dense (balanced) | 435,357 | 4,869,842 | 3.02 / 6.14 |
| Refined | 380,351 | 1,504,480 | 1.01 / 2.90 |

Refined adds 5,010 triangles over Lean by concentrating samples on the western slopes with high residuals. Within 15° of the summit the error fell to 0.42 / 0.84 px. Keep the 3,725 m hidden control and the 12,600 m reverse view as rejection tests. The latter catches changes on the lower left shoulder. Estimates use 98 bytes per extra vertex and 12 per triangle. The verified merged vista increased from 372,506 to 377,516 triangles.

All four variants share the 2,048 square BC1 budget, 12 mip levels and 2,796,344 bytes per DDS. Refined restores variation inside the snow mask from the red band of the same 17 May 2023 Sentinel acquisition. The earlier isolated compression test recovered 35 red levels in 8,564 formerly flat snow texels. Only compression blocks touching the change moved. No snow photography was pasted into the texture. Compare Flat snow and Refined at a wide lens before judging the zoomed channels.

At the start the extended summit does not cause the bright olive strip. Between Builds 8 and 9 the nearer foothill surface and shorter colour transition reduced the longest near-horizontal crest from 191 to 97 px in a matched 1920 × 1080 projection. The median encoded green minus blue channel difference in the first 12 m outside the rim dropped from 42.1 to 17.9. A material boundary remains visible below the 3,200 m view. Check continuity separately from hill overlaps. Browser haze is adjustable and has no ACR effect.

## Reproduce offline

Use the pinned Build 9 unplanted preparation, processed survey and corresponding preview. Keep each manifest with its report and markers. Preserve the route configuration, private source caches and cloud sidecars from that generation. Work in a fresh output directory. From the repository root in PowerShell, set `$manifest` to its private paths.json, `$survey` to the matching processed project, and `$work` to a new private directory.

```powershell
$uv = ".work/tools/uv.exe"
$check = Split-Path (Resolve-Path $manifest).Path
$p = Get-Content $manifest -Raw | ConvertFrom-Json
$ir = [IO.Path]::Combine($check, $p.prepared)
$markers = [IO.Path]::Combine($check, $p.markers)
$report = [IO.Path]::Combine($check, $p.report)
& $uv run --frozen python integrations/skyline_preview.py $ir $survey "$work/preview" --markers $markers --report $report
& $uv run --frozen python integrations/visual_skyline.py $ir "$work/relief"
```

For an exact historical preview use its frozen index and assets, including its cost report. The relief exporter checks the decoded mesh, UVs, source identity, retained terrain rim and original profile digests. Reproduce [the planting plans](PLANTING.md) before the following command. Use a new version folder under the local dashboard and point a local review copy at it. The saved Build 9 comparison uses version 6.

```powershell
& $uv run --frozen python integrations/skyline_study.py $ir $survey "$work/preview" "$work/relief" "$work/study" --vegetation-dir "$work/plans/upper" --plant-plan "$work/plans/lean.json"
```

Keep the old version intact. Select Lean for the cheaper relief or omit the extension to restore the original extent. No stage assembly or game access is required for these comparisons.

## Credits and limits

[Batholith's December view](https://commons.wikimedia.org/wiki/File:Mount_Fuji_20101204.jpg) is public domain. [m_someya at sunset](https://find47.jp/ja/i/n6Xj6.html) and [Makoto_Lab at Otome Pass](https://find47.jp/ja/i/uKv4A.html) are FIND/47 works under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The sunset supports dusty violet under particular lighting. Daylight supports cooler blue-grey layers. Neither establishes a fixed albedo. [Shakushi at 1:39](https://www.youtube.com/watch?v=DGUadobBT1g&t=99s) is a viewing reference for cloud cover, dry grasses and framing. These photographs and videos are linked only.

Contains modified Copernicus Sentinel data 2023. SRTM data courtesy of the U.S. Geological Survey via Mapzen. Summit reference 出典：国土地理院. See [source licences and credits](../DATA_SOURCES.md) for the underlying survey, vegetation, water and terrain. Viewport fog, culling, shadows, materials and vegetation are browser approximations. Check how far the game actually draws the mountain in an authorized drive.
