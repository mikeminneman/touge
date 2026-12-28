# Pilot validation · 28 December 2026

The 858.39 m pilot covers three survey tiles on Hakone Skyline. It has passed offline geometry and placement checks. Its driving behaviour is unknown.

## Check the road surface

| Measure | Observed |
| --- | --- |
| Input alignment | Projected stations 3,910 to 4,770 m of the southbound route |
| Pilot crop | 7,819,429 returns, within 35 m of one-metre guide samples |
| Interior observations | 196,648 class 2 points over an estimated 5,365.8 m², or 36.65 per m² |
| Occupancy | 99.90% of one-metre station bins × six lateral bands had at least one return |
| Height checks | 39,355 withheld points. Median absolute difference 1.34 cm, p95 3.35 cm, RMSE 3.29 cm |
| Elevation and grade | 929.80 to 864.38 m. Median grade −7.85%, steepest −11.15% |
| Crossfall | −9.37% to +9.83%. Positive means the left edge is higher looking forward |
| Estimated width | 5.24 to 8.34 m between inferred paint lines, median 6.37 m |
| Geometry | 184,599 vertices, 360,528 triangles. Smallest upward normal component 0.9907 |
| Review | 38.93% of stations flagged. No entire station required gap interpolation |

The [summary](site/reports/summary.json) and [diagnostic plots](site/reports/quality.png) describe one run. Density uses the estimated width after a 12 cm exclusion on each side. Occupancy does not measure accuracy. The held-out points are selected deterministically by XY before fitting. They still share a campaign, nearby training points, classification assumptions and possible systematic errors with the training sample. Heights are compared against the nearest strip triangle plane selected in road coordinates. The test cannot validate absolute elevation or the physical pavement edge.

Crossfall is the change in road height from right to left divided by width. A 12 cm rise over 6 m is 2%. The quadratic crown can change the slope inside the lane. The viewer shows the actual fitted cross-section and the edge-to-edge rise. Review flagged stations in `data/processed/hakone/review.csv`, especially where the white lines disappear into shadow. The 20 cm mesh spacing describes sampling. It says nothing about ground truth at that scale.

## Check tile seams two ways

1. **Shared geometry.** The exported grid contains 180,264 cells. Every one of 536,458 interior edges pairs with the reverse edge using identical vertex indices. Zero open interior edges. Maximum 3D endpoint gap is 0 mm. This covers the pavement collision mesh only. The outer boundary is open for future shoulders.
2. **Surface smoothness.** A welded grid could still have an abrupt height change. We compare changes in successive height increments. On the pilot, the largest second differences were 0.388 mm longitudinally and 0.501 mm across the surface. A 5 mm threshold catches abrupt changes at the configured spacing. Revisit this heuristic before adopting much coarser sampling. Regression tests introduce 30 mm shifts, broken faces and split vertices.
3. **Independent sheet fits.** At 179.68 m and 602.47 m all 43 columns cross the survey boundary. At five locations per crossing, plane and crown estimates fit separately on opposite sides differed by at most 5.20 mm and 1.98 mm. The largest change in along-road rise across either crossing was 0.034 mm. No per-sheet offsets were used.

![Measured ground heights and fitted road across both survey seams](site/reports/seams.png)

## Compare the independent vehicle survey

[The Kojiri audit](docs/MMS.md) covers another patch of road downstream of the pilot. The entire 4.23 GB mobile archive passed a CRC and record count check. The [comparison script](scripts/compare_mms.py) restricts the samples to a manually selected paved polygon. Within each 25 cm cell it takes the median mobile coordinates when at least five returns exist. It interpolates airborne class 2 heights with a robust local plane within 60 cm, requiring at least six neighbours and support on both coordinate axes. Equal cell weighting limits bias from repeated vehicle passes.

In 2,403 overlapping cells, the median mobile elevation was **4.13 cm higher**. Repeating with only mobile class 2 produced +3.86 cm. The relative offset may include calibration, sampling, surface change or horizontal misregistration. Neither survey is an absolute reference here.

We split by median station, 4,981.07 m. Applying the earlier cells' +4.32 cm median offset to the airborne heights in the later cells reduced median absolute disagreement from 3.85 cm to 0.48 cm. The halves are spatially adjacent. The result supports **local registration before combining surveys**. No adjustment was applied to the pilot. Never shift individual cells in isolation.

Only five overlapping 5 m windows had enough support on both sides for an independent crossfall fit. Median absolute differences were 0.075 percentage points for crossfall and 0.098 for gradient. Applying the airborne road model to mobile observations in those windows gave a 4.26 cm median absolute height difference before correction. [Detailed statistics](site/reports/comparison.json).

## Build checks

Two runs with the same cached inputs yielded identical forward SHA-256 digests.

| File | Digest |
| --- | --- |
| collision.glb | `566be042b7533fb5acad31ca7fbd420d26b8da6c151a6ca1b1b5a6bee3f420ab` |
| stage.json | `0e86f8e2fc9ad08ccf375100b7d27617d873f29da4fa1d4872a79582ee232994` |

The recorded Windows run took 8.68 s through export with cached survey crops, reached 349 MiB peak working set through export, and wrote 6,696,794 bytes of Stage IR. This excludes subsequent scenery and web rendering, external tools and downloads. Timing varies with hardware and cache state. [Builder validation](docs/ACR.md) passed in both directions. Countdown, off-road recovery, wheel contact, performance and removal remain untested.

Run `uv run --frozen pytest -q` and `node --test site/dashboard.test.mjs`. The offline tests simulate known profiles, missing returns, abrupt steps, broken GLBs, direction changes and independent survey offsets. The pinned upstream builder and real cached data are separate integration checks.
