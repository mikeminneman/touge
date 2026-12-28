# Touge · 峠

**From an airborne laser survey to a continuous mountain road for Assetto Corsa Rally.**

Touge traces two Japanese skyline roads from Nagao Pass to the Shakushi viewpoint via Kojiri. The first pilot reconstructs 858 m of Hakone Skyline with a 65.4 m drop. It combines aerial photography, a mapped route and measured laser returns, then exports a collision surface and timing layout for the 2025 rally title.

**Current status** · The 10.016 km route is mapped. Both directions of the short pilot pass offline placement checks. The game has not loaded this stage. No game files are included.

![Measured elevation and three road cross-sections](site/reports/profile.png)

[Route map](routes/hakone.geojson) · [GPX](routes/hakone.gpx) · [Coverage](site/reports/coverage.png) · [Validation](VALIDATION.md) · [Milestones](ROADMAP.md)

## What the measurements show

| Question | Pilot finding |
| --- | --- |
| How closely does the surface follow the survey? | Median absolute height error of 1.34 cm across 39,355 withheld returns. The 95th percentile is 3.35 cm. |
| Do cells meet at the borders? | All 536,458 shared collision edges have matching endpoints. Two survey boundaries have [separate smoothness checks](site/reports/seams.png). |
| Does mobile LiDAR agree? | At [Kojiri junction](docs/MMS.md), mobile heights are typically 4.13 cm higher. Five paired sections differ by a median 0.075 percentage points in crossfall. |
| What needs review? | Shadow and incomplete paint evidence flag 39% of width estimates. Absolute height, shoulders, start behaviour and real wheel contact remain unverified. |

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
- [Timing](http://127.0.0.1:8711/#m/3) · Inspect the 644 m timed section, two splits and runoff.
- [Scenery](http://127.0.0.1:8711/#m/4) · Filter 525 provisional features by source, class or confidence and export a draft correction.
- [Generator](http://127.0.0.1:8711/#m/5) · Save a local benchmark and compare runs.

The separate [MMS workflow](docs/MMS.md) downloads a 4.23 GB vehicle survey only when explicitly run. The [comparison plot](site/reports/comparison.png) is included in this checkout.

## Verify and export

```powershell
uv run --frozen pytest -q
node --test site/dashboard.test.mjs
uv run --frozen touge validate --project hakone
uv run --frozen touge export --project hakone --target acr
uv run --frozen touge export --project hakone --reverse
```

The reverse command is for the undivided pilot. Both exports write local Stage IR v2 under `build/hakone/`. The upstream dry run requires separate tools. Follow the [ACR build guide](docs/ACR.md) for the pinned checkout, SDK and local mapping requirements. No automatic installation is performed.

## Project reference

[Architecture](ARCHITECTURE.md) · [Road geometry](docs/ROUTE.md) · [Scenery model](docs/SCENERY.md) · [Source and licensing register](DATA_SOURCES.md) · [Progress log](PROGRESS.md) · [Changelog](CHANGELOG.md)

Processed survey and aerial imagery © Shizuoka Prefecture, VIRTUAL SHIZUOKA via AIGID, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Route and mapped features © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. Vegetation context from Japan's Biodiversity Center. Builder checks use [ACR Map Generator](https://github.com/icq4ever/ACRMapGenerator). This is an independent research project.
