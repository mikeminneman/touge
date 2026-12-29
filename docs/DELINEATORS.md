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
* The pinned builder places axis-aligned boxes **after** rotating the stage. The audit converts X east, Y elevation and Z south in metres to placed X, Y and vertical Z in centimetres, then compares geometry in metres. It uses the adapter’s reported width and the pinned 1.20 m height and 0.30 m embedment. A different post design requires a matching check.
* Each local strip is extruded, rotated and translated, including retaining walls, beam or cable spans, supports, plaza, island, landmark and fixture strips when present. The audit verifies instance and material triangle counts against the report. Reverse winding is counted once for distance. Matrix transforms, scaled strips, native tape substitution and nonzero ground offsets are unsupported.
* The nearest triangle centroid gives a conservative upper bound on the distance. Bounding boxes prune the search. The remaining tests cover vertices, faces and edges and clip triangles against all six box planes. A bounding-box overlap alone never establishes contact. `touching_markers` counts distinct markers. `contact_triangle_pairs` counts every touching marker and triangle pair. `contacts` groups those pairs by marker and strip instance.
* The closed volume includes the buried stem. A tangent face or a contained strip also counts. Review tiny gaps and overlaps visually because floating-point transforms can differ slightly from the runtime. This audit omits native meshes such as trees and gantries, marker-to-marker and strip-to-strip comparisons, terrain occlusion, road collision and driver visibility. For cable burial see [the rail occlusion check](RAIL_OCCLUSION.md). No placement is suppressed or moved.

## Full-route comparison

Skyline B15 and B16 each checked 502 markers against 4,931 strip instances containing 112,160 distinct triangles. Both included 249 placed roadside source records, 119 of them inferred rails. All 502 nearest-strip results matched between builds. Neither build had a contact.

Eight gaps were under 5 cm, including both sides at gate 23. The smallest gap was **36.7 mm** at gate 219 right, 2,190.92 m along the exported gates, beside an inferred cable. These are close visual neighbours. The geometric check gives no reason to remove those posts.

These measurements describe generated scenery. They do not verify the existence, spacing, height or reflector treatment of real-world delineators. Survey-derived roadside geometry uses Virtual Shizuoka FY2019, Shizuoka Prefecture via AIGID, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See the [source register](../DATA_SOURCES.md).
