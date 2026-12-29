# Skyline toll stations · 4.CE.010 and 4.178–180

[Compare the exit at 754 m](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=booths&gate=both&view=exitKerb&map=0&tolls=1&buildings=0) · [Check the Hakone wing](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=booths&gate=both&view=hakoneWing&map=0&tolls=1&buildings=0) · [Approach Minami](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=booths&gate=both&view=southSign&map=0&tolls=1&buildings=0)

The combined six-file package passed offline verification against Build 43. Keep Buildings and lettering off to see this version. The station meshes, their material and the kerb are visual. The route, through lane, overrides, physical terrain and original stage are preserved.

## What to look for

* At 754 m the diagonal patch of asphalt on the **left** island disappears. The [shaped cap](TOLL_KERB.md) covers 1.4966 m² of former breakthrough. The worst 32.64 mm penetration becomes a minimum 10.32 mm of cover across the checked tops. The taper returns to zero at the approach edge. A thin grey edge on the opposite coral island belongs to the retained original kerb. Do not use that edge to measure the left-side fix.
* Select **Hakone wing** and toggle the paving. The [additional 13.278 m²](TOLL_PAVING.md) fills the grass strip to the wall and continues underneath its base. The previous five island surrounds remain selectable without the new booths. The wing requires both the revised Hakone model and the paving. The cap follows the revised Hakone model even with paving off.
* Compare both directions at both gates. The [surveyed canopies](TOLL_MODELS.md) stay at their fitted elevations. Retain the uncertainty on the supports and the 4.508 m model clearance at Minami. A model clearance margin of 8 mm is smaller than the uncertainty in the fit. Neither dimension certifies a real structure.
* At the left island, collision still follows the original off-line ground. The unchanged outside edge can differ from that surface by **158.68 mm**. A replay of display triangles cannot test wheel contact or the final view from a moving car.

## Rebuild the local comparison

Use the registered Build 43 job manifest as `$manifest`. Keep its prepared directory read-only. The [station](TOLL_MODELS.md), [paving](TOLL_PAVING.md), sign and archived stage exports must be present. Run from the repository root with the locked environment.

```powershell
$prepared = (Get-Content -Raw -LiteralPath $manifest | ConvertFrom-Json).prepared
uv run --frozen python -m integrations.toll_detail $prepared
uv run --frozen python -m pytest tests/test_toll_stations_native.py tests/test_toll_kerb.py tests/test_toll_build.py tests/test_toll_wing.py tests/test_toll_wing_recipe.py -q
node --test site/civil-study.test.mjs site/toll-paving.test.mjs site/toll-booths.test.mjs
```

[The preview generator](../integrations/toll_detail.py) writes only the local `site/generated/projects/skyline/toll-detail/` derivative. It uses the same kerb register and wing recipe as the renderer. A missing derivative leaves older booth studies available. A present but mismatched derivative fails verification. Keep the previous island mask and station files in their original directories.

## Build handoff

Use the lead’s [combined caller](../integrations/toll_build.py) on a fresh private job. The frame is `a4d5ebe7fbf8424ccc68`. Preview coordinates are east, north, up in metres relative to the archived origin. Plan coordinates use EPSG:6676 and elevations use the source LAS heights. The prepared basis is local east, absolute height, negative local north. The renderer applies the original placement in centimetres. The native station pass uses the pinned export library for DDS conversion.

1. Stage with `prepare(prepared, skyline)` and retain the returned manifest digest. The registered station digest starts with `6c67c2c8`, wing with `ffbd7bf0` and original paving with `ec112231`. The adapters check full hashes.
2. Apply `adapt(text, prepared, station_sha256)` to the disposable renderer. It composes the island paving and wing, then the [station pass](../integrations/toll_stations_native.py). The [C# insertion](../integrations/TollStations.cs) follows median trimming and kerb pooling, immediately before strip submission. It checks the selected original corners and both windings. The native parent has no 4.CE.007 signs. The separate viewer removes only the lettering and hangers of the selected gates when that layer is present.
3. Call `verify(visual, prepared, station_sha256)` on the actual report. For previous checks use `toll_stations_native.restore_view(visual, info)` only after verification. It returns a copy with just the old strip entries, object count and section/material pairs restored. Keep the original result, aggregate totals, terrain and paving records, warnings, collision and package size for the combined build checks.

| Change | Before | After | Triangle difference |
|---|---:|---:|---:|
| Two station proxy sets | 584 | 20,628 | +20,044 |
| Selected exit kerb triangles | 40 | 224 | +184 |
| All object triangles including both changes | 197,929 | 218,157 | +20,228 |
| Wing ground before terrain processing | 756 | 850 apron + 206 ground | +300 |

The cap uses the existing concrete material. The two stations share 44,080 vertices and one 2048 × 2048 sRGB BC1 atlas with 12 mip levels. Twenty-six folded foliage faces use separate normals. Four empty proxy materials drop out and one station material enters, leaving 39 section/material pairs from 42. The existing nose, reflector and hazard tip geometry remains. Keep the [original data credits](../DATA_SOURCES.md).

## Verification boundary

The .NET 10 strip replay used 5,082 original strips and the original UV wrapping pass. It preserved the retained corners and 16 unrelated strip sections. Maximum placement drift on new geometry was 0.163 mm. Mutated counts, collision, winding, position, wrapped UV, section name and normal were each rejected. The report recovered the original Build 43 fields exactly. The harness read the DDS and simulated material creation. The environment artist independently checked the wing perimeter and ordered paving corners. The lead compiled all passes together.

## Reproduce the private package

This comparison depends on the registered Build 43 archive, its prepared stage and renderer, the local booth and paving studies above, and the [local ACR tools](ACR.md). The original survey, previews, game files, tools, DLLs and private distributions stay outside the repository. The control receipt contains local paths, so a different workstation or road needs its own reviewed registration.

From the repository root in PowerShell 7, use the archived control receipt and local game and mapping paths. The wrapper creates a fresh pair of job directories. It runs the native checks and produces a comparison receipt without deploying anything.

```powershell
pwsh -NoProfile -File scripts/build-toll-trial.ps1 -Control $controlReceipt -Game $gameFolder -Usmap $localMapping
```

To recheck a completed trial, pass the printed path to its `toll-trial.json` file.

```powershell
uv run --frozen python -m scripts.toll_trial --verify $trialReceipt
```

In the first build the transfer of 14,121 grass faces to paving changed which road edges the renderer cut. The southern dash check caught the difference. The [combined adapter](../integrations/toll_build.py) now uses the original directed contacts for road boundary detection only. Only the actual remaining ground reaches terrain processing and only one pavement is drawn. Preserve this separation on other roads. Regenerate the masks, station fits and expected counts for each survey.

## Packaged comparison

The [offline checker](../scripts/toll_trial.py) verifies the control, the five new inputs, the renderer, physics, the complete normalized report, package inventory and station texture. Container order may change. Compare assets by their IDs and contents. The registered result has 237 byte-identical stage chunks, plus a changed gameplay cell and header. The new station material and texture replace four pairs of obsolete assets. All 11 registry chunks agree.

| Quantity | Build 43 | Private trial |
|---|---:|---:|
| Six files in bytes | 737,997,380 | 743,797,667 |
| Display triangles | 2,953,354 | 2,971,645 |
| Materials | 42 | 39 |
| Rendered road triangles | 586,734 | 586,734 |
| Original instance placements | 4,852 | 4,852 |

An independent read of the packed procedural mesh found 29 identical sections, including the road, paint and gutters. Slot 35 resolves to the station material and all 12 levels of the intended atlas. The net change is 14,971 additional apron triangles and 20,228 additional object triangles, offset by 12,288 fewer ground triangles and 4,620 fewer edge and verge triangles.

The changed ground, apron and edge triangles cover about 409 m². Their planar footprints differ by small slivers. About 42 mm² of the old footprint lies outside the new one. The maximum horizontal coverage tolerance was 0.10 mm toward the new surface and 0.25 mm in reverse. This comparison cannot certify vertical alignment or the in-game view. The separate collision payload matches the control.

Tasks 4.157 and 4.180 still need a drive. Inspect both approaches, the wall-to-apron join and the left cap at 745, 752, 754 and 756 m. Check the opposite island separately. Record cockpit and chase views and report the off-line collision limitation with the drive.
