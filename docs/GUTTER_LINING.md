# Flush shoulder drainage

The optional Skyline layer follows **24.38 m** of measured depressions in six
short stretches. It gives the shoulder a narrow, low-contrast material cue.
The coarse ground still misses the surveyed floor by up to **12.6 cm**. There
is no new channel depth in the displayed geometry or wheel contact surface.
The material is procedural. Cover type and construction remain unknown.

## Evidence

The first full-route review examined 280 traces in six sections. Of 765
disjoint bins, 441 had enough airborne returns for a split test and 327
showed at least 4 cm of depression in each subset. Both subsets come from
the same survey. They do not provide independent mobile validation. Seven
bins on six traces contained mixed heights near the centre. This could come
from a lip or litter as well as a cover. No grate was established.

Grouping adjacent confirmed bins without mixed heights gave 203 runs.
Only 64 had at least two bins. The preliminary width, depth, paint and
obstacle checks left 49. Six met both floor and visual-to-collision limits.
The [register](../routes/skyline.gutters.toml) records their source IDs,
bin indices, forward arc extents and measured half-depth crossings.

The original 858 m pilot corresponds approximately to forward stations
3912–4772 m on this route. Candidates near 4282, 4302, 4309 and 4392 m
had held dips of 0.6 cm, 3.0 cm, insufficient sampling and 3.9 cm
respectively. They remain unlined. No dark stripe is substituted where the
survey leaves a gap.

## B11 offline replay

Stations and widths are metres. Left and right follow the forward drive.
Rim clearance uses the nearer of displayed and physical asphalt. Floor error
is the absolute vertical residual at trace stations. The signed range
compares the actual visual mask to the unchanged physical ground over its
entire area. The final column counts original road-edge warnings over each
**whole source trace**, including portions outside the selected bins.

| Section | Station and side | Width | Rim gap | Held dip (cm) | Floor median / max (cm) | Visual minus collision (mm) | Warnings |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ashinoko | 5320.01–5322.81 R | 0.285 | 0.409 | 5.9 | 5.1 / 6.4 | −10.4 to +6.0 | 15 |
| Ashinoko | 7385.13–7388.19 R | 0.334 | 0.108 | 10.2 | 9.6 / 12.4 | −8.7 to +16.1 | 70 |
| Shakushi | 8516.67–8519.43 L | 0.320 | 0.207 | 4.9 | 8.7 / 10.6 | −13.5 to +0.7 | 18 |
| Minami | 12052.31–12060.20 L | 0.228 | 0.169 | 8.7 | 9.4 / 12.5 | −14.1 to +23.9 | 41 |
| Minami | 12083.06–12086.31 L | 0.319 | 0.267 | 8.3 | 7.1 / 12.6 | −10.5 to +8.8 | 14 |
| Minami | 12104.66–12109.29 L | 0.333 | 0.116 | 7.0 | 8.9 / 11.3 | −22.2 to +8.2 | 37 |

On the private B11 copy with apron edges and fixtures, the lining added
303 vertices and 606 triangles. The one extra material section uses 305
triangles over 7.044 m² and a single 128 × 128 BC1 texture. Splitting the
triangles changed their parent planes by at most 0.071 mm from float
rounding. The closed-edge audit found 1,317,186 shared edges, 34,002 road
attachments and zero open interior edges. The collision file hash stayed
identical. Two replays produced identical output metadata and surface hashes.
This measures offline geometry. Contrast, readability at speed and wet
weather appearance still require a drive.

## Rebuild and review

1. With the forward Skyline survey, its per-section clouds and private
   builder available, add `-Gutters` to the existing `scripts/build-stage.ps1`
   invocation using `-SlimMarkers -CompactSurface -Aprons`. The material is
   off by default. Keep the existing apron, fixture and vegetation choices
   when comparing builds.
2. [Evidence checks](../integrations/gutter_evidence.py) bind the route
   frame, source section, scene hash and origin. Each bin must repeat the
   4 cm dip in training and held points. The measured width must be
   18–55 cm. Inset both half-depth crossings by 2 cm and preserve every
   intervening bend. A missing station, mixed trace, conflicting paint,
   stale frame or manual edit stops the layer for review.
3. [The adapter](../integrations/gutter_builder.py) splits the original
   displayed ground triangles with shared vertices. The lining replaces a
   subset of the grass material. It adds no surface on top. Existing pavement,
   apron IDs, paint and collision are untouched. The rounded footprint must
   keep 5 cm from pavement and 2.5 cm from obstacle footprints and apron
   envelopes. Reject median floor error above 10 cm or any station above
   15 cm. Intersect both meshes with the footprint and check all vertices of
   their common planar pieces, including interior peaks. Any visual-to-physics
   gap above 25 mm, missing coverage or open interior edge stops the build.
4. Inspect `render/touge_gutter.json` for residuals, warning counts and hashes.
   The private adapter verifies its inputs and the build report must identify
   one `terrain:lining_touge_gutter` section using `MI_touge_gutter` and the
   same mask count. The original apron surface remains available for direct
   comparisons. Omit the option to rebuild the control.

Run `uv run --frozen pytest -q tests/test_gutter_builder.py tests/test_drainage_lining.py`
for synthetic regressions without local survey data or game tools.

Survey coordinates use EPSG:6676 easting and northing in metres, with the
original survey Z retained. The IR stores local east, up and south.
The precise vertical realization remains unverified. Shizuoka Prefecture,
Virtual Shizuoka FY2019 LP Ground, via AIGID, processed by Touge under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
See [data sources](../DATA_SOURCES.md) for coverage and attribution.
