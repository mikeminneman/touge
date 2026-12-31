# Touge · 峠

**From an airborne laser survey to a continuous mountain road for Assetto Corsa Rally.**

[Explore the 13.60 km stage](https://mikeminneman.com/touge/) · [Try the shoulder experiment](https://mikeminneman.com/touge/shoulder.html) · [Build the public page](docs/SHOWCASE.md)

**Roadside vegetation.** [How the planting tool works](docs/GROWTH.md) covers fitting grass and brush to survey returns, checking views through bends and comparing the same road across revisions. The local [coverage map](http://127.0.0.1:8711/growth-atlas.html) and [driver comparison](http://127.0.0.1:8711/index.html#m/4/growth) require private generated data.

**Have your own LiDAR GeoTIFF?** [Start with the QGIS how-to](docs/GEOTIFF.md). Check the file or make a separate Float32 copy for a terrain importer. Add one traced centreline to preview a timed road in any supported projected metre grid. No Blender, game installation or Japanese survey download is needed for this path. The road export is a prototype with assumed width and level cross-sections.

**Try a real route.** [Rebuild Blackboards on the Isle of Man](docs/BLACKBOARDS.md) from a free 20 m terrain model and an OpenStreetMap guide. The [3D view](http://127.0.0.1:8711/pass.html?project=blackboards&s=5709.52&view=hills) and [elevation comparison](http://127.0.0.1:8711/geotiff.html?project=blackboards) share the same distance along the proposed road.

```powershell
uv sync --frozen --python 3.12
uv run --frozen touge geotiff --example --site
uv run --frozen python scripts/serve.py
```

Open the [synthetic Ridge Road preview](http://127.0.0.1:8711/geotiff.html?project=ridge-demo). To make a source-only starter ZIP with the guide, Windows helper and example generator, run `uv run --frozen python scripts/geotiff_kit.py`. The [file list](scripts/geotiff_kit.py) excludes survey files, working projects, private tools and game content.

Touge traces [both Skyline roads](docs/SKYLINE_ROUTE.md) from Nagao Pass through Kojiri and Shakushi to Hakone Pass. The [junction generator](docs/JUNCTIONS.md) connects six surveys into a continuous 13.997 km southbound road, with 13.597 km timed. The first pilot reconstructs 860 m of Hakone Skyline with a 65.4 m drop. It combines aerial photography, a mapped route and measured laser returns, then exports a collision surface and timing layout for the 2025 rally title.

[Explore both roads locally](http://127.0.0.1:8711/skylines.html?section=koji) · [Ride through both toll lanes](http://127.0.0.1:8711/pass.html?project=skyline&m=710) · [Inspect a possible gutter](http://127.0.0.1:8711/pass.html?project=nagao&s=31&view=high)

Four private Free Practice drives reached the finish. The fourth used [one Sentinel-2 pass](docs/SATELLITE.md) for the hills and extended provisional [cable barriers](docs/ROADSIDE_IR.md) where weaker laser returns supported them. A [standalone 3D viewer](docs/STAGE_PREVIEW.md) now compares the prepared road with 34 private screenshots. Reviewers can test palette and marker changes without launching the game. No game files are included.

[Ride the 3D preview](http://127.0.0.1:8711/stage.html?grade=violet) · [Compare the drives locally](http://127.0.0.1:8711/stage.html?view=drives&shot=5) · [View the terrain material](http://127.0.0.1:8711/roadside.html#satellite) · [Audit 60 roadside candidates](docs/ROADSIDE.md)

[Import a road](docs/IMPORT.md) · [Review a section](docs/SECTIONS.md) · [See how the trees are placed](docs/TREES.md)

![Measured elevation and three road cross-sections](site/reports/profile.png)

[Route map](routes/hakone.geojson) · [GPX](routes/hakone.gpx) · [Coverage](site/reports/coverage.png) · [Validation](VALIDATION.md) · [Milestones](ROADMAP.md)

## What the measurements show

| Question | Pilot finding |
| --- | --- |
| How closely does the surface follow the survey? | Median absolute height error of 1.32 cm across 39,357 withheld returns. The 95th percentile is 3.22 cm. |
| Do cells meet at the borders? | All 666,603 shared collision edges have matching endpoints. Two survey boundaries have [separate smoothness checks](site/reports/seams.png). |
| Does mobile LiDAR agree? | At [Kojiri junction](docs/MMS.md), mobile heights are typically 4.13 cm higher. Five paired sections differ by a median 0.075 percentage points in crossfall. |
| What needs review? | [Width audit](docs/WIDTH.md) flags 1,399 of 1,721 stations for at least one reason. No independent control verifies the 20 cm target for outer pavement width. |

The two outer paint stripes are typically 6.31 m apart. Supported shoulders take the median collision width to 7.39 m. The [Kojiri vehicle survey](docs/WIDTH_MMS.md) only covers a junction beyond the pilot. The 858.39 m initial photo trace and 860.03 m laser-aligned trace follow the same section.

![Paint span, paved margins and unresolved evidence](site/reports/width.png)

## Explore locally

On Windows with Python installed, double-click **Open Touge.cmd**. Or run the following from a checkout using [uv](https://docs.astral.sh/uv/). Python 3.12 is the tested version.

```powershell
uv sync --frozen --python 3.12
uv run --frozen python scripts/serve.py
```

Open the [dashboard](http://127.0.0.1:8711/) or the [task board](http://127.0.0.1:8711/#board). The overview, updates and saved plots work immediately. Checklist edits remain in the current browser. See the [dashboard guide](site/README.md) for review drafts and progress updates.

The interactive demos need the generated survey files. In a second terminal run the commands below. The three pilot LAS archives total about 760 MB compressed. The scripts cache downloads, crops and intermediate products outside version control.

```powershell
uv run --frozen python scripts/fetch_features.py
uv run --frozen python scripts/fetch_vegetation.py
uv run --frozen touge generate --route routes/hakone.geojson --provider virtual-shizuoka --site
```

- [Survey](http://127.0.0.1:8711/#m/1) · Orbit a coloured 3D point cloud and compare the alignment with equal-scale orthophotography.
- [Road mesh](http://127.0.0.1:8711/#m/2) · Switch to wireframe or width review. Use **Crossfall** to see how much higher one side is at each station.
- [Compare a bend](http://127.0.0.1:8711/width.html?s=730&source=intensity) · Step through the [310 review intervals](site/reports/width-review.csv), inspect the ground profile and save a correction for regeneration.
- [Section notes](http://127.0.0.1:8711/sections.html?id=weak-shoulders) · Save observations by generation step and try a model-assisted review.
- [Timing](http://127.0.0.1:8711/#m/3) · Inspect the 562 m timed section, two splits and runoff.
- [Scenery](http://127.0.0.1:8711/#m/4) · Filter 585 provisional features by source, class or confidence and export a draft correction.
- [Generator](http://127.0.0.1:8711/#m/5) · Inspect [generation steps](http://127.0.0.1:8711/process.html), save a local benchmark and compare runs.

The separate [MMS workflow](docs/MMS.md) downloads a 4.23 GB vehicle survey only when explicitly run. The [comparison plot](site/reports/comparison.png) is included in this checkout.

## Verify and export

```powershell
uv run --frozen pytest -q
node --test site/dashboard.test.mjs site/width.test.mjs site/sections.test.mjs
node --test site/geotiff.test.mjs
uv run --frozen touge validate --project hakone
uv run --frozen touge export --project hakone --target acr
uv run --frozen touge export --project hakone --reverse
uv run --frozen python scripts/check_repeatability.py
```

The [repeatability check](scripts/check_repeatability.py) uses the downloaded survey archives to run two independent exports in temporary folders. It compares SHA-256 digests of the inputs, road collision, stage description and review report. See [build results](VALIDATION.md#build-checks) for the limits of package reproducibility.

The reverse command is for the undivided pilot. Both exports write local Stage IR v2 under `build/hakone/`. The upstream dry run requires separate tools. Follow the [ACR build guide](docs/ACR.md) for the pinned checkout, SDK and local mapping requirements. No automatic installation is performed.

## Project reference

[Architecture](ARCHITECTURE.md) · [Road geometry](docs/ROUTE.md) · [Scenery model](docs/SCENERY.md) · [Source and licensing register](DATA_SOURCES.md) · [Progress log](PROGRESS.md) · [Changelog](CHANGELOG.md)

Processed survey and aerial imagery © Shizuoka Prefecture, VIRTUAL SHIZUOKA via AIGID, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Route and mapped features © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. Vegetation context from Japan's Biodiversity Center. Builder checks use [ACR Map Generator](https://github.com/icq4ever/ACRMapGenerator). This is an independent research project.
