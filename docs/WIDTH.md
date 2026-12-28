# Hakone Skyline road width

**The estimated median span between the outer painted lines is 6.31 m. The collision mesh spans a median 7.39 m including portions of the shoulders.** Both numbers describe the current model. No independent measurements of both outside pavement edges were available within the pilot to verify the 20 cm target.

[Open the local width review](http://127.0.0.1:8711/width.html?s=180) · [Browse all review intervals](../site/reports/width-review.csv) · [Inspect build measurements](../site/reports/summary.json) · [Check the vehicle survey](WIDTH_MMS.md)

![Original and refined paint spans, mesh width, centre adjustment and flagged sections](../site/reports/width.png)

## What changed

The [route configuration](../routes/hakone.toml) still samples the same projected 3,910–4,770 m interval. The original photo-guided centre trace was 858.39 m long. Following the laser returns along the centre stripe changes the plan length to 860.03 m. Distances below follow that revised survey axis from north to south. The midpoint of the exported mesh can move separately as the shoulders widen or narrow.

| Quantity | Minimum | Median | Maximum |
| --- | ---: | ---: | ---: |
| Original photo estimate | 5.24 m | 6.37 m | 8.34 m |
| Revised paint span | 5.62 m | 6.31 m | 8.38 m |
| Collision mesh width | 6.22 m | 7.39 m | 10.02 m |

The [width solver](../src/touge/width.py) and [roadside detector](../src/touge/margins.py) keep observations separate from the chosen collision surface.

1. **Align the surveys.** Trace the centre and two outer stripes on the 20 cm FY2019 orthophotos. Compare local laser intensity with both flanks 40 cm away in 10 cm lateral bins. Shift the survey axis towards a persistent centre stripe where supported. Original photo traces remain visible. A large shift may indicate a wrong feature or registration error.
2. **Fit each stripe and the road profile.** Search independently on each side, reducing the weight of bright returns above or below the road. Reject isolated reflections 70 cm or more from the aligned photo prediction. Keep a provisional estimate through gaps. Refit height, grade, bank and quadratic crown to class 2 ground returns inside the stripes, excluding 12 cm at either edge. A deterministic XY split keeps roughly one fifth of observations out of fitting and detection.
3. **Find pavement and roadside features.** Look for repeated height changes across the road, starting 45 cm inside the inferred paint. Require connected ground and samples on both sides of a break. A supported break beyond the stripe suggests a shoulder. A low trough between higher lips suggests a drain. A narrow, repeated band of elevated returns suggests a barrier. These shapes alone cannot establish surface material, drainage function or rail type. [Roadside checks](MARGINS.md)
4. **Build the surface.** Estimate margins from supported breaks, smooth isolated changes and constrain each side at survey stations. The automatic fit stays at least 5 cm inside a detected pavement limit and 15 cm inside a drain or barrier candidate. Where evidence runs out, the fit relies on paint and neighbouring sections. Mesh vertices sample the same fitted cross-section across both sides. The dimensions between stations are interpolated.

## What needs review

The audit recorded **1,399 of 1,721 stations** with at least one flag. It retains all 670 original photo warnings in 40 runs. Of those 670, 309 have supporting pavement breaks on both sides and only 20 have both laser stripes. Across the whole pilot, both stripes have laser support at 570 stations and both breaks have support at 1,131. The 2,869 pavement, 70 drain and 615 barrier observations count individual sides at stations. Nearby stations may follow one continuous feature.

The [audit script](../scripts/width_audit.py) checks that all 3,184 station-and-reason combinations occur exactly once in the 310 reported intervals. Reasons overlap. These are automated findings, with no claim of field verification. Low support remains visible after a fit. Start with the following locations.

| Local station | Finding and review priority |
| --- | --- |
| [180 m](http://127.0.0.1:8711/width.html?s=180) | The narrowest original photo measurement was 5.24 m. Two laser stripes indicate 5.70 m here. Breaks lie about 3.6 m right and 3.8 m left of centre. |
| [252–258 m](http://127.0.0.1:8711/width.html?s=255) | None of 13 stations has both breaks supported. Check each shoulder separately. |
| [280–308 m](http://127.0.0.1:8711/width.html?s=282) | One of 58 stations has two laser stripes. Check the suggested drains and the apparent widening. |
| [537–610 m](http://127.0.0.1:8711/width.html?s=570) | The longest weak-photo interval spans 147 stations. From 556 to 583 m there is no paired break support. Near 588–602 m, 12 stations across four intervals show a break more than 10 cm inside a predicted stripe. Check for a lip or gutter. |
| [730 m](http://127.0.0.1:8711/width.html?s=730.5) | The largest adjustment moves the axis 1.66 m left. Check the centre stripe against adjacent bends before accepting this alignment. |
| [758–789 m](http://127.0.0.1:8711/width.html?s=778.6) | All 63 stations have paired laser stripes, 49 have paired breaks. The 10.02 m mesh peak merits a check for extra paving even though both signals are strong at the peak. |

## What the accuracy checks establish

At 39,357 held-out interior points within the mesh, median absolute height disagreement was 1.32 cm and the 95th percentile was 3.22 cm. Eight other held-out interior points fell outside the mesh. On the shoulders, 6,688 held-out returns between the estimated paint and mesh limits were compared with the extrapolated profile. Median absolute disagreement was 1.49 cm, the 95th percentile was 4.51 cm and the maximum was 21.36 cm. The 44 differences over 6 cm flag 42 stations. A good height match can occur on a flat verge. It cannot prove the horizontal position of an edge.

Both [survey crossings](../VALIDATION.md) share one vertex grid. The exported surface had 666,603 paired interior edges, zero open interior edges and zero measured gap. [Synthetic tests](../tests/test_width.py) exercise known stripe spacing, asymmetric widths and corrections. [Seam tests](../tests/test_seams.py) deliberately introduce a 3 cm step. At [Kojiri](WIDTH_MMS.md), a separate check of the pilot's intensity detector found three interior stripe spacings within 4.8 cm of mobile estimates. The vehicle scan misses the pilot.

Published road dimensions give context. The [2008 NILIM case study](https://www.nilim.go.jp/lab/bcg/siryou/tnn/tnn0433pdf/ks0433.pdf#page=50) lists 6.5 m overall and 5.5 m for the carriageway. The [2016 MLIT yearbook](https://www.mlit.go.jp/road/ir/ir-data/tokei-nen/2016/pdf/d_genkyou38.pdf#page=8) labels 6.5 m as carriageway width. The [operator's 2024 resurfacing specification](https://siz-road.or.jp/cms/wp-content/uploads/2024/06/%E8%A8%AD%E8%A8%88%E6%9B%B8.pdf) specifies 15 cm white and 20 cm yellow markings for work in Gotemba. None supplies station-specific pavement limits here. [GSI road edges](https://service.gsi.go.jp/kiban/contents/screen/basismap/documents/FGD_DLFileSpecV4.1.pdf#page=39) can include shoulders and [GSI positional standards](https://www.gsi.go.jp/kiban/towa.html) cannot certify this tolerance. Keep the observed variation until surveyed sections with matching endpoints and comparable dates can test both sides.

## Save and replay corrections

1. In [Width review](http://127.0.0.1:8711/width.html), select a reason and step through the intervals. Compare the photo, intensity, ground residual and profile. Offsets are positive left in the survey frame. Stored edge pairs are unsigned distances in right, left order.
2. Choose a side in **Corrections**, set the distance from the survey axis (1.8–5.8 m) and taper radius (2–50 m), record the evidence and choose **Save anchor**. Each edit snaps to the nearest station. A cosine taper fades the adjustment to zero at the radius. Same-side anchors must be at least the larger radius apart.
3. Browser drafts stay local. **Export JSON** saves the full set. Review and save it as `routes/hakone.width.json`. Keep scenery edits in their separate overrides file. Version 1 corrections must match the project and the fingerprint of the ordered survey XY coordinates. Recheck edits against changed geometry if the frame differs. The reported baseline has zero manual anchors.
4. Regenerate, reload and inspect the edited side and neighbouring sections. The solver applies anchors after the automatic fit, so an edit can override a proposed limit. Check warnings for clearance and shoulder height. Re-run the reverse export when maintaining both directions.

```powershell
uv run --frozen touge generate --route routes/hakone.geojson --site
uv run --frozen python scripts/width_audit.py
uv run --frozen touge export --project hakone --reverse
uv run --frozen pytest -q
node --test site/dashboard.test.mjs site/width.test.mjs
```

The generator writes `data/processed/hakone/width-audit.json` and the local viewer's `site/generated/width.json`. The audit script refreshes the aggregate chart and review CSV without copying correction notes. See [viewer controls](../site/README.md#reviewing-the-width) and [data credits](../DATA_SOURCES.md).
