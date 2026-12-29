# Reviewed paint on the toll and junction aprons

This optional [adapter](../integrations/approach_paint.py) handles markings
entirely inside the finished paved apron. It cuts the original display faces
on their planes and assigns the white children to the existing road paint
material. Each triangle has one owner. There is no extra sheet of paint,
new material slot, wheel contact, AI path or drivable branch.

## What to inspect

Distances are guide metres from Nagao. The anchors in the
[review register](../routes/skyline.approach-paint.toml) define the local
coordinate frames. They differ from the positions of individual markings.

| Location | Guide interval | Evidence and limits |
| --- | ---: | --- |
| Hakone toll approach | 690–715 m | Twelve diagonal hatch interiors. The two clipped outer ends are omitted. Width and endpoints are estimated. |
| Hakone toll approach | 700–705 m | Hatches 06 and 07 remain **provisional**. Each has just one bright orthophoto sample. Both LP strips support each band. |
| Kojiri branch | 4,973–4,974 m | A mobile-survey arrow lies inside the [branch pavement](BRANCH_APRON.md). Check the small hole in its silhouette. |
| Kojiri opposite approach | 4,981–4,987 m | Two arrows on the far side. The nearer one has two pieces separated by a worn gap. |

Inspect the near toll from roughly 675 m. Check Kojiri from both directions,
including a side view towards the lake road. The second toll at Hakone Pass,
lettering, uncertain paint fragments, islands and through-road markings are
outside this review. Keep them separate from this selection.

## Evidence and limits

The [source register](../DATA_SOURCES.md) covers
[Virtual Shizuoka FY2019](https://registry.opendata.aws/virtual_shizuoka/),
Shizuoka Prefecture via AIGID, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Touge processed LP Ground and Ortho sheets 08MF7057 and 08MF8048 and
MMS Ground 08MF8048. The guide credits
[OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
The register stores derived observations and archive identities only.

Use EPSG:6676 east then north in metres. At each anchor, take the guide
tangent as positive **u** and the left normal as positive **v**. This is a
rigid frame. Convert each outline to projected coordinates before subtracting
the stage origin. The local display coordinates are east, up, south. All
heights come from the existing triangle plane in the original vertical
reference. A polygon part has an exterior ring followed by any interior rings.

* At 749 m, the toll bands follow LP intensity peaks near a slope of
  0.97 m in u per metre in v. The fitted bands are 29 cm wide with a
  conservative 33 cm setback in v from the estimated ends. Check LP Ground
  class 2 returns above intensity 1,300 within the outline on source IDs 141
  and 142. Each must have at least three. Hatches 06 and 07 have respectively
  4 + 4 and 3 + 3. The two strips are passes from one survey campaign.
* The photo check uses a 20 cm tangent grid with cell centres offset 10 cm.
  For each band, let c be its u coordinate at v = −3.36 m. The sample window
  is within 24 cm in u of `c + 0.97 * (v + 3.36) + 0.33`. The 33 cm
  adjustment accommodates apparent local photo displacement only. It never
  moves geometry. Put `t = (c + 60) / 26` and restrict v to
  `−5 + 0.73t + 0.20` through `−1.9 + 0.35t − 0.65`. Count mean RGB above
  183 on a 0–255 scale. Fewer than five bright samples keeps the provisional
  flag. Repeated samples can address the same source pixel.
* At 4,973 m, examine 4 cm MMS cells starting at (−16, −18) in local metres.
  The local ground slice uses returns within 45 mm of the cell minimum
  between 849.12 and 850.38 m. The worn silhouette uses at least two
  returns and a minimum mean RGB channel over 0.48 on a 0–1 scale.
  Join sub-cell gaps with a 25 mm buffer and inverse buffer. Ignore parts
  smaller than 0.008 m² and simplify to 25 mm. Count cells inside the
  registered outline with three or more returns. The stronger
  colour threshold of 0.62 passes 406 of 581, 421 of 632 and 896 of
  1,127 cells, respectively, in register order. This second threshold uses
  the same mobile survey. The airborne intensity check is separate.

The photo, mobile and per-strip figures are **review observations**. Ordinary
generation checks the registered survey frame and source identities in the
apron metadata. It re-counts the combined class 2 and bright LP returns per
outline from `junctions/cloud.npz`. The crop has no source IDs. Revisit the
original archives for a fresh per-strip, colour or shape assessment.
Do not carry these heights, thresholds or photo displacement into another
road without independent review.

## Repeatable generation

Use the locked environment and a fresh private prepared stage. First finish
the compact surface, apron review, branch continuation and gutter partition.
Add `-ApproachPaint` to that package recipe or set `approach_paint = true`
in its options table. It requires `-BranchApron` and `-Gutters` with their
normal prerequisites. Omission keeps the previous pipeline.
Any fork, centre dash and flank patches must run before this final adapter.
Keep every earlier verification step. For a Python caller, `stage_dir` and
`folder` are the prepared stage and processed survey directories as Paths.

```python
from integrations import approach_paint

info = approach_paint.prepare(stage_dir, folder)
approach_paint.patch(private_visuals_cs, info)
# After the private builder and earlier product checks
audit = approach_paint.verify(stage_dir, report)
```

Generation writes only `render/touge_approach_surface.glb` and
`render/touge_approach_paint.json` in the prepared stage. The patch accepts
a disposable private builder only. It keeps the original road and gutter
inputs locked, waits for the existing white transfers, then adds the apron
white faces to the same native paint section before UV projection. With
flanks active the append precedes the flank constructor's corner snapshot
so its final wrap check covers the enlarged white stream.

For a web preview, call `read_surface(stage_dir)` to obtain the vertices,
full terrain faces, final apron IDs, gutter IDs and approach paint IDs. Exclude
**all three** ID sets from grass. Render the white IDs in a separate visible
layer sharing the existing white material. Retain the original transferred
road paint separately.

Every replay checks the same registration, the affected parent positions
and winding, at least 5 cm of apron clearance, preserved gaps and holes,
and a complete TIN with the road perimeter attached. It reproduces the full
GLB and compares the hash, including the untouched road and paint buffers.
Verification also checks affected triangles after the builder's float32
centimetre placement, the final native paint count and original baked counts.

The B20 isolated trial split 196 parent faces. It retained all 34,002 road
attachment edges and 305 gutter faces. The minimum outline clearance was
55.46 mm. The maximum plane discrepancy was 0.033 mm. It added 570 vertices
and 1,140 triangles for 14.64 m² of paint. With the B20 transfer active the
expected section counts are as follows.

| Count | Calculation |
| --- | ---: |
| Source apron mask | 50,452 |
| Final apron | 50,452 + 1,140 − 576 = 51,016 |
| Final white | 242,579 − 697 + 576 = 242,458 |

`touge_apron_triangles` describes the original mask.
`touge_approach_paint.output_apron` and `.output_paint` describe the final
sections. Only `added_triangles` increases the total. These figures describe
an offline geometry replay. They do not establish in-game visibility.

For another route, start with registered guide, apron, island, branch and
gutter inputs. Review only supported polygons and record their uncertainty.
Pin the affected parent geometry in lexicographic XYZ order using the three
original float32 vertices of each triangle, preserving its winding. Recompute
the local evidence and face counts before approving new settings. A mismatch
stops generation. Unreviewed routes should omit the adapter.

```powershell
.work/tools/uv.exe run --frozen pytest -q tests/test_approach_paint.py
```
