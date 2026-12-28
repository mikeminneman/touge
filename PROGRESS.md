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

## Resume here

Start by reading [the roadmap](ROADMAP.md), [validation](VALIDATION.md) and [builder notes](docs/ACR.md). Inspect the width flags in data/processed/hakone/review.csv and test an independent intensity-based edge detector. Recheck start alignment. The installed game still needs a matching local mapping file and retoc before packaging. Keep the builder in dry-run mode until those prerequisites are checked. Installation, in-game validation, full-route meshing and the second-road trial remain open.
