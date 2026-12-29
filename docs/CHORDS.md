# Straight runs between cable supports

A straight cable between two existing posts can shed intermediate vertices and remove a small amount of visible waviness. This is an optional display treatment for 4.VQ.014 and [4.101](RAIL_OCCLUSION.md). A different alignment or an elevation change at a post needs separate evidence.

## First comparison

Repeated the same calculation on the 13.997 km Skyline guides for Builds 20, 21 and 22. These controls differ in paint and wall treatment. The accepted selection is the same on each.

| Measure | Input | Trial |
|---|---:|---:|
| Two-sided cable triangles only | 127,600 | 96,016 |
| Strand templates and materials added | 0 | 0 |
| Supports | 1,426 | 1,426 |
| Linked connections | 2 | 2 |
| Matching marker selections on replay | 502 | 502 |

388 post intervals on 88 runs qualify. The largest plan displacement is 53.5 mm and the largest vertical displacement is 52.7 mm. The closest altered interval stays 254.6 mm from paving. Every removed internal knot saves four triangles on each of four two-sided strips. The 31,584 triangles saved are an IR count. Merged batch size, runtime memory, delivery size and frame time require separate measurements.

The difference in upper cable buried length is **0.371 m** against display ground and **0.374 m** against collision. Lower cable gains are 0.374 m against each. This calculation includes the small change in plan length. A 50 mm sweep on Build 19 estimated 13.98 m of buried upper cable. Clipping every interval to triangle edges gave 14.05 m, of which most also occurs on the collision surface. The terrain owner still needs to review the right side near 13,915.5 m, the left near 6,179–6,208 m and the right near 6,827 m. Local elevated returns do not establish a continuous, correctly registered low bed there. Leave inferred runs and overrides in place until independently reviewed.

## Replay against a prepared stage

Use a matching unplanted control after the wall check. Register the survey, source features, display, collision and marker plan against that same control. Refuse changed inputs. Local IR coordinates are X east, Y survey height and Z south, in metres. Ground inputs are pairs of vertices and triangle indices in that system. The paved footprint and marker centres use X,Z.

```python
from integrations import visual_chords

edits, report = visual_chords.plan(
    stage,
    rows,
    features,
    road,
    display,
    collision,
    markers_xz,
    marker_radius,
    obstacles=extra,
)
updated_rows = visual_chords.apply(stage, edits)
```

The plan leaves its input unchanged. Applying it modifies the given stage in memory and returns the paired roadside review. Save both together on a private copy. The edit is tied to the stage, selection, count and review bytes. Rerun registration, link checks and the full marker planner using the same height routine and apron exclusions, then verify the final combination in the engineering adapter. Any later planting pass requires a fresh control. An upcoming utility layout can contribute exclusions via `utility_exclusions(roots, parts, pole_radius)` before attaching the utility strips.

Only unflagged single-segment preview traces are candidates. Exclude manual edits, conflicts and linked anchors. Require the matching post owner at each support. Check the whole proposed line for paving, gate, fixture, furniture, other-run and post conflicts. Reject movement above 54 mm horizontally or 60 mm vertically. On both surfaces, split each original and proposed line at every intersected triangle edge. At equal fractions along the span, each strand must keep the lesser of its old clearance and 100 mm. Check the crossover at 100 mm as well. This catches narrow peaks between uniform samples. Incomplete or inconsistent ground coverage fails closed.

`uv run --frozen pytest -q tests/test_visual_chords.py` exercises clearance, altered registers, missing anchors, fixtures and utility spans. [Survey and guide credits](../DATA_SOURCES.md) apply to the control and derived observations. No game assets are included.

## Combined control

`integrations/chord_control.py` fits the selection to a separate, unplanted dry stage. Call `apply(target, survey, control, utility=use_poles)` after any coping and before attaching poles or plants. Pass the matching unplanted manifest as the control. The target must still match that control's stage, collision and roadside review. The dry marker plan, survey files, render surface and masks are checked against the archived preview. Enabling poles includes the approved pole and conductor footprints in the search and records the exact expected geometry.

Run `verify(folder, markers, survey)` after the final surfaces and markers exist. The wall check must verify the two linked registers when chords are present. Verify the original wall and review digests before cable changes and the complete new strip and review set afterward. Keep the collision mesh, material partition and replayed marker plan identical. A fixed copy of the original poses, templates, road and other stage metadata is checked separately. Only registered later layers may add instances.

On two Build 22 rehearsals the same cable changes passed with and without the 21 utility strips. Both gave the original 502 markers when the planner ran again. The rehearsal used the original registered surfaces. A fresh package must still pass the final surface guard. Exercise both layers with `uv run --frozen pytest -q tests/test_chord_control.py tests/test_visual_chords.py`.

## Moving inspection

A geometric projection of the Build 21 comparison used an 80° horizontal view, 1.32 m centre eye at 1,920 × 1,080 and 20 m/s. Sampling at 60 Hz gave 89,024 unobstructed full-span observations across 385 intervals. The 95th percentile bow removed was 2.12 pixels overall and 4.34 pixels within 3–10 m. On 127 of 768 visible directional approaches, the difference reached at least two pixels for 15 consecutive frames. Inspect the approach to Nagao from 437–470 m forward, then Kojiri from 3,699–3,683 m in reverse. The largest projected change is 9.76 pixels at 3,683.21 m on an inferred segment. Inspect the more distinct turn at the post near 3,970.01 m and again near 6,822.20 m. Native foliage, motion blur and antialiasing can change how visible those transitions are.
