# Measured centre dashes

The Shakushi trial replaces **81.12 m of continuous white paint** with the
existing asphalt material, spread over 22 interruptions between guide
stations 8229.6 and 8445.0 m. The [review register](../routes/skyline.center-dashes.toml)
keeps the two observations of each gap separate. No gap is created by
extrapolating a repeating pattern or by treating missing returns as asphalt.

## Evidence and limits

Use the forward Skyline guide in EPSG:6676 metres. The road samples supply
the local tangent, bank, crown and survey Z. Registration is checked against
the Shakushi section frame and the continuous stage frame. The aerial and
laser channels come from the same regional survey programme. A held subset
of the airborne returns is a repeatability check, not a vehicle survey.

The [evidence pass](../integrations/dash_evidence.py) samples FY2019 Ortho
sheets 08MF9100 and 08MF9110 every 20 cm along the road. It compares the
brightest mean RGB within 65 cm of the centre with local asphalt 0.8–1.4 m
away. The longitudinal Gaussian has a 20 cm standard deviation. The gap
must stay below 19 brightness levels of contrast. Both neighbouring marks
must exceed 24 at their median.

The second channel uses classified LP Ground points within 13 cm of the
fitted surface. Compare mean intensity within 23 cm of the centre with
local asphalt 0.78–1.42 m away. Filtering the point sums and counts uses
a 30 cm standard deviation. Every seven-sample neighbourhood must include
at least three centre and ten asphalt training returns. Each bright mark
and gap must also contain at least four held centre returns. The LP
threshold is 1.30 times the nearby asphalt signal. The two sources must
agree on each boundary within 61 cm and overlap for at least four metres.

| Check across all 22 gaps | Weakest neighbouring mark | Strongest gap |
| --- | ---: | ---: |
| Median photo contrast on a 0–255 scale | 32.73 | 9.31 |
| Median training intensity ratio | 1.52 | 1.08 |
| Median held intensity ratio | 1.35 | 1.09 |

The gap interiors contain 279 held returns in total. A shared lighting,
fit or registration bias can still affect these readings. Existing road
warnings remain visible. The register applies only to this reviewed run.
The timed start and the short blocks by the Shakushi viewpoint are excluded.

## Transfer

The [mask generator](../integrations/center_dashes.py) intersects each
pair of measured intervals and snaps inward to the original transverse
rows. This shortens the combined 99.60 m of overlapping evidence to
81.12 m of displayed interruptions. Individual cuts are 2.40–4.41 m.
The difference is visible and should be considered when assessing the
dash rhythm at speed. It is not a survey of the exact paint thickness.

Every cut must cover an unbroken centre stripe and have complete end caps.
The check rejects partial outer triangles, notches, shifted corners,
unpaired edges and overlaps with the optional Kojiri fork mask. Reviewed
XYZ triplets are pinned individually per window. The road and all other
paint retain their original corners, elevations and winding.

Use compact display geometry and reviewed apron paving. If the
[Kojiri gaps](FORK_PAINT.md) are requested, prepare that register first.
The dash pass then owns **one** late material transfer for the combined
mask. The two adapters must never run separate transfers over the same
indices. The local preview uses this same combined register. Report
verification checks the original baked contact-material counts separately.

Run the synthetic regressions and verify an opted-in private report with
the following commands. Omit `--with-fork` for a dash-only stage.

```powershell
uv run --frozen pytest -q tests/test_center_dashes.py tests/test_fork_paint.py
uv run --frozen python integrations/center_dashes.py PREPARED REPORT --with-fork
```

## B14 offline control

| Mode | White triangles moved | Display tarmac | Display paint |
| --- | ---: | ---: | ---: |
| Unchanged compact mesh | 0 | 592,037 | 242,579 |
| Centre gaps only | 632 | 592,669 | 241,947 |
| Centre and Kojiri gaps | 697 | 592,734 | 241,882 |

These display counts precede the private builder's normal verge cuts.
The offline combined helper replay used the original geometry,
placement and road UV settings with placeholder ground material names.
After verge processing the tarmac count went from 572,511 to 573,208.
The helper checked all 727,737 original white corners. It added 76 road
vertex records and removed 580 unused paint records. No new triangle,
texture, material slot or collider was needed. All source GLBs and the
stage file remained byte-identical. The replay does not establish how the
markings read from a moving car.

Source credit goes to Shizuoka Prefecture, Virtual Shizuoka FY2019 LP Ground
and Ortho via AIGID, processed by Touge under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
See [data sources](../DATA_SOURCES.md).
