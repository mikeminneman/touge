# [Visual] Lake Ashi hillside · 4.VQ.031–032

[Compare the slope](http://127.0.0.1:8711/lakeside.html) · [Original camera](http://127.0.0.1:8711/lakeside.html?view=wide&split=78) · [Include foreground shade](http://127.0.0.1:8711/lakeside.html?shade=1) · [Task board](http://127.0.0.1:8711/index.html#m/4/lakeside)

**Keep the 512 canopy for the first future native trial.** Keep crest shade in the browser. The lead and vegetation artist reviewed the comparison. The viewer estimates light and vegetation. There is no new stage package, installation or frame-time claim.

## What was visible

The Build 43 wide camera sits at guide 12,202 m, fitted distance 12,188.130 m, lateral −1.45 m, height 1.40 m, yaw −66°, pitch 0° relative to the grade and horizontal field 81°. Both sides use Deep Blue. A closer view tracks a fixed world point while moving ±40 m. The approach and exit centres are 12,166 and 12,240 m. The lake check looks left at 11,691 m and yaw −101°.

The dark wedge comes from the regional vista. A 1920 × 1080 independent projection with opaque proxy foliage found 66,269 vista pixels at column 1,100 or farther right and under 600 m away. All fall on the selected terrain. In a clean 240 × 46 pixel rectangle starting at (1600, 552), the original accesses only nine different nearest texels. The comparison below uses a bilinear, base-level CPU simulation of the stage light and haze. Values are display luma on a 0–255 scale. Browser mip filtering, wind and game lighting can differ.

| Option | Distinct nearest texels | Mean | Standard deviation | BC1 DDS including mip chain |
|---|---:|---:|---:|---:|
| Original | 9 | 56.15 | 0.80 | Existing |
| 256 | 289 | 60.66 | 10.63 | 43,832 bytes |
| 512 | 1,065 | 60.48 | 12.73 | 174,904 bytes |
| 1024 | 3,560 | 60.61 | 14.04 | 699,192 bytes |

The first version ended abruptly at the survey sheet boundary. The second extended into the adjacent sheet but stretched highlights into bright stripes. The third reduced the directional stretch and let measured height variation dominate. The smaller texture looks soft from the lane. The largest adds detail mainly at high magnification for about four times the 512 storage. The full 15-pose CPU comparison covers the five presets and ±30 m from each. The three lake-check poses have zero visible remapped faces.

## Display geometry and cost

1. Check the stage, fitted path, original atlas, vista mesh and both survey archives. The review frame is `a4d5ebe7fbf8424ccc68`. All coordinates are east, north, up in metres in EPSG:6676 with original survey heights. Height above local soil is used solely for the canopy mask.
2. Compute one-metre canopy support across the sheet join. The 280 × 380 m crop contains 94,619 observed cells with median-filtered cover at least 4 m above soil. Invert each triangle's UV chart to find survey coordinates. The crown highlights and smaller leaf shapes are procedural, with a fixed seed. Preserve openings and feather back to the parent atlas.
3. Remove the selected 1,135 triangles from the proposed vista indices and draw them once with local UVs. All 636 vertex positions, normals and ordered corners are copied from the same original mesh. No added triangles, height offsets, planting, road, water or collision edits. The browser uses the shared surface study drawing path with its normal polygon offset. A future native implementation should use ordinary partitioned sections without a depth bias.
4. The 135 perimeter edges match geometrically. Testing 41 locations per edge on the decoded 512 texture gave mean absolute RGB channel error 1.09 and maximum 4.54 levels against the original. The expected additional native cost is one material section, a 174,776-byte compressed mip payload plus asset metadata and any duplicated boundary vertices. The comparison viewer loads all three options, renders both sides in split mode and uses browser-generated mipmaps. Its memory and speed are unsuitable estimates for the game.

## The foreground crest

Of 785 adjacent screen samples at the grass edge, median eye distances are 50.30 m to grass and 176.95 m to the forest behind. Median paired depth separation is 127.28 m. This is primarily an occlusion edge. The nine possible shrub positions had low returns on two flight strips and passed local root checks. The vegetation artist's standard sweep of 1,346 poses and 718 lake targets found 252 of 30,116 previously clear rays intersecting padded candidate volumes. All nine positions were rejected, even though the two targeted left views kept 29 and 504 open samples.

Crest shade darkens only foreground ground near overhead returns. The uncompressed R8 browser mask is 256 square, 65,536 bytes before browser mipmaps, over 64 m square. It fades away near the surveyed centreline. Median simulated light reduction was 25.4% on the first grass pixel and 3.9% 24 rows below. It adds some depth under trees but can emphasize the straight crest. No shrub reaches the viewer. Lake and Fuji occluding geometry remains unchanged.

## Local reproduction

Use the locked environment, the local Build 43 archive and ride, the existing Deep Blue comparison tile, authorized BC1 encoder and original LP archives. These commands regenerate only independent study assets and scratch evidence.

```powershell
.work/tools/uv.exe run --offline --frozen python -m integrations.lakeside_study
.work/tools/uv.exe run --offline --frozen python -m integrations.lakeside_lip
node scripts/lakeside_sightlines.mjs
.work/tools/uv.exe run --offline --frozen python -m pytest -q tests/test_lakeside_study.py tests/test_lakeside_lip.py
node --test site/lakeside.test.mjs
```

The viewer verifies the generated manifest, tile and geometry hashes before enabling the controls. The 512 DDS digest is `57336aa1a223609cabbeabef2b7a58a28a8df743823d5c3a49929e8e3d1ff80a`. Private diagnostics are in `.work/skyline/art/ashihill`, including `crop_check.py`, `grass_check.py` and `replay/b43/inspection.json`. Keep generated assets local. The stage viewer remains the rollback control. For any later native trial, register the final vista independently, check positions, normals, section budgets and material continuity again, then compare the three road angles and both shoreline views in motion with the lead.

## Credit

出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）を加工して作成。 FY2019 LP Ground 08MF9184 and 08MF9194, Shizuoka Prefecture via [AIGID](https://registry.opendata.aws/virtual_shizuoka/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Contains modified Copernicus Sentinel data 2023. USGS SRTM via [Mapzen Terrain Tiles](https://registry.opendata.aws/terrain-tiles/). Guide and lake © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. See [the source register](../DATA_SOURCES.md). No additional photographs or game assets were imported.
