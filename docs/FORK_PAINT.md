# Reviewed breaks in edge markings

The Kojiri junction has two openings where the generated through road carried
solid white stripes across turning paths. The optional fork paint pass moves
65 existing visual triangles into the stage's existing tarmac section. The
road, collision, terrain, grates, kerbs and apron meshes are left intact.

## Why only two breaks

The [register](../routes/skyline.fork-paint.toml) records the two mobile
survey probes at guide station 4973 m. In the local tangent plane, U points
forward and V points left. Coordinates are metres in EPSG:6676, derived from
the guide using the apron review frame. They are neither geographic angles
nor arc distances on the final driving line. The IR keeps the original
survey elevation and uses east, up and south.

| Side | Reviewed U (m) | Visible 4 cm cells | Faint or bright white | Existing cap centres U (m) | Area (m²) | Faces |
| --- | --- | ---: | ---: | --- | ---: | ---: |
| Left | −4.00 to +4.00 | 746 | 0 | −2.952 to +3.243 | 0.931 | 25 |
| Right | −4.20 to +5.40 | 886 | 0 | −3.947 to +5.391 | 1.402 | 40 |

Each cell averages low mobile returns. The faint threshold requires all
three normalized RGB channels above 0.48. Worn paint, shadows and survey
age remain sources of uncertainty. The observations support removing the
current stripe only within these windows. Original edge confidence flags
remain in force.

The generator snaps **inward** to two transverse edges already in the
white mesh. An endpoint can remain up to 1.30 m inside the evidence
window. This preserves square ends and avoids cutting triangles. Every
selected corner must lie inside the rectangle. The result must be one
continuous strip with no holes and exactly two complete white-to-white
end edges. The original face positions must match the reviewed digest.

The current template gives every white face the same material. Line style
comes from the actual triangle pattern. A dashed run, branch or single-lane
centre interruption must stay intact. A discontinuity inside a proposed
cut fails the continuous-strip test. Do not remove the later Kojiri blocks
near guide stations 4980–4989 m. Their shape and spacing need separate
placement evidence.

## Integration and checks

The opt-in requires forward compact geometry with reviewed apron paving
and a single smooth tarmac style. It works with or without the separate
gutter material. [The Python adapter](../integrations/fork_paint.py)
generates `render/touge_fork_paint.json` after the display surface has
been finalized. Face numbers refer to the visual `RoadLine` primitive.
The WebGL preview uses the same index sets.

The private builder distinguishes white paint during the worn-edge pass,
which can trim 40 cm of tarmac. Switching the material too early would
change that trim. [The transfer](../integrations/TougeForkPaint.cs)
therefore records the selected corners after placement and winding,
waits for the edge cuts, then moves the original triangles to the existing
road section. It uses the road's UV projection, reuses exact matching
vertex attributes and checks every original paint corner before baking.
One tiny triangle in the B13 offline replay used the road's usual planar
UV fallback. The change requires no new material or triangle. Section
vertex record counts can change where the same point carries multiple UVs.

Both `TSD+` and `RoadLine` have smooth tarmac contact in this IR.
No collision primitive or contact label is reassigned. The standalone
verifier checks the original per-material physics counts separately from
the changed visual counts.

```powershell
uv run --frozen pytest -q tests/test_fork_paint.py
uv run --frozen python integrations/fork_paint.py PREPARED REPORT
```

Use a prepared folder and the matching opted-in private report. The verifier
recomputes the reviewed mask and rejects a control report or stale mesh.
For another road, review new windows, register its own guide, direction,
frame and local face digests, and compare against its own control.

## Offline evidence

* The B11 mask left all 1,234,923 paired road edges and every ordered
  triangle triplet intact. The maximum pre-existing visual-to-collision
  difference over the selected faces was 0.744 mm.
* A B11 sweep sampled six illustrative vehicle paths in 5 cm increments
  across 12 m. It used track and wheelbase pairs of 1.60 and 2.50 m,
  1.75 and 2.85 m, each at lateral offsets of −0.4, 0 and +0.4 m.
  All 5,784 wheel probes hit the physical road. Reassignment changed
  visual heights by 0 mm at every probe. This is a geometric test only.
* The B13 offline helper replay used the prepared road, apron and gutter
  masks, existing placement and road UV settings with placeholder ground
  materials. It checked 727,737 white corners, moved 65 faces and changed
  road and paint record counts by +7 and −61. Final contrast and the
  junction's legibility at speed remain untested in the game.

Shizuoka Prefecture, Virtual Shizuoka MMS Ground 08MF8048 via AIGID,
processed by Touge under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
See [data sources](../DATA_SOURCES.md) and [mobile coverage](MMS.md).
