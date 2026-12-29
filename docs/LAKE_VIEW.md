# Lake View parking and marshal fit · 4.CE.013

The [operator](https://www.ashinoko-skyline.co.jp/service/) identifies a car park at Rest House Lake View. In the direction from Nagao to Hakone Pass, the two earlier mapped lots around guide 6,690 and 7,110 m are on the right. FY2019 sheet 08MF9162 shows angled spaces, a planted island and an aisle on the left before the lake view. This is our best match for Mike's description. The event positions are artistic choices. The [survey credits](../DATA_SOURCES.md) apply to the local plans.

## Find the group on a drive

The reference tangent at guide 10,960 m corresponds to 10,704.93 timed metres. The car registers at 10,710.83 timed metres. Look left for an angled car with two standing crew on its road side. Check the feet, wheels, visual stance, post, shoulder and view through the bend. The gameplay surface is grass. A full paved lot and stalls are absent in this build.

All measurements use metres. The origin is EPSG:6676 east 44957.650560, north −88930.098972, raw LAS Z 995.059452. The local axes point forward along the tangent (0.99950933, 0.03132265) and to the driver's left (−0.03132265, 0.99950933) in east and north. The car axis turns 69° left from the tangent. Local render coordinates instead use east offset, absolute elevation and south offset. The [event plan](../routes/skyline.events.json) uses east and north offsets in the layby records. Its vehicle bearing is clockwise from north.

| Reference | Forward, left | Ground Z | Road gap | Paint gap | Post gap |
|---|---:|---:|---:|---:|---:|
| Security car | 6.78, 10.37 | 995.793 | 4.202 | 4.093 | 5.836 |
| Orange crew | 4.00, 7.00 | 995.529 | 2.500 | 2.440 | 7.169 |
| Yellow crew | 8.00, 6.40 | 995.618 | 2.422 | 2.311 | 3.542 |

Gaps use the padded rotated bounds in the reviewed placement report. The car and nearest crew bounds are 0.842 m apart. All 2,538 sampled driver segments in both directions clear the group by at least 5.47 m in plan. The nearest of 93 nominated replay segments is 60.62 m away. These checks cover lines to targets, not the entire camera field.

The earlier ground study sampled 99 points per envelope over a 5.5 × 2.4 m car box and two 1.1 m squares. The car plane rises 5.82% along its axis and falls 1.35% to its left. Maximum sampled departure is 7.85 mm. The 742 ground returns beneath this box are within 12.73 mm of the fit at the 95th percentile. The two crew boxes contain 77 and 63 returns. The collision mesh differs from the visible ground by up to 19.64 mm across the three grids and 1.74 mm at the four assumed wheel positions. The terrain and laser fits share survey control. The estimates do not prove actual tyre contact.

## Separate surface proposal

The optional apron selects 334 complete B43 visible ground triangles covering 236.325 m². It keeps the same vertex lattice, covers the rotated footprints with at least 1.92 m to its boundary, stays clear of the apparent planted island and has zero positive-area overlap with road or paint. The mask stops within the observed parking area. Its perimeter follows mesh edges and is approximate. Before any use, match native triangle corners, recheck the terrain revision and review the edge line, existing post, stall markings and unchanged grass contact. Do not use preview face numbers as native indices.

The private notebook draft keeps the adjacent registration issues and all 57 flagged half-metre survey rows at guide 10,955–10,983 m. No live road, ground, scenery override or confidence flag changed.

## Reproduce locally

The revised survey measures a minimum plan distance of 132.49 m from the padded event group to the brush envelopes in the B43 low cover layer. It checks grass patches separately. The radius correction leaves both apron selections unchanged.

With the original B43 check, registered sward, local survey, and the lead's reviewed event plan available, run

```powershell
uv run --frozen python -m integrations.lake_view
uv run --frozen python -m integrations.lake_view --events .work/skyline/rally-controls/reviewed-v2/survey.json
uv run --frozen python -m pytest tests/test_lake_view.py -q
uv run --frozen touge notes --project minami --check .work/reviews/layby/minami.sections.json
```

The first run produces the survey plan and two JSON records in `.work/reviews/layby/`. The second writes the rotated reference comparison in its `event/` subdirectory. The marked plan is `event/plan.png`. The notebook is a separate local draft. Keep all survey crops, generated reports and game material local.
