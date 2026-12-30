# Bring a road into Touge

[Open the local generation steps](http://127.0.0.1:8711/process.html) · [Inspect a section](http://127.0.0.1:8711/sections.html?id=weak-shoulders)

For a local ground raster anywhere in a supported projected metre grid, follow the [GeoTIFF and QGIS how-to](GEOTIFF.md). The `geotiff` provider reads a user-supplied DTM and line, with explicit width, height reference and source credits. It stops at a road-only prototype.

The following survey workflow reads FY2019 Virtual Shizuoka LP Ground and Ortho in Japan Zone VIII. Start with one continuous, undivided road inside its coverage. Check the [source register](../DATA_SOURCES.md) and the licence for your guide. The solver expects a visible centre stripe and two outer stripes. Investigate forks, tunnels and bridges separately. A sheet intersection alone cannot establish coverage.

## Create a project once

Place a WGS84 GeoJSON LineString or one Feature containing that geometry in `routes/`. Coordinates are longitude, latitude. The file stem is the project ID. Use letters, digits, underscores and hyphens. Avoid an ID ending in `Reverse`, which marks a reverse export. Use a unique ID for each independent section. The following example assumes you have supplied `routes/ridge.geojson` and its guide is your own survey.

```powershell
uv run --frozen touge import --project ridge --start 0 --length 800 --name "Ridge Road" --credit "Guide from my field survey"
uv run --frozen touge plan --project ridge
```

Import writes a sibling TOML once, refusing to replace an existing file. Start and length are **metres along the projected guide**. Plan checks bounds and shows the requested sheets offline. The provider supports at most eight sheets per batch. The fitted stripe, mesh midpoint and timing distances can differ from the guide.

For multiple projects on the same road, set `guide = "skylines"` at the top of each TOML to read `routes/skylines.geojson`. Set `section.max_batches` to 2 or 3 for up to 16 or 24 sheets in one fit. Batches limit the individual reads. One combined cloud feeds a single road lattice. Optional `region` shares regional water, imagery and reference manifests. Each project keeps its own widths, scenery overrides, notes and exports. See [the six-section example](SKYLINE_ROUTE.md).

## Run and inspect

For the included pilot skip import and use the following commands. Substitute another project ID to use your own project.

```powershell
uv run --frozen touge plan --project hakone
uv run --frozen touge generate --project hakone --site
uv run --frozen python scripts/serve.py
```

Generate runs the following work in order. You can run commands individually to investigate a problem. Some commands repeat upstream work from the cache. Inspect the receipt in `data/processed/ID/generation.json` for file presence and input and export hashes. Presence alone says nothing about accuracy.

| Step | What runs | What to inspect or record |
| --- | --- | --- |
| `fetch` | Index sheets, cache licensed archives and crop ground and colour returns. | `cloud.json`, coverage gaps and survey year. |
| `reconstruct` | Trace paint, compare laser intensity and fit elevation and asymmetric boundaries. | `width-audit.json`, topography, candidate gutters and barriers. [Methods](WIDTH.md) |
| `validate` | Mesh on one vertex lattice, compare withheld elevations and inspect sheet crossings. | A seam or implausible discontinuity needs investigation. Retain uncertainty about physical edges. |
| `export` | Serialize the road, reopen the collision mesh and check timing and shared edges. | `report.json` and `build/ID/stage/`. Use `export --reverse` separately only for two-way roads. |
| `scenery` | Resolve geographic candidates and saved overrides into SQLite and GeoJSON. | Compare positions, units, confidence and omitted features. Additional OSM and vegetation fetch scripts are pilot-specific. |
| `notes` | Match the section notebook to the fitted station frame. | Open the notebook and record any areas needing judgment. Stale frames require explicit reconciliation. |

The pilot dashboard stays at the site root. Other projects get separate `/generated/projects/ID/width.html` and `sections.html` viewers. Site output stays local. The full dashboard and game packaging demos are curated for Hakone.

## Use judgment where it helps

Create or select a note with a generation step and station range. Choose **Copy review prompt**. A person, a Codex skill or a model can compare the evidence. A step might involve deciding whether a lip is a drain, checking a treetop against the road edge, or explaining a camera problem. Driving footage is optional. A review can conclude that the evidence is insufficient.

```powershell
uv run --frozen touge review --project hakone --section-id weak-shoulders
```

The command emits a JSON request with the saved observation, overlapping warnings, survey path and digest. It makes no model call. In a client that supports repository skills, use [`$touge-road-review`](../.agents/skills/touge-road-review/SKILL.md) or pass the request to an authorized reviewer. For external services disclose only material whose licence and privacy constraints allow it. Keep private builds, footage and local paths out of shared prompts.

For example, ask the skill to check the left and right shoulders separately, identify evidence against the proposed edges and return a validated draft under `.work/reviews/`. Review the diff against `routes/ID.sections.json` before merging it. See the [notebook schema](SECTIONS.md). A note records reasoning. Geometry and scenery changes require explicit persistent edits to `routes/ID.width.json` and `routes/ID.overrides.json` respectively. Save them with their source and review the regenerated neighbourhood. No model or network service runs during decision replay.

## Verify the result

```powershell
uv run --frozen python scripts/check_repeatability.py --route routes/hakone.geojson
uv run --frozen touge build --project hakone
```

The first command compares two cold exports from the local archives. The second prepares a private stage and checks placement using the [separately installed upstream builder](ACR.md). No installation or game launch occurs. Tune the terrain footprint with the [sheet planner](TERRAIN.md). Inspect [paint and posts](PAINT.md), [asphalt](ASPHALT.md), [trees](TREES.md), [art and service park](PREVIEW.md) separately. Packaging and an actual drive are separate checks.

An offline smoke test used a copy of the pilot guide with a different ID, a 3,980 m start and a 710 m window. It produced an independent 711.81 m midpoint path, location metadata, review pages and empty notebook without touching the pilot. A second mountain road still needs a field test.

## Roadside and regional inputs

The ordinary `generate` and `scenery` steps rebuild [rail and wall observations](ROADSIDE.md) from the forward survey. Keep appearance decisions in `routes/ID.overrides.json`. If a course has no registered returns or fitted edges, this step emits no automatic linear structures. Record video observations with the road, direction, timestamp and confidence in the [section book](SECTIONS.md). Do not transfer a location from a neighbouring road.

For every new route review source rights, coverage and units. Three optional sidecars are included in the generation receipt.

* `routes/ID.references.json` lists reviewed Commons JPEGs, file credits and hashes. The optional `menu_photo` selects a location photograph in place of the survey illustration. The private builder fetches only that photo when missing. The gallery can cache the complete set in advance and creates a local ZIP of the unchanged files with credits and hashes.
* `routes/ID.lake.geojson` enables the [regional surface and water](HORIZON.md) for this builder. The current adapter supports a single lake outside the survey footprint. Preserve the Terrarium cache in `.work/relief` for repeat builds.
* `routes/ID.satellite.json` selects [one reviewed satellite pass](SATELLITE.md) to colour the regional terrain. Run `uv run --frozen python -m touge.satellite --inspect routes/hakone.satellite.json` for the pilot. Preserve the pixel cache and credits. Without a satellite manifest the regional adapter generates procedural colour.

For the Hakone pilot, run the first command after reviewing the [photo manifest](../routes/hakone.references.json). Run the last two after [private packaging](ACR.md) with the matching prepared IR directory and report from the build log. The report and game files stay private.

```powershell
uv run --frozen python -m touge.references --project hakone --site
uv run --frozen python integrations/horizon.py $prepared $reportFile --cover-check
uv run --frozen python integrations/local_demo.py $prepared $reportFile
```

[Roadside evidence](http://127.0.0.1:8711/roadside.html) is the local forward pilot demo. It checks that the scenery digest agrees with the build. The sample views render the longest included rail and wall from our generated geometry and materials on a neutral grid. The relief map shows where the road sits relative to Lake Ashi. The bar chart is a separate test of sightlines over bare ground.

Before replacing an installed-stage baseline with a new demo, [save its private review files](DRIVE_REVIEW.md). A matching baseline allows the viewer to compare the original screenshots with future rail decisions.
