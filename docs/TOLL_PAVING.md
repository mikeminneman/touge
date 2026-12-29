# Pavement through the two Skyline toll plazas

The 29 December review called for paving around the raised toll islands. The visible grass here came from the terrain finish. The nearest low planting envelope was 18.81 m away. This review changes the visual assignment of whole faces only. It provides no new evidence about toll lane widths, heights under roofs, friction or whether any extra lane can be driven.

## Local review

Open [Hakone, 735 m](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&m=735&pitch=-6&map=0&tolls=1) or [Minami, 12,925 m](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=40&m=12925&pitch=-6&map=0&tolls=1). Switch **Paved toll islands** to compare at the same pose. Ride past the gates and look along both kerb edges. The matched current stage starts paved. An archived reference starts with its original surface unless the link requests the study. The independent [six-camera split](http://127.0.0.1:8711/generated/projects/skyline/Toll-comparison.html) uses local diagnostic projections and flat material colours.

| Plaza | Guide window in metres | Existing ground triangles moved | Plan area |
|---|---:|---:|---:|
| Hakone | 705–769 | 8,038 | 220.61 m² |
| Minami | 12,920–12,960 plus enclosed holes in this apron | 6,083 | 165.41 m² |

Use [the registered footprints](../routes/skyline.toll-paving.toml) only on the reviewed parents. The guide and apron boundaries are projected east and north in metres, JGD2011 Japan Plane Rectangular CS VIII, EPSG:6676. The preview is local east, north, up. Native stage coordinates are east offset, survey height, south offset. Keep the original height datum. Ground and pavement already have the same winding and elevation in both representations after conversion.

At Hakone allow whole faces meeting the kerb with positive area and all corners within 0.40 m of the island when it extends outside the recorded paving. The remaining 40 contacts outside the apron sit behind the outer edge and below the cap. At Minami close the holes inside the combined apron and through lane only. No positive-area intersection with the lane is allowed. Actual outer grass, the departure divider, other junctions and the booth, kerb and nose models remain unchanged. At 754 m a piece of pavement still shows through the top of the left concrete kerb by up to 33 mm. Track the [separate height study](EXIT_KERB.md) under 4.157. Review this selection again after a kerb adjustment.

## Reproduce the review

Use the matching local Build 43 paths manifest as `$manifest`. The 3D review needs only this command and the archived stage. The six-camera diagnostic is an extra local artifact.

```powershell
$prepared = (Get-Content -Raw -LiteralPath $manifest | ConvertFrom-Json).prepared
$root = "site/generated/projects/skyline"
uv run --offline --frozen python -m integrations.toll_paving $prepared "$root/history/b43" --out "$root/toll-paving.json"
uv run --offline --frozen python -m pytest tests/test_toll_paving.py tests/test_toll_paving_native.py -q
node --test site/toll-paving.test.mjs
```

The Build 40 preview also reproduces the 276,765-byte review with SHA-256 `ec112231656fa19faadbd6cd6d3f079abfd51e194f44f2647a5b44e19547564e`. The web viewer checks the source and review identities, reorders one index buffer and issues one extra draw when enabled. No added triangles, texture or duplicate terrain buffer. A stale requested comparison fails. An unregistered stage keeps the original material. Use a new configuration, review counts and digests for another road.

## Optional native handoff

The shared build scripts, installed stage and collision are unchanged. Apply only to a new disposable export with the matching terminal gutter, median and paint passes. The lead owns the caller and package check.

1. Verify the exact reviewed source files and mask. For offline arrays use `integrations.toll_paving.transfer(prepared, review, grass, paving)` with the final GRS+ face IDs after all exclusions. These are half-open ranges in `surface`. The `ground` ranges refer only to preview indices.
2. For the native build stage a copy of the reviewed JSON in the new prepared tree as `render/touge_toll_paving.json`. Apply `integrations.toll_paving_native.adapt(text)` once to the disposable Visuals.cs after the other adapters. This selects only remaining bare ground into the existing apron section before adding vertices. Do not also transfer the input masks. Retain all existing parent, paint, collision and clearance checks. Run `integrations.toll_paving_native.verify(report["cell"]["visuals"])` on the new receipt. Use the resulting partition for the future preview, avoiding a second overlay.
3. Expect 862,687 → 848,566 ground and 56,218 → 70,339 pavement triangles before native cutting. The other 2,990 stay assigned. Both lists together reference 494,867 → 493,313 distinct vertices counted per material before cutting or wrap. An isolated C# test replayed the decisions on all 921,895 source faces. This does not establish the final vertex count, package size, frame time or in-game result. Check the real output and drive both gates before release. Omit the optional adapter and review to reproduce the parent.

## Hakone right wing with the revised station · 4.VQ.029–030

[Compare the three floors](http://127.0.0.1:8711/generated/projects/skyline/wing-fit.html). The two new Hakone islands and the three Minami islands fit the original paving. The nearest grass was 3.25 m from the islands at Hakone and 1.28 m at Minami. The right wall of the [revised Hakone station](TOLL_MODELS.md) revealed a separate green strip. The frame projection covers part of the 10.45 m² strip, leaving 8.92 m² outside the projected supports.

Use the wing finish only with that Hakone model and the registered island paving. The proposed extension covers 13.28 m² including the wall base and stops inside the wall. It follows the existing paving vertices within 97 mm of the wall ends. Its nearest source face is 10.49 m from the driving lane and 13.85 m from the two exit kerb panels. The [separate kerb correction](EXIT_KERB.md) still needs checking at 754 m. No wheel geometry moves.

### Reproduction

Use the B43 parent, the local archive at `site/generated/projects/skyline/history/b43`, its original `site/generated/projects/skyline/toll-paving.json` and the registered `site/generated/projects/skyline/toll-models` exports. Run from the project root. Keep the data in the local workspace.

```powershell
.work/tools/uv.exe run --offline --frozen python -m pytest -q tests/test_toll_wing.py tests/test_toll_wing_recipe.py tests/test_toll_paving.py tests/test_toll_paving_native.py tests/test_review_exit_kerb.py
```

The caller reads the B43 parent and stages the result in a **new** prepared job. The recipe uses east and north in EPSG:6676 metres and the measured station axes. It projects the cut on the original face planes. The intermediate mesh retains its original X east, Y survey height, Z south coordinates. The native helper evaluates barycentric weights on the already placed Unreal coordinates in centimetres, using double precision and a single float32 rounding step.

```python
from integrations import toll_paving_native, toll_wing

# prepared is a new job/ir/TougeSkylinePilot with the checked B43 inputs.
# The project lead stages the unchanged island mask separately.
selection = toll_wing.generate(prepared, preview, stations)
with (prepared / "render" / toll_wing.MANIFEST).open("xb") as f:
    f.write(selection)
text = toll_paving_native.adapt(text)
text = toll_wing.adapt(text)
# Apply the independent station and exit kerb adapters before the final check.
toll_wing.verify_source(text)
```

After export run `toll_wing.verify(report["cell"]["visuals"])` as well as the station, kerb, placement and collision checks. The wing verifier checks the previous island receipt. The caller checks actual station presence. Missing prerequisites, a changed parent or an incomplete result must fail the combined trial. Without the wing option omit the second adapter and its sidecar.

| Pre-cut section | With original island paving | With Hakone wing |
|---|---:|---:|
| Ground faces | 848,566 | 848,016 |
| Apron faces | 70,339 | 71,189 |

The separate `touge_toll_wing` receipt preserves the history of the previous pass. Of 756 affected ground triangles, 609 transfer whole and 147 split. The replacement contains 850 apron and 206 ground triangles. Net cost before native slope processing is 300 display triangles and 150 unique positions, with the same material and texture. Selection size is 74,507 bytes, SHA-256 `ffbd7bf0e6ccb50a3db904acaa3eb3d0317fa29780c44a6cb4ace159eb425bf1`. It is a private build input. Measure actual package cost and frame time on the combined export.

The isolated B43 fixture reproduced all 2,757,615 ordered ground and apron corners. It preserved 503 original positions and 248 oriented perimeter edges. Maximum plane error was 0.02725 mm. The first UV wrap added 263 apron vertices at texture boundaries, the second added zero. Both retained all 213,567 apron corner positions, normals and texture phases. The remaining check is a paired, installed drive through both approaches with the station and kerb changes enabled.

## Credit

Processed FY2019 LP Ground and Ortho, [Shizuoka Prefecture via AIGID](https://registry.opendata.aws/virtual_shizuoka/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. See [data provenance](../DATA_SOURCES.md). Keep the generated reviews private.
