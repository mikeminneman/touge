# Reading pavement lettering

The warning **料金所有リ** announces a toll booth ahead. Read it from the far end back towards the car, with the left lane going south. The reviewed registration centres the five characters near guide metre 12,870 on the Hakone Pass approach. The [historical driving video](../DATA_SOURCES.md#driving-footage-reviewed-in-the-youtube-player) helps identify the message. It provides no sampled pixels, shapes, dimensions or offsets. Shizuoka Prefecture's FY2019 LP Ground and Ortho survey provides the metric observations on sheet 08NF0105 via AIGID under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The route guide uses © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).

## Running a review

With the local Skyline road and original licensed survey archives in place, run the following from the checkout. The first command writes only local diagnostic data.

```powershell
uv run --frozen python -m touge.pavement_text skyline --site
uv run --frozen pytest tests/test_pavement_text.py tests/test_inscription.py
node --test site/inscription.test.mjs
```

Open [the local inspection page](http://127.0.0.1:8711/inscription.html) on the project server. Choose a character. Hide the outlines, look at the two sets of laser returns, then bring the outlines back and try a lateral shift. Aerial cells show the darkest RGB channel at the original 20 cm pixel centres. The page shows the saved, rounded measurements. Moving a stroke here is a visual check and does not modify the registration.

## Mapping a new inscription

1. Check the source terms, scene date, direction and road access. Confirm the actual wording visually. Keep uncertain characters provisional. Record the surveyed sheet, its input file digests, the two pass IDs and the survey frame in a [route register](../routes/skyline.inscription.toml).
2. Use the EPSG:6676 tangent at the reference station. Set u forward and v to the left. Pick a bounded fit window for each character and one lateral range. Record the actual plaza extents and preserve all quality flags. This importer only handles a verified no-centreline approach in a single tile. Unsupported roads require a new review.
3. Draw original straight strokes on a 100 by 100 grid with right and down positive. They are angular approximations, with flat ends, mitred joins and no font dependency. Record a starting estimate for the centre, length, width, shear and stroke thickness in metres. Intersecting strokes are unioned before any road triangle is cut.
4. Fit position, length, width and shear separately to each airborne strip. Keep the stroke thickness fixed. Review changes to the registered pose against the two fits. The Gaussian response with a 9.5 cm standard deviation helps fit sparse returns. It is a modelling choice and has no bearing on a claim of sensor accuracy. Each pass needs at least 80 ground returns in each window, including 10 bright returns.
5. Test the response against the other strip and compare with shifts of 36 cm in both lateral directions. Require correlation over 0.70 and a margin over 0.25. Also compare the median aerial intensity inside the traced strokes with that in a ring 28–55 cm outside. Require at least 32 codes of contrast. Do not promote a different pose or evidence digest without repeating this review.
6. Follow the [private build checks](INSCRIPTION_CONTROL.md). Only after reviewing the parent roads and every clipped face, register the exact binary and position digests. Older builds with no lettering stay replayable.

## What the survey supports

| Character | Flight 91 hits | Flight 92 hits | Fit 91, test 92 | Fit 92, test 91 | Aerial contrast |
| --- | ---: | ---: | ---: | ---: | ---: |
| 料 | 302 | 123 | 0.865 | 0.872 | 85 |
| 金 | 242 | 105 | 0.833 | 0.847 | 57 |
| 所 | 292 | 105 | 0.854 | 0.829 | 60 |
| 有 | 354 | 106 | 0.885 | 0.844 | 67 |
| リ | 355 | 100 | 0.771 | 0.789 | 64.5 |

In these five windows the two passes contribute 2,084 ground returns. The largest correlation on any shifted control is 0.4752. The largest pairwise centre differences are 12.9 cm along the road and 3.7 cm across it. Both strips informed the shape review, so these are internal agreement checks. They cannot establish absolute road width, present condition or exact typography. All 36 flagged road rows remain flagged.

On the first private replay the transfer covered 4.53 m² with 316 white triangles on 61 original asphalt faces. The display surface gained 640 triangles. The paint uses the existing white material. It leaves collision, elevation, crossfall, pace notes and driving rules alone.
