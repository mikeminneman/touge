# Checking paint spacing with vehicle LiDAR

**At Kojiri, the vehicle and airborne estimates of paint spacing differed by 2.3 cm and 5.1 cm.** Only two of nine adjacent 2 m windows resolved both markings in both surveys. These are interior stripes at a junction. Pavement continues beyond the lines on both sides. The [vehicle footprint](MMS.md) ends short of the pilot.

![Kojiri orthophoto, airborne and vehicle intensities and a row for each 2 m interval](../site/reports/width-mms.png)

## What this tells us

The two stripes yielded nine matched positions across the windows. Vehicle detections lay a median **11.9 cm** farther east along the transverse axis. A common displacement of both lines cancels from their separation. Check edge locations and widths separately before merging data. We made no adjustment to the surveys or the pilot.

| Local interval | Airborne spacing | Mobile spacing | Mobile minus airborne |
| --- | ---: | ---: | ---: |
| 4 to 6 m | 3.175 m | 3.152 m | −2.3 cm |
| 6 to 8 m | 3.155 m | 3.104 m | −5.1 cm |

The two observed differences are within 20 cm. **The pilot's pavement-width target remains unverified by this check.** The adjacent samples cover just 4 m in one hand-selected area. Neither sensor has been tied to independent surveyed control here. The signal depends on scan angle, surface condition and support. Changing the minimum contrast ratio from 1.30 to 1.20 gives three paired windows with a maximum absolute spacing difference of 5.2 cm. At 1.40 none remain. The [full results](../site/reports/width-mms.json) include every attempt and both sensitivity checks.

## Does the pilot's intensity detector find these lines?

The separate `pilot_contrast_check` in the results keeps the same mobile reference and runs [the pilot's transverse contrast function](../src/touge/width.py) on airborne intensity alone. It averages the occupied cells into 10 cm lateral bins in each 2 m interval, applies a Gaussian width of 0.65 bin to sums and counts before dividing, and requires the strongest score per search band to exceed 0.20. The mobile positions play no role in selecting the peaks. The test isolates the contrast function. The pilot also uses orthophoto alignment, along-road tracking and elevation filtering.

Ten stripe positions matched. The median vehicle offset was +11.9 cm, with a maximum absolute difference of 17.5 cm. Three intervals supported both lines. Their spacing differences were −2.4 cm, −4.8 cm and +0.4 cm, respectively, from 2 to 8 m along the local axis. These observations overlap the rows above and cannot be counted as additional reference data. The agreement supports using local contrast to locate reflective markings. Extracting pavement limits still requires separate evidence beyond those markings.

## How to repeat the comparison

Run the [Kojiri survey steps](MMS.md#reproduce-the-complete-check) through `scripts/compare_mms.py` once. The following command reuses the verified mobile crop, airborne crop and 20 cm orthophoto. Omit `--site` to keep outputs under `data/processed/hakone/`.

```powershell
uv run --frozen python scripts/width_mms.py --site
uv run --frozen pytest -q tests/test_mms_width.py
```

1. Inspect the orthophoto for a reasonably straight approach with two interior markings. Both surveys use the same local grid. The origin is 43,576.95 m east, −85,232.00 m north in EPSG:6676. The longitudinal axis follows the normalized vector (0.18, −1). Positive offset points left looking south. The frame measures projected spacing perpendicular to this fixed axis. The calculation uses XY only.
2. Use class 2 returns independently in each survey. Collapse repeated points in each 5 cm square into one mean position and intensity. Split the approach from −8 to +10 m into nine disjoint 2 m intervals. Search from 0.90 to 2.10 m either side of the local axis at 2.5 cm increments. A search increment describes sampling, without implying absolute accuracy.
3. Compare a 20 cm band to the brighter median of two 20 cm bands centred 27 cm to either side. Require at least four occupied cells per band, with support in both longitudinal halves. Require a median intensity ratio of at least 1.30 and three or more cells meeting that ratio across both halves of the central band. Select the highest ratio and take the median bright-cell offset. This rejects many partial scans and broad bright surfaces.
4. Subtract the western offset from the eastern offset separately per sensor. Leave unsupported observations empty. The photograph sets the search area and provides context. Neither survey supplies a target position to the other. The image uses separate intensity scales, from the 10th to 98th percentile per survey. White dashed lines show the 5 m comparison strip on the wider orthophoto.

Source [Shizuoka Prefecture, VIRTUAL SHIZUOKA FY2019](https://registry.opendata.aws/virtual_shizuoka/), sheet 08MF8048, accessed 2026-12-28 via [AIGID](https://github.com/aigidjp/opendata_virtualshizuoka). Cropped, transformed, aggregated and plotted by Touge under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See [source notes](../DATA_SOURCES.md).
