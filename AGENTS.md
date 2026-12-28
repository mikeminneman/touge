# Working on Touge

- Read PROGRESS.md and the milestone board before changing the pipeline. Record the outcome, tests and unresolved questions in PROGRESS.md and site/progress.json. Stable task IDs live in site/plan.js.
- Use uv with the committed lockfile. Run the Python and dashboard tests in README.md. On the existing Windows checkout the uv executable may be under .work/tools.
- Preserve separate raw, intermediate, demo and export trees. Keep survey archives, user footage, proprietary files, local tools and packages out of Git. Keep original data credits and review DATA_SOURCES.md before introducing an input. Never use Google Maps, Earth or Street View as reconstruction inputs.
- Work in metres with explicit coordinate order and vertical reference. Keep neighbouring cells on the same vertex lattice. Add negative tests for any new seam or registration fix. Never apply a tile-wide or global correction solely from the Kojiri result.
- Preserve manual scenery edits in the route overrides file. Keep observations, unconfirmed geometry and procedural proposals distinct.
- Use the local-only dashboard for demos. A passing upstream placement check does not certify an in-game drive. Do not alter base game files. Keep portfolio drafts local unless publication is specifically requested.
