# Skyline verge materials

Local, optional colour treatment on the V9 Detailed comparison `bceeb93f22d4a11d`. The road, terrain mesh, driver contact, event positions, planting and all warning flags stay fixed. The lead owns viewer integration. No game trial was conducted.

## What survives at the two approaches

[Start](http://127.0.0.1:8711/growth.html?m=0&yaw=0&pitch=-4&mode=after&ref=v9&fields=1&woods=1&paving=1&verge=1) · [Hakone](http://127.0.0.1:8711/growth.html?m=483&yaw=0&pitch=-4&mode=after&ref=v9&fields=1&woods=1&paving=1&verge=1)

| Surface | Nagao | Hakone |
| --- | ---: | ---: |
| Ground with a nonzero material weight | 360.24 m² | 564.06 m² |
| Neutral tonal variation | 137.32 m² | 414.00 m² |
| Directional dry grass detail | 222.92 m² | 150.06 m² |
| 95th percentile absolute LP to surface height difference | 10.5 cm | 12.3 cm |
| Left view samples in window, 491 × 277 camera | 20,417 | 30,107 |
| Mask hits before distance fade | 1,387 | 17,245 |

**Nagao remains a review exception inside the −15 to +55 m legacy reserve.** There is still an unresolved hollow and possible crossing around timed 21 m. Of 2,377 low returns, 70 lie left of the route and 36 are deep on strips 140 and 141. The screen protects every approach-to-return segment in plan view. At all 144,096 pixel corners the minima are 1.85146 m from the approach hull, 5.10648 m from a low point and 6.10934 m from the warning station. Required minima are 1.85, 4.05 and 6.05 m. The nearest event footprint remains 2.004 m away. This prevents an edit to most of the bare area seen straight ahead. Keep its original colour and elevation. Preserve the alert when the surface trial is enabled.

**Hakone has a service strip below a cut bank.** At 19–21 m forward and 2–4 m left of guide 715 m the median absolute ground error is about 1 cm and the median local RMS about 2 cm. The aerial image shows grey-brown ground and the median low and middle return counts are both zero. Here neutral fine grit can modulate the existing colour. The inferred turnout gets 83.29 m² of this treatment, no grass or new asphalt. The roof edge, vehicles, equipment pad, poles, kerbs, plaza and through lane remain clear. On steeper ground some display triangles depart from the laser surface by tens of centimetres. Those areas stay out.

## Evidence and registration

The two windows cover 229,300 sample centres. Coordinates are B43 local east, north and up in metres. Subtract (43072.8238889594, −82134.17447920142, 907.9273217012517) from projected EPSG:6676 east, north and original LAS height. No correction to the vertical reference. The V9 archive supplies the displayed triangles, BGRA weights, route, 0.5 m bilinear field and separate 10 cm parking grids. Source archives are verified against the FY2019 register. Nagao uses `08MF7047`, Hakone uses `08MF7057` and `08MF7058`. The 20 cm aerial reference helps identify surface colour and obstructions. It cannot establish individual grass blades, milling or mowing patterns.

- Fit a class 2 plane from up to 32 samples within 0.85 m. Require at least nine across three quadrants, one within 0.42 m, a well-conditioned fit, RMS below 9 cm, height mismatch below 16 cm and a bounded gradient difference. Retain only unique intersections on slots 1 and 12.
- Use the aerial colour and neighbouring class 1 returns to qualify a procedural grass texture. At least two returns must be 0.075–0.75 m above the plane and at least six between 0.075 and 4 m within 0.78 m. Grass requires slope below 44% and no turnout hold. Neutral grain has its own fit and colour tests. Both classes use inward edge fading and omit isolated groups under 24 samples.
- Protect hard civil features, paths, rails, all parking and the aerial keep-outs. Preserve a 2 m margin around events, gantries and the Lake View transfer. Check the full square against the actual terrain footprint and the distance to the nearest civil features independently of centre tests. The original [plant limits](GROWTH_LIMITS.md) remain the sole authority for planting. No visibility or contact exception is added.

## Display and diagnostics

Use `.work/skyline/lab/verge/verge.json` with `verge.r8`. The register SHA-256 is `c451bc1f72edf91ab69723471f5a8153d8329f6e76133d4308564050971d5bd7`. The texture SHA-256 is `984d8b7c21dce81e284f3141f692ecbabcfef51700b1d2d5da8cc6d8253353d5`. The 540 × 1264 R8 atlas takes 682,560 bytes raw and 79,403 compressed. On terrain only, compute `floor((EN − origin_xy) / 0.1)`, check local bounds and add `offset_px`. Origins are the lower-left outer corner, row zero south. Fetch a single nearest byte with no wrap or mips. Zero preserves the base. 1–127 weights neutral grain, 129–255 weights directional tips. Divide the low seven bits by 127. Reject 128. Apply after field colouring and before contact shade and the parking override.

| First test at 1002 × 564 | Nagao | Hakone |
| --- | ---: | ---: |
| Terrain samples with a nonzero mask anywhere in view | 10,730 | 82,713 |
| Within the 36 m shader fade | 1,984 | 81,827 |
| Median surface distance per pixel | 0.363 m | 0.021 m |
| Samples retaining medium detail | 362 | 74,679 |
| Samples retaining fine detail | 0 | 54,468 |
| Estimated base modulation above 1% | 468 | 66,529 |
| Lead's changed output pixels with the distance study enabled | 283 | 71,597 |

The first table counts unshaded mask hits within the left 48% below the top 40% of the image, restricted to the two windows. The second uses the whole frame. CPU rays include opaque terrain and civil geometry. They omit foliage occlusion, shadows, labels and image quantisation. The shader model measures multiplicative colour variation before highlights and lighting. Its estimate and the final count measure different things. At Nagao all in-range hits project to rows 251–313, at least 10.73 m from the camera. The nearest ground in front remains unchanged. A future comparison could test broad, broken tonal variations on the already accepted pixels. Increasing blade frequency would be lost at the grazing angle.

## Low banks at timed 5.70 and 8.34 km

These two controls test the existing continuous colour field independently of the frozen verge atlas. The matched Leaf01 comparisons use 982 × 552 cameras at guide 5943.746 m and 8592.077 m with yaw and pitch of −16°, −6° and 0°, −3° respectively. The halves of each pair share a camera. The analysis samples terrain rays at half resolution before foliage and HUD occlusion. It limits the foreground to columns below 230 and rows 105–259 in the 491 × 276 frame and coordinates −4 to 46 m forward, 1 to 18 m left. The comparison uses FY2019 LP and 20 cm ortho sheets 08MF8069, 08MF9110 and 08MF9111. See the local `bank-views.png` and `verge-views.png` beside the receipts.

Both tan faces use slot 1 behind a narrow slot 12 grass toe. No sampled face in the foreground band below uses rock slots 5 or 14 or dirt slot 13. At 5.70 km the median triangle angle 0.4–0.8 m from pavement is 51.48° against 27.24° for the interpolated shading normal. Only 7.6% match local ground. At 8.34 km in the 1.2–1.8 m band these figures are 61.44°, 49.78° and 58.4%. Keep the trimmed shape. An incline, high returns, surface colour or a shader class cannot establish exposed rock.

| Foreground 0.8–2.5 m from pavement | 5.70 km | 8.34 km |
| --- | ---: | ---: |
| Mixed surface samples | 17,481 | 19,543 |
| Triangle angle at least 55° | 11.24% | 54.43% |
| Median red field value | 0.833 | 0.954 |
| Median current weight before distance fade | 0.000 | 0.080 |
| Median candidate weight | 0.148 | 0.339 |

Matching requires nine ground returns inside 0.85 m in at least three quadrants, nearest below 0.42 m, determinant above 0.03, RMS below 0.10 m, elevation difference below 0.16 m and slope magnitude within 15°. It does not establish agreement in downslope direction. There are 285 and 137 existing plants, including 218 and 105 mats, in the first 27 m forward, 1–18 m left and under 2.5 m from pavement. For a tentative 0.175 m radius, require this match, at least two low and six total elevated returns, slope below 55°, over 0.995 m from pavement, over 0.20 m from hard surfaces and over 0.24 m from roots. Among 10 cm grid sites, 784 and 63 pass before accounting for low vegetation bounds. **Zero** clear the existing low bounds in either the normal or optional population. These conservative envelopes exceed individual blade footprints. They screen out more planting without claiming complete visual coverage.

### Proposed colour response

Retain blade weights and add a muted earth or litter tint only. Use mixed terrain with a positive registered field signal. Preserve the zero values where civil margins already trim the field. Let `s` be the sampled field red channel, `q` the existing material shares and `n` the interpolated normal. The analysis compares weights before distance fade.

```text
old   = 1 - smoothstep(0.08, 0.60, max(q.r, q.a))
face  = smoothstep(0.075, 0.24, 1 - abs(normalize(n).z))
stone = 1 - smoothstep(0.34, 0.62, q.a)
bank  = 0.34 * face * stone * smoothstep(0.14, 0.60, s)
tint  = mix(old, max(old, bank), reserveFade) * s * (2 - s)
```

The initial rule outside both local windows and the start reserve affected 220,187 sites, including three within 2 m of events and 38 within 2 m of gantries. Use all six closed local east,north rectangles in `sky_verge_route.RESERVES`. Set `reserveFade` to smoothstep from zero to 3 m of Euclidean distance outside their union. The replay checks the entire two original windows and plaza bounds as well as 2 m around all event, gantry and parking polygons. This includes the Lake View parking proposal.

Of 875,677 V9 sites, 861,482 resolve to unique mixed or grass terrain. With reserves, 219,320 show increased colour weight including 213,347 above 0.01 gain. Zero changes on slot 12 or within the three protected 2 m margins. Minimum hard and pavement distances are 0.377 m and 0.448 m. This samples sites, not every fragment. 15,227 changed sites lack a direct height match within 0.265 m. These results support a procedural colour trial only. No inferred rock, new material masks, geometry or plant permissions follow from this test.

## Techniques from game development

- Ubisoft layers a road spline and markings over ground detail and orients material textures in world space. Preserve this order locally. Let the measured road, gutter, kerb and paint win at every transition. World coordinates prevent a repeating phase change at cell boundaries. [Terrain Rendering in Far Cry 5](https://media.gdcvault.com/gdc2018/presentations/TerrainRenderingFarCry5.pdf#page=80)
- DICE describes terrain masks and shader composition, including the limitations of height and slope rules in isolation. Use the sparse atlas to constrain a small number of procedural signals. Preserve the distinction between a rendered surface, a planting permission and a collision material. [Terrain Rendering in Frostbite](https://media.contentapi.ea.com/content/dam/eacom/frostbite/files/chapter5-andersson-terrain-rendering-in-frostbite.pdf#page=9)
- Guerrilla demonstrates procedural placement that responds to changing artist-defined roads. Here the equivalent is to revalidate exclusion footprints when terrain or road registration changes. Automatic population of the unverified hollow would be inappropriate. [GPU-Based Procedural Placement in Horizon Zero Dawn](https://www.guerrilla-games.com/read/gpu-based-procedural-placement-in-horizon-zero-dawn)

## Local replay

Bank replay also needs the private Leaf01 camera report and frames. Use a fresh name such as `bank2` to repeat the extraction. Compare the two resulting archives to `sky_verge_material.PINS`. For read-only repeats of the analysis call `sky_verge_material.replay()` and `sky_verge_route.survey()` against the pinned `bank` directory. Their receipts are `bank/audit.json` and `bank/guarded.json`.

Use the archived V9 index, the matching immutable local packets, the Detailed civil and survey caches and the committed lockfile. Commands refuse to overwrite earlier output. On a clean private rebuild run the following.

```powershell
uv run --frozen python -m integrations.sky_verge_survey survey1
uv run --frozen python -m integrations.sky_verge
uv run --frozen python -m integrations.sky_verge_check
uv run --frozen python -m integrations.sky_verge_response
uv run --frozen python -m integrations.sky_verge_banks bank
uv run --frozen python -m integrations.sky_verge_material
uv run --frozen python -m integrations.sky_verge_route
uv run --frozen pytest -q tests/test_sky_verge.py tests/test_sky_verge_material.py
```

For a repeat run use a new name such as `survey3` on the first command and `comparison3` on the second. Match the fresh survey digests against `sky_verge.SAMPLES` first. The placement-independent mask builder always reads the pinned `survey1` originals. Call `sky_verge_check.replay(folder)` to check a fresh copy without writing a second receipt. The two survey archives and final atlas and manifest matched on two generations. Keep all binaries, source imagery and figures private.

Survey credits follow [DATA_SOURCES.md](../DATA_SOURCES.md). Processed by Touge from Shizuoka Prefecture VIRTUAL SHIZUOKA FY2019 LP and Ortho via AIGID, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). 出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）を加工して作成。 Guide and mapped data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL.
