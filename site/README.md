# Touge local dashboard

From the repository root, start the loopback-only server with `uv run python scripts/serve.py`. Open [the overview](http://127.0.0.1:8711/) and press Ctrl+C in the terminal to stop serving. The static pages use browser modules, local files and system fonts. Opening `index.html` directly bypasses the server and prevents data loading.

## Following a build

[GeoTIFF road preview](http://127.0.0.1:8711/geotiff.html?project=ridge-demo) links the north-up plan to an elevation profile. Select a gate, click a point or use the slider and arrow keys. The synthetic example comes from `uv run --frozen touge geotiff --example --site`. For your own files, see the [QGIS guide](../docs/GEOTIFF.md). Only the sample positions, credits and report go to the local site. Run `node --test site/geotiff.test.mjs` to check the viewer.

[Stage preview](http://127.0.0.1:8711/stage.html?grade=violet) loads the private geometry and generated textures into WebGL 2. [Compare both drives](http://127.0.0.1:8711/stage.html?view=drives&shot=5) or [match the camera](http://127.0.0.1:8711/stage.html?view=match&shot=5). See [export, calibration and controls](../docs/STAGE_PREVIEW.md).

[Drive review](http://127.0.0.1:8711/drive.html) pairs private screenshots with two guardrail tracks. The lower track represents prepared geometry. See [baseline capture and refresh](../docs/DRIVE_REVIEW.md). [Satellite](http://127.0.0.1:8711/roadside.html#satellite) shows the decoded distant material and overlap statistics. Contains modified Copernicus Sentinel data 2023. See [input and quality checks](../docs/SATELLITE.md).

- [The route explorer](http://127.0.0.1:8711/) follows the OpenStreetMap centerline. Use **Explore route** and move the slider to read approximate distance and coordinates. **Jump to pilot** locates the highlighted survey section.
- Open [LiDAR survey](http://127.0.0.1:8711/#m/1), [Road mesh](http://127.0.0.1:8711/#m/2), [First drive](http://127.0.0.1:8711/#m/3), [Full stage](http://127.0.0.1:8711/#m/4) or [Route generator](http://127.0.0.1:8711/#m/5) for the objective, recorded updates, demos and checklist. A planned demo describes future evidence.
- [The task board](http://127.0.0.1:8711/#board) groups tasks by status. Filter by milestone or epic. Each card shows its parent story. Drag cards between columns, change the status menu or tick a checkbox. The same tasks appear under their stories on milestone pages.
- [The update log](http://127.0.0.1:8711/#updates) lists the newest entries first. The dashboard checks `progress.json` every 30 seconds while visible. Reload when prompted to see a new build.

Task edits apply to this browser and origin only. **Reset local edits** restores recorded status across milestones. A change to a task's recorded status supersedes its prior browser edit. Percentages count completed tasks with equal weight. A checked task does not certify a build or a playtest.

The [performance report](http://127.0.0.1:8711/run.html) reads the latest local build summary. Its dated repeatability table describes the saved pilot checks. Refresh the hashes independently with the [repeatability script](../scripts/check_repeatability.py). Use **Save baseline** to keep the current measurements in this browser. After regenerating, reload the report for percentage changes. Compare like-for-like sections and distinguish an initial download from a cached run. **Download run report** saves the full JSON summary.

## Regenerating the demos

The site works without generated data and shows build instructions when a preview is missing. To populate `site/generated/` from public data, run the following in the repository root. The initial fetch needs a network connection.

```shell
uv run python scripts/fetch_features.py
uv run python scripts/fetch_vegetation.py
uv run touge generate --route routes/hakone.geojson --site
```

The [scenery inspector](http://127.0.0.1:8711/scenery.html) reads `generated/scenery.geojson`. Filter by class, source or minimum confidence. Fit the results, view the whole route or zoom back to the pilot. Use the wheel or +/− to zoom, then drag or use the arrow keys to pan. Click anchors, lines or polygons to see evidence, or step through the candidate list to reach overlapping features.

The local map is north-up. It uses an approximate metric scale based on WGS84 radii at the route midpoint. Placement anchors and original line and polygon footprints are displayed together. The inspection panel identifies the source, score and any asset assignment. A score ranks evidence and does not estimate a probability of correctness.

Use **Review notes** to save a draft for a single ID. Download the combined JSON patch and review it before merging its individual fields into `routes/hakone.overrides.json`. Preserve any unrelated existing entries and fields. Re-run the generate command to apply changes. Drafts remain in browser storage until removed. The preview does not modify the repository.

## Reviewing the width

Open the [road width review](http://127.0.0.1:8711/width.html?s=180) with a local build. Change the `s` query parameter to start at another distance in metres. The scrubber covers the pilot from Nagao toward Kojiri. Choose a reason to highlight its intervals. The arrows beside the review list visit each section, including overlapping issues. You can also enter a station, move the slider with the keyboard, or click the strip. **Open this station** opens a local link that preserves the station and source layer.

The straightened strip advances to the right with the driver's left at the top. Each column represents a survey station. Compare the aerial photo, laser intensity and ground height residual. The profile looks forward. It exaggerates vertical relief and shows the grade-adjusted ground estimates alongside the fitted surface. Hover over the section for the lateral distance, height residual and intensity. Sparse bins can be empty.

**Paint** follows the refined stripe estimates. **Original** shows the initial photo trace. **Roadside** shows pavement, drainage and barrier candidates. The current mesh can stop short of uncertain pavement. A candidate shoulder spans the stripe to a supported pavement limit. Scores show signal strength and never establish centimetre accuracy.

1. In **Corrections**, pick a side and set the unsigned distance from the survey centre to the proposed mesh edge. You can click the profile to set both fields. Enter the radius over which this correction tapers back to zero and describe the evidence.
2. **Save anchor** before changing station. The pink draft shows the proposed surface limits. An anchor affects only its selected side. Keep adjacent anchors on the same side at least the larger of their two radii apart.
3. **Export JSON** saves all draft anchors, including existing entries from the last build. **Import** checks the route, survey frame and anchor limits before replacing the draft. **Revert** returns to the last build. Export a backup before changing builds or browser storage.
4. Review the export, save it as `routes/hakone.width.json`, then run `uv run touge generate --route routes/hakone.geojson --site`. Reload the viewer and check the mesh. The preview stays in the browser until the CLI rebuilds the surface and runs its geometry checks.

## Recording progress

Edit `plan.js` for the milestone → epic → story → task hierarchy. Keep existing task IDs stable. Edit `progress.json` to share the recorded status in version control. Refreshing generated assets does not mark tasks done.

- `updated` and each update's `date` use YYYY-MM-DD. Add news as `{date, milestone, title, text}`. Put the newest entry first for equal dates.
- `status` maps task IDs to `todo`, `active`, `blocked` or `done`. Omitted tasks default to `todo`.
- `stats` contains short `{label, value}` pairs for the overview.
- `demos` contains `{milestone, title, src, type, caption}`. Use `image` or `iframe` and local URLs. The first item for each milestone opens by default. The optional `requires` field specifies an iframe's required data file. The server must support HEAD requests.
- `route` points to the Hakone LineString Feature with `properties.length_m` and `properties.landmarks`. Keep the optional `pilot.start_m` and `pilot.end_m` values in sync with the route's configured section. The dashboard and relief are curated for Hakone. A different route needs its own map frame.

Run `node --test site/dashboard.test.mjs site/width.test.mjs site/sections.test.mjs` with Node 22.12+ to check task consistency, route alignment, geometry projection, width corrections and local survey files if generated.

## Overview map sources

The road alignment is [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright), under [ODbL](https://opendatacommons.org/licenses/odbl/1-0/). See [route provenance](../docs/ROUTE.md).

The shaded backdrop and 50 m contours use SRTM terrain data courtesy of the U.S. Geological Survey, via [Mapzen Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) accessed 2026-12-28. See [source attributions](https://github.com/tilezen/joerd/blob/master/docs/attribution.md). This regional relief gives geographic context only. The driving surface is reconstructed separately from the survey.

To regenerate the background, run `uv run python site/relief.py`. It reads four zoom-12 Terrarium tiles into `.work/relief/` and writes `site/hakone.webp`. Keep the projection in `map.js` synchronized with `relief.py`. Additional licensing and processing details are in [DATA_SOURCES.md](../DATA_SOURCES.md).

## Evidence and decisions

- [Generation steps](http://127.0.0.1:8711/process.html) shows the last generation receipt and runnable commands. [Import instructions](../docs/IMPORT.md) cover other projects.
- [Section notes](http://127.0.0.1:8711/sections.html) links questions to the width survey, evidence layers and an optional review skill. Export the book to keep changes outside the browser. [File format and validation](../docs/SECTIONS.md).
- [Tree placements](http://127.0.0.1:8711/scenery.html?category=tree) distinguishes private build decisions from geographic candidates. The overlay and [menu artwork](http://127.0.0.1:8711/#m/4/2) require the [local demo step](../docs/TREES.md#local-map) after private packaging.
- [Roadside evidence](http://127.0.0.1:8711/roadside.html) compares the procedural geometry with time-linked references. Open **Photos** for the four credited originals, **Lake & terrain** for the sightline estimate, and **All detections** for a filterable list. Select a survey interval to focus the map. See the [private refresh commands](../docs/IMPORT.md#roadside-and-regional-inputs).
