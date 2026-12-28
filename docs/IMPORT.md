# Bring a road into Touge

[Open the local generation steps](http://127.0.0.1:8711/process.html) · [Inspect a section](http://127.0.0.1:8711/sections.html?id=weak-shoulders)

The available survey provider reads FY2019 Virtual Shizuoka LP Ground and Ortho in Japan Zone VIII. Start with one continuous, undivided road inside its coverage. Check the [source register](../DATA_SOURCES.md) and the licence for your guide. The solver expects a visible centre stripe and two outer stripes. Investigate forks, tunnels and bridges separately. A sheet intersection alone cannot establish coverage.

## Create a project once

Place a WGS84 GeoJSON LineString or one Feature containing that geometry in `routes/`. Coordinates are longitude, latitude. The file stem is the project ID. Use letters, digits, underscores and hyphens. Avoid an ID ending in `Reverse`, which marks a reverse export. Use a unique ID for each independent section. The following example assumes you have supplied `routes/ridge.geojson` and its guide is your own survey.

```powershell
uv run --frozen touge import --project ridge --start 0 --length 800 --name "Ridge Road" --credit "Guide from my field survey"
uv run --frozen touge plan --project ridge
```

Import writes a sibling TOML once, refusing to replace an existing file. Start and length are **metres along the projected guide**. Plan checks bounds and shows the requested sheets offline. The provider supports at most eight sheets per batch. The fitted stripe, mesh midpoint and timing distances can differ from the guide.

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
