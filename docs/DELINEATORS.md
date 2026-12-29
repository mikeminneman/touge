# Check edge marker clearance

Run this optional, offline inspection after a private build with slim markers and strip scenery. It reports the shortest 3D gap from each procedural white post to the generated strip surfaces. It leaves the export and game untouched.

## Run

Set `$currentManifest` to the completed build’s local `paths.json`. Keep the matching prepared folder, marker plan and builder report. The inspection reads them through the manifest and writes JSON to standard output.

```powershell
uv run --frozen python scripts/check_delineators.py $currentManifest

$review = uv run --frozen python scripts/check_delineators.py $currentManifest --details | ConvertFrom-Json
$review.contacts
$review.nearest_by_marker | Sort-Object gap_m | Select-Object -First 10 gate, side, gate_distance_m, gap_m, source, instance
uv run --frozen pytest -q tests/test_check_delineators.py tests/test_marker_builder.py
```

| Exit | Meaning |
| --- | --- |
| 0 | The audit completed and found no contacts. |
| 1 | The audit completed and found contact. Inspect the affected marker and strip pairs in `contacts`. |
| 2 | Missing, unsupported or inconsistent inputs. Check the error before interpreting results. |

Gate indices start at zero. Sides and `gate_distance_m` follow the exported direction, including any lead-in before the timing gate. The fitted survey station and the HUD distance can differ. The `source` field preserves the stable roadside ID where available. Other strips use their instance and template names. An ID containing `/inferred/` still denotes an inferred span. A clearance result cannot increase confidence in its real-world position.

## Geometry and scope

* The command checks the builder revision, stage identity, stage digest recorded in the marker plan, gate pairs, offsets and reported marker samples. It also checks grove and gutter registrations when present. Only the gutter register binds the full marker file digest. Builds without gutters have weaker protection against a substituted plan.
* The pinned builder places axis-aligned boxes **after** rotating the stage. The audit converts X east, Y elevation and Z south in metres to placed X, Y and vertical Z in centimetres, then compares geometry in metres. It uses the adapter’s reported envelope width and the pinned 1.20 m height and 0.30 m embedment. The optional finish fits inside each original box, so the reported distance then gives a conservative lower bound.
* Each local strip is extruded, rotated and translated, including retaining walls, beam or cable spans, supports, plaza, island, landmark and fixture strips when present. The audit verifies instance and material triangle counts against the report. Reverse winding is counted once for distance. Matrix transforms, scaled strips, native tape substitution and nonzero ground offsets are unsupported.
* The nearest triangle centroid gives a conservative upper bound on the distance. Bounding boxes prune the search. The remaining tests cover vertices, faces and edges and clip triangles against all six box planes. A bounding-box overlap alone never establishes contact. `touching_markers` counts distinct markers. `contact_triangle_pairs` counts every touching marker and triangle pair. `contacts` groups those pairs by marker and strip instance.
* The closed volume includes the buried stem. A tangent face or a contained strip also counts. Review tiny gaps and overlaps visually because floating-point transforms can differ slightly from the runtime. This audit omits native meshes such as trees and gantries, marker-to-marker and strip-to-strip comparisons, terrain occlusion, road collision and driver visibility. For cable burial see [the rail occlusion check](RAIL_OCCLUSION.md). No placement is suppressed or moved.

## Full-route comparison

Skyline B15 and B16 each checked 502 markers against 4,931 strip instances containing 112,160 distinct triangles. Both included 249 placed roadside source records, 119 of them inferred rails. All 502 nearest-strip results matched between builds. Neither build had a contact.

Eight gaps were under 5 cm, including both sides at gate 23. The smallest gap was **36.7 mm** at gate 219 right, 2,190.92 m along the exported gates, beside an inferred cable. These are close visual neighbours. The geometric check gives no reason to remove those posts.

These measurements describe generated scenery. They do not verify the existence, spacing, height or reflector treatment of real-world delineators. Survey-derived roadside geometry uses Virtual Shizuoka FY2019, Shizuoka Prefecture via AIGID, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See the [source register](../DATA_SOURCES.md).

## Optional marker finish

Use `-SlimMarkers -MarkerFinish` for the private build or set `slim_markers = true` and `marker_finish = true` in the [recipe options](STAGE_RECIPE.md). Omit the finish to restore the wide white boxes. This changes the display of procedural edge markers across the route. The cable supports in the foreground at the start belong to [separate surveyed and inferred assemblies](ROADSIDE_IR.md). Their shapes, placement and material remain untouched.

The first two pairs ahead of the clock are at gates 28 and 33, near fitted stations 279.6 and 329.6 m. The airborne crop has only five or six returns within 22 cm of each planned centre. Those returns cannot establish individual posts or colours. The approved [Ashinoko Skyline 01 photograph](../routes/hakone.references.json) shows roadside structures further south but cannot resolve a specific Nagao marker. Keep the current procedural locations separate from future observations. The narrower profile, light weathering and neutral inset are appearance choices. No real reflector colour or performance is inferred.

The original builder gives every face the same solid near-white material. The finish aims each 9 × 7 cm stem along the local road using its gate edges. It gives only the side facing approaching traffic a small, non-emissive inset. The original 15 cm safety box still bounds every orientation. The user’s marker plan, omitted apron pairs, terrain and collision stay unchanged. The builder checks the placed vertex positions, normals, indices and face UVs and retains the road and marker count checks. The verified local preview uses the same dimensions and original atlas before BC1 compression and game lighting.

On B24 geometry, the first left stem ahead of timing projects 9.1 cm across the local direction of travel, down from 20.8 cm. The 502 markers retain 10,040 vertices and 5,020 triangles in one existing `MI_posts` section. The five-level 64 × 256 BC1 texture replaces a 4 × 4 solid block, adding 10,904 raw bytes before resource metadata and package compression. This comparison used local geometry and a simulated report. Verify the package and inspect close views at gates 23, 28, 33 and 219 before recommending the finish for a drive.

```powershell
uv run --frozen pytest -q tests/test_delineator.py tests/test_check_delineators.py tests/test_marker_builder.py
uv run --frozen python scripts/check_delineators.py $currentManifest --details
```

## Packed marker cost

The post texture is generated in the private builder. The prepared DDS list cannot see it. Stage comparisons now check the embedded BC1 mip chain in the verified stage container and list it under `embedded_posts`. No material is extracted to disk. A missing, ambiguous or unexpected chain stops the comparison. Its byte count is included only in the texture payload metric. The package file size already includes it.

The earlier 4 × 4 plain post used 8 compressed bytes. The 64 × 256 finish uses 10,912 bytes across five levels, an increase of 10,904 bytes in the Build 25 to 26 comparison. The narrower shape also changes geometry. Keep the post material check separate from the fence and broader package size changes.

Run `uv run --frozen pytest -q tests/test_marker_cost.py tests/test_compare_stages.py` before comparing private builds.

## Replacing strips in the marker audit

A joined island keeps its original source instances for review. When `-IslandFinish` is selected, the marker checker requires the matching manifest and binary, verifies the input strip count, replays the geometry, checks the resulting two-sided count and tests each placed triangle once. It omits the superseded grass strips from contact queries. The reported `strip_instances` count describes the original inputs. The `welded_turf` record gives the replaced instance count and output face count. A mismatched or incomplete selection fails before any distances are published.

For Build 29 this replaces 180 source strips carrying 4,816 two-sided triangles by 2,852 unique triangles. The minimum clearance to a conservative marker volume is 36.69 mm. The test excludes terrain, foliage and visibility. A clean result cannot establish that every post is correctly placed in the real road.
