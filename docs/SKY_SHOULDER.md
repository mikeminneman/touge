# Skyline shoulder material preview

The visible light brown strip at timed 8,968 m is the grass verge in the Detailed V9 viewer. It has a material discontinuity at the mixed ground above it. The optional study changes only the four material bytes on selected verge vertices, keeps the original buffer and uses existing world-space textures. It grants no new plant placements. Collision, surface physics, heights, UVs, all road assets, registrations and warnings stay unchanged.

## Diagnosis

The right-hand reference in `.work/skyline/lab/cardedge1/1-8968.png` uses yaw +32°, pitch −8°, 81° horizontal field of view, lateral −1.45 m and eye height 1.4 m. Timed 8,968 m is guide 9,218.31 m. At column 470 in the 1002 × 564 image, projecting the original opaque surfaces gives this sequence, counting from zero.

| Rows | Material | Observation |
| --- | --- | --- |
| through 246 | 1 mixed ground | Nonzero soil, forest and rock weights |
| 247–271 | 12 grass verge | Median triangle slope 27.1°, median image RGB 119, 105, 70 |
| 272–279 | 11 paved edge | Separate asphalt slot |
| 280–292 | 2 road | Original deck |
| 293–295 | 6 paint | Original marking |

The same strip flattens to about 1.4° at column 980. On the right, 351 ground samples between timed 8,960 and 9,005 m landed on slot 12 at offsets 0.075–0.675 m outside the registered deck. Direct FY19 class-2 fits within 0.85 m put median survey slope at 15.5° against 14.2° on the mesh. Display minus local fit was +2 mm at the median and −29 to +28 mm between the 10th and 90th percentiles. All 299 left and 351 right samples passed the [local support checks](../integrations/sky_verge_material.py). Only four right samples passed the stronger raised-return indicator. The 08MF9130 aerial gave median right RGB 162, 149, 138 against 159, 147, 137 on adjoining mixed terrain. These observations support a continuous surface response. They cannot identify stone fraction, species, pavement composition or the present extent of a surfaced pull-off.

All 182,758 slot 12 rows in 143 cells had zero material bytes. All 65,421 distinct exact joins to slot 1 had RGBA 89, 89, 255, 89 on the mixed side. The [shader](../site/growth-shaders.mjs) uses R for soil, G for leaf mixture and A for rock. A zero value starts at 76% dry straw and 24% leaf with no soil or rock. The independent half-metre field can tint that but has median red zero on both sampled strips. Blue is unused by this shader.

## Limits and decisions

The survey and material rule are separate. [Survey code](../integrations/sky_shoulder_survey.py) reads the registered 1 m FY19 class-2 plane grid plus 56 georeferenced aerial sheets. The route screen uses the containing metre and its fitted neighbours. The denser 0.85 m local check above is a separate diagnostic. Local east, north, up are in metres in B43 frame `a4d5ebe7fbf8424ccc68`. Add (43072.8238889594, −82134.17447920142, 907.9273217012517) for EPSG:6676 east, north and original LAS height. Distances in the audit follow the timed drive, with left positive.

* Require a valid plane, at least three class-2 samples in the containing metre, RMS below 0.10 m and absolute height residual below 0.16 m. Reject missing, very dark or clipped imagery. The thresholds are review choices.
* Hold the six existing verge reserves, timed 57 m and below, 13,596 m and above, junctions with dirt or rock verge, and all positions shared with cells `-1_-10`, `0_-10`, `25_-66` covering the wall options. One collapsed triangle near 12,564.6 m stays untouched. Every corner of a disallowed face is held in every cell.
* Keep the original [civil masks](../integrations/sky_verge.py) including turnout, building, service, post, rail, kerb, paint and gutter. Use a 2 m guard at event, gantry and parking and 0.04 m at other protected features. Slots 2 and 11 keep all original bytes. The test for the adjoining paved edge uses the actual displayed float32 faces. The older horizontal exclusion projection produces 0.146 m² in summed edge slivers over the route. Rechecking directly against the V9 slot 11 triangles gave 105,356 intersecting pairs and zero positive-area overlap. The overlay never modifies a planting or clearance mask.
* The [blend](../integrations/sky_shoulder_blend.py) needs paired whole edges with slot 1, at least 1.2 m of seam per connected eligible patch and at most 1.5 m travel on the verge mesh from a donor. It fades within 0.78 m of held vertices. At full strength the shared rim matches slot 1 byte for byte. The inside becomes a drier mix with more soil and less leaf, varied by broad aerial brightness, slope and a small original world-space pattern. No photographic texture is transferred.

## Extent and replay

The packet covers 43,085 distinct points, 50,020 rows in 119 cells, 50,294 triangles and 3,935.10 m² of affected triangle footprint. Of 17,648.49 m of shared edges summed across both sides, 4,862.84 m match exactly, 1,304.85 m blend partially and 11,480.79 m remain unchanged. The length-weighted mean absolute difference across R, G and A falls from 89 to 8.69 bytes on treated joins. This measures input continuity. Lighting, normals and texture filtering can still reveal a join.

All 80 right verge vertices at 8,968–8,980 m receive at least 89% blend. The turnout hold starts to affect the strip near 8,980.55 m. For other comparisons try 600 m left, 4,600 m right or 12,400 m right. The left cut at 5,700 m and the 13,065 m terrace stay unchanged. Review `audit.json` for per-side 50 m bins, overlapping rejection counts and material evidence. Edge length belongs to its first sorted endpoint. Totals count each shared edge once.

The [generator](../integrations/sky_shoulder.py) and [client helper](../site/sky-shoulder.mjs) use a private `.work/skyline/lab/shoulder/` folder. Only the index and compressed packet are required by the local viewer. Verify the registered index, load the packet through the existing SHA-checked loader, then use `shoulderMap(index,buffer,originalV9)`. The returned function exposes `.ids` and `.copy(vertices,record)`. Use the latter on unpacked data to get a separate alternate array or null. The in-place call is for disposable private copies only. Bind the original on control selection. No additional sampler or replacement geometry is needed.

| Private file | SHA-256 |
| --- | --- |
| support.npz | `1d24a7d061f571b26dabda836c551c897113f07177c7b00eaeae20de21ffba2d` |
| index.json | `6de2e16175a618a2b813a2eb8948c87e123a1fbad41af3ee650c1380a8f53c58` |
| Deflated .bin named for its digest | `3d07e41fb526eedbe2479ccfc4379dff17d5e563e5b46fc5d8feb0b486c9e02d` |
| audit.json | `c4fe8807a25b47e8109bda0e3bd05e09210fd55cbac6441246d8446d7c008563` |

Each 16-byte sidecar record stores three little-endian float32 XYZ coordinates and four bytes in shader order. It deduplicates exact positions across cell boundaries and never snaps nearby points. The 485,700-byte packet expands to 689,360 bytes. CRCs verify the complete original and alternate slot 12 sequences before copying. Geometry options use their own source file identities.

```powershell
.work/tools/uv.exe run --frozen python -B -m integrations.sky_shoulder --remeasure
.work/tools/uv.exe run --frozen python -B -m integrations.sky_shoulder --verify
.work/tools/uv.exe run --frozen pytest -q tests/test_sky_shoulder.py
$env:TOUGE_SHOULDER_REPLAY = '.work/skyline/lab/shoulder'
node --test site/sky-shoulder.test.mjs
```

Credits follow [DATA_SOURCES.md](../DATA_SOURCES.md). Shizuoka Prefecture VIRTUAL SHIZUOKA FY2019 LP Ground and Ortho via AIGID, processed by Touge under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). 出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）を加工して作成。 Route data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
