# Skyline road study · 4.CE.001–006

Open the [moving comparison](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=civil&m=12030&pitch=-5&map=0&tolls=0)
or the [Milestone 4 workboard](http://127.0.0.1:8711/index.html#m/4/civil).
Build 43 is on the left of the split. Road study is on the right.
Both use one camera, the same light, road heights and terrain. The
[69 private morning captures](http://127.0.0.1:8711/drive-frames.html?run=morning43#51)
show the game. Their rounded HUD distances locate neighbourhoods only.
The two halves of the comparison are local WebGL previews.

| Camera | What to inspect |
| --- | --- |
| Straight and Edge lines | Compare the centre and both margins in the distance with frames 50–52 and 63. |
| Wall and Long wall | Check the [cap grades and two guarded footings](CIVIL_WALL.md) in motion. Median deviation from a short straight grade fell from 155 to 40 mm over 15 runs. Two excluded walls remain untouched. The [pale terrain study](http://127.0.0.1:8711/cutbank.html#34) addresses a separate problem. |
| Asphalt | Compare near-field chip size and the distance fade. The [procedural mix](CIVIL_ASPHALT.md) uses a documented 790 m resurfacing as a visual reference across the road. Extending it over both skylines is an estimate. |
| Kojiri and Stop sign | Inspect [two reconstructed sign faces](CIVIL_SIGNS.md) from the lane and side road. K4 has uncertain small lettering. K5 faces branch traffic. |
| 40 km/h | Follow the amber numerals in the correct direction. Ten forward and eight opposing placements passed the survey checks. Six candidates remain open. |
| Dashes and Hakone | Inspect the edges of the strokes. Also [approach the three new breaks](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=civil&m=3045&pitch=-6&map=0&tolls=0) on Hakone. |

## Why the paint wandered

The old centre follows the sampled road trace. Its position in each display
row comes from the distance to the right edge. Edge markings also depend on
the measured lateral offsets and clipping. Width alone does not decide
where to paint. Small local errors can move the stripes back and forth even
when the pavement height fits well.

At guide 10,400–10,700 m the Minami review found 582 weak photos, 352
centre alignment warnings and 149 stripe disagreements in 600 half-metre
samples. The central photo peak within 0.32 m of the trace exceeded
adjacent pavement by a median 6.13 RGB levels. The ratio of laser
intensity to the local pavement was 1.52. In the preceding and following
100 m those pairs were 6.89 and 1.74, then 1.18 and 1.05. The median
absolute central height residual stayed between 4 and 5 mm. Faint paint
and uncertain registration still compete as explanations. Keep all flags
and the local draft `.work/reviews/civil/minami.json` open. The study
leaves the survey, width, banking, guide and collision unchanged.

## Standard dimensions and local evidence

[MLIT's painted line table](https://www.mlit.go.jp/road/sign/kijyun/pdf/19741226kukakusenn.pdf#page=1)
gives a 20 cm single solid centre and a nominal 5 m stroke with 5 m gap
for a broken centre. The [Hakone Skyline operator's 2024 schedule, p. 3](https://siz-road.or.jp/cms/wp-content/uploads/2024/06/%E8%A8%AD%E8%A8%88%E6%9B%B8.pdf#page=3)
specifies 15 cm white edges, 20 cm solid yellow centre and 15 cm white
broken centre in the repair. These set target widths. Observations decide
where to put the breaks and colour. Exact repaint dates, legal restrictions
and present paint condition remain unknown.

* Keep the 233 archived gaps. [Three more](CIVIL_DASHES.md) have support
  in both photography and laser intensity. They add 10.90 m of visible
  pavement. Hold the other 19 isolated or paired candidates. Narrow the
  centre stroke only between neighbouring gaps at the supported pitch.
* The [colour check](../integrations/civil_amber.py) compares the warmest
  red peak near the trace against both lane samples at ±1.2 m. Check
  ground intensity separately within 0.15 m of the centre against the
  0.7–1.2 m flanks. In 264 windows of 10 m, including overlapping short
  tails, the weakest median excess of red over blue was 16 levels and
  the smallest intensity ratio was 1.84. Only the image informs colour.
  The eight selected yellow runs cover 2,585.02 guide metres after
  rounding inward to full rows. The receipt records each boundary.
  Short shadows, pigment and exact ends are interpreted.
* [Fit each stripe separately](../integrations/civil_lines.py) in plan.
  Penalise bending along the actual stripe and limit movement to the
  measured cross section. The smoothing length is 4.2 m. Limit offsets
  to 0.35 m before a final snap within 5 mm of a lattice vertex. Ease the
  edit over 16 m into protected areas. The existing Nagao multi-line
  geometry, junctions, toll channels, red panels, legends and terminal
  rows retain their cut positions. The fit reaches 12,079 m including
  transitions. All 16,990 retained rows of the 69,960-row source and the
  outer rim stay in place. The road partition pairs 1,340,004 internal
  edges exactly. Marking boundaries share the road vertices.

The table describes local lateral oscillation on the full-resolution
paths, outside the blends. Take five points 3 m apart, apply weights
`[1, −4, 6, −4, 1] / 6`, project onto the middle cross section and take
the absolute value. A straight line and a gently varying cubic give zero.
The measure highlights short reversals. It cannot establish geographic
accuracy or the motion of the compact mesh in the game.

| Stripe | Build 43 path, 95th percentile | Study path, 95th percentile | Largest lateral change |
| --- | ---: | ---: | ---: |
| Centre | 56.5 mm | 3.3 mm | 0.282 m |
| Right | 85.9 mm | 17.1 mm | 0.350 m |
| Left | 89.2 mm | 13.6 mm | 0.350 m |

## Local reproduction and handoff

Run from the project root with the private Build 43 archive, prepared
stage, registered surveys and local sign font described in the linked
notes. Keep raw inputs, the prepared stage, the demo and the export apart.

```powershell
.work/tools/uv.exe run --frozen python -m scripts.civil_study
.work/tools/uv.exe run --frozen python -m pytest -q
node --test "site/*.test.mjs"
```

[The generator](../scripts/civil_study.py) checks the Build 43 digest,
regenerates the visual partitions, fits the wall controls, checks the new
numerals against the revised paint and reloads the review GLB before
publishing its local receipt. The viewer validates the archive and hashes
the changes. Omit `study=civil` to load the ordinary preview.

* `site/generated/projects/skyline/civil` contains the private comparison.
  The trial adds 55,704 visible triangles, four mesh batches and three
  images relative to the Build 43 preview. The split view also keeps the
  old versions resident. These counts describe display geometry only.
* `build/skyline/civil/skyline-civil.glb` has 947,300 triangles and is
  38,941,728 bytes in this run. Keep the matching JSON for the origin,
  digests, data credits and evidence. The export includes road, wall and
  sign context only. Local review buffers use east, north, up in metres
  relative to the receipt's EPSG:6676 easting, northing and original
  survey elevation. GLB axes are local east, up, south. Numerals lift
  3 mm in that file only. WebGL uses depth bias and adds broad surface
  weathering. The standalone model does not reproduce the shader.
* For 4.CE.006 the lead owns native integration. Use the paired
  [wall controls](CIVIL_WALL.md) and [asphalt trial](CIVIL_ASPHALT.md)
  separately. The native asphalt experiment loses the existing tyre and
  crack masks. The road and paint replace a common partition, so swap
  them together and keep the warm flanks and vermilion. Give the yellow
  centre, the two sign faces and the numerals their own bindings. Check
  clearance, depth bias, normals, back faces, draw cost, package size,
  motion and wet lighting against the preserved build. No package,
  installation or in-game acceptance is part of the artist export.

[Source credits and licence record](../DATA_SOURCES.md). The private
drive frames and source imagery remain local.
