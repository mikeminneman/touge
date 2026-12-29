# Follow a stage from survey to local comparison

Start with the [import guide](IMPORT.md) and [repeatable stage recipe](STAGE_RECIPE.md).
The local recipe page answers three questions. Which controls did this build use?
How did its size and geometry change? Which stages have a matching installation
check or a stationary start capture?

## Walk a recipe

```powershell
uv run --frozen python scripts/recipe_review.py skyline
```

Open [Stage recipe](http://127.0.0.1:8711/recipe.html) with the local server running.
A first pass shows the plan. The command writes only the local project’s
`recipe.json` under `site/generated/projects`. It does not run the builder or
touch installed files. Running without assignments clears archive links in
this one page. Existing previews and package history stay intact.

To link a step to a real archive, provide the names and numbers explicitly.
Include every earlier control used by that step. On a machine where the
first four comparison steps correspond to local archives 20 through 23, use

```powershell
uv run --frozen python scripts/recipe_review.py skyline --match b20=20 b21=21 b22=22 b23=23
```

The following shortcut works only when the local archive numbers really
match all these step names.

```powershell
$labels = 20..38 | ForEach-Object { "b$_=$_" }
uv run --frozen python scripts/recipe_review.py skyline --match $labels
```

The page defaults to the last step. Choose a target to show only its dependencies.
Select any row to inspect options and open a local 3D view. Earlier controls
appear as buttons in the detail panel. A joining line indicates that the
preceding row supplies the displayed comparison. Other required inputs can
come from a different branch. **Show all** also includes independent trials.

For example, [the hillside step](http://127.0.0.1:8711/recipe.html?to=b42&step=b40)
compares against the road with both additional drains. It also needs the
earlier planting reference. The number of additional trees relative to an
already planted trial is a separate comparison. A single package delta can
include several changes.

## What an archive link proves

The report matches the stage ID, project, unique report digest, local archive
number, builder checks, recorded options, required control manifests, collision
digest and package totals. Section and instance counts have to agree with
the archived preview and cost record. Planting origins must match the
named preview, including its exact pre-archive encoding if registered
before the archive number was added. A companion plan also has to name
the same primary planting file. An invalid assignment stops the update
before replacing the previous page data.

The drainage control on a dry run is a separate post-build comparison.
Use the dedicated comparison checks to verify which faces changed. Matching
the input recipe alone cannot certify that result, prove source accuracy,
or replace a native package audit. Merged triangle counts exclude instanced
meshes. Three million triangles is a project target. Measure frame
rate in the game separately.

The local build history supplies installation and capture information only
when the number, package size, collision digest, triangles, trees and low
plants agree. Installation reflects the last recorded check. A start
capture says nothing about motion, contact, or later sections.

For another road, use its own project name in the command and in
`recipe.html?project=PROJECT`. A plan can be viewed before starting any
builds. Matching completed steps requires the same local preview, report,
cost and control formats. Skyline-specific driving viewpoints appear only
on the Skyline page. Paths and raw imagery stay out of this report.
