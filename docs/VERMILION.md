# Red panels on the southern approach

Build 30 shows plain tarmac between the ordinary white lines on these two southbound bends. The FY2019 orthophotos show repeated red bands. Airborne returns show a brighter transverse pattern in the same lane. [The generator](../integrations/vermilion.py) uses both signals to place 62 short panels. Their function, surface material, present condition and effect on grip are unknown.

## Evidence

Guide distances are metres along the southbound Skyline survey, independent of timing and odometer distance. Coordinates use JGD2011 EPSG:6676 east, north and unmodified survey height. The panel endpoints below are signed lateral distances to the left of the fitted axis. They describe interior display crops, with a common 0.50 m longitudinal width. The two runs have different apparent paint wear. Colour fades toward the end of the Shakushi sequence. One original muted red material approximates both.

| Measure | Shakushi | Minami |
| --- | ---: | ---: |
| Guide interval reviewed | 9,946–10,010 m | 11,448–11,574 m |
| First and last fitted centres | 9,946.98–10,009.38 m | 11,449.02–11,572.50 m |
| Panels | 22 | 40 |
| Lateral crop | +0.70 to +2.32 m | +0.48 to +2.42 m |
| Spacing between adjacent centres | 2.82–3.12 m | 2.94–3.58 m |
| Training intensity ratio, weakest half-panel | 1.56 | 1.73 |
| Held intensity ratio, weakest panel | 1.62 | 1.74 |
| Held points inside panels | 152 | 363 |
| Largest LP to photograph centre difference | 0.175 m | 0.418 m |
| Smallest red contrast, either half | 3.93 | 13.08 |
| Flagged half-metre survey rows retained | 129 of 129 | 247 of 253 |

The station decimals identify fitted positions. Actual geolocation uncertainty exceeds this precision. The LP and photograph share a survey programme. The held points share the LP acquisition. Neither tests absolute accuracy against independent mobile data. Small differences in epoch, shadows and photographic registration can affect the results.

## Detection and rejection

1. Load the registered section cloud and original aerial sheets in [the route settings](../routes/skyline.vermilion.toml). Require the recorded source and linked survey frames. Keep classified ground returns within 13 cm vertically of the local road model, including grade, crossfall and crown. Split out the established one-in-five spatial holdout.
2. Look for LP intensity peaks in the left lane, using training points only. Fit each band independently in local tangent and lateral coordinates. Reject a missing peak, an unexpected additional peak, excessive skew, ambiguous width or inconsistent spacing. Do not extrapolate another panel to complete a sequence.
3. Compare each half of the strip and the held points to both the preceding and following pavement. Require at least 1.5 times the stronger background intensity and a 95th percentile absolute road height residual of at most 5 cm. Compare the opposite lane to its weaker background and reject ratios above 1.28.
4. Resample the original orthophoto every 20 cm along the guide. Require the peak within 46 cm of the LP estimate. Red excess is R minus the mean of G and B on an 8-bit scale. Each half must exceed both neighbouring backgrounds by at least 3.5 levels. Reject a comparable peak in the opposite lane. Require apparent widths from 0.40 to 0.80 m in the photo and 0.50 to 0.86 m from the bright LP returns. The 10 cm lateral sample step does not increase photographic resolution.
5. Register the half-panel measurements, before and after sample counts, surveyed footprint, held values, offsets and all original warning flags. Refuse changed evidence. The warm marking near 11,443 m, denser alternating pattern around 10,740 m, toll lettering, centreline interruptions and southern splitter remain separate questions.

## Surface and cost checks

Use the [matched build procedure](VERMILION_CONTROL.md). The unmodified recipe has no panel pass. Keep the same controls and add `-VermilionReference $control` to select the option. The controller checks the untreated package and binds the sparse transfer to that placement. A white-finish comparison needs its own completed red baseline.

Each mask splits only the original visible asphalt triangles on their existing planes. The matcher runs after the builder's edge and white transfers, before the optional Nagao flanks. It requires the exact ordered coordinates of every affected parent. The separate mesh insert has no collision. White triangles retain their positions. All new vertices are shared across the two material regions, and the surface retains its perimeter.

The offline Build 30 rehearsal matched 842 source triangles, produced 1,388 red triangles and added 1,084 asphalt triangles. This costs 2,472 additional triangles, 1,236 extra geometric vertices and one material section. The sparse transfer recorded 137,520 bytes. The original 128 × 128 BC1 texture used 11,064 bytes with mipmaps. These are intermediate file sizes. Package overhead and frame time require a built stage.

The registered footprint covers 56.62 m². Minimum clearance to existing white was 19.6 cm. The closest parent was 52.8 cm from the road edge. Maximum error against the original triangle plane was 0.056 mm. The smallest predicted triangle after placement measured 0.59 mm². The combined flanked preview retained 1,259,709 paired road edges and no interior cracks. A separate replay with the corrected Kojiri turn and tapered median produced the same sparse binary. Recheck the actual placement and monitor flicker and colour from drive height before accepting the finish.

Run `uv run --frozen pytest -q tests/test_vermilion.py` for the synthetic observation, geometry, placement and report checks. A new route needs a separately reviewed register and new source support. The current checks assume forward travel and left-lane strips.

Virtual Shizuoka FY2019 LP Ground and Ortho 08MF9150 and 08MF9173, Shizuoka Prefecture via AIGID, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), processed by Touge. Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
