# Ground at the station entrances

[Inspect the Nagao approach](http://127.0.0.1:8711/growth.html?mode=after&m=460&yaw=-31&pitch=-7&fov=94&landmark=1&gain=1&glass=1&paving=1&threshold=1) · [Inspect the raised verge](http://127.0.0.1:8711/growth.html?mode=after&m=470&yaw=-31&pitch=-7&fov=94&landmark=1&gain=1&glass=1&paving=1&threshold=1) · [Inspect the Minami bay](http://127.0.0.1:8711/growth.html?mode=after&m=12650&yaw=-31&pitch=-7&fov=94&landmark=1&gain=1&glass=1&paving=1&threshold=1)

Remove `threshold=1` for the original surface with the same [buildings](SKY_GLASS.md) and [parking](GROWTH_LIMITS.md). The local V9 comparison applies a subtle grit colour only on measured, relatively flat, largely bare ground. It leaves the pavement classification, drainage, collision, heights, road edges and plants unchanged. No new parking bay or driveable area is inferred.

## Why some of the grass remains

The eye-level approach at 470 m shows a rise beside the steps. In local forward and left coordinates around guide 715 m, the 4–6.4 m forward and 4–5.5 m left window has median ground grades of 34% in the airborne survey and 30% on the display mesh. Within a 0.78 m radius, the median counts were 14 low returns and 26 returns 0.75–4 m above the plane. There is evidence of a raised and occupied area. Its exact cover and the shape of the step are unresolved. Keep the entire rise, vehicle, equipment and foundations out of the treatment. On the flatter approach, from −3 to +3 m forward and 4–8 m left, both median counts were zero. Neutral variation is more defensible there.

At Minami the broad approach to the open bay is pale grey with little elevated support. Near the long second building, vehicles, shadow, roof edges and vegetation prevent a reliable classification. That frontage remains on the original surface. A small strip near the third building passes the same conservative checks as the first.

## Survey and limits

Processed by Touge from Shizuoka Prefecture VIRTUAL SHIZUOKA FY2019 LP and Ortho via AIGID, CC BY 4.0. Guide and mapped features © OpenStreetMap contributors, ODbL. See [source terms](../DATA_SOURCES.md). The registered viewer uses local east, north, up metres. Subtract (43072.8238889594, −82134.17447920142, 907.9273217012517) from EPSG:6676 east and north plus original LAS height.

| Frontage | Sheet | Cells | Area | Median grade | Largest height difference between fitted ground and viewer | Farthest fifth ground return |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Nagao N1 | 08MF7057 | 2,944 | 29.44 m² | 11.8% | 36.6 mm | 0.572 m |
| Minami S1 | 08NF0105 | 6,520 | 65.20 m² | 1.8% | 32.8 mm | 0.334 m |
| Minami S3 | 08NF0105 | 835 | 8.35 m² | 3.9% | 31.4 mm | 0.308 m |

These values describe the accepted centres. They cannot establish which surface was installed or certify centimetre accuracy. Each 10 cm cell is smaller than the 20 cm orthophoto sampling. The colour is procedural and no survey image is distributed.

1. Use the signed V9 index, original hardstanding, station axes and [verge checks](SKY_VERGE.md). Evaluate only the original terrain slots 1 and 12 within the reviewed windows.
2. Stay inside an existing turnout hold. Preserve equipment and vehicle exclusions, every protected structure, parking, event and turf opening. No positive cell touches an occupied parking cell in area. Adjacent cells can share the boundary at Minami.
3. Require a supported class 2 ground fit, at least five ground returns within 1.2 m, terrain grade under 22%, elevation disagreement under 105 mm and local RMS below 65 mm. Allow at most two nearby returns in the 0.075–4 m band. Use only muted source colours with less than 45 levels between channels.
4. Drop isolated components under 24 cells. Feather inward over the eligible cells only. Independently verify the union of their full squares against displayed terrain and the released turf footprint.

## Viewer registration

The separate `lab-threshold.json` and 6,498-byte packet contain an optional 380 × 1,180 unsigned R8 lookup. Unit 9 keeps the original 380 × 600 Minami parking samples at exactly their previous positions. The 228,000-byte prefix is checked during load. Paint and wet-apron lookups are bounded by the previous 380 × 600 extents. The three new pages follow at rows 600 and 940. Mikuni continues to use unit 8. The trial texture requires 448,400 bytes with the original parking texture retained for direct comparison.

Use `threshold=1` with `paving=1`. A nearest texel lookup returns an inward weight for a warm neutral surface on the Nagao side and a cooler tone at Minami. Three spatial scales fade with pixel footprint. The modulation fades between 39 and 86 m. The old parking material has final priority and receives no new markings.

For a 1,002 × 564 left-facing camera using −31° yaw, −7° pitch, 94° lens, 1.4 m height and −1.45 m lateral offset, CPU projections found 40,118 nonzero samples at 460 m, 10,815 at 470 m, zero at 480 m and 27,239 at 12,650 m. The last strip has a small visual footprint, just 344 samples at 12,700 m. These estimates precede foliage occlusion, the distance fade, lighting and final rounding.

### Matched comparisons

The two local runs used the same viewpoint, with the treatment off, on and off again. Every original frame returned byte for byte across 16 daylight and 12 rainy views. Submitted triangle, plant and draw counts stayed fixed. Rain used the traced reflection pass. Equal draw counts alone do not measure shader time.

| Camera, looking left | Pixels changed in daylight | Mean daylight luma, off → on | Pixels changed in rain | Mean rainy luma, off → on |
| --- | ---: | ---: | ---: | ---: |
| 450 m | 2,344 | 76.56 → 82.72 | 2,339 | 51.14 → 54.68 |
| 460 m | 40,127 | 77.47 → 83.53 | 40,040 | 48.75 → 52.27 |
| 470 m | 10,798 | 80.05 → 83.40 | 10,674 | 49.10 → 51.04 |
| 480 m | 0 | unchanged | 0 | unchanged |
| 12,650 m | 27,252 | 75.29 → 87.47 | 27,251 | 47.02 → 54.06 |
| 12,700 m | 348 | 68.68 → 80.39 | 348 | 44.45 → 51.12 |

Luma is 0.21 R + 0.72 G + 0.07 B on changed, eight-bit display pixels. The colour separates the worn approach from the raised strip. The Minami result looks a little soft. At 12,650 m the mean absolute luma difference from a 0.92-pixel Gaussian blur falls from 1.61 to 0.77 in daylight. A future grain comparison could retain more fine variation.

The CPU test samples the centre of each pixel. Four pixels at 12,700 m whose centres projected inside parking changed slightly in the images. Every one straddles a parking edge and a nonzero sample of the new treatment within the projected pixel footprint. The two underlying sample sets remain disjoint, the original parking bytes are identical and the parking lookup wins at every occupied texel. The [step shadows](SKY_FOOTING.md) are a separate option.

## Replay

Use the original private survey and viewer inputs. The [generator](../integrations/sky_threshold.py) writes its independent review to `.work/skyline/lab/mid-weather/threshold`. It refuses to overwrite a changed receipt. Only the manifest and matching compressed packet are needed by the local viewer.

```powershell
uv run --frozen python -m integrations.sky_threshold
$env:TOUGE_THRESHOLD_REPLAY = '1'
uv run --frozen python -m pytest tests/test_sky_threshold.py -q
node --test --test-concurrency=1 site/sky-threshold.test.mjs site/sky-apron.test.mjs
```

Omit the environment variable to run the public test cases without the private survey replay. The tests reject shifted pages, changed prefixes, unsupported ground, equipment overlaps and paint drift. They also check the unchanged material path and texture state after an upload failure.
