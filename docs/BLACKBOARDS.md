# Blackboards · Isle of Man

A local road and terrain prototype of stages 3 and 9 of the 2026 Manx National Rally. The project includes a 3D ride, a route and height plot, a georeferenced terrain crop and a Stage IR road export. The game has not been built or driven.

## Take a look

In the extracted Blackboards folder, start the local viewer with Python 3. No additional packages are needed to view the included example. If the Touge server is already running in the project checkout, open the links directly.

```powershell
python scripts/serve.py
```

- [Follow the descent at split 2](http://127.0.0.1:8711/pass.html?project=blackboards&s=5709.52&view=hills). Select **Road view** and **Ride**. Use **Next bridge** to visit each of the four mapped crossings. The orange marks on the profile locate them.
- [Start near Blackboards](http://127.0.0.1:8711/pass.html?project=blackboards&s=260.496). The start, splits and finish buttons jump directly to the proposed timing gates. The inset shows grid north up.
- [Compare the ground and the proposed road](http://127.0.0.1:8711/geotiff.html?project=blackboards&m=7962.8). Click a position on either plot, then use **3D road view**. In 3D, **Ground and timing** returns to the same distance. Orange dashes represent unsmoothed ground on the proposed line.

The server binds to this computer only. Ctrl+C stops it. If port 8711 is busy, add `--port 8712` and change the port in the links. The ride requires WebGL. The plan and elevation plot work without it.

## Reproduce the stage

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run the following commands from the project root. First setup needs network access for the locked environment. The ZIP contains the two prepared inputs and the project settings.

```powershell
uv sync --frozen --python 3.12
uv run --frozen python scripts/prepare_blackboards.py data/raw/blackboards/ground.tif --contour
uv run --frozen touge plan --project blackboards
uv run --frozen touge generate --project blackboards --site
uv run --frozen touge validate --project blackboards
uv run --frozen python scripts/manx_ride.py
```

**Using a checkout without the crop?** Download the [UK 20 m v2 GeoTIFF](https://drive.google.com/file/d/1ZYfeEtZKut-xhkCOTa5HDWRjQNOtbnie/view) from [Sonny's UK folder](https://drive.google.com/drive/folders/1LJgFMEajBACo2QVVg7DsWLspr2ar4Y-Q). For the preparation command above, pass the downloaded TIFF path in quotes instead. The tool reads only the required window, checks grid and pixel hashes, and copies the supplied guide from `routes/blackboards.geojson`. It refuses to overwrite differing inputs. The one-arc-second HGT product is a different grid.

| File or folder | Use |
| --- | --- |
| `data/raw/blackboards/ground.tif` | Inspect the native 20 m terrain crop in QGIS. |
| `data/raw/blackboards/route.geojson` | Examine the joined OSM roads before smoothing. |
| `routes/blackboards.toml` | Review width, smoothing, timing and credits. |
| `data/processed/blackboards/generation.json` | Check warnings, distances, topology and hashes. |
| `data/processed/blackboards/mesh.npz` | Regenerated intermediate with original guide XY and ground Z on the proposed path. |
| `site/generated/projects/blackboards/` | Local browser data. The surrounding terrain is visual only. |
| `build/blackboards/stage/` | Keep `stage.json` and the road-only `collision.glb` together. |

For your own road use the separate `docs/GEOTIFF.md` guide. The 3D terrain and bridge markers in this example are specific to Blackboards. Use a separate project for a different route.

## Try the terrain in Contour

Open `build/blackboards/contour/Blackboards-20m-interpolated-to-10m.tif` to test terrain loading. The [Contour reader at 048bed4](https://github.com/generaljudas/contour-track-painter/blob/048bed4445e3318e3c1bddcaba4febe29eaf28f0/app/lidar_import.py) rejected the native 20 m crop because it accepts grids spaced at most 10 m apart. A Float32 conversion alone leaves that spacing unchanged. This finding applies to our crop and the tested reader. The Reddit poster’s original file is unavailable.

The optional `--contour` switch interpolates midpoints between the original 20 m samples and writes a separate uncompressed 741 × 323 Float32 TIFF. This changes the spacing without increasing the measured detail. Every original point keeps its coordinates, value and missing-data status. Missing endpoints produce missing midpoints. The reader generated a preview and sampled all 8,584 road positions within 0.000006 m of bilinear sampling on the original. That number checks arithmetic only. The stage uses the original crop. A full Contour stage build has not been tested.

## Where the road came from

[Schedule 1 on page 14 of the road closure order](https://jurbyparish.com/wp-content/uploads/2026/05/20260501-ROAD-CLOSURES-Manx-Rally-Road-Races-Authorisation-2026-MADE.pdf#page=14) lists the A25 from the A5 at Blackboards, the B23 through Port Soderick Glen and the A37 as far as the southern vehicle restriction gate on Marine Drive. We follow that order. [The signed results](https://www.rallies.info/res?e=692&i=300&r=i&s=40&t=33) give 5.08 miles for each run on 8 May 2026.

The guide joins 20 road ways from [Geofabrik's Isle of Man extract](https://download.geofabrik.de/europe/isle-of-man/index.html) dated 28 December 2026. The 385 positions are WGS84 longitude then latitude in degrees. Negative IDs in the `ways` array mark ways traversed in reverse. The guide starts at [node 283479719](https://www.openstreetmap.org/node/283479719) and ends at [node 283497913](https://www.openstreetmap.org/node/283497913). The route data is © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), available under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Retain the attribution and route data when reusing the sample.

| Quantity | Prototype | Interpretation |
| --- | ---: | --- |
| Projected OSM length | 8,582.5 m | Closure limits inferred from the road order |
| Modelled length | 8,549.6 m | Horizontal length after rounding bends |
| Approach / timed / runoff | 260.5 / 8,174.1 / 115.0 m | Gates chosen to approximate the published mileage |
| Elevation range | 35.1–97.2 m | Original height reference, smoothed |
| Peak absolute grade | 37.2% ground / 15.0% model | Inspect the raw change near 7,963 m |
| Mesh | 102,996 road triangles | No open interior edges or measured seam gaps |

The published mileage was a design target. It cannot establish the official start or flying finish. The first trial gate was placed beyond the first bridge. The other timing distances are proposals. Bridge locations along the model are approximately 204–220, 1,815–1,827, 2,262–2,284 and 4,441–4,478 m. Decks and underpasses need independent evidence.

Three angular bends folded the full-width road when traced literally. The proposed alignment uses Gaussian smoothing with a 6 m standard deviation in plan and 20 m along the ground profile. Samples move by up to 3.58 m horizontally and 1.77 m vertically. The 95th percentiles are 0.44 m and 0.59 m. These describe edits, not positional accuracy. The prototype assumes 5 m of level tarmac with zero banking or crown. Steep verges, missing coastal cells and transitions onto bridges deserve particular scrutiny. There are no measured road edges or roadside objects.

The 3D view uses local east, north and up in metres. The stage export uses local east, elevation and local south. The placement check with ACRMapGenerator a956e48 required an enlarged world of 21.98 km². The route exceeds the default host bounds. No game assets, scenery package or installer are included.

## What is free

[Sonny](https://sonny.4lima.de/) compiled and resampled *DTM United Kingdom 20 m v2* in April 2023. His [source notes](https://drive.google.com/file/d/1xCG9Bad02APNkwLbV9WnGowbzedlaQUI/view) describe an airborne LiDAR compilation, credit the Isle of Man Department of Infrastructure 20 m terrain model and give [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) terms. Our changes are a geographic crop, credit and unit tags, a derived mesh and a smoothed road proposal. The crop preserves source values. Keep this credit and identify any further edits.

There is no verified link from individual pixels to the [2013 commercial survey](https://lidarmag.com/2016/09/07/bluesky-publishes-first-online-3d-maps-of-isle-of-man/). Searches of the [island catalogue](https://opendata-manngis.opendata.arcgis.com/), [English 1 m composite footprints](https://environment.data.gov.uk/spatialdata/survey-index-files/ogc/features/v1/collections/LIDAR_Composite_1m_DTM_2022_extents/items?bbox=-4.85,54.0,-4.29,54.44&limit=1&f=json) and [OpenTopography](https://portal.opentopography.org/API/otCatalog?minx=-4.82&miny=54.04&maxx=-4.30&maxy=54.44&detail=false&outputFormat=json&include_federated=true) did not reveal a free, dense airborne point cloud or a 1 m ground model for this stage.

The source is EPSG:32630 (WGS84 / UTM zone 30N), easting then northing in metres. The exact vertical datum is unconfirmed. Decimal height increments of 0.1 m do not imply that accuracy. The native window begins at zero-based column 11,529 and row 37,523, spanning 371 columns by 162 rows. Its first pixel centre is at 394738.4723 E, 5999462.2516 N. NoData is −32767. SHA-256 of the row-major little-endian Float32 values, including NoData, is `24443f3ac5ec68d78c90ee4447ca3bb93302931e0e69d8dcd1685ccae48c7a0d`.

## Independent laser check

Run `uv run --frozen python scripts/manx_altimetry.py` after generation with the included NASA subsets in `data/raw/manx-sources/icesat2/`. The optional audit writes `data/processed/blackboards/altimetry.json`. In a checkout without the subsets, `queries()` in that script lists the filenames and public requests. The audit has no effect on generation.

Four ICESat-2 track 321 queries yielded 294 usable ATL08 segment centres. We compared **changes** in height over successive 90–110 m intervals on a single pass and beam. Among 264 pairs the median absolute disagreement was 0.33 m and the 95th percentile was 2.14 m. Only eight pairs had both ends within 100 m of the road. The closest segment centre was 11.3 m away. These figures describe nearby relief. They cannot establish an absolute height datum, road alignment or pavement accuracy.

Across three selected ATL03 subsets, 28 of 3,159 high-confidence photon positions were within 2.5 m of the proposed line. They may include vegetation or other objects. No shift, elevation correction or interpolation from those photons was applied.

**Data credit.** NASA National Snow and Ice Data Center Distributed Active Archive Center via [OpenAltimetry](https://openaltimetry.earthdatacloud.nasa.gov/data/openapi/swagger-ui/index.html), accessed 29 December 2026. Neuenschwander et al. (2025), [ATLAS/ICESat-2 L3A Land and Vegetation Height, Version 7](https://doi.org/10.5067/ATLAS/ATL08.007) and Neumann et al. (2025), [ATLAS/ICESat-2 L2A Global Geolocated Photon Data, Version 7](https://doi.org/10.5067/ATLAS/ATL03.007). The API omits individual processing versions and full quality flags. The manifest `sources.json` preserves the query labels and caveats. Query dates can differ from granule dates.
