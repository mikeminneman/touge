# Kojiri sign finishes

The [optional sign module](../integrations/sign_finish.py) produces two original, unlettered enamel finishes for the [Kojiri island fixtures](../routes/skyline.fixtures.toml). Standalone review writes to a fresh comparison directory. The private builder uses these finishes only when explicitly selected.

## Measured and inferred features

The frame is JGD2011 / Japan Plane Rectangular CS VIII (EPSG:6676), easting and northing in metres, with the original LAS heights. Guide stations are forward distances from Nagao.

| Panel | Evidence | Proposed finish |
| --- | --- | --- |
| K4, 4,978.44 m | A 0.904 × 1.19 m rectangular face on two supports. The mobile colour and return intensity both change near 852.08 m, about 26 cm below the 852.34 m top. | Pale grey-blue header across the top 28 of 128 texture rows, deep indigo below. Leave both fields free of lettering, emblems and arrows. |
| K5, 4,976.80 m | A 0.711 × 0.65 m inverted triangle on one support. The central returns are red-biased. The pale perimeter lies close to an existing folded rim. | Even, muted oxide red on the existing courses. Keep the rim, back and support unchanged. |

The measurement used [Virtual Shizuoka FY2019 MMS Ground](../DATA_SOURCES.md), 08MF8048, point source 116, Shizuoka Prefecture via AIGID, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). No image pixels or third-party surface assets are in the proposed finishes.

To recheck the division, use the K4 horizontal axis from the first to the second measured profile point and its left normal. Take points within 3 cm of that plane and 40 cm of the horizontal midpoint, at heights 851.97–852.18 m. In eight 10 cm vertical strips, test horizontal splits at 1 mm intervals from 852.02 through 852.13 m. Minimize disagreements with the upper region classified by intensity below 25,500 or, in a separate pass, red above 112 on a 0–255 scale. The best splits were 852.071–852.076 and 852.081–852.086 m respectively. Both observables share the same scan. These ranges describe the fit and cannot certify millimetre accuracy. Laser response, daylight, occlusion and the camera's blue cast make exact paint colour uncertain.

The K4 face is nearly square to centreline observers between guide 4,930 and 4,967 m. K5 appears almost edge-on before the vehicle passes its plane near 4,967 m. These are geometric sight directions without an occlusion or in-game visibility test. Do not paint the shared metal reverse. An apparent narrow yellow band on the K5 support has weak intensity contrast and no confirmed reflector function. The other large approach boards lack independently resolved supports. Leave those placements open.

## Inspect privately

Use a fresh output folder alongside the other private studies. Set `$prepared` to the matching prepared directory identified by a verified dry job's `paths.json` and `$newReview` to an unused destination outside that stage. The CLI needs the [pinned local builder](ACR.md) Python source on its import path. The numerical tests use the project environment alone.

```powershell
uv run --frozen python -m pytest -q tests/test_sign_finish.py tests/test_fixtures.py
uv run --frozen python -m integrations.sign_finish $prepared $newReview
```

The output holds two BC1 DDS candidates, decoded PNG proofs and `sign-finish.json` with source, registration, stage and material digests. The Python API `integrations.sign_finish.propose(stage)` returns two RGB arrays keyed by `indigo` and `oxide`, plus a review receipt. It performs no export. The CLI additionally checks both original DDS files against a deterministic regeneration and decodes the proposed colours before publishing the comparison folder.

* Registration binds the observed records, guide, lane file, fixture inventory and placed strips. An unrecognized profile, changed UVs, moved placement or any other panel sharing either enamel stops the review. The metal texture remains shared.
* In the pinned builder, each strip starts at V = 0 and extrudes to V = 1. The terrain UV wrap pass excludes these strips. K4 maps U from the first profile point to the second and V from the top to the bottom. On K5 each of fifteen 40.625 mm courses runs upwards and starts again at V = 0. A full triangle graphic would repeat fifteen times. The oxide candidate stays uniform.
* The B20 control has one double-sided indigo quad and fifteen oxide quads, totalling 64 triangles. The two 128 × 128 candidates use the same two material sections and 11,064 bytes each including mipmaps. Added geometry, material slots and raw DDS bytes are all zero. Final package compression and in-game appearance remain untested.

## Before adding readable content

The mobile scan contains partial markings. The licensed 2014 junction photograph shows several boards from another view. The recorded drive observations do not tie specific text to these panels. Keep the fields blank until a reviewer establishes the same panel, side, date and orientation, records the exact reading and verifies reuse rights for the lettering and symbols. Preserve conflicting observations separately. A future implementation can typeset verified content with a suitably licensed Japanese font and original vector artwork, then check mirrored text and directions in both views. K5 would first need a continuous face UV or a separate registered face. Omit any uncertain drive instructions.

## Optional private build

Add `-SignFinish` alongside `-Fixtures` to an approved [private Skyline command](JUNCTIONS.md). The equivalent [recipe option](STAGE_RECIPE.md) is `sign_finish = true`. Check the survey credits, review the standalone proof first and allocate a fresh archive for the trial. Leave the switch off to return to the standard enamel on the next build. No installation step is included.

The final preparation pass runs after any utility, coping and planting edits. It checks the registered scene and both original DDS files, replaces those two files in the fresh private input, then records `render/touge_sign_finish.json`. Stage JSON, collision and geometry stay unchanged. An interrupted verification restores both originals on a handled error. Generate the receipt separately for each preparation. Reusing an older receipt after edits to the scene or collision will fail validation.

Packaging checks both complete BC1 mip chains in the output container along with the sign strip counts. Review checks the material receipt hash against the job manifest. The resulting archive shows **Kojiri sign finish** only with matching evidence. A browser texture is an approximation of the in-game result. Record the selected job and compare both signs in motion before promoting a change.
