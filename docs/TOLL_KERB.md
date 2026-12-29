# Hakone exit kerb · 4.157

Two concrete boxes on the departure island at Hakone showed up to **32.64 mm of ground above their tops**. The replacement uses the [reviewed cap grid](../routes/skyline.exit-kerb.toml) over the same footprints. It raises selected points by up to 45 mm, tapers to zero at the through lane and preserves the submerged wall bases. The grade at the leading edge is interpolated. The [original study](EXIT_KERB.md) describes the 52 supporting ground returns, visibility limits and the existing difference between display and collision.

## What changes

[The Python helper](../integrations/toll_kerb.py) reads the B43 archive, prepared inputs and local survey mesh. It returns a complete **preview** concrete section, a **native** replacement patch and a report. It never writes to the prepared stage, collision, archive or game. The [station preview](../integrations/toll_detail.py) and [native pass](../integrations/toll_stations_native.py) consume the two results separately.

Only the noncolliding templates `touge_plaza_0064` through `touge_plaza_0067` are replaced. Templates 0062 and 0063 provide the preceding joint check. All four replacement ranges use the existing `touge_plaza_kerb` material.

| Stage | Triangles in shared section |
|---|---:|
| Original double-sided strips | 2,720 |
| Trim 220 median strip faces and pool 653 concrete faces | 3,153 |
| Remove 40 exit faces and add 224 shaped faces | 3,337 |

* The preview stores two windings separately. Original triangle intervals [200, 220) and [1450, 1470) come from an exact corner and UV lookup. Preserve the other 3,113 triangles in order, compact unused vertices, then append the replacement. The result contains 5,765 interleaved records of eight float32 values, each holding local east, north, up, normal and UV, followed by 3,337 uint32 index triples. The packed preview SHA-256 is `119327290488932c40240c1174ebd5d4bcb239da954bc15d2b73c8c11cc00574`.
* The native builder emits both windings for each quad together. After median pooling and before material emission the original strip faces start at 400, 416, 420 and 436 and have lengths 16, 4, 16 and 4. The combined interval [400, 440) references vertices [800, 880). Cutting that range removes both windings. The patch returns 244 float32 position triples, 224 uint32 face triples, 244 float32 normal triples and 244 UV pairs. SHA-256 of the four streams concatenated in that order is `b5271515de55fb7e1c57a8768a6274febcf8cfb93ff741b07fe9575ccd294d03`. The adapter interleaves the attributes for its own file.
* The patch uses Stage IR coordinates in metres, east offset, original LAS height, south offset. The local reference is JGD2011 Japan Plane Rectangular CS VIII, EPSG:6676. Transform positions through `Placement.ToUe` and normals through its linear axes alone. Preserve winding and UVs. Exchanging height and south reverses handedness, as required by `Facades.Quad`. The largest dot product of a placed unit face cross with its corner normals is −0.991. The original 1.8 m perimeter repeat, top UV interpolation and hard edges are preserved.

## B43 checks

The previous exposure covered 1.4966 m². Triangle clipping found no remaining intrusion. The measured gaps below are minima between the top and the original surfaces in the registered frame.

| Underlying surface | 0064–65 | 0066–67 |
|---|---:|---:|
| Collision | 11.33 mm | 10.80 mm |
| Final display ground | 11.36 mm | 10.32 mm |
| Archived preview ground | 11.36 mm | 10.32 mm |
| Final display, simulated placed float32 | 11.33 mm | 10.34 mm |

The nearest cap edge remains 0.29887 m outside the through pavement. Both overlaps remain within 1 mm of the adjoining tops. The largest simulated placement drift was 0.157 mm. Raised triangles remain within 96.86 mm of the existing collision terrain. Unchanged areas still have up to **158.68 mm** difference between the visual kerb and collision. Vehicles can encounter the original ground off the through lane.

The independent B43 depth replay matched the replacement's ordered corner digests. At guide positions 745, 752, 754 and 756 m, the 960 × 540 diagnostic showed 269, 2,189, 6,611 and 7,065 exposed pixels respectively before the change and zero in each view afterwards. The new cap alone blocked none of the 2,538 driver and 282 chase segments in the [registered sightline audit](TOLL_SURVEY.md). These checks use the control geometry. A cooked candidate, its final scene and a live drive require separate checks.

## Reproduce

Use the local Build 43 paths manifest as `$manifest`. The helper requires the matching prepared stage, archive under `site/generated/projects/skyline/history/b43` and processed Skyline road and mesh. The independent depth replay also needs the matched report, cost, ride and FY2019 LP Ground 08MF7057.

```powershell
$prepared = (Get-Content -Raw -LiteralPath $manifest | ConvertFrom-Json).prepared
uv run --offline --frozen python -c "from pathlib import Path; import sys; from integrations.toll_kerb import build; print(build(Path(sys.argv[1])).report['material'])" $prepared
uv run --offline --frozen python scripts/review_exit_kerb.py $manifest --version 43 --out .work/reviews/toll-kerb-b43
uv run --offline --frozen python -m pytest tests/test_toll_kerb.py tests/test_review_exit_kerb.py -q
```

The 45 synthetic tests include damaged joins, missing reverse faces, changes to protected normals or median UVs, movement of the approach edge, altered register, reversed native winding and invalid placement. The helper refuses mismatched B43 controls. Retain the existing [source attribution](../DATA_SOURCES.md) and the review register with this derived geometry.
