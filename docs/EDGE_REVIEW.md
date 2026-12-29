# Route-wide road edge review

Use this offline screen to decide where to inspect abrupt roadside drops. It reads the full-resolution collision mesh and local airborne surveys. It never fetches data, changes the stage or runs the game.

## Reproduce the screen

Run from the repository root. Replace `STAGE` with the prepared IR directory. Pick a new private output file outside the inputs for each run.

```powershell
uv run --frozen python -m scripts.edge_review STAGE --output .work/edge.json
uv run --frozen python -m pytest -q tests/test_edge_review.py
```

The command expects a forward, painted Touge stage with matching joined survey records. The IR contains `stage.json` and `collision.glb` with pavement, terrain and paint. The local root defaults to `data` and accepts `--data PATH`. Its `processed/<stage>/` directory must contain `road.npz` and the generation receipt with the road hash and frame. Its `raw/2019/LP/Ground/08/` tree supplies the original Virtual Shizuoka ZIPs. This screen supports the FY2019 Zone VIII layout.

The reader checks attachment and edge pairing, registered vertex digests, and both fitted pavement rims against every collision row within 2 mm per axis. It converts local east, up, south to EPSG:6676 east, north, absolute survey elevation in metres. It preserves the delivered survey heights. The registration check tests agreement between two representations of the same fit.

## Read the station list

Match `stage`, `frame` and `collision_sha256` to the requested viewer before placing the markers. The schema 1 JSON includes digests of the stage, survey fit, guide-to-arc samples and streamed airborne archives. It contains no raw returns. Each item in `sites` represents a review interval.

| Field | Meaning |
| --- | --- |
| `side`, `start_m`, `end_m` | Left or right in forward travel and inclusive guide metres. Interpolate the fitted arc back onto the station guide. |
| `first_row`, `last_row` | Inclusive zero-based collision rows for [detailed tyre checks](WHEEL_CONTACT.md). |
| `rows`, `covered_rows`, `observations` | Flagged rows, distinct flagged rows with hits, and paired class-2 hits. Intervening unflagged rows do not contribute. |
| `median_m`, `p90_m` | Signed airborne elevation minus rigid wheel support height, measured as minimum axle height minus radius. |
| `surface_median_m`, `surface_p90_m` | Signed airborne elevation minus collision triangle height vertically below the same XY. |
| `severity`, `missing_sheets` | Inspection priority and locally unavailable archives. A missing file also has a null digest in `lp_sha256`. |

**Positive residuals mean the airborne point is higher.** Both quantiles weight returns equally and retain their signs. `high` requires at least 20 hits, median airborne minus triangle of at least +0.15 m, and all selected archives. `review` covers other sites with hits. `no_data` retains the interval with zero observations and four null statistics, including when local archives exist but supply no matching returns.

## Selection and limits

1. At each pavement mesh rim, sample exterior collision triangles along the cross section. Flag a row if terrain drops more than 0.20 m at 0.15 m out or 0.35 m at 0.25 m out, **and** more than 0.40 m at 0.45 m out. Group flagged rows on one side when successive indices differ by at most eight. Keep groups with at least five flags. Row spacing affects the length of a group. The rim may differ from a painted stripe, drainage lip or measured asphalt limit. Shorter and shallower anomalies can escape detection.
2. Search both sides and all rows for each unshifted class-2 return’s nearest rim vertex. Pair only within 0.65 m, 0.05–0.25 m outward, when that row and side are flagged in a retained group. Collapse exact duplicates by east, north, elevation and source ID. Overlapping passes can weight a small area heavily. Sparse observations, uncertain classifications and registration errors matter at a steep lip. These surveys share inputs with the reconstruction.
3. Intersect the actual collision triangle at each hit. For the second comparison, put a 0.32 m radius, 0.205 m wide rigid cylinder at the same axle XY, aligned with travel at zero yaw. Check the full projected footprint across terrain, road and paint. The tread may rest on higher pavement even when its centre lies over a drop. Missing terrain probes, conflicting triangle heights or incomplete footprints stop the report. There is no suspension, deformation, impact or game simulation.
4. Review the original profiles and scan strips before proposing a change. A flagged site can represent a real channel. The screen cannot establish a missing barrier, true lip position, independent width accuracy or safe driving.

On the Skyline B27 control, 13 local sheets supplied 1,303 paired hits across 633 of 879 flagged rows. The screen retained 22 sites and prioritized seven. At 9,929–9,955 m on the right, the median triangle discrepancy was +25.0 cm and the median rigid support discrepancy was +3.6 cm. [The local drop study](RIGHT_DROP.md) explores the registration uncertainty there.

Shizuoka Prefecture, VIRTUAL SHIZUOKA FY2019 LP Ground via AIGID, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), processed by Touge. Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL.

## Explore the archived result

For the local Build 27 study, put the checked export at `site/generated/projects/skyline/edge.json`. Open `edges.html` on the project site. The map requires the matching ride frame, guide range and Build 27 stage and collision digests. It positions each section by the midpoint of its guide interval. In the 3D viewer, read the guide station below the view. The distance overlay follows the fitted road and can differ by several metres.

The current control has 22 groups and 1,303 paired airborne returns. Seven meet the priority rule. Of 879 flagged rows, 633 have paired returns. Over the right-side group from 9,929.1 to 9,955.3 m, 137 returns give a median difference of +25.0 cm to the collision mesh and +3.6 cm to the nominal rigid tyre support. These summarize the group. The separate fitted cross-section at 9,947.6 m uses different support and registration assumptions. Neither measures suspension travel or establishes a safe shoulder.
