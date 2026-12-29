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
uv run --frozen pytest -q tests/test_rail_occlusion.py tests/test_rail_links.py
```

Supply `--evidence` with the [rail evidence report](RAIL_REVIEW.md) generated using the same prepared stage and `--placements` to include survey classifications. Without `--source`, the geometry checks still run. Every unmeasured break stays on hold. The source arguments select the original local point clouds to stream. The inspection requires the associated section road files.

## Interpretation

* The report checks the frame, scenery hash, placement IDs, counts, strip materials, stage geometry, collision hash and compact surface digest. It uses the refined apron terrain when present. A stale review or mismatched surface must be regenerated.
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

## Approve a specific connection

[Skyline's link file](../routes/skyline.rail_links.toml) names the ordered pairs of anchor IDs, source and route frames, side, station limits, expected interior hit count and image review. This input is optional. The controls for ordinary beam detection remain in [the separate review file](../routes/skyline.rails.toml).

1. Generate the connected road and inspect the matching prepared run. For another road, choose an eligible pair from `breaks`, inspect the source profiles and check an independently registered photo before recording a decision. The connection must fit between existing terminal posts on the same side of one source section. A moving or inferred trace cannot anchor another connection.
2. Add a reviewed entry to `routes/<connected-project>.rail_links.toml`. Run the [connected generation and validation steps](JUNCTIONS.md#rebuild-and-inspect). The generation receipt includes the link configuration. Generation checks the anchors and reprojects original LP returns. A spacing over 3 m, an intervening competing footprint, duplicate endpoint, changed expected count or a support gap over 0.8 m fails the check.
3. Review the new `measured_rail_link` detections in the scenery inventory. Each stores its own ID, both anchor IDs, underlying return stations, review notes, 0.25 maximum confidence and width flags. The 12 m beam detector can mark a short connector inconclusive because it requires alternating metre bins. Retain that warning and inspect the separate short-break evidence.
4. In a fresh private preparation, the adapter draws four independent cable strips directly between the registered world endpoints. It does not create a post. A missing or adjusted anchor, edited link, discontinuity or insufficient terrain clearance withholds the connection. Run the audit again against this preparation. Its `measured_links` list checks all four strands for endpoint gaps below 0.1 micrometre in the serialized representation. This tolerance checks numerical continuity only.
5. Confirm that the two approved intervals have moved from `breaks` to `measured_links` and the total post count is unchanged. The expected increase in visual rail length is about 4.84 m in plan over the previous build. No barrier collision is added. In-game visibility and performance remain separate checks.

To defer one connection, use `"preview": false` in its normal route override. To withdraw all approvals, remove the optional link file and regenerate. Check for unmatched edits before the next preparation. No measured links are inferred for a route without its own reviewed link file.

Source credit — 静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）, FY2019 LP Ground and Ortho, processed by Touge. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
