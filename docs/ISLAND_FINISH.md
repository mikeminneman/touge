# Optional Kojiri island finish

Use `-IslandFinish` on a private package with `-Gutters` and `-BranchApron`. A recipe can opt in on a package or review step with `island_finish = true`. Omission preserves the original strips and materials. The finish runs on the final road display after branch review, any access continuation, gutter work and any approach paint. Both approved and held candidate faces in the branch and access reviews are protected. The survey, road, collision, source object IDs and original island outline remain unchanged.

## Three different effects

At guide 4,987 m, yaw −70°, pitch −22°, a B23/B24 first-hit projection identified these separate regions.

- A narrow green band directly at the kerb sits mostly inside the historical rim left exposed by the intentional visual setback. The adapter assigns 123 ground faces to a separate visual infill section using the existing kerb material. All lie completely within the original island and cross its installed edge. About 0.0756 m² remains visible in plan. This is a design choice. It is excluded from the surveyed paving totals.
- The larger wedge centred near E43582.483 N−85231.046 is unresolved. Its two faces total 0.01635 m². Each misses the three-hit low airborne support test at one probe. The two airborne returns inside sit 12–14 cm above the displayed plane. No mobile returns fall within 4 cm. The exact classification remains open. A second small triangle at the right toe also extends outside the registered setback.
- Four slivers parallel to the white line are approximately 11–22 mm wide where the lower-resolution road chord crosses the dense collision footprint. Keep the full-face road guard. The finish pins all ten unresolved and seven road-edge exclusions by original positions and winding.

The sawtooth along the top is a separate intersection of stepped grass courses and the 19 cm kerb cap. The new grass shell uses the same footprint and surveyed height profiles. It splits incident courses at shared stations, joins the border to a 16 cm skirt and applies a local visual drop of at most 24 mm. This reaches zero by 0.38 m inward or 1.449 m left in the 4,973 m tangent frame. The two registered sign supports retain their original fill heights. The review checks the exposed cap in the target sector only. Interior return strips beyond the cap and the rest of the island remain outside this clearance claim.

## Survey and rendering limits

On a private reference sample of 2,388 interior airborne returns, 49 probe heights change by more than 1 mm. The 95th percentile absolute difference from airborne elevations rises from 43.0 to 43.2 mm overall, and from 41.5 to 43.6 mm in the affected 164-point sector. No measured elevation was corrected. This local visual compromise addresses fill visibly protruding through the kerb.

The source inventory stays at 4,816 two-sided grass triangles. The welded version has 1,468 top and 1,384 skirt triangles before duplicating back faces, or 5,704 rendered triangles in all. The net increase is 888 triangles, one material section, no additional texture. Each setback triangle is removed exactly once from the ground section. The 652 kerb triangles retain their original geometry. The preview uses neutral grey for the setback, while the private build reuses the kerb material slot.

The [review](../routes/skyline.island-finish.toml) pins the original guide, island, strip digest and exact protected face geometry. The [adapter](../integrations/island_finish.py) also records hashes of the registered source surface, materials, stage, collision and the emitted binary. Post-build verification regenerates the controls and tests triangle orientation and coverage. The display mesh stores little-endian float32 stage positions (east, absolute height, south) and UV pairs, then uint32 triangle indices. The original survey uses EPSG:6676 east and north metres with source LAS heights.

The earlier private B25 rehearsal used a real registered terrain pass and the recorded placement in an isolated C# geometry check. A simulated report supplied only the additional display inventory for preview checks. It is neither a shipped build nor a driving test. The illustrative 1,920 × 1,080 material projections measured 4,334 of 4,556 green kerb-toe pixels covered by the distinct infill and 20,734 pixels of grass replaced by the visible kerb at pitch −22°. The larger wedge and stripe-edge gaps remained ground.

Run `uv run --frozen pytest tests/test_island_finish.py tests/test_island.py tests/test_stage_recipe.py`. Compare archived views with `m=4987`, `yaw=-70` and `pitch=-22` or `-12`, horizontal field of view 81° and a 1.4 m eye height. Check the two shoulders, retained wedge, sign bases and complete kerb.

Virtual Shizuoka FY2019 LP Ground, MMS Ground and Ortho 08MF8048, Shizuoka Prefecture via AIGID, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), processed by Touge. Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).

## Repeating the access combination

For the access family, insert `-IslandFinish` only after generating the untreated and wall-only reviews. Keep it enabled on the corresponding unplanted, flank and planting comparisons. The dry apron and the placed kerb still need the same protected edge decisions. The infill treats a visual setback. It does not establish the location of a concrete edge from the survey or change the tyres' contact surface.

Build 29 verified the full combination. The 4,816 two-sided turf triangles became 5,704. A separate 123-face strip takes its material from the kerb, without a second copy of the underlying ground. The closest approach to the top of the kerb is 5.48 mm and the maximum vertical tuck is 24 mm. The concrete outline, the earlier access decisions and the wheel mesh are unchanged. Use the same camera on Builds 26 and 29 to see the effect on the inner lip. The thin seam by the road stripe and the small outer wedge are still present.
