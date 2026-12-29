# Three additional centre gaps on Hakone Skyline · 4.CE.002

[Approach the three gaps](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=civil&split=50&m=3045&pitch=-6&map=0)
and follow the white stripe through the bend. Build 43 leaves this short
section continuous. The [review register](../routes/skyline.civil-dashes.json)
changes only the three intervals below. Distances run forward from Nagao
on the projected guide, in metres. The survey uses EPSG:6676 easting and
northing, with the original survey Z in metres.

| Photo gap | LP gap | Shared interior | Inward grid limits | Held LP points in gap | Flagged samples retained |
| --- | --- | --- | --- | ---: | ---: |
| 3,068.4–3,073.2 | 3,068.4–3,073.2 | 3,068.4–3,073.2 | 3,069.30–3,072.90 | 11 | 10 |
| 3,078.8–3,083.6 | 3,078.6–3,083.2 | 3,078.8–3,083.2 | 3,078.97–3,082.63 | 13 | 10 |
| 3,089.2–3,094.2 | 3,089.0–3,093.8 | 3,089.2–3,093.8 | 3,089.93–3,093.57 | 24 | 11 |

The two channels overlap for 13.8 m. Rounding inward to whole compact
display rows retains 10.90 m. The white strokes can therefore still look
long. Preserve all 31 flagged half-metre samples within the measured
windows. The surveys support a local interpretation of the 2019 paint.
Exact end shapes, current condition and repainting dates are unknown.

## Screening and exclusions

The [screen](../integrations/civil_dashes.py) checks guide 430–515 m
using the Nagao cloud and 940–4,850 m using the Koji cloud. It repeats the
existing [centre dash measurements](CENTER_DASHES.md). Filter the
orthophoto and classified low laser returns in 20 cm steps, then require
bright neighbours, continuous ground support and qualifying held laser
returns. Both channels must place each boundary within 61 cm of the
other and share at least 4 m of exposed surface. Neither channel alone
can cut a gap. Overlapping windows retain context on both sides.

Of 22 qualifying gaps, only three formed an uninterrupted sequence of
at least three at 8.75–11.25 m pitch, the same rule used for the
[southern markings](SOUTH_DASHES.md). The 19 remaining singles and
pairs stay unchanged. At Nagao, several plausible breaks appear after
the [warm flanks](FLANK_PAINT.md). None passed all tests in the 430–515 m
window. For example the two estimates of the end near 492 m differ by
80 cm, and the two following gaps fail the contrast or held-return check.
Preserve the transition and toll approaches. Never insert another gap
just because it would fit the rhythm.

In the approved run the lowest neighbouring median photo contrast is
67 levels, against at most 7.82 in the gaps. Neighbouring median LP
intensities are at least 1.66 times the local pavement level and held
medians at least 1.27. In the gaps these ratios stay below 1.07 and
1.12 respectively. Held points come from the same campaign and can
share registration bias. There is no correction to road or survey
coordinates.

## Reproduce

The preview reads the checked register and uses the common interiors.
The first command remeasures those three records and all warning counts.
The second repeats the whole northern search on the original local
survey. A changed frame, evidence digest or accepted group stops review.

```powershell
.work/tools/uv.exe run --offline --frozen python -m integrations.civil_dashes
.work/tools/uv.exe run --offline --frozen python -m integrations.civil_dashes --screen
.work/tools/uv.exe run --offline --frozen python -m pytest -q tests/test_civil_dashes.py tests/test_center_dashes.py tests/test_south_dashes.py
```

Processed FY2019 LP Ground and Ortho, Shizuoka Prefecture,
[Virtual Shizuoka via AIGID](https://registry.opendata.aws/virtual_shizuoka/),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The registered
window uses 08MF8008 and 08MF8018. Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright),
ODbL. See [data sources](../DATA_SOURCES.md).
