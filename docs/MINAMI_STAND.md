# A measured planting trial above the south toll

From the lane near guide 12,835 m, the roofs at the Minami toll stand out against a bare grass slope. A forest polygon and repeated elevated laser returns support a stand on the slope behind the buildings. Sixteen possible planting locations survived the review. The trees are estimates. A return from a crown cannot tell us exactly where its trunk meets the ground.

## What the group changes

`-MinamiStand` selects a separately checked group of five broader crowns and eleven narrow ones. It requires a Skyline package with both [additional gutters](GUTTER_CONTROL.md), extended flanks and the Nagao plant plan. The generator adds instances using two existing local templates. It retains the original list of objects in order and leaves the surveyed ground, road, barriers, tree locations, route, collision and replay path unchanged. There are no extra merged triangles or surface materials. Check the separate cost of 46,316 nominal full-detail instanced triangles in the package receipt.

Use the viewer’s **Minami hillside** control to inspect this group in isolation. The browser substitutes simple tree shapes and recalculates shadow coverage when the group changes. A screenshot can show tree positions and possible obstruction. Check lighting, wind, detail transitions and frame time in the game.

## Survey and visibility limits

The [registration](../integrations/minami_register.json) pins the source sheets, campaign, guide frame, canopy heights and local terrain tests. The [source notes](../DATA_SOURCES.md) distinguish the 2002 Minami vegetation polygons from the Hakone surveys. Easting and northing are metres in EPSG:6676. Use survey elevation for height. Six candidate cells have only one or two direct ground hits. Test each root against the displayed bank and collision separately. Leave gaps where that test fails.

The hill is in front of the projected summit from some viewpoints. Simple horizontal overlap would reject every tree visible in the summit direction, including those hidden by a nearer rise. Each tree therefore has a conservative static envelope covering the reviewed level-of-detail shapes and extra margin. The [visibility replay](../integrations/minami_screen.py) checks whether continuous patches of foreground terrain block the relevant rays to those envelopes.

- Out of 1,119,344 guide segment and tree combinations, 12,406 require a foreground check in 757 groups. The replay camera check adds 16 groups. Only these registered cases are certified.
- The [record](../integrations/minami_screen_record.json) contains geometry lookup keys, membership indices, partitions and integrity checks. It needs the actual private mesh. Replaying the 773 groups checks 139,290 uses of 4,937 distinct oriented ground triangles. A missing or ambiguous lookup stops the check.
- On the B35 registration the smallest computed margin was 62.4 mm at an endpoint and 75.0 mm at the outer edge of a patch. These are internal geometric margins. They do not establish survey accuracy or predict animated branches.
- Use the separate [Fuji comparison](FUJI_PLAN.md) at three eye positions as a second check. Keep the standard plan intact and inspect every matched row. Updated terrain, survey frame, camera paths or selection may invalidate the record.

## Generate the companion

Start with the [recipe](STAGE_RECIPE.md) for B40. Keep the ordinary B35 dry archive and its exact 24-tree, 1,417-plant plan. Here `$dry` is the matching B35 check manifest, `$parent` is its accepted lean planting plan, and `$out` is a fresh private JSON file. Use the correct archive path if you remapped the review number.

```powershell
$preview = "site/generated/projects/skyline/history/b35"
$survey = "data/processed/skyline"
uv run --offline --frozen python -m integrations.minami_plan $dry $preview $survey $parent --out $out
uv run --offline --frozen python -m integrations.minami_plan $dry $preview $survey $parent --verify $out
```

Supply `-PlantPlan $parent -MinamiStand $out` to the B40 step. Use the extended B39 dry package for `-FlankReference`. The placement check repeats against the extra drain footprints. The manifest stores both snapshots and both file digests. The final receipt validates that all sixteen instances appear once with the expected transforms and component counts. B41 and B42 must inherit the same companion. Reject a plan that changes the prefix, masks, surface, controls or previously accepted positions.

For another road, use the same sequence of evidence review, selection, clearance tests, dry registration and paired build. This group’s register and visibility record apply only to this one slope. Omit the option until another survey has its own reviewed records.
