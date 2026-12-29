# Check cable visibility and proposed connections

Run this optional local inspection after preparing the connected stage with the compact surface. It reads the prepared strips and exact terrain triangles, then writes one JSON file. It leaves geometry, configuration and package contents untouched.

```powershell
# Use the paths.json from the matching private build.
$paths = Get-Content -Raw -LiteralPath $currentManifest | ConvertFrom-Json
uv run --frozen python integrations/rail_occlusion.py $paths.prepared data/processed/skyline --source nagao --source koji --source ashinoko --output .work/skyline/occlusion.json
$review = Get-Content -Raw -LiteralPath .work/skyline/occlusion.json | ConvertFrom-Json
$review.summary
$review.breaks | Select-Object start_m, end_m, side, assessment, issues
$review.segments | Sort-Object { $_.display.all_hidden_m } -Descending | Select-Object -First 10 id, start_m, end_m, display
uv run --frozen pytest -q tests/test_rail_occlusion.py tests/test_rail_links.py tests/test_rail_faces.py tests/test_gutter_builder.py
```

Supply `--evidence` with the [rail evidence report](RAIL_REVIEW.md) generated using the same prepared stage and `--placements` to include survey classifications. Without `--source`, the geometry checks still run. Every unmeasured break stays on hold. The source arguments select the original local point clouds to stream. The inspection requires the associated section road files.

## Interpretation

* The report checks the frame, scenery hash, placement IDs, counts, strip materials, stage geometry, collision hash and compact surface digest. It uses the most detailed registered surface in the preparation. Compact terrain can be refined by the apron and then by the flush gutter lining. A partial or stale gutter layer stops the audit. The verified gutter register, section and face count appear under `gutter`. The entire refined surface participates in the height test because the gutter faces and paving share the terrain mesh.
* Prepared coordinates are X east, Z south and Y absolute survey elevation in metres. Stations follow the forward fitted road. For each strand, the report samples midpoints at intervals up to 5 cm along its plan path and interpolates the intersecting terrain triangle. Use `--step 0.025` to halve the spacing. A small hidden interval can fall between sample points.
* Each segment has independent display and collision profiles, ordered from the lowest cable to the highest. The buried length counts a cable only when its top edge is at or below the surface. Partial burial counts separately. Every interval includes the stable parent ID through its segment, estimated start/end stations and plan length. The top strand measures how much of the run disappears completely. Clear samples do not establish visibility through trees or from a particular camera.
* Posts are sampled at their centres. Buried length includes deliberate embedment. A fully buried post has no exposed length. Inspect the corresponding feature ID and centre before proposing changes. Pair counts use the 10.8 cm post diameter. The wall test compares swept wall strips with rail centrelines in plan.
* The short-break check considers adjacent segments on one side within 4 m of station. A hypothetical chord must fit the nominal post spacing, preserve both end posts, clear pavement by 25 cm and remain 10 cm above both surfaces. Changed anchors, conflicting materials, walls or intervening detections block promotion.
* Direct support requires at least four elevated hits within 18 cm of the chord, no unsupported interval over 0.8 m including the ends, and distinct ground below and behind. The upper returns, lower ground and rear ground each need support in at least two thirds of independent station bins. The upper band must be concentrated, with limited height spread and agreement with the proposed top cable. A passing chord is a review candidate. The auditor never creates a link.

## Skyline baseline before links

The ninth prepared build contained 233 rail runs and 1,443 posts. Every run ended at posts. No two post centres were within one diameter. The closest placed wall was 6.74 m from a cable path. The two new right-side Ashinoko spans matched their observed plan positions within 0.01 mm of numerical serialization. This check measures placement fidelity only.

The display surface cleared 221 complete runs. Across the stage, 171.41 m of lowest cable and 19.56 m of top cable were buried. Four post tops lay under terrain. The ten previously flagged rising-ground cases account for 17.47 m of the buried top cable. Much of the problem also occurs on the full collision mesh.

| Forward station | Finding |
| --- | --- |
| 6,675.56–6,680.0 m left | Two of three post tops are buried. |
| 6,826.90–6,828.53 m right | All strands disappear for 1.65 m of plan length in a patch classified as clutter. |
| 6,886.47–6,888.55 m left | All four strands disappear continuously for 2.34 m along the outer path. |
| 13,914.76–13,934.10 m right | The top cable is buried for 6.09 m in total. Only 0.90 m of the path exposes four complete strands. |
| Near 13,910 m and 6,176 m left | Longest continuous lower-cable burial runs of 11.88 m and 10.84 m. |

These profiles warrant separate review of the crest, bank or wall. Raising every rail would erase the measured relationship to the road.

Of nine short breaks, only two had both acceptable geometry and measured support. Ashinoko right 5,791.1593–5,793.1528 m had nine interior elevated hits and no gap over 0.493 m. The 5,801.0410–5,803.6421 m break had eleven with no gap over 0.664 m. A fresh comparison with registered sheet 08MF8059 showed a pale streak 0.2 m outward in 10 of 11 samples on the first chord and directly above the second in 13 of 13. The material remains uncertain.

## Check whether a cable follows a bank

Use a matching processed survey and occlusion report. Keep a snapshot of each survey used for comparisons. An earlier stage will fail registration after the live scenery inventory changes. The section cloud files belong beside the route folder for the break check. The face check separately reads local Virtual Shizuoka FY2019 LP Ground archives, Ortho TIFFs and cached MMS Ground catalogues under `data/raw`. Use `--raw` to point to another local archive root. No downloads are made.

```powershell
uv run --frozen python integrations/rail_faces.py data/processed/skyline .work/skyline/occlusion.json --out .work/skyline/rail-faces
$faces = Get-Content -Raw -LiteralPath .work/skyline/rail-faces/rail-faces.json | ConvertFrom-Json
$faces.rows | Select-Object start_m, end_m, side, hidden_m, hold_reasons
Get-Content -Raw -LiteralPath .work/skyline/rail-faces/review-proposal.json
```

For each partly buried, complete and unshifted LP trace, the review reads the original LAS point-source IDs. Source groups can disagree on where a steep bank lies. Mixing low ground from one group with raised points from another can mimic a suspended beam. At 6,853.2–6,871.4 m left, 274 of 278 raised echoes in group 145 appeared to have low ground nearby when all groups were combined. Only 24 did within the same group. Ground fits from groups 14 and 145 differ laterally by about 26 cm at 60 cm height. That disagreement does not identify which group is correct.

* Work in EPSG:6676 metres with lateral distance increasing away from the road. Use the original LP base height at each sample. Fit outward offset as a function of height to class 2 only, separately per source ID, with a Theil–Sen fit. Omit each metre in turn. The held-out 90th percentile lateral error must stay within 12 cm.
* Test non-ground points within 18 cm of the line and 0.35–1.35 m above its base. At least ten are needed. At least 90% must fall within 8 cm horizontally of accepted faces, with support from two or more source IDs. Check for rising ground behind the line and for separate lower ground beneath it. The lower-ground search uses an ellipse with radii of 45 cm along and 12 cm across the trace.
* A nearby bright stripe, poor lighting, isolated upper band, existing manual edit, protected anchor or listed mobile survey tile keeps the case on hold. The imagery test samples the registered 20 cm photograph. An absent stripe cannot establish that a rail is absent. A mobile tile hit requires checking actual coverage and measurements. None of these twelve traces crossed a listed MMS Ground tile in the local catalogue.

The output is a suggested preview change for human review. Retain the original observations, flags and existing edits. Inspect `hold_reasons`, `excluded`, source groups and the registered photograph before merging any individual entry into the route overrides. Regenerate and check the new preparation. These exploratory thresholds were selected on this route. A source ID is not an independent survey and the held-out errors measure internal consistency. They cannot verify absolute positions or identify construction materials.

## B13 and B14 comparison

Both prepared stages used the same terrain and collision hashes and the same 305 flush gutter faces. The audit checked each stage against its own scenery inventory and registered gutter material, then sampled at 5 cm and rechecked the seven short breaks against Nagao, Kojiri and Ashinoko returns.

| Forward stage check | B13 | B14 |
| --- | ---: | ---: |
| Placed runs including two measured links | 235 | 232 |
| Completely clear runs | 223 | 223 |
| Posts | 1,443 | 1,426 |
| Fully buried post tops | 4 | 1 |
| Lowest cable hidden by display terrain | 171.41 m | 147.41 m |
| All cables hidden by display terrain | 19.56 m | 13.73 m |
| All cables below the collision surface | 19.26 m | 13.48 m |
| Short breaks on hold | 7 | 7 |

The B14 [preview overrides](../routes/skyline.overrides.json) defer three left-side cable proposals in Ashinoko. The source checks explain 11 of 11 elevated returns at 6,675.6–6,680.0 m, 281 of 286 at 6,853.2–6,871.4 m and 64 of 69 at 6,876.9–6,889.9 m as consistent with steep faces. Each observation stays in the inventory for review. The change withholds 39.52 m of candidate rail and its 17 posts, including 5.83 m where all strands were buried. Every retained run and post has the same measured clearances as in B13. Both measured links retain their exact terminal posts. Neither stage has a post pair within one diameter, a cable crossing a placed wall, or a mismatched connection material.

Nine runs still have some burial. Repeating the source-ID check on B14 reproduced the same nine unresolved profiles with no new deferral proposals. The remaining hidden post top sits about 5.5 cm below the surface at 13,914.8 m right. That run accounts for 6.09 m of complete burial, with a changing bank and heavily shaded imagery. The longest uninterrupted complete burial is 1.65 m in plan near 6,826.9–6,828.5 m right. The terrain tests concern authored geometry. They cannot establish whether a real rail exists, whether the rendered cable is visible from a car, or how it behaves in a collision.

## Approve a specific connection

[Skyline's link file](../routes/skyline.rail_links.toml) names the ordered pairs of anchor IDs, source and route frames, side, station limits, expected interior hit count and image review. This input is optional. The controls for ordinary beam detection remain in [the separate review file](../routes/skyline.rails.toml).

1. Generate the connected road and inspect the matching prepared run. For another road, choose an eligible pair from `breaks`, inspect the source profiles and check an independently registered photo before recording a decision. The connection must fit between existing terminal posts on the same side of one source section. A moving or inferred trace cannot anchor another connection.
2. Add a reviewed entry to `routes/<connected-project>.rail_links.toml`. Run the [connected generation and validation steps](JUNCTIONS.md#rebuild-and-inspect). The generation receipt includes the link configuration. Generation checks the anchors and reprojects original LP returns. A spacing over 3 m, an intervening competing footprint, duplicate endpoint, changed expected count or a support gap over 0.8 m fails the check.
3. Review the new `measured_rail_link` detections in the scenery inventory. Each stores its own ID, both anchor IDs, underlying return stations, review notes, 0.25 maximum confidence and width flags. The 12 m beam detector can mark a short connector inconclusive because it requires alternating metre bins. Retain that warning and inspect the separate short-break evidence.
4. In a fresh private preparation, the adapter draws four independent cable strips directly between the registered world endpoints. It does not create a post. A missing or adjusted anchor, edited link, discontinuity or insufficient terrain clearance withholds the connection. Run the audit again against this preparation. Its `measured_links` list checks all four strands for endpoint gaps below 0.1 micrometre in the serialized representation. This tolerance checks numerical continuity only.
5. Confirm that the two approved intervals have moved from `breaks` to `measured_links` and the total post count is unchanged. The expected increase in visual rail length is about 4.84 m in plan over the previous build. No barrier collision is added. In-game visibility and performance remain separate checks.

To defer one connection, use `"preview": false` in its normal route override. To withdraw all approvals, remove the optional link file and regenerate. Check for unmatched edits before the next preparation. No measured links are inferred for a route without its own reviewed link file.

Source credit — 静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）, FY2019 LP Ground and Ortho, processed by Touge. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
