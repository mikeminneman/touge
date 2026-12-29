# Does WorldDEM change the Skyline ridgeline?

[Compare Mount Fuji](http://127.0.0.1:8711/worlddem.html#fuji) · [Compare the hills across Lake Ashi](http://127.0.0.1:8711/worlddem.html#hakone)

**Keep the current relief for this build.** In the Ashinoko view, only 35 of 1,920 image columns move by at least one pixel. Lake Ashi is a better place to test a future alternative. There, 350 columns move by at least one pixel and the largest shift reaches 3.64 pixels. Neither figure establishes which outline is closer to the real road. A registered photograph or independent survey would help decide. The study changes no game asset, collision, road elevation, source archive, texture or live setting.

## Measured outline changes

Both surfaces use a level 80° horizontal lens at 1,920 × 1,080 and the same camera at each station. The first four cameras face Kengamine. The last points across Lake Ashi toward the lakeside study target at E 45,826 m, N −89,642 m. Bearings run clockwise from grid north. The 1.32 m eye sits on the road midpoint. These comparison cameras look at the targets directly. The [driving study](FUJI_DRIVE.md) uses a different lens orientation, planting and visibility test.

| Road midpoint distance including approaches | Bearing | 95th percentile absolute change | Maximum absolute change | Columns moving ≥1 px |
| --- | ---: | ---: | ---: | ---: |
| [Nagao, 620 m](http://127.0.0.1:8711/worlddem.html#nagao) | 297.32° | 0.86 px | 2.05 px | 79 |
| [Screened bend, 3,725 m](http://127.0.0.1:8711/worlddem.html#bend) | 301.50° | 0.90 px | 1.59 px | 65 |
| [Ashinoko, 6,200 m](http://127.0.0.1:8711/worlddem.html#fuji) | 303.09° | 0.84 px | 1.77 px | 35 |
| [Shakushi, 9,335 m](http://127.0.0.1:8711/worlddem.html#shakushi) | 306.08° | 0.77 px | 1.93 px | 26 |
| [Hakone, 12,202 m](http://127.0.0.1:8711/worlddem.html#hakone) | 73.44° | 1.89 px | 3.64 px | 350 |

The [comparison](../integrations/worlddem.py) projects every unique triangle edge, clips at 10 cm ahead and takes the highest projected intersection at each column centre. Static foreground includes the archived ground, road, paint, grove and lake meshes. The two silhouettes use identical horizontal positions and triangle connectivity. Counts include columns screened by the foreground. The centre of the screened bend stays unchanged. Individual tree and grass instances, signs, buildings, atmospheric scattering and game culling are outside the calculation. The lower plot magnifies vertical differences 25 times. The results describe this projected mesh at these five stations.

## Registration and height limits

- Restored the Build 43 ENU terrain and the same 69,960-point centreline used by the earlier Fuji drive study. Added the shared origin before inverse projection. Absolute coordinates are easting, northing in JGD2011 Japan Plane Rectangular CS VIII (EPSG:6676), then original survey height in metres. The trackside path distance includes both approaches. Do not substitute elapsed race distance.
- Kept all terrain vertices within a kilometre of the route or within the lake polygon and its 250 m buffer. The point sampling test includes an extra metre along the road. Faces crossing these limits can still interpolate to changed vertices beyond them. This comparison makes no exportable terrain join.
- Replayed all 30 pinned Mapzen Terrarium tiles at zoom 12. The 93,340 distant surface vertices and 654 lower perimeter copies matched within 0.198 mm after accounting for the original 500 m drop. This checks that the original source and lattice agree. It says nothing about absolute accuracy.
- Resampled the two GLO-30 tiles bilinearly at those same projected vertices. The median signed change was +1.04 m and the 95th percentile absolute change was 9.80 m, excluding lower copies. The original westward grid includes extra points chosen from Mapzen residuals. Rebuilding the adaptive mesh from GLO-30 could give different results.
- At the [GSI Kengamine reference](https://cyberjapandata.gsi.go.jp/3d/mountain/mountain.html), E 20,674.428 m and N −70,886.672 m, the two rasters give **3,740.73 → 3,757.58 m**. The highest sampled mesh vertices give **3,753.63 → 3,767.14 m**. The original Build 9 version 6 study records the same peak across all three extended profiles. All 21 extension tile hashes match the present route manifest. The GSI reference is 3,776 m. The coordinates of a mesh maximum can differ from the summit. No peak was lifted to force agreement.

## Source terms and credits

[Copernicus DEM GLO-30 Public](https://registry.opendata.aws/copernicus-dem/) accessed 2026-12-29 via the public AWS S3 endpoint, 2021 release, [DOI 10.5270/ESA-c5d3d65](https://doi.org/10.5270/ESA-c5d3d65). The [official terms and technical specifications](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM) describe general public access and require separate notices for source and modified products. The importer saves and verifies the exact modified-data notice and embeds it in the diagnostic. Keep the full notice with derived displays and consult [the source register](../DATA_SOURCES.md) before distribution. No original tile is published.

The [AWS COG format](https://copernicus-dem-30m.s3.amazonaws.com/readme.html) omits the shared eastern column and southern row. N35 E138 and N35 E139 each contain 3,600 × 3,600 point samples, covering the comparison extent 138.61287°–139.10400° E and 35.12399°–35.44908° N. Both use WGS84 longitude, latitude (EPSG:4326), one arc-second spacing, with height in EGM2008 metres (EPSG:3855). The importer joins the columns before interpolation across 139° E. The model includes vegetation and structures. TanDEM-X observations date mainly to 2011–2015, with other elevation models including SRTM available as infill. Agreement cannot be treated as independent ground verification.

SRTM data courtesy of the U.S. Geological Survey via [Mapzen Terrain Tiles](https://registry.opendata.aws/terrain-tiles/). [USGS specifies EGM96](https://www.usgs.gov/centers/eros/science/usgs-eros-archive-digital-elevation-shuttle-radar-topography-mission-srtm) for SRTM. Mapzen supplies resampled tiles with no per-point source or vertical verification here. Original survey Z, nominal SRTM heights and GLO-30 heights remain on their respective references. No vertical conversion, global shift, curvature or refraction correction is applied.

出典：国土地理院. Shizuoka Prefecture, VIRTUAL SHIZUOKA FY2019 LP Ground, processed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Guide and lake © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. The [source register](../DATA_SOURCES.md) describes the retained survey heights and attribution requirements.

## Reproduce the private comparison

Requires the existing Skyline Build 43 archive, trackside v4 path, and the 30 local tiles in `.work/relief` matching `routes/skyline.relief.json`. The first command fetches missing public tiles and the required derivative notice into `data/raw/worlddem`. It checks all input hashes and writes only the ignored comparison under `site/generated/projects/skyline/worlddem`. The second command repeats the comparison offline. Changes to source bytes, licence text or registration require review.

```powershell
$uv = ".work/tools/uv.exe"
& $uv run --frozen python -m integrations.worlddem --fetch
& $uv run --frozen python -m integrations.worlddem
& $uv run --frozen python -m pytest -q tests/test_worlddem.py tests/test_horizon.py tests/test_visual_relief.py
node --test site/worlddem.test.mjs
```

The viewer checks the SHA-256 digest of the local comparison before drawing. Two runs produced the same 157,385-byte JSON on the original workstation. Load the page through the local dashboard on loopback.
