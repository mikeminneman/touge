# Surveyed utility lines at Nagao

The [route register](../routes/skyline.utility.toml) contains five measured support locations and ten spans. The optional [generator](../integrations/utility_spans.py) draws four poles and seven wires. One wire crosses the approach behind the timed start. Three continue along each of two bays on the driver's left. No wire has a free end.

## Position and support

Coordinates are east, north in EPSG:6676 and the original LAS elevation in metres. The fitted station projects onto the reconstructed centreline. Elapsed distances below use the stage gates and the timing start near fitted station 249.86 m. A negative value is behind the timer. Direct projection onto the original guide gives a different station, especially at the first support 25.21 m right of the road. Both checks are in the register.

| Pole | Fitted station m | Elapsed m | Height above ground m | Elevated hits by flight 140 / 141 | Ground hits | Draw |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 0 | 215.984 | −33.78 | 10.24 | 18 / 15 | 3 | Yes |
| 1 | 245.695 | −4.16 | 11.14 | 32 / 14 | 3 | Yes |
| 2 | 286.378 | 36.55 | 11.50 | 10 / 20 | 3 | Yes |
| 3 | 326.782 | 76.97 | 11.47 | 9 / 21 | 7 | Yes |
| 4 | 360.812 | 110.92 | 11.50 | 16 / 17 | 1 | Withhold |

The source is Virtual Shizuoka FY2019 LP Ground, Shizuoka Prefecture via AIGID, sheet 08MF7047, processed by Touge under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The guide is derived from [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). No game media or external photographs enter the generator.

The observations are hand selected. Look for a vertical stack spanning several heights, a change of curvature at the top and a continuous high trace toward another stack. Recheck these against both flight strips. They come from the same airborne campaign and cannot establish independent measurement accuracy. The review preserves all five existing road flags. It does not settle road width, wire type, ownership, exact conductor count or date of construction.

At each support the generator takes class 2 ground within 0.29 m and checks the median against the register. It counts class 1 returns more than 0.8 m above that median, requiring at least eight in each flight, nine occupied metre bins and a measured top within 5 cm. Every registered wire attachment has at least two nearby support returns within 0.50 m in height and one within 0.36 m. At pole 3 the nearest matches are within 27 mm and the three retained endpoints lie within 0.11 m of the pole axis.

| Bay | Hits per wire from both strips | Midpoint sag m | Decision |
| --- | --- | --- | --- |
| 0–1 | 131 | 1.361 | Keep the strongest crossing only |
| 1–2 | 88, 143, 58 | 1.05, 1.10, 0.55 | Keep three repeated traces |
| 2–3 | 89, 132, 68 | 0.91, 0.91, 0.47 | Keep three repeated traces |
| 3–4 | 72, 117, 65 | 0.46, 0.77, 0.19 | Withhold the complete bay |

For a new trace, project returns along the straight horizontal chord between shaft centres and divide by length to obtain `t`. Fit signed offset to the left of this chord linearly. Fit absolute height to `(1-t) z0 + t z1 - 4 t (1-t) sag`. Review these coefficients, then record the two offsets, two levels, sag and counts. Verification excludes the first and last 0.85 m of the span and accepts class 1 returns within 10 cm in both lateral offset and height. A return can support only one wire. Each flight must provide at least 20 returns, no gap of 6 m or more and a separate fitted curve within a conservative 15 cm error bound throughout the span. Missing evidence stops generation. Other traces above the road rely mainly on one flight. They remain absent.

## Appearance and checks

* The shafts and brackets reuse the existing dull coping material. Crossed double-sided ribbons use the existing cable material. The shaft radius of 0.17 m approximates lower shaft circle fits of 0.170, 0.182, 0.187 and 0.145 m. A vertical cylinder and short brackets are visual approximations. Surveyed tips, ground levels and sag remain fixed. Nearby incoming and outgoing ends share a bracket.
* Each wire follows the measured parabola with at most 10 mm of vertical chord error. The 44 mm ribbon width is a visibility choice. At 1,920 pixels wide and a 70° horizontal field of view, a broadside ribbon projects to about one pixel at 60 m. The crossed planes reduce edge-on disappearance. Thin lines may still shimmer. Check the opening at speed with the intended anti-aliasing and revisit the appearance if it distracts. There is no emission, shadow card or collider.
* The first trial put pole 4 in the target ray of replay camera 2 near stage distance 361.68 m. The ray passes 0.144 m from the registered axis. A lower shaft circle fit to 18 returns gave about 0.207 m radius and a centre only 0.074 m from the ray. The final trial ends at pole 3. Future changes must clear every camera target ray and keep a half metre in plan between each shaft surface and those rays.
* In a scratch copy of the Build 20 input the four supports clear the entire pavement by at least 1.094 m. The conservative crossing clearance is 8.964 m. The nearest furniture and marker clearances are 0.658 m and 2.938 m. The nearest tree stem is 3.646 m from the projected geometry. Native branch outlines are unknown. The four roots match the collision and display centre heights within 3.2 cm. All 502 marker positions and the original 232 rail runs, 1,426 posts and 17 wall records survived. All 93 existing camera target rays cleared the trial. These are offline comparisons with the existing camera and marker plans. A simulated report exercised the added template counts. A new package and an in-game drive are still required.
* The additional 21 strips use 200 cap and 552 cable triangles, for 752 total. The trial added no texture or material. Its template prefix is `touge_utility_`, keeping guardrail IDs and totals separate. The pooled display sections for this control were 16,792 cap and 128,152 cable triangles.

## Repeat or remove

Add `-UtilitySpans` to the [private build wrapper](../scripts/build-stage.ps1). It runs `add_utility(target, survey_folder)` after the optional coping fit and before planting. Use the pre-existing LP archive under `data/raw/2019/LP/Ground/08/MF/70`. The generator pins the archive, guide, lanes, fitted frame, pavement, terrain and resolved scenery. Its validation record binds the source, prior furniture, new strips, collision and existing DDS files.

1. Keep the same unmodified pre-utility `-CopingControl` for every pass. Applying the lines first would invalidate the exact input used to fit the wall tops.
2. Generate a fresh dry control with `-UtilitySpans` and the desired coping setting. Use the resulting manifest for `-FlankReference` if warm paint is wanted. A pre-utility flank reference describes a different stage.
3. Generate planting against the matching dry preview and repeat the same flags for the planted pass. The original survey trees remain separate. The low-plant filter reserves the pole footprints. The stand and fringe generators also reserve the wire chords in plan. A new dry control or different draw limit requires a new planting plan.
4. Review the verified local preview. The generator keeps utility IDs separate from roadside IDs. The archived digest binds the Utility lines label to the placed strips. The preview and private report pool cap and cable triangles by material, so use the roadside inventory for guardrail lengths and the independent utility record for wire counts.

Run the independent checks from the checkout.

```powershell
uv run --frozen pytest -q tests/test_utility_spans.py
uv run --frozen python integrations/utility_spans.py $prepared $report --markers $markers
```

With slim markers the verifier also accepts their conventional path beside the private build's `acr` directory. Omit `-UtilitySpans` to restore the original geometry. Keep the survey register to preserve the reviewed observations and the camera hold. Rebuild dependent plans when the optional layer changes.
