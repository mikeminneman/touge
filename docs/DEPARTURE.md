# Hakone departure median

This offline check locates a narrow visual proposal beside an existing through lane. It emits a private JSON study. It does not open a stage, set a material, move a vertex or add collision. A downstream trial must check the prepared deck, terrain, paint, protected splits, other obstacles and cameras independently.

## Reproduce

Run at the project root with the committed lockfile, the registered skylines guide and lanes, and the approved local FY2019 LP Ground archive for sheet 08MF7057. The script streams this sheet directly to retain point-source IDs. It will not download data or overwrite an existing report.

    uv run --frozen python scripts/review_median.py routes/skyline.departure.toml --output .work/skyline/departure.json
    uv run --frozen python -m pytest tests/test_review_median.py

The optional --data and --routes flags select existing local roots. Preserve the original survey archives and keep derived measurements private. The TOML registers the review bounds and input digests. A different road needs its own reviewed guide, search offsets, source sheets, station counts and explicit gaps.

## Read the evidence

Guide station s runs in metres from Nagao. The search uses the same positive-left, smoothed normals as the apron review. Horizontal coordinates are east then north in metres, JGD2011 Japan Plane Rectangular CS VIII, EPSG:6676. Heights retain the original LAS elevations without datum adjustment. Absolute agreement remains unverified.

Each half-metre section takes class-2 returns within ±0.85 m. Offsets account for local drift of the search path. The fit estimates a plane from both flanks 1.0–2.3 m from the search centre, refitting after excluding residuals above 8 cm. It requires at least three samples per side. Returns 9.5–28 cm above that plane within 85 cm of the search path indicate a possible raised strip. At least five high returns and lower returns bracketing both ends must exist. The fit repeats separately on each available point-source ID. At least two strips must support the result and their centre estimates must span at most 15 cm.

These thresholds are local screening choices. Adjacent windows overlap. Multiple strips from one airborne campaign cannot establish independent absolute accuracy. They cannot determine whether a rise is concrete, grass or another material.

## Output contract

The touge.departure.v1 receipt records the SHA-256 of the review script, recipe, guide, lane file, frame helpers and source ZIP. It describes a trial, with neither placement approval nor measured clearance. The Hakone recipe supplies 156 anchors across two inclusive runs at 772–788 m and 791–852 m. The ordered protected_gaps list contains the open interval between each pair of runs. Do not join the endpoints across a gap. Lower returns interrupt the rise near 789 m, and the endpoints of the longer feature remain uncertain.

Within each run, anchors are ordered by station. The lo and hi fields bracket the estimated rise and v is their midpoint. The proposed 52 cm core is narrower than the pooled measured footprint. The center_xy, right_xy and left_xy fields retain double precision at v, v − 0.26 and v + 0.26 m. The measured crest_z is a local height estimate with longitudinal grade removed at that station. Never use it as an instruction to raise the existing display or collision surface.

The rise_m field is height above the flank plane. The n_ground count covers high class-2 observations. The n_flank count and flank_rms_m summarize the retained flanking samples. Individual fits are in strip_estimates. The spread_m field reports the range of the strip centres. A negative min_strip_margin_m flags an inset extending past an individual strip estimate. The 780.5 m and 781 m stations are flagged by about 0.4 and 3.1 mm respectively. The observations cannot resolve millimetres. Keep the warnings visible.

## Credits

出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）. Touge clipped and fitted [Shizuoka Prefecture’s FY2019 LP Ground via AIGID](https://registry.opendata.aws/virtual_shizuoka/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The 20 cm aerial informed the review limits. The numerical fit only reads the LP archive. Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL 1.0. See [source notes](../DATA_SOURCES.md).
