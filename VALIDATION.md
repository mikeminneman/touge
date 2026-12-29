# Pilot validation · 28 December 2026

The original 858.39 m trace and the new 860.03 m laser-aligned trace cover the same section of Hakone Skyline on three sheets. The midpoint between the two asymmetric mesh edges travels 861.14 m. The stage uses that midpoint for timing. The pilot passed geometry, placement and forward package checks. The first [Free Practice drive](docs/ACR.md#first-drive--steam-build-26756580) reached the finish.

## Check the road surface

| Measure | Observed |
| --- | --- |
| Input alignment | Projected stations 3,910 to 4,770 m of the southbound route |
| Pilot crop | 7,819,429 returns, within 35 m of one-metre guide samples |
| Interior observations | 196,874 class 2 points over an estimated 5,369.2 m², or 36.67 per m² |
| Occupancy | 99.88% of one-metre station bins × six lateral bands had at least one return |
| Height checks | 39,357 withheld points over pavement. Median absolute difference 1.32 cm, p95 3.22 cm, RMSE 1.74 cm |
| Elevation and grade | 929.81 to 864.40 m. Median grade −7.86%, steepest −11.28% |
| Crossfall | −9.57% to +9.89%. Positive means the left edge is higher looking forward |
| Estimated width | 5.62 to 8.38 m between paint lines, median 6.31 m. Mesh including margins 6.22 to 10.02 m, median 7.39 m |
| Geometry | 228,006 vertices, 447,304 triangles. Smallest upward normal component 0.9899 |
| Review | 1,399 of 1,721 stations (81.29%) trigger one or more review rules. No entire station required gap interpolation |

The [summary](site/reports/summary.json) and [diagnostic plots](site/reports/quality.png) describe one run. Density uses the refined paint span after a 12 cm exclusion on each side. Occupancy does not measure accuracy. The held-out points are selected deterministically by XY before fitting. They still share a campaign, nearby training points, classification assumptions and possible systematic errors with the training sample. Heights are compared against the nearest strip triangle plane selected in road coordinates. The test cannot validate absolute elevation or the physical pavement edge.

Eight additional withheld interior points landed outside the conservative collision extent and were excluded from the error statistics. The separate shoulder comparison checks 6,688 held-out points against the extrapolated fitted profile beyond the paint. Median absolute difference was 1.49 cm and p95 was 4.51 cm. Forty-four points in 42 stations exceeded 6 cm. The worst difference was 21.36 cm. Those warnings are preserved.

The [width audit](docs/WIDTH.md) checks all 310 intervals, including the original 670 weak photo stations and ten unusual width runs. The warning count combines different, overlapping tests. No manual anchors are active. Neither [the junction stripe check](docs/WIDTH_MMS.md) nor [driving footage](DATA_SOURCES.md#driving-footage-reviewed-in-the-youtube-player) establishes centimetre accuracy on the pilot. The 20 cm pavement-width target is unverified.

Crossfall is the change in road height from right to left divided by width. A 12 cm rise over 6 m is 2%. The quadratic crown can change the slope inside the lane. The tilt is real road geometry. If the model ignores it, correctly measured shoulder returns can look like a false step. At 8% crossfall, a 25 cm lateral mismatch alone can look like a 2 cm elevation error. The viewer shows the actual fitted cross-section and the edge-to-edge rise. Review flagged stations in `data/processed/hakone/review.csv`, especially where the white lines disappear into shadow. The 20 cm mesh spacing describes sampling. It says nothing about ground truth at that scale.

## Check tile seams

1. **Shared geometry.** The exported grid contains 223,652 cells. Every one of 666,603 interior edges pairs with the reverse edge using identical vertex indices. Zero open interior edges. Maximum 3D endpoint gap is 0 mm. This covers the pavement collision mesh only. The private adapter attaches [terrain strips](docs/ACR.md#ground-beside-the-road) to the outer boundary.
2. **Surface smoothness.** A welded grid could still have an abrupt height change. We compare changes in successive height increments. On the pilot, the largest second differences were 0.403 mm longitudinally and 0.280 mm across the surface. A 5 mm threshold catches abrupt changes at the configured spacing. Revisit this heuristic before adopting much coarser sampling. Regression tests introduce 30 mm shifts, broken faces and split vertices.
3. **Independent sheet fits.** At 179.68 m and 603.44 m all 53 columns cross the survey boundary. At five locations per crossing, plane and crown estimates fit separately on opposite sides differed by at most 5.75 mm and 1.93 mm. The largest change in along-road rise across either crossing was 0.052 mm. No per-sheet offsets were used.

![Measured ground heights and fitted road across both survey seams](site/reports/seams.png)

## Compare the independent vehicle survey

[The Kojiri audit](docs/MMS.md) covers another patch of road downstream of the pilot. The entire 4.23 GB mobile archive passed a CRC and record count check. The [comparison script](scripts/compare_mms.py) restricts the samples to a manually selected paved polygon. Within each 25 cm cell it takes the median mobile coordinates when at least five returns exist. It interpolates airborne class 2 heights with a robust local plane within 60 cm, requiring at least six neighbours and support on both coordinate axes. Equal cell weighting limits bias from repeated vehicle passes.

In 2,403 overlapping cells, the median mobile elevation was **4.13 cm higher**. Repeating with only mobile class 2 produced +3.86 cm. The relative offset may include calibration, sampling, surface change or horizontal misregistration. Neither survey is an absolute reference here.

We split by median station, 4,981.07 m. Applying the earlier cells' +4.32 cm median offset to the airborne heights in the later cells reduced median absolute disagreement from 3.85 cm to 0.48 cm. The halves are spatially adjacent. The result supports **local registration before combining surveys**. No adjustment was applied to the pilot. Never shift individual cells in isolation.

Only five overlapping 5 m windows had enough support on both sides for an independent crossfall fit. Median absolute differences were 0.075 percentage points for crossfall and 0.098 for gradient. Applying the airborne road model to mobile observations in those windows gave a 4.26 cm median absolute height difference before correction. [Detailed statistics](site/reports/comparison.json).

## Build checks

Run `uv run --frozen python scripts/check_repeatability.py` after `touge fetch` and repeat with `--reverse`. Each direction ran in two fresh processes and disposable directories, rebuilding the crop from the six original archives. The [input and output digests](site/reports/repeatability.json) are identical within each pair on the tested Windows host. The width report also matches across directions. File hashes depend on serialization, line endings, software and platform. These are the forward Stage IR digests.

| File | Digest |
| --- | --- |
| collision.glb | `d98e79e3ecd232e5ae2bb1ae35734cea462120f80e50ff665fdf08584318e0c1` |
| stage.json | `d8c76bad0f15baead889a4e676616c05f3f5843504e3d9ce9b6b9826f1a1eaba` |

The recorded Windows run took 20.4 s through export with cached survey crops, reached 601 MiB peak working set through export, and wrote 8,261,382 bytes of Stage IR. This excludes subsequent scenery and web rendering, external tools and downloads. Timing varies with hardware and cache state. [Builder validation](docs/ACR.md) passed in both directions. A driver completed the timed section with both splits and a finish prompt. Recovery, precise wheel forces and performance remain untested.

Two private forward packaging runs used separate workspaces. The prepared road with terrain and stage with pace notes were byte-identical. Of 737 files in the builder's staging tree, only the creation timestamp in `.source.json` differed. Both packages passed the verifier and both `.pak` files matched. The two `.ucas` and two `.utoc` files differed. The cause of that binary difference remains open. A matching source tree does not establish equivalent game behaviour.

Run `uv run --frozen pytest -q` and `node --test site/dashboard.test.mjs site/width.test.mjs site/sections.test.mjs`. The offline tests simulate known profiles, missing returns, abrupt steps, broken GLBs, direction changes and independent survey offsets. The pinned upstream builder and real cached data are separate integration checks.

## After the first drive

Two new private forward builds each passed the game builder checks and preserved ten registry tables byte for byte. The prepared collision GLB, tree proxies, tree decision list and survey artwork matched across runs. The second run also recorded the scenery digest in stage metadata. The two PAK files matched. The four UCAS and UTOC containers differed again. That revision later completed a second Free Practice run in 48.054 s.

The [new ground](docs/TERRAIN.md) has 377,181 triangles. All 8,706 pavement joins were closed before the paint step. [Stripe subdivision](docs/PAINT.md) retained the road planes and checked 807,627 shared pavement edges in the forward build. It clips outer paint at the mesh limit in 352 right rows and 182 left rows. The manual review remains open. Both directions produced identical tree decision lists, with 235 placed and 26 excluded. The [service park target](docs/PREVIEW.md) has ground under it, with only 24.33% coverage of the wider footprint.

The [alternate import](docs/IMPORT.md) used the same source road, new project metadata and a different survey frame. Two more isolated cold exports per direction matched the original pilot geometry, stage and width audit. The optional review skill produced a separately validated observation at 252–258 m. The accepted text changed the notebook alone.

## After the second drive

The next forward build passed upstream package verification. The prepared collision GLB and tree decisions match the installed second pilot byte for byte. Forward and reverse preparation produced identical roadside decisions, regional mesh, water texture and both menu PNGs. Reverse placement passed. Only the forward version was packaged in this round.

* Of 562 resolved observations, 37 are [linear roadside candidates](docs/ROADSIDE.md). The adapter placed 16 possible rails and four faces. Thirteen possible graded banks and four traces with low clearance remain excluded. The private report accounts for all 551 decorative strips and 19,412 roadside triangles. No barrier collision is claimed.
* The regional mesh shares 689 rim positions before building. Of 303,322 triangles, 302,999 survived. The [cover audit](docs/HORIZON.md) found no discarded area outside the survey footprint. The builder dips some overlapping vertices by a metre, including 337 on the rim. Inspect that transition in game. Water accounts for 1,236 triangles. The terrain-only sightline estimate is independent of engine culling.
* The third build has not been installed or driven. Test the route overlay on the photo, park camera, barrier gaps, terrain joins, draw distance and frame rate. The 1,399 warning stations and independent width evidence gap remain unchanged.

## After the third drive

The [16 private captures](docs/DRIVE_REVIEW.md) showed a real interruption in the modelled barriers and a patchwork hillside. Package inspection found the host’s Wales material on the regional mesh. It cannot date the material's source photos.

| Check | Result for Pilot 04 |
| --- | --- |
| Road | Drive 03 and Pilot 04 share the exact collision GLB. All 666,603 shared edges matched. Zero open interior edges and zero maximum shared gap. |
| Right verge between timing gates | 114.08 m to 408.05 m of 561.67 m. Of the new total, 241.43 m comes from weaker continuations. Seven gaps remain. The longest measures 37.52 m. |
| Full survey | 43 cable runs and four retaining faces placed. Thirteen other banks remain review-only. Fifteen visual runs shifted outward by up to 70 cm. [Review the placement rules](docs/ROADSIDE_IR.md). |
| Material | [One pass](docs/SATELLITE.md) on 2023-05-17. Two adjacent tiles. Residual median channel difference 2/255 on their overlap. The private builder reported `MI_touge_vista`, matching DDS digest and `TEXCOORD_0`. |
| Regional mesh | 302,999 retained faces, 1,236 water triangles. Coverage replay found no discarded area outside the surveyed footprint. The builder still lowered 337 rim vertices. |
| Repeatability | Independent preparation from cached sources reproduced all 16 files byte for byte. The forward package verifier and reverse fit passed. Container repeatability was not tested in this pass. |

Inspect the 60 m colour transition and lower rim, baked shadows, distant texture filtering and water visibility from the car. Guardrails remain visual and their exact locations are provisional. The new package has not been driven. Contains modified Copernicus Sentinel data 2023.

## After the fourth drive

Pilot 04 reached a Free Practice finish at 28.087 s. See [paired screenshots, sample coordinates and cable checks](docs/DRIVE_REVIEW.md#drive-04-observations). The local stage exporter verified the road, terrain and texture registration. Its decoded geometry matched at 8,706 road perimeter edges and 689 regional rim edges. The browser uses the prepared rim, prior to engine adjustments. [The preview](docs/STAGE_PREVIEW.md) is a diagnostic. Dark valley detail, precise openings, lake visibility, cable repairs and the proposed colour transfer need further checks. The installed build is unchanged by this review.
