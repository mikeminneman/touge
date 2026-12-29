# Kojiri path fence

An optional display-only prop follows the path beyond the junction, most visible from guide station 4974 m facing roughly −70° with −12° pitch. The survey resolves round members and uprights. It does not distinguish wood from coated metal, establish crash performance, or prove present-day condition.

| Selection | Span along local trace | Measured posts | Inferred posts | Strips | Added two-sided triangles |
|---|---|---:|---:|---:|---:|
| Omitted | None | 0 | 0 | 0 | 0 |
| `measured` | 38.315–55.337 m | 14 | 0 | 40 | 960 |
| `survey` | 2.300–27.940 and 29.230–55.337 m | 14 | 28 | 122 | 2,928 |

All measured strips retain their IDs, templates and poses in the extended selection. The geometry reuses the existing dark neutral cable texture. Hexagonal approximations have open ends, no collision and no new texture allocation. Shadow and capture colour cast limit the interpretation of the dark mobile RGB. The material is a visual choice.

## What the data supports

The route-specific [review](../routes/skyline.path-fence.toml) stores local trace distance from south to north, EPSG:6676 easting and northing, and original survey heights in metres. Use the geographic coordinates for placement. Trace distance is unrelated to road chainage.

* The complete mobile 08MF8048 stream misses the structure by about 2 m. Neighbouring 08MF8049 resolves 13 bays in a primary sweep of strip 116. Fitting round sections to upright returns between the members and to each member separately yields median diameters about 114, 105 and 76 mm for posts, upper and lower members. Median pitch is 1.309 m. Each joint uses the fitted post axis and paired member heights. The later overlapping sweep shows centimetre-scale offsets, so the register uses GPS time below 270280 s. No scene-wide alignment correction is applied.
* Measured replay tests a 16 mm radial band on each post between 0.30 and 0.13 m below the upper centre. It tests an 18 mm radial band on each member excluding the first and last 0.16 m per bay. Returns per post range from 78 to 195. Counts per bay range from 433 to 882 for upper members and 267 to 633 for lower members.
* The southern option follows a hand-reviewed curve through elevated airborne returns. Each upper bay has 5–13 class 1 returns from at least two of flight strips 143, 144 and 145 within 0.20 m laterally and 0.13 m vertically. These thresholds test continuity at survey resolution. The airborne and mobile axes differ by roughly 0.10 m where they overlap. No global shift is applied. Southern post pitch is inferred near 1.3 m and the lower centre follows 0.43 m below the upper. Only 16 of the 27 additional bays have a compatible low hit. The 20 cm ortho cannot resolve individual poles.
* A 1.11 m interval without reliable upper returns remains unbridged. This could be occlusion or a real opening. The southern end is set back from an approximate OpenStreetMap path crossing near 1.01 m. The northern terminal follows mobile evidence near a second mapped crossing. Neither end is extended beyond the approved knots.

## Replay and limits

The [adapter](../integrations/path_fence.py) runs on a fresh prepared IR after any cable chord fit, before utility spans, planting, marker plans and surface hashes. Call `add_path_fence(stage_dir, folder, mode)` explicitly. Omit the call to preserve an existing recipe. The adapter checks the route and road frame, road vertices, terrain positions, scenery, original archive hashes, counts and local twelve-neighbour class 2 ground fits before updating only `stage.json`. Store the three verified archives at their original paths below `data/raw/2019/`. The LP files are `LP/Ground/08/MF/80/08MF8048.zip` and `08MF8049.zip`. The mobile file is [MMS/Ground/08/MF/80/08MF8049.zip](https://virtual-shizuoka.s3.ap-northeast-1.amazonaws.com/2019/MMS/Ground/08/MF/80/08MF8049.zip), 24,628,088 bytes, CRC32 `3dd053ad`, with 1,643,388 LAS records. The review records the full SHA-256 values. The adapter performs no downloads.

Run the optional post-build audit on a matching private report and marker plan.

```powershell
uv run --frozen python integrations/path_fence.py $prepared $report --markers $markers
uv run --frozen pytest tests/test_path_fence.py -q
```

The audit recreates the approved geometry and checks the pooled cable triangle count, gate and marker clearance, stems, other strips, apron, replay cameras and sampled ground. It does not certify an in-game drive. Negative tests cover unsupported extensions, registration, midspan conflicts, ground gaps and altered inventory.

An isolated replay on the B21 control used real terrain, roadside placements, markers and cameras with simulated added builder counts. Minimum road gaps were 24.48 m and 4.91 m for the two selections. Apron gaps were 4.52 m and 4.01 m. Minimum displayed lower clearance was 0.271 m and 0.263 m. All 93 sampled replay rays cleared both versions.

Two northern post rims at local 52.722 and 54.042 m exceed the 0.16 m display tolerance on the collision surface. A local notch puts the lowest collision sample 0.308 m below estimated ground. Display errors stay below 0.110 m. The 0.36 m buried stems preserve surveyed axes. Collision drops of 0.32 m or more fail. Display checks always apply the tighter tolerance. `ground.outside_display_tolerance` lists affected zero-based post indices in south-to-north order. These props do not repair the underlying terrain.

## Credits

Virtual Shizuoka FY2019 LP Ground, Ortho and MMS Ground, sheets 08MF8048 and 08MF8049, Shizuoka Prefecture via AIGID, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), processed by Touge. Guide and path context © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). See [data sources](../DATA_SOURCES.md) and [mobile coverage](MMS.md).
