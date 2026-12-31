# Skyline verge at the original survey resolution

The second optional preview extends the [first material comparison](SKY_SHOULDER.md) by 2,104 m of combined left and right joins. Both start from V9. Select a single manifest and retain the original control for switching back. This option changes slot 12 material bytes only. No cut cell, plant, terrain height, paint, asphalt, physics or mask changes.

| Measured in the display mesh | First | Second |
| --- | ---: | ---: |
| Exact match along slot 1 | 4,862.84 m | 6,535.66 m |
| Partial blend | 1,304.85 m | 1,736.03 m |
| Unchanged joins | 11,480.79 m | 9,376.79 m |
| Distinct revised corners | 43,085 | 58,113 |
| Triangle footprint in plan | 3,935.10 m² | 5,292.78 m² |
| Affected triangles | 50,294 | 67,711 |
| Cells | 119 | 125 |

The second study retains every first-option corner and face. Of those original corners, 2,067 receive revised values as the boundary fade moves. Its sidecar supplies 67,888 vertex rows counting duplicate owners. The loader's compact slot path agreed byte for byte with the full alternate array, including all duplicate corners. The revised verge faces share zero area with the displayed paved edge. Driving remains untested.

## What is measured

The [sequential reader](../integrations/sky_shoulder_las.py) checks the registered FY19 LP Ground archives, with one active decoder. The 48 intersecting sheets contain 793,565,617 records. The cache retains 2,946,368 nearby class-2 samples in integer millimetres, including the adjacent metre cells. Five source extents overlap the nominal boundaries by up to 50 mm. The project’s half-open sheet rule excluded 962 out-of-owner class-2 records before cropping. The crop stays private.

The [fit](../integrations/sky_shoulder_direct.py) uses one search across sheet boundaries. Coordinates are east, north and up in local B43 metres. Add (43072.8238889594, −82134.17447920142, 907.9273217012517) for EPSG:6676 east, north and unadjusted LAS elevation. The original 1 m fit retains precedence where it passed. At a failed corner the second option requires direct support from the nearest 32 ground samples within 0.85 m. Reopening a face also requires support at its centroid. All 150,718 corners and 169,360 centroids were tested.

* Require the complete search neighbourhood, nearest distance below 0.42 m, at least nine samples across at least three quadrants and fit determinant above 0.03.
* Require local RMS below 0.10 m and absolute height error below 0.16 m. The angle between upward-facing survey and display normals must stay below 15°. Corner normals are area-weighted from incident verge faces. A bank falling in the opposite direction fails even if its slope magnitude matches.
* Keep the first aerial, civil, timing, surface and protected-cell rules, including every duplicate of the cut cells. No direct observation overrides them. Continue to hold all three corners of any rejected triangle. The original shared-edge connectivity, wear response and feathering rules still apply.

Of 29,921 previously failed metre-grid corners that passed the local test, 9,569 support treated faces relying on the direct fit. For these corners and the 14,421 corresponding face centres the minimum neighbour count was ten. The largest absolute height difference was 0.1501 m rounded up, largest RMS 0.0998 m rounded up and maximum normal difference 14.99°. Another 2,996 newly touched faces already had coarse support and gained a valid connected path. These thresholds are visual review criteria. The LAS samples do not determine the true mix of soil, grass or stone.

## Camera checks

In the first viewer trial the tan band at 8,968 m right receded into the grassy bank, with the turnout still visible ahead. At 600 m left the straw texture no longer made a separate continuous strip alongside the white line. All 17 first-option control repeats gave exactly the original RGB. The cut and exposed cables at 5,700 m remain unresolved.

The [projection check](../integrations/sky_shoulder_views.py) estimates material reach in the opaque V9 mesh. The 17 views include five controls and one 50 m bin with the greatest added corner count per side per sector. It excludes plants, lighting, alpha and antialiasing. No sampled ray lost material coverage. These are camera opportunities, not final rendered pixel differences.

| Timed view | Visible verge samples | First | Second |
| --- | ---: | ---: | ---: |
| 700 L | 7,716 | 937 | 7,632 |
| 3,100 L | 12,730 | 0 | 11,898 |
| 8,900 R | 2,930 | 46 | 2,096 |
| 8,968 R | 16,385 | 14,271 | 14,271 |
| 5,700 L | 9,339 | 66 | 66 |
| 8,340 L | 6,025 | 0 | 0 |
| 13,065 L | 11,046 | 0 | 0 |

Sweep checks use 491 × 276 samples, yaw ±31°, pitch −7°, FOV 94°. The 8,968 m check uses the original 1002 × 564 camera at +32°, −8°, FOV 81°. The eye is 1.4 m above the drive path, lateral −1.45 m.

## Private reproduction

Use the [first register](SKY_SHOULDER.md) and existing archives. Keep all inputs unchanged. Only the separate second index and compressed packet go to the local loader. In `.work/skyline/lab/shoulder2/` the expected SHA-256 values are

| File | SHA-256 |
| --- | --- |
| las.json | `a1eceef0b13cfe4436a07ebb86fdf87acc8028c13201eb378f35f96324e04240` |
| index.json | `77838e2bcf6c2aa720d9bac00c02a61c6019502e7c5ef98ee449e3b2e57ff1ab` |
| 655,136-byte .bin named for its digest | `9792f09f6d9d048c1da5429bb34b180a1549d1e40100cd10ecd878f7bbb7edaa` |
| audit.json | `ce6ef9fc36d2f23a81cbc8dec8190281ecc5f6a212a8400716a6aa32288df269` |
| projection.json | `2da5579d022e7681d5d1d7dca1d27bbbafd39ee13d363f4bbd75f0264407b572` |

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
.work/tools/uv.exe run --frozen python -B -m integrations.sky_shoulder_las
.work/tools/uv.exe run --frozen python -B -m integrations.sky_shoulder_extend
.work/tools/uv.exe run --frozen python -B -m integrations.sky_shoulder_extend --verify
.work/tools/uv.exe run --frozen python -B -m integrations.sky_shoulder_views
.work/tools/uv.exe run --frozen pytest -q tests/test_sky_shoulder_direct.py
```

Credits follow [DATA_SOURCES.md](../DATA_SOURCES.md). Shizuoka Prefecture VIRTUAL SHIZUOKA FY2019 LP Ground and Ortho via AIGID, processed by Touge under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). 出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）を加工して作成。 Route data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
