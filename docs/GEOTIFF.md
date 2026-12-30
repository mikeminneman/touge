# Turn a QGIS elevation TIFF into a road preview

**Already trying Contour?** Start with a small crop and try the [Float32 copy](#make-a-copy-for-contour). You can stop there. You need only a TIFF for that test. No tracing, Blender, game installation or upload is required.

**Want to see a timed road?** [Try the included example](#try-the-example), then add one line showing where the road runs. Touge makes a local map, an elevation profile, timing gates and a road collision mesh. It cannot identify which road you mean from heights alone. The result is an intermediate file for developers. Assetto Corsa Rally cannot load it directly.

## Check the source in QGIS

1. Open the original elevation layer. Right-click it and choose **Properties → Information**. Look for one band, the pixel size, coordinate reference system (CRS), data type, scale, offset and NoData value. Check the supplier's notes for vertical datum and units.
2. Confirm it's a **bare-earth digital terrain model (DTM)**. Use Identify on a few road pixels and compare the heights with the source. A shaded hill image can look perfect in QGIS while storing brightness. A surface model may include roofs and tree crowns. Use raw ground heights in metres.
3. Keep a copy of the original. In Processing Toolbox, use [Clip raster by extent](https://docs.qgis.org/3.44/en/docs/user_manual/processing_algs/gdal/rasterextraction.html) around a few bends, for example 300–500 m of road with at least 30 m of valid ground around it. Keep more space for larger editor corridors. A 1–2 m grid is a reasonable first trial if the source supports it. Upsampling adds no survey detail.
4. Use a north-up projected grid in metres with an embedded EPSG code. If the source is in degrees, use [Warp (reproject)](https://docs.qgis.org/3.44/en/docs/user_manual/processing_algs/gdal/rasterprojections.html) with a suitable local grid. **Assigning a CRS only changes the label.** EPSG:27700 is an example for a file actually in British National Grid. Check the Manx supplier's metadata before choosing it. Horizontal reprojection alone does not establish the height datum.
5. For heights already stored as plain metres, you can try [Translate (convert format)](https://docs.qgis.org/3.44/en/docs/user_manual/processing_algs/gdal/rasterconversion.html) in QGIS. Choose **Float32** for output data type and save a new `.tif`. Keep NoData. Reload the export and compare heights at the same locations. The Touge option below also applies stored scale and offset.

## Make a copy for Contour

Extract the Touge GeoTIFF kit first, or use the Touge repository with these tools. Install [uv](https://docs.astral.sh/uv/getting-started/installation/). Initial setup needs internet access to obtain Python and the locked dependencies. Processing reads your local files.

**On Windows** drag the cropped TIFF onto **Check GeoTIFF.cmd** in the extracted folder. A successful run reports the valid and missing pixel counts. Look in `build` for a new file ending in `-float32.tif`. Load that copy in Contour. The shortcut refuses to overwrite an earlier copy.

**Or use the terminal.** Open PowerShell in the folder containing `pyproject.toml`. Replace the paths in quotes. On macOS or Linux use your own paths in a terminal.

```powershell
uv sync --frozen --python 3.12
uv run --frozen touge geotiff --dem "C:/Rally/crop.tif"
uv run --frozen touge geotiff --dem "C:/Rally/crop.tif" --float32 "build/crop-float32.tif"
```

The first Touge command checks metadata only. In the result, `shape` is rows then columns, `resolution_m` is east then north pixel size and `bounds_m` is west, south, east, north. A missing unit tag requires confirmation from the supplier. The second command writes a separate, uncompressed, single-band Float32 GeoTIFF. It keeps the grid and uses NaN for missing heights. No projection, hole filling or datum adjustment is performed.

We tested the [Contour reader at 048bed4](https://github.com/generaljudas/contour-track-painter/blob/048bed4445e3318e3c1bddcaba4febe29eaf28f0/app/lidar_import.py) on synthetic conversions with scaled integer elevations, masks and NoData. It loaded the copies and produced previews. That reader accepts up to 64 million pixels and pixel sizes up to 10 m. The copy command enforces the pixel count and warns on coarser resolution. Other releases and your own TIFF may differ. If it fails, note the exact error and whether terrain appeared. Share a redacted layer information screenshot before considering sharing any survey files.

## Try the example

Run these in the folder containing `pyproject.toml`. No survey download is needed.

```powershell
uv sync --frozen --python 3.12
uv run --frozen touge geotiff --example --site
uv run --frozen touge validate --project ridge-demo
uv run --frozen python scripts/serve.py
```

Open [Ridge Road on this computer](http://127.0.0.1:8711/geotiff.html?project=ridge-demo). Leave the server running. If the Touge dashboard is already running in this same folder, reuse it. Press **Ctrl+C** in its terminal to stop it.

The example generates an invented road and terrain in a projected grid. Expect **792.9 m total**, **628.9 m timed** and **0 open interior edges**. Select **Split 2**. The map and profile should both mark 471.9 m from the beginning. The approach and runoff are dashed. Use the slider or click a bend to see height and grade. Distances begin at the first sample, before the start gate. Grade spans up to 5 m on each side. Keep this example separate from real data.

## Use your own road

### Put two files in one new folder

In the kit or repository, create `data/raw/manx/`. Use a different ID for each new road. Use letters, numbers, underscores and hyphens. Reserve `ridge-demo`, `hakone` and names ending in `Reverse`. Keep survey and route files under `data/raw/`.

| File | How to prepare it |
| --- | --- |
| `ground.tif` | Copy your checked DTM here. It can use scaled heights. The Float32 copy is optional. |
| `route.geojson` | In QGIS, load a permitted track or create a temporary LineString layer. Draw the road centre in driving order, adding closely spaced vertices around bends. Include room before the start and after the finish. Select just that line, then use [Export → Save Selected Features As](https://docs.qgis.org/3.44/en/docs/user_manual/managing_data_source/create_layers.html) and choose GeoJSON. |

Use one open line without crossings. A GPX track can be edited in QGIS first. Split multipart tracks and select one continuous section. Avoid bridges, tunnels and divided junctions for the first attempt. Check the line against the DTM in QGIS.

* Prefer the same projected CRS as the DTM, with a named EPSG CRS in the GeoJSON. Coordinates are easting, northing in metres.
* Standard GeoJSON without a CRS is read as WGS84 **longitude, latitude**. Touge projects it into the raster grid. Datum transformations can differ between machines. Check the displayed eastings and northings against QGIS at several bends. Elevations on the line are ignored.

### Save the settings once

In a second terminal, use your actual country, full paved width in metres, vertical reference and both source credits. Replace the example descriptions. `IM` is the country code for the Isle of Man. The example width is a guess. If the datum is unresolved, record that explicitly. Only proceed with heights you know are in metres.

```powershell
uv run --frozen touge import --provider geotiff --project manx --country IM --width 5.5 --name "Manx trial" --vertical "Survey metres, datum unconfirmed" --credit "My own route trace" --dem-credit "Replace with DTM provider, year and licence"
uv run --frozen touge plan --project manx
```

Import checks the selected road and writes `routes/manx.toml` once. Plan rechecks it without writing a stage. The whole guide is used by default. For part of a longer guide add, for example, `--start 100 --length 400` to **import**. These are projected guide metres. Choose 100–25,000 m with at least 100 m remaining after sampling. To revise a project, edit the saved TOML or your source files and run **plan** again.

### Optional settings for coarse terrain

The default follows the original alignment and bilinear heights. For a separate proposal, edit the existing `[section]` in the project TOML. These are the settings used on an 8.55 km Isle of Man road. Change the distances for your own route.

```toml
plan_sigma_m = 6.0
profile_sigma_m = 20.0
timing_m = [260, 8435]
```

The first two values are Gaussian smoothing distances in metres along the guide. Omit either or use zero to disable it. Touge rounds bends before sampling the DTM, then optionally smooths the sampled profile. The report gives maximum and 95th percentile changes. The preview compares original ground and proposed heights along the rounded line. Check these against the source and inspect each bend for corner cutting. A new path can leave the road.

The optional timing pair sets a proposed start and finish in horizontal metres from the beginning of the **generated** forward road. Leave 15 m or more at each end and at least 50 timed metres after snapping to mesh rows. Reverse export mirrors this interval. Omit the pair for automatic placement.

If import rejects a sharp fold, first check the width and trace. For a guide with a valid straight section, import that section using `--start` and `--length`. Set `start = 0`, remove `length` and add the settings above before running `plan` on the full road. Missing coverage still fails the checks.

### Generate and inspect

```powershell
uv run --frozen touge generate --project manx --site
uv run --frozen touge validate --project manx
```

With the local server running, open [your Manx trial](http://127.0.0.1:8711/geotiff.html?project=manx). Look for spikes, implausible grades, and a launch on a sharp corner. Compare three or more heights and locations with the source. Correct the input and regenerate. The page is a snapshot refreshed by `generate --site`.

| Location | What it contains |
| --- | --- |
| `data/processed/manx/` | The local mesh, a demo and `generation.json` with source credits, warnings, geometry checks and file hashes. |
| `site/generated/projects/manx/geotiff.json` | Local preview data including coordinates. Only generated with `--site`. |
| `build/manx/stage/` | Stage IR v2 `stage.json` and road-only `collision.glb`. Check both together. |

Touge samples the middle of the line by bilinear interpolation at intervals of at most 1 m. It checks raster coverage at the proposed mesh vertices. Each row has the same height across the full user-supplied width (2–20 m). Surveyed pavement edges, crown, banking, scenery, rendered terrain and pace notes are absent. The export uses local east, original elevation and local south in metres. The start, two splits and finish lie on the shared road grid.

`validate` checks input and output hashes and reopens the collision file to check faces, shared edges, timing and gates. For a verified two-way route, `uv run --frozen touge export --project manx --reverse` writes a separate `build/manx/reverse/`. Validate with `--reverse` too. The preview stays in forward order. The Japan-specific packaging command is unavailable for GeoTIFF projects. A downstream builder, additional scene work and an actual drive are separate steps.

## If something fails

| Symptom | Next check |
| --- | --- |
| Multiple bands, palette or 8-bit image | Return to the raw ground model. Casting an image to Float32 cannot recover elevations. |
| Missing CRS, rotated grid, feet or degrees | Check the actual source CRS and units. Warp to a north-up metre grid and convert heights to metres where needed. Embed georeferencing and masks. World files and auxiliary XML are ignored. External masks are rejected. |
| Outside pixel centres or NoData | Inspect the reported easting and northing. Verify axis order and projection. Include the full road width and extra valid pixels. Crop back to connected ground if needed. A height of zero can be real. |
| Road folds or overlaps | Trace the bend more closely and check your proposed width. Split a switchback or crossing into independent tests if needed. |
| Export changed or preview missing | Regenerate with the same project ID and `--site`, then validate. Use the localhost link from the same folder as the server. |
| Source looks correct but the profile jumps | Check vertical units, scale, holes, a surface model, bridges and whether a digitized corner cuts across a bank. |

Keep the original credits and licence with any derivative. Confirm rights before sharing data or output. Use your own or permitted guides and elevation data. Exclude Google Maps, Google Earth and Street View. No private survey, video, game files or third-party stage is needed for the example.
