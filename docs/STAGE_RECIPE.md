# Repeat a private stage build

A recipe records the options shared by a set of comparison builds and which dry controls they depend on. The planner emits JSON. It never runs PowerShell, generates a stage, reads an installed game, installs files or changes a receipt. Existing `touge build` and [private build commands](ACR.md) work independently.

## Start with a road

1. Follow [Import](IMPORT.md) to register a guide and licensed surveys. Review the route, widths, road surface, seams and scenery overrides. For a connected route, also review its [junctions](JUNCTIONS.md).
2. Run the normal generation and validation steps. Keep `data/processed/ID/generation.json`, the project survey and `build/ID/stage` together. Recheck their hashes after a change. A single-road receipt uses `export_sha256`. A connected road records `artifacts_sha256`.
3. For an example project named `ridge`, add `routes/ridge.recipe.toml` with the following contents. Version 1 targets forward exports and uses the same project-derived IDs as `touge build`.

```toml
schema = 1
project = "ridge"

[[step]]
name = "placement"
```

From the repository root, inspect the plan.

```powershell
uv run --frozen python scripts/stage_recipe.py ridge
```

This example requests an offline fit. It inherits the builder's 9,000 m cap and 400 m margin. Choose any changes from this road's own survey and placement report. New projects inherit no Skyline lighting, planting, branch, island or marking choices.

## Read the Skyline comparison

```powershell
$plan = uv run --frozen python scripts/stage_recipe.py skyline | ConvertFrom-Json
$plan.steps | Format-Table name, status, depends_on, missing_inputs, unbound_slots
uv run --frozen python scripts/stage_recipe.py skyline --step b21
```

[Skyline's recipe](../routes/skyline.recipe.toml) records one baseline and alternative trials. Names identify comparisons. They make no claim about completed packages or drives. A dry build has no plant plan. It may still include measured trees, the grove and white road paint.

| Step | Question | Private evidence to keep |
| --- | --- | --- |
| b20 | What do the ordinary white markings and existing wall tops look like? | Matched dry `paths.json`, report, marker plan and uniquely archived preview. |
| b21 | What changes with [extended amber flanks](FLANK_PAINT.md)? | Use b20 as the unpainted flank reference. Inspect inferred edges and gaps. |
| b22 | Can guarded wall coping follow the registered roadside? | Use b20 as the untreated coping control. Verify the dry archive, marker, paving, gutter and wall hashes. |
| b23 | How do the two changes look together? | Keep b20 for coping and use the unpainted b22 for flanks. Preserve this combined dry preview before any subsequent review. |
| b24 | Does low cover and the surveyed fringe improve the view? | Keep b23's exact b20 and b22 references. Generate a fresh plant plan against b23. |
| b25 | Can the approach paint, sign finish and utility span treatment coexist? | Use b20 for coping and camera checks, b22 for cable chords. |
| b26 | Do the fence and narrower post shapes keep every clearance? | Keep the b25 controls and add the reviewed path fence and post finish. |
| b27 | What changes with the second Kojiri approach? | Make a new, untreated [access control](SLIP_ROAD.md). Retain the mobile grid and original holds. |
| b28 | Can the wall caps still meet the same clearances? | Use b27 as the new coping control. |
| b29 | How do the access, kerb finish, pole spacing, paint and fence look together? | Use b27 for coping and camera checks, b28 for chords. No amber flanks or extra planting. |
| b30 | How much budget remains after adding the amber side stripes? | Use the same controls and b29 as the dry flank reference. |
| b31 | Does the new vegetation clear all registered assets? | Keep b30's b27, b28 and b29 controls, then build a fresh planting plan against b30 with the fifteen-cell Nagao register. |

Generate the ordered dependency list with `uv run --frozen python scripts/stage_recipe.py skyline --step b31`. It selects b27 through b31. Step names identify recipes and say nothing about install or drive status. The controls change when the junction mesh changes. Avoid carrying a plan from the earlier b20 family into this chain.

A package or review step can add `slip_road`, `sign_finish`, `marker_finish` or `approach_paint` with a boolean true. Use shared options for the underlying requirements, including the branch, survey fixtures, slim marker plan and gutters. All references must agree on the access repair. The flank reference and the dry planting reference must also keep the same finish and service placement. The optional `island_finish` uses the [kerb register](ISLAND_FINISH.md). Keep the [alternative service park](PARK_PLACEMENT.md) in a separate comparison.

For b24, use the [lean planting process](PLANTING.md) with both reviewed banks, the registered stand, matching cloud inputs, summit target, `--stable-sites --check-feet --tall --green-banks` and the [fringe step](BANKS.md) capped at eleven. The final slot takes the checked fringe output built from green `lean.json`. Check every exclusion, footprint, sightline and rejection again. The procedural vegetation requires visual review. Never reuse a plan after changing the survey, registration or dry scene.

## Options and dependencies

* Place an optional `[options]` before the steps. It applies to every step. Use `max_length_m` from 1 to 15,000, `world_margin_m` from 400 to 800, `ridge` from source, lean or balanced, `walls` from source, lean, balanced, weathered or compact and `relief` from off, lean, balanced or refined. `leaf_strength` is a quoted `"0.73"` or `"0.93"` with `grove_detail`. The other [Skyline options](../routes/skyline.recipe.toml) are individually optional booleans. Missing prerequisites are errors.
* Each `[[step]]` has a unique `name` and optional `mode` of `fit` (default), `package` or `review`. Review includes private packaging. Use local names of letters, digits, underscores and hyphens starting with a letter or digit. Unknown fields, arbitrary flags, paths and commands are rejected.
* References name other steps in the same recipe. Use `flank_reference` with `flank_trial = "core"` or `"extended"`, `coping_control` for a registered dry review, or `plant_from` for a matching dry review. Planting accepts optional `green_banks` and `fringe_cap` from 1 to 32 within the approved cell count. Each referenced build needs matching base options, compact ground and paving. The planner checks that paint and coping references agree. It rejects cycles, missing controls and planted controls.
* `--step` includes only the requested step and its transitive controls, in dependency order. For example, b24 requires b20, b22 and b23. The paint-only b21 comparison is independent.
* On Skyline only, `sign_finish = true` needs `fixtures = true`. This selects the [Kojiri sign finishes](SIGN_FINISH.md) for the entire comparison. Keep the historical controls unchanged when replaying their original materials.
* Numbering is deliberately separate. For a new review, add `--archive b21=41` only if 41 is unused. Repeat the option with distinct numbers for other reviews. The planner checks the history directory and reserves nothing. The builder checks again. An optional `--compare-installed b21` requests read-only comparison for that numbered Skyline review when manually built. Omit it for other roads. Keep a unique matching dry archive before any coping trial.

### Optional replay trial

For the [fifth Nagao pole and replay adjustment](UTILITY_CAMERA.md), set `utility_spans = true` and `utility_camera_control = "b20"` on a new package or review step with slim markers. Keep the same camera reference on its paint and planting steps. The reference must be a dry review with automatic cameras, before fitting cables or adding utilities or flanks. A pre-coping control can fill both slots. A chord fit reserves all five poles before the camera file is generated. The private wrapper checks the route and rejects existing camera overrides.

For the [Kojiri path fence](PATH_FENCE.md), add `path_fence = "measured"` to a compact package or review step for the 14 mobile-surveyed posts. Use `"survey"` to include two southern sections with 28 inferred posts. Omit the field on the original dry coping, chord and replay camera references. Select the identical mode in downstream flank and planting steps. The private flag is `-PathFence measured` or `-PathFence survey`. Each run checks original LP and MMS archives and preserves a gap in airborne support.

## Act on the evidence

The plan shows recipe and builder SHA-256 digests, common `requires`, then each step's evidence and `argv`. `blocked` means a required project file is missing or redirected, a parameter is unsupported by the local builder, an earlier control is blocked, or a private slot remains unbound. The plan retains the proposed arguments for inspection. `requires_review` still requires checking hashes, registration, survey coverage, permissions, private tools and fresh destinations. The planner checks file presence and parameter declarations only. It cannot validate game outputs, or certify a drive.

Use the manifest printed by the exact matching private job for a slot such as `<b20.paths.json>`. Use the final reviewed planting JSON for `<b23.plant-plan.json>`. A label alone cannot identify a compatible job. Reuse an existing control only after checking its report, inputs and required archived preview. Otherwise build and review a fresh control first.

For a separately approved manual build, keep each `argv` item as one argument. Replace a whole slot locally with its verified absolute path, without embedded quotes. A path containing spaces remains one item. Never join the array into a shell string or evaluate recipe text. The wrapper takes `ACR_GAME_DIR`, `ACR_USMAP` and `RETOC` from the private environment. Keep their values, substituted arguments, package files, manifests and previews out of Git. The planner has no execution or private binding mode.

## A separate comparison for the measured turn paint

`uv run --frozen python scripts/stage_recipe.py skyline --step b36` lists the five steps for the Kojiri side road. Each is a new review with the same registered driving surface and survey frame. Use unused archive numbers on a new machine or a repeat run. Preserve each control’s manifest, report, inputs and archived view.

| Step | Purpose | Reused inputs |
| --- | --- | --- |
| b32 | Pave the access and add the [stop, arrow and centre line](TURN_PAINT.md) and [triangle border](TRIANGLE_RIM.md). Keep the plain kerb, no utility work, no flanks or planting. | Original survey and generated stage |
| b33 | Fit coping with the original line of roadside cables. | b32 |
| b34 | Finish the islands, including the [tapered median](TAPERED_MEDIAN.md), signs, path, posts and utility spans. | b32 for the caps and replay check, b33 for cable chords |
| b35 | Cut the longer amber flanks into the display road. | b34, with its exact kerb and swept triangles |
| b36 | Regenerate green banks and the fifteen-site fringe from the latest dry view. | b35 and the [paired Fuji check](FUJI_PLAN.md) |

`turn_paint` requires access paving and approach paint, and belongs on individual package or review steps. It changes the apron partition, so use the same selection on every referenced step, including the untreated control for wall caps. A build with `tapered_median` also needs `turn_paint` and `island_finish`. Preserve the taper for the flank, plant and alternative service park comparisons. Both switches are specific to the registered Skyline junction. Prior trials through b31 keep their original settings.

For another route, establish its own measurements and confidence limits before proposing either switch. Set up a new route register, verify it against the base surface, then replay the same dependency order. Copying a Skyline profile to another project is rejected.

## Repeat a checked layout for final paint work

After the main road, junctions and planting have a matching review, a new step can repeat that entire configuration and change only its road finish. Use an earlier review as `finish_on`. The new step inherits the exact placement, survey, flanks and planting slots. Do not include other fields besides `name`, `finish_on` and `add`. Each review still needs its own unused archive number.

```toml
[[step]]
name = "b37"
finish_on = "b36"
add = ["south_dashes", "inscription", "vermilion"]

[[step]]
name = "b38"
finish_on = "b37"
add = ["white"]
```

Each applicable treatment in the first step takes the **same** untreated package manifest. The [southern gaps](SOUTH_DASHES.md) require the earlier centre dashes. The [toll inscription](INSCRIPTION.md) and [red panels](VERMILION.md) use different parent triangles. Every selection requires measured registration in the current Skyline survey, a placement check and a count after UV wrapping. Omitting a treatment leaves its geometry out. To change the selection, start from the untreated layout again.

Use [white finish](WHITE_FINISH.md) alone in a separate step against the exact desired geometry. Verify that only the white material and its texture change. A second white finish, adding new cuts after white, or binding earlier geometry passes to one of these late controls is rejected. The planner lists the manifest slot once even if several arguments need it. Each occurrence must receive the same verified file.

Run `uv run --frozen python scripts/stage_recipe.py skyline --step b38` to inspect the entire chain. The tool emits a plan and keeps private manifests unbound.

## Checking the two short drain runs

Run `uv run --frozen python scripts/stage_recipe.py skyline --step b42` to include the [gutter extension](GUTTER_CONTROL.md). Use fresh archive numbers for new runs. The names B39–B42 identify steps and can be remapped to free slots.

1. Compare the untreated B34 layout with B39. Supply `gutter_control` for the separate dry comparison. It is a dependency and a slot in the plan. It never becomes a builder flag. Review the comparison before using this new dry parent.
2. For B40 keep the exact B35 planting plan and point the paint reference to B39. The dry geometry before adding drains must match the one used to generate the plan. Check every placed footprint on the extended surface and keep all earlier exclusions.
3. Use B40 to register the three cuts in B41 and B41 to check the white finish in B42. Always specify the same gutter mode throughout the new chain. The value `section` enables only the first registered run. Use `both` to include the second.

The planner verifies these relationships and lists the evidence still required. Geometric checks need the actual private builds.

### Optional Minami hillside

See [the Minami planting trial](MINAMI_STAND.md) for the survey limits, credits and companion check. With `minami_stand = true` in B40, issue one extra companion for the same dry origin as the regular Nagao plan. Keep the original plan unchanged. The separate `<b35.minami-stand.json>` slot binds that plan to the checks for sixteen proposed trees on the south approach. A valid companion requires the exact survey frame, matching parent, fresh exclusion and sightline checks, and a complete replay of the native tree receipt. B41 and B42 inherit both slots.

To review a layout without the extra group, omit the switch from B40 and use fresh archives for the entire subsequent chain. A section-only drainage test also requires omitting this switch. The named group is specific to these surveyed positions.

Open the matching route preview and toggle **Minami hillside** near the southern toll. The control hides the sixteen stand-ins and recalculates their shadow contribution. The trees and low vegetation already present remain in place. Use `&stand=0` to share the comparison. Package counts always show the full export. Wind, tree models and draw distance need a separate game check.

## Compare the forest colour on the same prepared layout

B43 repeats B42 with a single [forest colour adjustment](GROVE_FINISH.md).
The adjusted image belongs to the distant canopy near the Nagao start. It
does not change lake terrain, the hillside trees at the toll, or the sky.

```toml
[[step]]
name = "b43"
finish_on = "b42"
add = ["grove_finish"]
```

Keep the B42 arguments, including the earlier white-paint control.
Use a fresh archive number and bind `-GroveFinishReference` to B42's completed
private manifest. Check B42 against B43 with `--grove-only`. Compare the
same parked camera in the game before evaluating the effect in motion.
A match in byte count alone cannot establish that the correct material
changed.

The [local recipe viewer](RECIPE_REVIEW.md) follows the earlier controls
and marks a step as archived after the local evidence has matched.
Use `20..43` for the example assignment shortcut only on a machine where
all those step numbers match the local history.
