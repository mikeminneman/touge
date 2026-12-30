# Northern toll exit island

The [combined toll build](TOLL_INTEGRATION.md) uses the [shaped cap](TOLL_KERB.md) from this study. The comparison here preserves the original controls. The physical surface remains unchanged.

The local [review tool](../scripts/review_exit_kerb.py) tests a visual correction at the end of the left island on Hakone Skyline. It reconstructs two alternative views in memory and writes a private comparison. The live importer, prepared stage, collision, release recipes and source surveys stay unchanged. No game or package builder is needed.

## Run the comparison

Start at the repository root with the locked environment already installed. Set `$manifest` to the local `paths.json` for the selected archive. This example uses B37. Change the number and the manifest together for another registered archive.

```powershell
$out = "site/generated/projects/skyline/exit-kerb"
uv run --offline --frozen --no-sync python scripts/review_exit_kerb.py $manifest --version 37 --out $out
uv run --offline --frozen --no-sync python -m pytest tests/test_review_exit_kerb.py -q
```

Open `index.html` in that output directory or follow the local dashboard link. Select a station to change both panels. Toggle **Show location** to see the unobstructed edges. The comparison uses inline diagrams and needs no internet connection. The lane links use the local dashboard's relative paths. `review.json` carries the checks and source digests. Keep both files local.

Use an empty output folder or a previous exit-island review. The script needs the completed build's prepared files, matched report, cost receipt, archived preview, current matching ride, processed survey, route files and FY2019 LP Ground tile 08MF7057. It does not fetch missing inputs. The [route register](../routes/skyline.exit-kerb.toml) binds the exact collision, source tile, crop, through-lane rows, concrete material and protected vertices. It also pins the proposed corner attributes. A different road or parent mesh needs its own review.

The replay checks the supplied report and local geometry, including the final extended gutter surface when selected. It reads the archived cost totals. Independent package verification remains the job of the [build comparison](COMPARE_STAGES.md). The synthetic tests exercise the geometry and projection without private inputs.

## What the evidence supports

At approximately 757.33–760.06 m along the registered left pavement edge, terrain rises through the existing concrete by up to 32.64 mm. Clipping each original cap to the visible ground and accounting for the overlapping ends gives 1.497 m² of exposed ground. The nearest edge of the proposed island is still 29.89 cm beyond the through pavement. The separate approach island near 716–731 m is untouched.

The 52 classified ground returns within the two boxes give a median rise of 205 mm from the pavement edge. The middle half fall between 192 and 218 mm. Flights 141, 142 and 143 contribute 7, 26 and 19 samples. All three flight strips belong to the same airborne survey that informed the terrain. The class-2 support here starts at 757.32 m. Interpolation into the earlier part of the display box is a design choice. The 167 unclassified returns do not justify inferring a particular plant, rail, sign or raised object.

The candidate fits the same 52 observations with a median absolute difference of 13.28 mm, down from 36.38 mm. The 95th percentile falls from 75.29 to 49.82 mm. Flight 143 alone improves by only 0.25 mm at the median. These numbers measure agreement with the input survey. There is no independent ground-truth measurement of the concrete profile.

## Why shape the cap

A simple 45 mm ramp removed the intrusion but increased the maximum gap to the collision terrain from 158.68 to 164.84 mm. A vehicle leaving the racing line would still encounter the original ground. Retain the warning for that existing discrepancy.

The proposed cap raises selected vertices by 0–45 mm, keeps the side-wall bases sunk and tapers to zero at the road-facing edge. The two longitudinal grids share a registered cross section at their join. Each transverse fraction runs from the outer edge toward the road. The heights are reviewed design offsets above the existing box tops. Their leading zeros protect the preceding segments.

The checks intersect every top triangle with all underlying local triangles. The height difference on each intersection is affine, so its extrema occur at the clipped vertices. This covers the physical terrain, the final display ground and the archived preview separately. Every triangle with a positive rise stays below 98 mm of separation in the registered frame. Under simulated binary32 placement it stays below 99 mm and above 9 mm. Higher existing edges retain the original surface height. The proposals leave about 10.32 mm minimum space above the display ground in these controls.

Ordered edge checks weld coincident positions for inspection, including hard-normal and UV seams. Only the submerged bottom perimeter may remain open. The original box overlaps retain about 0.024 m² each and have less than 1 mm maximum stagger in the source frame. UVs use the original repeat distance along each perimeter and interpolate the existing top phase. The local depth check also measures the nearest other furniture and the canopy.

## What the driver can see

The B37, B38 and B39 local probes gave the same exposed areas. The numerical views match the centred lane at 1.4 m eye height, zero yaw, −6° pitch and 81° horizontal field, at 960 × 540. Camera positions follow the ride's guide-to-stripe mapping.

| Guide position | Original exposed pixels | Proposed exposed pixels |
| ---: | ---: | ---: |
| 745 m | 269 | 0 |
| 752 m | 2,189 | 0 |
| 754 m | 6,611 | 0 |
| 756 m | 7,065 | 0 |

Only ground pixels changed class in these probes. The depth calculation uses local triangles, excludes those crossing the 12 cm near plane, and omits trees, distant scenery, lighting and material effects. It does not model the driver's exact cockpit view or confirm in-game clearance.

## Constraints for a future build

The following are proposed comparison labels. No new packaging option is active.

1. **exit-kerb** would repeat an otherwise identical uncoloured control, including every selected road cut, planting choice, gutter and flank. Register a derivative display pass after the median adjustment and before the shared concrete section is emitted. Keep the prepared stage and original strip records immutable. Match the four original noncolliding templates ending in 0064–0067 by ID, transform, ordered positions and material. Verify physical flags and the registered roles before acting.
2. Recompute native ranges from the eligible templates. Their expected starts in the existing kerb slot are 400, 416, 420 and 436, with counts 16, 4, 16 and 4. The preview has separate ranges for opposite windings. Never use those preview indices as native offsets. Replace 40 double-sided faces with 224, using the same concrete slot. The local preview has 244 new vertex records replacing 80. Compare every protected corner, material, UV and normal. Verify actual packed counts, transformed normals and UVs after wrapping.
3. Keep the earlier receipt chain. The road-cut verifier compares the complete prepared file inventory and normalized report with its control. Before reconstructing that comparison, prove the new sidecar, exact prior and replacement corner streams, +184 count changes and absence of other deltas. Reject any unknown file or receipt. Recheck placement, neighbouring objects, replay-camera rays and the driving envelope on the final candidate. A simple early edit to the plaza generator would instead require fresh dependent controls.
4. **kerb-white** would need a freshly paired exit-kerb control with identical sidecar and geometry. The [white comparison](COMPARE_STAGES.md) checks every other prepared byte and normalized report. **kerb-grove** would similarly need an otherwise matching control that already carries the same cap and white selection. Compare one change at a time. No exemption for previously registered layers is implied.
5. Forecast merged visual counts are 2,953,346 on B37/B38 and 2,936,374 on dry B39. These derive solely from the expected +184 faces. No new texture, material or draw section is planned. Recheck package size, actual cost, both driving directions where applicable and a live offline drive before claiming a release result.

## Sources and units

The maps and diagrams are derived from original Touge geometry and the registered survey. 出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）. Shizuoka Prefecture via AIGID, FY2019 airborne LP Ground 08MF7057, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. See [data provenance](../DATA_SOURCES.md).

Use projected east and north in metres, JGD2011 Japan Plane Rectangular CS VIII, EPSG:6676. The stage stores east offset, original survey height and south offset. The viewer uses local east, north and up. Retain the LAS height reference and the independently recorded caveats. Do not apply this offset to another island or tile.
