# Reading a roadside cross-section

The white stripe, the edge of the paved shoulder, the bottom of a channel and a barrier can occupy four different positions. The [margin detector](../src/touge/margins.py) searches the survey for each feature outward from an independently supplied stripe. It produces **candidates to review**. The geometry alone cannot establish that a surface is asphalt or that a raised object will stop a car.

## Coordinates and inputs

Use `detect(road, points, classes, intensity, lines)` with the fitted road and the original [Virtual Shizuoka](../DATA_SOURCES.md) corridor arrays. Use the full crop, including returns outside the fitted pavement. Positions are east, north and unmodified survey Z in metres, with XY in JGD2011 Japan Plane Rectangular CS VIII (EPSG:6676). The detector drops the same withheld XY locations as the road fit. It extrapolates local grade, crossfall and quadratic crown and measures each point's height relative to that extrapolation.

Each row of `lines` and of the four outputs corresponds to one fitted station. The two columns are **right, then left**, looking along increasing station. Both distances are positive outward from the fitted centre. Use NaN for an unknown position. A missing stripe disables that side of the search. Keep the same centreline for all layers when comparing or measuring offsets.

| Field | Interpretation | Evidence |
| --- | --- | --- |
| `lines` (input) | Search origins, 45 cm inside the paint for this pilot | Observed or estimated upstream, with their own quality flags |
| `pavement` | First supported height break outside each search origin | Ground departing from the fitted surface, e.g. a curb or shoulder drop |
| `drain` | Possible gutter bottom | A sampled low point between two higher lips |
| `barrier` | Possible rail or closely spaced posts | A narrow, repeated group of elevated returns |
| `support` | Strength of evidence for the pavement break, 0 to 1 | Zero for an unknown break. The score gives no probability or accuracy guarantee. |

Subtract the actual paint offset from `pavement` to inspect the apparent shoulder on each side. Add the two pavement distances to estimate the span between breaks only where both are present. A smooth gravel verge can merge into pavement with no height change. A low curb can be part of a concrete gutter. A misregistered stripe can put the true break inside the search origin. Review the imagery and surrounding profiles before including the shoulder in a driving surface.

## What triggers a detection

1. **Ground.** Aggregate class 2 residuals in 10 cm transverse bins at stations within 1.25 m along the road. Limit extreme contributions to ±40 cm. Search up to 2 m beyond the supplied origin. Stop at sparse coverage or where the inward 30 cm band has already left the extrapolated road by more than 7.5 cm.
2. **Edge.** Compare adjacent 30 cm bands with at least eight returns each. Require a 4.8 cm change in their means and at least 5 cm departure in the same direction in the band 20–50 cm beyond the candidate, with six or more returns. At least three station rows must separately show a change larger than 2.5 cm in that direction. Resolve a broad transition by selecting the strongest change within 20 cm of onset. Support combines the measured step (50%), point counts (25%) and relative local intensity contrast (25%). A bright stripe alone cannot supply an edge.
3. **Channel.** Look for a sampled 20 cm bottom at least 4 cm below both flanking bands and more than 2.5 cm below the extrapolated road. Require three station rows to corroborate the depression. If the surface recovers quickly, accept the measured inward drop of at least 3.5 cm within 31 cm of that trough. Exclude the far rim from the usable shoulder. Ignore depressions farther than 50 cm beyond a detected pavement break.
4. **Raised object.** Search for returns outside class 2 between 40 cm and 1.2 m above the reference surface. Within 3 m along the road on either side of the station, require at least seven hits over three or more rows, including local support. Most must lie in a 40 cm band with less than 17 cm vertical standard deviation. Reject tall clutter, large offsets from underlying ground and candidates inside a detected pavement break. A nearby bush or fence can still resemble a rail, and sparse cables may be missed.

The windows overlap. Adjacent detections may describe one physical feature. No return can mean occlusion, sparse sampling or a road feature below the survey resolution. Keep these gaps visible during review.

## Checks and limits

Run `uv run --frozen pytest -q tests/test_margins.py`. The synthetic road includes an 8% descent, 5% banking, a quadratic crown, a varying curb offset, a narrow gutter, a raised rim and a rail. Tests also exercise an isolated dense scan, missing coverage, tall clutter, a bright flat stripe and perturbations to held-out points. Synthetic tolerances measure algorithm behaviour on known geometry. A 10 cm bin size does not establish 10 cm field accuracy.

The [Kojiri vehicle survey](MMS.md) samples a different part of the road. Independent end-to-end pavement width on the pilot still requires aligned observations of both physical edges. See [validation](../VALIDATION.md) for the run-specific results.
