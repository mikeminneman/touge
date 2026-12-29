# Comparing an additional gutter pass

[Survey, uncertainty and local figure](GUTTER_EXTENSION.md) describe the eligible stations. This experiment changes the displayed ground only. Earlier receipts retain their original counts. The terminal receipt accounts for the complete gutter material after the last cut.

## Build order

1. Retain the original dry control with `-TurnPaint -IslandFinish -TaperedMedian`. Keep its existing road, island, camera, marker and vegetation settings. It must have no added centreline flanks, extra paint trials or planted cover.
2. Repeat that control with `-GutterExtension section` or `-GutterExtension both` and a fresh archive number. The two short runs require the registered Skyline data. Omitting the flag disables the experiment.
3. Compare the matching unplanted controls before continuing. Here `$original` and `$extended` point to the two private `paths.json` files.

   ```powershell
   uv run --frozen python scripts/compare_stages.py $original $extended --gutter-extension-only
   ```

4. Apply the same mode to each later run. For centreline flanks, pass the **extended dry** `paths.json` as `-FlankReference`. A bare report cannot supply the checked surfaces. For vegetation, keep the original accepted `-PlantPlan` generated from the original dry stage with flanks. The terminal adapter checks that exact plan, every instance, marker plan, crown envelope, and registered grass footprint. It does not regenerate planting. A changed placement or overlap requires review.
5. Subsequent road cuts require a matching untreated package with the same gutter mode, flanks and planting. The white finish needs the matching post-cut package. The sparse and white comparators still require identical prepared inputs except for their own outputs. A control without the experiment cannot certify a package with it.

## Evidence to inspect

- `render/touge_gutter_extension.json` records the source and placement checks, face IDs and input hashes. `render/touge_extended_surface.glb` is the final display mesh. Both stay private. Keep the preceding registers and surfaces for replay.
- The dry comparison binds stage, road, previous masks, edge bands, section layout, textures and placements. The change in reported terrain triangles must equal the native section delta plus the new gutter triangles. The total must also account for the change in verge and edge strips. A combined absolute change exceeding four times the added input triangles stops the comparison for inspection.
- The nominal native verge at 5–70 cm from the edge would intersect approximately 74% of the existing 5,316 m lining on the dry Skyline surface. The custom lining is removed from the terrain before native cutting. Testing all 389 lining faces against the remaining display triangles yielded zero overlapping area in local metres and in placed, rounded centimetres. The verifier repeats both tests, including triangles spanning an entire footprint.
- The builder must still find the same noncolliding slot and every original ordered lining corner after verge cuts, service pad adjustment and UV wrapping. Inspect `touge_gutter_extension.checked_after_wrap` in the report. The preview replays the last terrain split, preserves the 305-face early receipt, and shows all 344 or 389 final faces. This checks allocation and geometry. Actual contrast, shader coverage and visibility at driving speed need a game review.

The synthetic tests require no game, aerial photos or licensed point clouds.

```powershell
uv run --frozen pytest -q tests/test_gutter_extension.py tests/test_gutter_control.py
```

Survey and attribution are recorded in [the register notes](GUTTER_EXTENSION.md). All materials remain procedural. No new lane, shoulder collision, wheel depth, warning suppression or inferred drain cover is introduced.
