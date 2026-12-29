# Touge field log

## 2026-12-28 · Initial survey

- Repository started on main. User authorized public code at mikeminneman/touge. No deployment or game asset publication.
- Verified the pilot route and checked source implementations. Six connected OSM ways traverse the three passes. First candidate is a 540 m southbound section from station 100.
- Downloaded the FY2019 LP Ground and Ortho archives for 08MF7047. LAS header matches projected bounds. No embedded CRS. Preserve raw Z.
- Milestone demos and a task board are in development under site/. Scenery scope includes separate detections, overrides, provenance and a future video input.

## 2026-12-28 · Pilot and independent vehicle check

- Chose projected stations 3,910–4,770 m after finding a divided toll approach in the Nagao test tile. Reconstructed 858.39 m from FY2019 sheets 08MF8027, 08MF8037 and 08MF8038. See [the measured results](VALIDATION.md).
- Published the route and code to [GitHub](https://github.com/mikeminneman/touge). Kept the site on loopback. The local board reads site/plan.js and site/progress.json. Browser edits and scenery drafts stay local. Double-click Open Touge.cmd to restart the site.
- Verified the complete Kojiri vehicle archive and compared 2,403 common quarter-metre cells. Recorded the local height bias and repeated the analysis using mobile class 2. No global offset applied.
- Added the scenery SQLite inventory and regeneration-safe overrides. Reviewed [source availability and reuse](docs/SCENERY_SOURCES.md).
- Checked forward and reverse GLBs, stage specs, timing and placement. Both had zero open interior edges. Repeated forward exports had matching SHA-256 digests. No modifications to the installed game.
- Verification passed with 48 Python tests, six Node tests, Ruff, a frozen dependency lock and manual browser inspection of the board, survey playback, live crossfall, mesh, seam chart, timing and scenery.
- The draft case study stays in the ignored local portfolio folder. Nothing was deployed to a portfolio domain.

## 2026-12-28 · Width reconstruction and pilot package

- Completed the Milestone 2 pilot mesh and uncertainty audit. The 858.39 m photo trace became 860.03 m along the laser-aligned stripe, with the same route endpoints by guide station. The asymmetric mesh midpoint follows 861.14 m. See [findings](docs/WIDTH.md), [width viewer](http://127.0.0.1:8711/width.html?s=730&source=intensity) and [validation](VALIDATION.md).
- Compared inferred paint, shoulders, drains and barriers. Preserved all 670 weak photo flags. Audited every station and reason in 310 overlapping intervals. Two player-only uphill references support a qualitative comparison near the S-bend. No footage was ingested. Mobile line spacing at Kojiri is an independent method check outside the pilot. No on-pilot outer-pavement measurements can verify 20 cm accuracy.
- Tested a temporary left-edge anchor near 730 m in the browser and replayed it during isolated regeneration. It left the opposite side, centre elevations, bank and crown intact. The published baseline uses no anchors. Corrected scenery marking export to use the registered lines. Updated the local case study.
- Verified 666,603 shared pavement edges. The first private package attempt exposed a missing terrain section. Attached 12 m verges with 8,602 exact boundary joins and kept the original collision vertices. Both directions passed placement. The 561.67 m forward timed stage passed two private package builds on Steam build 26756580. The first launch generated local mappings. The offline verification left the game installation alone.
- Repeated cold exports from archive in isolation. The road, stage and width audit matched in both directions. Private builder inputs matched. Two of six game containers were byte-identical. Each builder run passed its registry round trip. [Pace note map](site/reports/pace.png) shows four geometry-derived corner calls needing driver review.
- Validation passed with 107 Python tests, 12 Node tests, Ruff checks, the frozen lock, all 16 demo URLs, interactive browser inspection and a read-only check of the installation plan. Mock installation tests cover removal, stale receipts, late conflicts and rollback. Package and mapping material is local and ignored.

## 2026-12-28 · First drive

- With approval, installed the six privately built files using an exact receipt. In Free Practice the driver reached the timed finish in 27.045 seconds. Cumulative splits were 13.785 and 19.552 seconds. Observed the generated HUD icons, stop prompt and a car on the pavement through each sector. Audio timing, every wheel contact, recovery and final stop acceptance remain unverified.
- The driver reported missing ground beyond the verges, incorrect asphalt appearance, missing paint and roadside markers, a Wales preview and a camera under the road. Added tasks 4.10–4.14. This version is a driving prototype.
- ACR exited normally. The removal tool validated the receipt again and removed exactly six files, its receipt and the empty mod folder it had created. All 185 original package files matched the original name, size and last-write inventory.

## Resume here

Read [the roadmap](ROADMAP.md), [validation](VALIDATION.md) and [builder notes](docs/ACR.md). Keep the 20 cm target open until station-specific edge measurements are available. Prioritize the weak shoulders at 252–258 m, wide section near 290 m and S-bend. Retain the original driving test as a baseline. Expand the terrain and improve markings, materials, markers, camera and preview. The route beyond the pilot needs a separate junction solution and full-route meshing.

## 2026-12-28 · Repeatable road imports and the revised pilot

- Added [offline planning and import](docs/IMPORT.md), input and export receipts, a [local workflow demo](http://127.0.0.1:8711/process.html) and six [section records](docs/SECTIONS.md). A separate 710 m test window generated independent pages without network or pilot changes. A different mountain road remains pending.
- Tested the [review skill](.agents/skills/touge-road-review/SKILL.md) on a real weak section. No paired pavement breaks at 252–258 m. Kept all warnings and both edges. The review command emits a bounded request for a person or model without contacting a service.
- Extended the terrain and added provisional paint, marker posts, asphalt, survey menu art and 235 visual-only trees to two verified private packages. Both directions passed placement and selected the same trees. Zero interior cracks were detected. Repeated road export digests match. See [verification and limitations](VALIDATION.md#after-the-first-drive).
- Passed 167 Python tests, 19 Node tests, Ruff, frozen lock and skill validation. Clean checkout passed all 167 Python tests and 14 standalone browser-model tests. The other five require generated data and passed locally. All 20 local demo links served successfully. Updated the local case study and board. The new camera, terrain horizon, tree appearance, audio timing and materials still need in-game inspection. The original six files remain removed.

## 2026-12-28 · Drive 02 and the third private pilot

- Drive 02 reached results in 48.054 s. The six files from that test are still installed and match the receipt. The 185 top-level game packages showed no inventory changes. The driver reported missing scenery on the right, an unrealistic cut face and an overlay on the aerial artwork. The camera remains unconfirmed.
- Reviewed Japan Drive+ uphill in the player, recorded links only and distinguished the Hakone cable barrier from the Ashinoko beam. Imported four licensed Commons stills to the local cache. Selected Kojiri Pass for the private menu. Kept the references and credits in a reusable manifest and added three open field notes.
- Generated 37 linear detections. The third private build includes 215.31 m of provisional cable rails and 214.96 m of block walls. Four close rails and 13 possible banks remain under review. Added a 24.576 km backdrop and the mapped lake. The builder lowered 337 overlapping rim vertices. Inspect for a lip, especially on the right. Check for a possible glimpse of water 411 m after the start.
- Forward packaging, reverse placement and the coverage replay passed. Road collision is byte-identical to drive 02. The two directions agree on the roadside decision list, regional GLB, water texture and both menu images. The third build has neither been installed nor driven. All new structures and background elements are visual only.
- Passed 206 Python tests, 21 Node tests, frozen lock, Ruff lint and format. Checked all 21 local demos and 9 registered notes. In the browser, verified both close-ups, the map, all four originals and the filter from 37 candidates down to 17 deferred observations. A selected row opened the correct survey trace. Updated the local portfolio draft. Remaining validation is listed in [VALIDATION.md](VALIDATION.md#after-the-second-drive).

## 2026-12-28 · Drive 03 review and satellite terrain

- Checked 16 local captures. The 54.342 s finish HUD includes a separate 13 s penalty indicator. Open stretches, a stepped wall toe and patchy hills are visible. The package used a Wales material on the regional mesh. The screenshots alone cannot date the underlying imagery or establish lake visibility.
- Added [the local comparison](http://127.0.0.1:8711/drive.html), three section notes and timed-side coverage. Preserved the 37 existing traces and added 23 weaker rail candidates. The prepared model covers 72.7% of the timed right verge, up from 20.3%. Seven gaps remain open. Fifteen runs have provisional visual offsets of at most 70 cm across the full pilot. Collision geometry matches Drive 03 exactly.
- Built and verified a private forward package using [a single Sentinel-2A pass](docs/SATELLITE.md) and the terrain UVs. Reverse fit passed. All 16 prepared files reproduced from cache. The private dashboard displays the decoded texture with scene IDs and attribution. Contains modified Copernicus Sentinel data 2023.
- Passed 228 Python and 22 dashboard tests, frozen lock, lint and format. Verified 23 local demos, 12 notes and all 16 capture hashes. Updated the private portfolio draft. Drive 03 remains installed. Six tracked mod files match the receipt. The 185 base package entries match the pre-test inventory.
- Next drive should check the seven gaps, visual shifts, curb trim, hillside colour, terrain transition and possible lake view. See [the validation record](VALIDATION.md#after-the-third-drive). The new package is uninstalled and awaits an in-game test.

## 2026-12-28 · Drive 04 and the browser preview

- Installed the six verified pilot files with a fresh receipt. Free Practice loaded Hakone and showed the Peugeot in the service park above ground. The driver completed the stage. The 18 captures show a 28.087 s finish. The six mod files match the receipt. All 185 base package entries match the original inventory.
- Compared 34 local captures and six real driving videos. [The paired ridge](docs/DRIVE_REVIEW.md#drive-04-observations) lost its stretched field pattern but gained a strong green cast. More of the outside now has cable. The wall toe is smoother. Seven openings, the dark valley band, the scale of markers and a possible lake glimpse remain open.
- Built an [interactive WebGL preview](docs/STAGE_PREVIEW.md) from 11 meshes with 235 tree stand-ins and 4,302 road samples. Compared the game and approximate camera at matching HUD positions. The driver preferred 10–20% colour and observed a purple cast in reference videos. Trialled Slate and Violet at 15%, plus slimmer markers and an amber stripe. These are browser experiments. No game material or placement changed.
- Reproduced the bent runoff wires in the browser. Geometry checks found one buried terminal near 361.88 m timed. Straight chords would violate the pavement margin in 16 of 152 timed bays. Check local supports, cable tension, bank clearance and shadow detail before the next build. A private section draft passed validation for the survey frame. Existing overrides remain unchanged.
- The preview export and clearance report reproduced byte for byte. Passed 238 Python and 26 Node tests, frozen lock, lint and format. Checked all 25 local demos and the 34 original capture hashes. Updated the local portfolio draft. Private files stay outside Git.

## 2026-12-28 · Both Skylines and roadside drainage

- [Map and survey rides](http://127.0.0.1:8711/skylines.html?section=koji) cover 13,000 projected metres of the extended 14.007 km guide through Shakushi to Hakone Pass. The original guide, pilot and installed package are unchanged. See [the measured results, commands and source credits](docs/SKYLINE_ROUTE.md). Six independently validated exports, 9,495,755 shared edge checks and zero interior cracks. Their end rows are separate. At 10.3 km the right edges are 1.466 m apart in plan and 128 mm apart in height. Refit overlapping windows before joining.
- One guide can drive several projects with dedicated overrides and frame-checked notes. Batches of eight input sheets share the full crop and one road lattice. Local horizontal search priors follow reviewed paint evidence and expire on a guide change. Keep flags on the 32–38 mm source discrepancy near 7495 m, eight interpolated stations near 12495 m, weak stripes and uncertain shoulders. Height residuals do not establish width accuracy. Twenty open notes record local decisions.
- [Five gaps](http://127.0.0.1:8711/skylines.html?m=750) cover both ends, two toll plazas and Kojiri. Repeated independent crops gave the same counts for 1,007 probe rows. Nine rows under the first roof and four under the second lack nearby ground on all three probes. Survey the divided lanes and gutter lips separately. Mobile evidence remains local to Kojiri. The map includes 69 local ortho tiles and compares both sides of the two interior section boundaries.
- [Gutter review](http://127.0.0.1:8711/pass.html?project=koji&s=237&view=high) retains 280 possible drainage runs with side, depth, attribution and overlapping holdout checks. All 80 Koji samples hit prepared terrain. Median terrain minus inferred floor was +22 mm. Inspect covers and grates before any new wheel contact geometry.
- Longer private Koji package passed offline placement with 396 gates and 3726.34 m timed. No install or drive. Review the 5.26 million visual triangles, 79 post triangles over the corridor limit, steep start, service area earthworks and recovery. The float32 paint check now requires exact stored road positions and bounds the width roundoff locally.
- Clean source tests passed 269 Python and 31 Node tests with 10 data-dependent skips. The shared checkout with local demos passed 311 Python and 50 Node tests. Ruff lint and format and the frozen lock passed. Browser checks covered section selection, missing ground, gutter jumps and alignment with the survey notebooks. The afternoon Turnpike remains a separate survey task.

## 2026-12-28 · One southbound stage through both toll lanes

* 4.36, 4.46–49 and 4.50–51. Joined the six checked surveys with five editable lane paths. Refit the common rows at 7.9 and 10.3 km. The [lane overlay](http://127.0.0.1:8711/skylines.html?m=749) and [ride](http://127.0.0.1:8711/pass.html?project=skyline&m=710) distinguish roof interpolation from ground measurements. See [generation and rollback](docs/JUNCTIONS.md). Kojiri still needs independent mobile comparison at the split.
* Regeneration reproduced the stage, collision and scenery file hashes. All 2,448,553 shared pavement edges matched. The surface uses 0.2 m longitudinal spacing and 12 cells across. The 95th percentile height error against the held-out split is 24.1 mm. Keep all 47 interpolated stations, the 91.2% review rate and unresolved width and tile checks visible.
* Package verification passed for a 13,996.76 m road with 13,596.88 m timed. Placed 3,393 trees, 526 markers, 3.65 km of provisional rails, 921 m of walls, two overhead gates and five divider runs. Booths and islands have no collision. Terrain covers all 2,706 gutter samples, at median +117 mm to the inferred floors. Open, covered and flush channels need separate evidence.
* The first build reports 6,471,765 visual triangles against 3 million and 232 intrusive marker triangles. The service area target has ground underneath but only about 16% of the forecast footprint is covered. A drive, frame times and recovery checks remain open. The working checkout passed 374 Python and 56 dashboard tests.
