# Nagao centre markings

The optional renderer divides the visible tarmac into triangles for the existing road and two possible warm-coloured bands. The white paint, terrain, collision, warnings and timing stay intact. The longer trial contains inferred geometry. The default build adds no bands.

## Add the material to a private build

Make a dry build with the intended stage options, including `-Package -CompactSurface -Aprons`, and preserve its `paths.json`. Rerun those options with `-FlankReference <dry-job>/paths.json` to select the extended trial, or add `-FlankTrial core` for the short crop. A private report JSON also works. The job manifest permits extra checks against its prepared stage and collision. Pass the reference explicitly for each new run. A build already containing the flank material cannot serve as a dry control.

If the next pass adds native ground cover, keep the original reference. The checker verifies the planting snapshot, survey frame, collision and compact, apron and gutter hashes. It reconstructs the dry fork and dash register hashes by substituting only the original stage digest and the corresponding nested fork digest. Every face ID, observation and setting must still match. The renderer then binds to the new planted register. Changes to the visual surface, placement or earlier road materials require a fresh dry control.

The preparation step writes `render/touge_flank.bin`, `.json` and `.dds` to the disposable private stage. The sparse binary carries only affected corner triples, replacement triangles and interpolation data. The 128 × 128 BC1 texture is original muted ochre grain with sparse, darker flecks. One new non-colliding section named `terrain:lining_touge_flank` uses `MI_touge_flank`. Package review checks its registered mip chain and material slot. The browser uses a flat approximation on the same assigned triangles. Local history identifies which trial was reviewed.

The C# adapter runs after road UV generation, edge trimming and the combined white-line transfer. It requires an exact match for each ordered triangle in placed coordinates. It reuses old corners, interpolates the existing surface normals and four UV channels, preserves true UV seams, and removes retired asphalt records. The checker rejects inverted and near-vertical faces. It also checks all road, band and white corners again after service-park processing and UV wrapping. Final road and total triangle counts must reconcile with the dry build.

For a completed package, run `uv run --frozen python integrations/flank_builder.py PREPARED REPORT` to recheck the transfer. Use `uv run --frozen pytest -q tests/test_flank_builder.py tests/test_flank_paint.py` for synthetic guard tests without private inputs.

## What the survey shows

The clock starts at guide 249.86 m in this forward stage. Elapsed distances below use the gate distances, interpolated along the surveyed guide. The guide uses projected easting and northing in EPSG:6676. Positive lateral offsets face the driver's left.

| Guide metres | Approximate elapsed metres | Evidence |
| --- | --- | --- |
| 75–100 | −175 to −150 | One bright return near the middle, with warm aerial colour. |
| 102–103 | −148 to −147 | Aerial colour changes at 102.2 and 102.6 m on the two flanks. LP intensity increases near 102.8 m on each. |
| 103–220 | −147 to −30 | Three peaks in each of six 15–22 m windows in both flight strips. Peak positions vary. The middle is warmer here than at the start. |
| 220–340 | −30 to +90 | Both flight strips resolve three peaks. Aerial samples show a near-neutral middle and warmer outer bands. The trial preserves the existing white centre. |
| 340–429 | +90 to +179 | The aerial photo still shows warm flanks. The LP profiles do not determine their individual widths or offsets reliably. |
| 429–431 | +179 to +181 | Warm colour drops at 430.0 and 430.2 m. LP changes at approximately 429.0 and 430.8 m. Treat the interval as uncertain. |
| 433.6 onward | +183 onward | The first clearly separated bright dash lacks the warm fringe. This study makes no changes to dashes. |

The comparison uses Virtual Shizuoka FY2019 LP Ground and Ortho 08MF7047. Ground returns within 12 cm of the fitted road were grouped by point source ID. Each profile is relative to nearby pavement. The 20 cm aerial pixel centres were aligned to the brightest local centre response for colour sampling only. Their apparent lateral shift was about −55 cm at guide 250–280 m and −3 cm at 310–340 m. No road coordinates moved.

At guide 250–340 m, a three-band model with 46 mm Gaussian blur gave mean absolute errors of 0.415 and 0.451 on 238 and 317 held-out returns from flight strips 140 and 141. One broad band gave 0.652 and 0.623, two bands 0.581 and 0.559. Errors are fractions of the local pavement intensity. The fitted middle width was 17–18 cm and the flanks 11–15 cm. Blur assumptions influence these estimates. The two flight strips belong to the same survey and provide no independent mobile validation.

At guide 250–280 m the median RGB increases above pavement were approximately (64, 38, 17) on the right, (88, 80, 75) in the middle and (60, 40, 26) on the left. Red and green dominate blue on both flanks. A muted amber is plausible. Exact pigment, wear, narrow gaps and present-day condition remain unknown. Keep the shoulder stripes under review. In the 240–260 m window the right, middle and left intensity ratios were about 1.12, 3.52 and 1.33. Weak edge response alone is insufficient evidence to remove white paint.

### Separate observations before the clock

Twenty-one reddish transverse bars in the opposing lane have centres near guide 195.25–245.85 m, about 54 to 4 m before the clock. Median pitch is 2.5 m and the apparent length along the road is about 0.5 m. They carry no measured height here. Earlier approach arrows, lane guidance and lettering shapes around guide 3–72 m require a separate review. Neither trial includes those features.

## Reproduce a trial

Use an existing forward prepared stage with a verified compact apron surface, optionally with gutters, and its corresponding private build report. Run from the repository root. Absolute paths work from a private builder directory with the project's locked Python environment.

```powershell
uv run --frozen python integrations/flank_paint.py $prepared data/processed/skyline $scratch --report $report --trial core
uv run --frozen python integrations/flank_paint.py $prepared data/processed/skyline $scratch --report $report --trial core --check
uv run --frozen pytest -q tests/test_flank_paint.py
```

Use `--trial extended` for the alternative. Choose one trial at a time. Both touch the same faces. Their limits are in [the register](../routes/skyline.flank-paint.toml). The core crop deliberately stops where evidence weakens. Its endpoints are artificial. The extended trial uses a constant offset of ±27.5 cm and 13 cm width even through the uncertain tail.

| B16 visual change | Core, guide 220–340 | Extended, guide 102–430 |
| --- | ---: | ---: |
| Flagged guide samples, all retained | 200 of 241 | 556 of 657 |
| Original tarmac triangles split | 818 | 2,704 |
| Extra vertices | 2,140 | 7,026 |
| Net extra triangles | 4,280 | 14,052 |
| Triangles assigned to the new material | 2,160 | 7,188 |
| Plan area | 31.20 m² | 84.97 m² |
| Minimum clearance to existing paint | 10.55 cm | 10.52 cm |
| Maximum height change from original face plane | 0.032 mm | 0.032 mm |
| Paired road edges including white paint | 1,241,343 | 1,256,001 |
| Open interior edges | 0 | 0 |
| Smallest placed triangle in plan | 1.509 mm² | 0.0107 mm² |

The JSON records hashes of the source stage, collision, display mesh, report, register and complete road flag array. Replay rebuilds the patch and compares every stored array. The NPZ contains the original tarmac indices to replace, their replacement faces, appended faces, appended points and final tarmac face IDs for the two bands. IR coordinates use east and south from the stage origin with absolute survey height in the middle. Apply the replacement and append steps to a copy of the registered TSD+ primitive before selecting the new material. All other indices keep their original meaning.

## Why split faces

No whole tarmac face falls completely within either core band. A majority vote would recover only 1.36 m² and spill 0.69 m². Mapping all touched triangles to an atlas would replace 86.61 m² of surrounding pavement as well. The pinned material writer lacks a separate pigment mask over the existing game asphalt. A custom shader could change this calculation.

The solver splits each face on its own plane. Only the inferred mask outline is simplified, within 0.5 mm. The unsimplified outline created one inverted tarmac triangle after placement. Every run checks the original directed perimeter, full interior pairing, two uninterrupted regions, coverage versus the registered masks, and distance to the original white triangles. It also checks the plan bounds, vertex uniqueness, winding and height lookup in the builder's float32 centimetres. The extended trial's smallest placed face has a plan determinant of 0.000214 cm² against a 0.000001 cm² lookup threshold. The minimum normal up component across all affected faces was 0.948 against a 0.3 threshold. Recheck every placement and material pass.

The separate C# replay on the B19 guarded terrain matched all 2,704 extended parents after edge cuts and the earlier 697 white-face transfers. It preserved 241,882 white triangles and changed the final tarmac from 573,215 to 580,079 triangles. The new section held 7,188 triangles and 7,109 vertex records. The asphalt needed 7,044 new records, including 18 for UV seams, and retired 84 old records. The replay used a simplified grass classification for road edge processing. It checked the actual service-park pad and UV wrapping. Moved source parents and a post-wrap vertex edit both failed verification. This test provides no in-game appearance or drive certification.

Derived measurements from Shizuoka Prefecture, Virtual Shizuoka FY2019 via AIGID, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), processed by Touge. Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
