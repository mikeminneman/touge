# Skyline visual comparisons

Use this local review to decide whether a viewer experiment helps at driving distance. Pick a target feature and the views where it should matter. Keep the rest of the scene fixed, look at the full frames first, then inspect the changed pixels and check the road ahead. A large difference is neither a pass nor an artistic goal.

## First run

Run from the repository root with Node 24, Playwright and local Chrome. The script uses a project Playwright installation when available and can find the existing desktop runtime copy. It uses the current machine's graphics driver and a fresh headless browser. Close other GPU reviews before comparing timing.

The source reference is the frozen V9 viewer under `.work/skyline/lab/base/`. It consists of the 23 HTML, CSS and JavaScript files listed in `viewerFiles` in `scripts/sky_compare.mjs`. Preserve their original filenames. The combined SHA-256 of the sorted filenames and LF-normalized source hashes is `75725677571535501c905758998b54e57be4fcf36133bbaece270f461aa5ab38`. A checkout still at V9 may also serve as the reference. Otherwise, if the archive is absent, use `--current-reference` deliberately for a comparison between two settings in today's viewer.

Both sides need the local V9 data pack `bceeb93f22d4a11d` under `site/generated/projects/skyline/growth/`. This includes terrain, placement, study and texture files. Keep private data, overrides, screenshots and reports out of Git.

```powershell
node scripts/sky_compare.mjs --preflight
node scripts/sky_compare.mjs --name repeat01 --base-variant --identical --poses 18
node scripts/sky_compare.mjs --name leaf01 --poses 1,7,10,13,17 --variant 'leaf=1' --samples 20
node scripts/sky_compare.mjs --name verge01 --poses 0,3 --variant 'verge=1'
```

The preflight reads local files without starting Chrome. It checks the reference source digest where applicable, six registered manifests, 40 unique DDS payloads, camera selection and any override map. During capture every requested binary must match its digest filename. The named lab manifests `lab-verge.json`, `lab-bamboo.json`, `lab-broad.json` and `lab-edge.json` may evolve, so each requested revision is fingerprinted in the report. A missing, malformed or unrequested required texture stops the review. Hashes check identities. The visual review still needs to check UVs, material binding and fallback appearance.

Open `.work/skyline/lab/compare/<name>/index.html` locally. The file contains its own images and works offline. A fresh name is required for every run, including reruns after errors. The script never replaces an existing review. Keep this page private. It embeds full-size screenshots.

- Drag across the frame, use the slider, or show either image in full. Choose the camera from the selector or use the arrow keys.
- **Full frames side by side** helps judge composition without the central seam. Check sky, horizon and shadow detail as well as the focal subject.
- **Change mask** shows pixels where the largest absolute RGB byte difference is at least 8 in cyan, and at least 32 in orange. `--threshold N` changes the first threshold. The second is the larger of 32 and twice N.
- **Region labels** show the fraction affected within each of nine equal screen regions. A1 is upper left and C3 is lower right. A narrow road line can matter even when a whole-image average barely moves.
- `report.json` records raw timing samples, input hashes, pose matrices, active packet sets by digest, exact and thresholded deltas, visibility, stability and flags. Reference, variant and transparent change masks are also saved as separate lossless PNGs. The capture reads WebGL pixels directly. Dashboard controls and HUD are excluded.

## Change one variable

```powershell
node scripts/sky_compare.mjs --name shade01 --reference 'shade=1' --variant 'shade=0' --poses 1,7,14
node scripts/sky_compare.mjs --name wind01 --variant 'wind=0.5&phase=4' --poses 0,12,18
node scripts/sky_compare.mjs --name shrub01 --variant 'habitat=thickets' --poses bends --allow-geometry
node scripts/sky_compare.mjs --name sweep01 --variant 'distance=1' --poses all --samples 48
node scripts/sky_compare.mjs --name close01 --variant 'leaf=1' --wide --poses 7
```

Both URL strings start with `mode=after&trees=1&air=1&woods=1&fields=1&paving=1&ridge=1`, with shadows on and optional habitat off. Each argument replaces individual parameters on its own side. Quote the string when it contains `&`. Experimental features need a viewer or override that implements them. The reference normally comes from the V9 archive and the variant from `site/`. `--base-variant` starts both from the archive. `--current-reference` selects the live local source for the reference. Check the reported source digests and override hashes when comparing runs.

Wind uses an explicit phase to lock the two draws. Where wind is enabled without a phase, phase zero is used. This tool does not measure animation smoothness. Camera and resolution parameters are reserved. Repeated settings, split mode and ambiguous shrub selections are rejected. Unknown experiment keys are reported for manual verification. Recheck any apparent no-op against another camera and the module hashes before assuming the feature is inactive.

Default camera IDs are 7, 10 and 12. `--poses stations` runs the 18 registered `growth-model.mjs` views in order, `--poses bends` runs a dedicated selection of six forward views and `--poses all` runs all 24. The dedicated views use yaw 0° and pitch −4°. Their guide positions in metres are 18 at 7,999.63, 19 at 11,742, 20 at 11,708, 21 at 11,310, 22 at 11,730.69 and 23 at 11,250. All views use 81° horizontal field of view, driver height 1.4 m and lateral offset −1.45 m. The normal capture is 982 × 552. `--wide` requests 2,150 × 1,209. Check the actual sizes in the receipt.

A useful review set includes the start and toll approach for verge work, 1 and 7 for shaded foliage, 6 and 13 for depth and atmospheric changes, 10 and 18 for corner silhouettes, 12 and 17 for nearby vegetation, 14 for distant road text and 16 for a finish control. Include a camera where the experiment should have little effect. Inspect white clipping, missing texture detail, shadow contact, visible cards and repeated shapes as well as colour.

## Unmerged code

Use trusted, private experiment modules only. A JSON override map under `.work/skyline/lab/` uses requested module basenames as keys and paths relative to its own directory as values. The files must stay inside the physical lab directory. Every declared replacement must be requested. Browser requests use an ephemeral authenticated loopback origin, a small allowlist and blocked service workers. The harness does not require the dashboard server and does not modify its files.

```json
{"growth-render.mjs":"render.mjs"}
```

```powershell
node scripts/sky_compare.mjs --name low01 --poses 1,10 --base-variant --overrides .work/skyline/lab/shadow/overrides.json --variant 'sun=low'
```

`--reference-overrides` applies a separate map to the reference. Use a new named run for each isolated effect, then another for the selected combination. This can reveal interactions between lighting, materials and placement. The override modules still execute inside Chrome. Local routing is no substitute for reviewing their code.

## Six bend cameras

```powershell
node scripts/sky_compare.mjs --name targets01 --sights --archive-check --variant 'habitat=thickets' --allow-geometry
node scripts/sky_compare.mjs --name targets02 --sights --reference 'habitat=thickets' --variant 'habitat=thickets&wind=.5&phase=6'
```

`--sights` always uses both registered resolutions and all six forward cameras. It skips screenshot encoding and benchmarking. Each view projects a point at each integer guide distance from 10 to 55 m ahead, at lateral offsets −1.45, 0 and +1.45 m, raised 0.4 and 1.2 m above the camera model's road surface. That gives 276 point pairs per view and 1,656 pairs per resolution before excluding out-of-frustum targets.

The depth check uses the existing V9 reversed-depth projection. It submits a one-pixel point with colour and depth writes disabled and queries whether any samples passed the depth test. Offscreen positions are separate from occlusion. Both sides must use identical projections. A loss is a point visible only on the reference side. A gain is a point visible only in the variant. A missed point includes those already hidden on both sides.

The self-contained report and `sights.json` separate 10–40 m from 41–55 m, each camera from the combined tally, and each resolution from the other. Open a camera row for exact positions. `report.json` preserves the underlying paired arrays. The additional `--archive-check` uses the original private `.work/skyline/growth-view/sight-v9/sights.json` and `sight-v9-hi/sights.json`, checks their digests, ordering and projections, and compares the matching control, bare, strict or thicket result by mode. Any mismatch in archived reference visibility fails the run. Variant differences are recorded so the effect can be reviewed.

The normal image review uses only the −1.45 m, 0.4 m target series. A side-facing or finish view may contain no targets. Even the six-view study measures a limited number of one-pixel samples in a browser depth buffer. Off-centre sightlines, movement, transparent materials, different eyes and real vehicle dimensions remain untested.

## Reading the checks

For fixed settings, the harness compares repeated RGBA reads at the same pose before comparing the two RGB frames. It checks camera equality, GL error state, active terrain and original plant packets, submitted triangle counts, plant counts, LOD and stratum counts. `--allow-geometry` allows intentional count or supplemental packet changes while retaining the earlier packet checks. It never relaxes camera registration. The checks cannot establish unchanged vertex positions after a shader deformation. In particular, inspect silhouettes and run the raised-target comparison for wind or changes to shrub shape.

Exit 1 indicates an execution or registration error. Exit 2 indicates a completed run with failed checks. `--identical` makes any RGB difference a failure in image mode, or any visibility loss or gain a failure in sightline mode. Exit 0 can still carry review flags, such as lost targets, possible magenta fallback colour or an unchanged image. A clean receipt concerns the browser sample only.

Timing starts after the requested packets settle and three warm-up draws. The reviewer records requestAnimationFrame intervals, CPU draw submission time and GPU elapsed time where supported. GPU disjoint intervals are discarded. The table reports the median and nearest-rank 95th percentile in milliseconds. Default sample count is 12 per camera. Use 60–120 and repeat the run under comparable load for a performance decision. Compare matching cameras individually. CPU clocks may be quantized, stationary lighting can reuse cached shadows, frame intervals can be limited by refresh rate, and one slow frame dominates a short p95. This excludes streaming, launch, capture encoding, readback and the probe pass. It cannot predict driving performance in ACR.

The protocol follows the [Playwright visual comparison guidance](https://playwright.dev/docs/test-snapshots) on matching environments, [Epic's screenshot comparison workflow](https://dev.epicgames.com/documentation/en-us/unreal-engine/screenshot-comparison-tool-in-unreal-engine) on capture conditions and local versus global deltas, and [MDN's timer query reference](https://developer.mozilla.org/en-US/docs/Web/API/EXT_disjoint_timer_query) for handling GPU measurements. The local thresholds are diagnostic choices. They do not imply perceptual equivalence.

```powershell
node --test site/sky-compare-model.test.mjs
```

## First private run

The 31 December V9 replay matched all six archived views in both registered sizes. Each resolution had 1,116 eligible samples through 40 m and 526 farther away. The 14 off-screen pairs were excluded. Adding thickets to strict V9 lost zero targets through 40 m. Farther away, 134 were lost at the smaller size and 135 at the larger.

When thickets were on in both views, the broad shrub study changed no target at either size. The edge study changed none through 40 m. At the 11,708 m camera it lost four and gained one farther away at 982 px, and lost three and gained two at 2,150 px. Each observation applies only to the recorded query, source and camera.

The 24-camera leaf run took about 57 seconds on the review machine. All 915 eligible driver targets retained their status and four cameras had no eligible target. Two independent contexts loading identical V9 code sometimes differed by one channel level in up to three pixels per tested frame. Those strict checks failed as intended. Repeated draws inside each context were stable. Keep the exact count visible even if no pixels cross the review threshold.
