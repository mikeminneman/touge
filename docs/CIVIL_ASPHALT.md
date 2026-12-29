# Skyline asphalt · 4.CE.003

The road study replaces the coarse purple-grey noise on the local preview
with a neutral, fine-grained surface. [Compare the near lane](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=civil&split=50&m=11140&pitch=-8&map=0), its shadowed
edge and the white stripe while moving. The game still has the [Build 43
material](ASPHALT.md). Friction, width, height, collision and the road mesh
are unchanged.

## Why this surface

The Shizuoka Prefectural Road Public Corporation specified recycled
dense-graded asphalt concrete (13), mix A, for the carriageway and shoulders
of a 790 m Hakone Skyline repair in Kamiyama, Gotemba. The drawings allow
an average finished course of 50 mm over 5,740 m². The modified emulsion is
the tack coat below that surface. It gives no evidence for a glossy finish.
[Operator's 2024 design, pp. 1 and 19](https://siz-road.or.jp/cms/wp-content/uploads/2024/06/%E8%A8%AD%E8%A8%88%E6%9B%B8.pdf#page=19).

Shizuoka's general specification for dense-graded (13) gives 95–100% passing
the 13.2 mm sieve, 55–70% passing 4.75 mm and 35–50% passing 2.36 mm by mass.
[Prefectural civil works specification, Table 2-27, column ②](https://www.pref.shizuoka.jp/_res/projects/default_project/_page_/001/029/089/r2-7kyoutuusiyousho.pdf#page=199).
This establishes the scale of the larger chips. The quantity visible on top
depends on compaction, binder coverage, exposure and wear. The render uses
an estimated exposed area, with no conversion from sieve mass to surface
coverage. The exact mix outside the contract, actual paving dates, binder
colour and condition through both skylines remain unknown.

The dated [Ashinoko Skyline 01](https://commons.wikimedia.org/wiki/File:Ashinoko_Skyline_01.jpg)
by Σ64, 12 September 2012, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/),
shows a grey main lane with distinct white lines and a lighter adjacent
turnout. Haze and distance limit any colour comparison. The material is
original procedural artwork. No photographic or game pixels enter the tile.
See [source credits](../DATA_SOURCES.md).

## What the morning shots show

In three of the driver's private 29 December 2026 bonnet frames the road has
dark broad streaks and a blue bias. Each row samples bare pavement in a
1920 × 1080 JPEG. Coordinates are left and top inclusive, right and bottom
exclusive from the upper left. Luma uses the encoded RGB weights 0.2126,
0.7152 and 0.0722. The HUD readings are rounded distances from the start.

| Capture | Timed km | Pixel rectangle | Mean RGB | Median luma / 255 |
| --- | ---: | --- | --- | ---: |
| 08:44:44 | 0.6 | 150,540 to 430,690 | 48.5, 45.7, 52.5 | 46.1 |
| 08:47:21 | 2.6 | 625,631 to 970,790 | 62.4, 60.1, 67.1 | 61.1 |
| 08:54:13 | 10.9 | 655,625 to 998,795 | 52.4, 48.6, 53.9 | 49.4 |

Exposure, shadows and motion differ. These samples describe the game
appearance only. They cannot establish a calibrated pavement reflectance.
At 08:47:21 soil penetrates the raised toe of the wall. Treat that separately
from the material.

## Reproduce the local material

From the repository root, run the following in PowerShell for a standalone
swatch. The civil comparison calls the same function in its own demo tree.

```powershell
.work/tools/uv.exe run --offline --frozen python -m integrations.civil_asphalt .work/skyline/civil-asphalt
.work/tools/uv.exe run --offline --frozen python -m pytest tests/test_civil_asphalt.py tests/test_asphalt.py -q
```

The [generator](../integrations/civil_asphalt.py) stamps irregular worn
facets at 4.75–13.2 mm and 2.36–4.75 mm. Fine sand and binder share a
speckled background. In the 1024² preview the two populations cover about
38% and 16% of the tile. The mean unlit RGB is 68.2, 68.0, 68.8. The
two-metre repeat uses local east and north in metres. Each texel spans
1.953 mm in plan. The shader adds broader weathering in world space and
filters the detail with mipmaps. The same finish reaches the preview road
and paved apron. White paint, flanks and red warning surfaces stay separate.

Both cuts through the repeat are continuous. Mean absolute encoded RGB
differences between neighbouring texels were 7.69 across the top cut and
8.22 across the left cut, against 7.80 within the full tile. An isolated
corner chip also reaches all four corners in the regression test. Green
channel standard deviation fell from 11.41 to 2.64 under 32 × 32 box
averaging, a check on loss of fine contrast with distance. Check actual
sparkle and repeat visibility from a moving camera.

## Optional native material trial · 4.CE.006

The original Build 43 report names `MI_SaverneAsphalt2` in road slot 2
with 586,734 triangles. Median UV0 scale was 2.302 m across and 3.909 m
along. The builder reported 100% within UV tolerance after 7,903 planar
remaps, rounded to four decimal places as a fraction. The report also
lists 7,208 m without an edge strip. Review
the visible transitions independently.

The [native adapter](../integrations/civil_asphalt_native.py) creates a
second version of the same artwork for the existing 2.3 × 3.9 m nominal
mapping. This is an isolated contribution for the lead's paired build.
Use the [pinned local writer](ACR.md) in a fresh output directory.

```powershell
$env:PYTHONPATH = (Resolve-Path .work/acr/ACRMapGenerator/src).Path
.work/tools/uv.exe run --offline --frozen python -m integrations.civil_asphalt_native .work/skyline/asphalt-trial
```

Two generations matched at 2,796,344 bytes for 12 BC1 levels, 2048² down
to 1². SHA-256 was
`8129a1811f6f9837758dd3360e5d4100ea93c1ed1fdc0f25aa69418146ea11bd`.
The decoded top level averaged 55.5, 55.2, 55.9 after compensating for the
builder's expected 1.5 linear base-colour gain. The disposable C# source
compiled with the adapter. No package or driving test of the tile has run.

For the paired trial, stage `touge_civil_asphalt.dds` in the fresh
prepared `render/` directory after the baseline comparisons. Call
`adapt(text)` on the disposable Visuals.cs after other geometry adapters.
The patch binds the tile in the single through-road slot using the
builder's flat normal and roughness 0.85. Its terminal check is
`verify(control_report, trial_report)`. The existing stock material gate
expects the original road name. The lead needs to integrate this explicit
paired check, register the new tile in the package cost audit, verify every
mip in the output and preserve the original checks on ordinary runs. Keep
the stage, wheel mesh, other texture digests and camera fixed.

The native trial loses the stock tyre and crack masks. It keeps the
existing apron, edge and grip settings. Review the boundary to the stock
edge, the toll aprons, wet lighting and repeat visibility before selecting
either finish. Omit the adapter and tile to retain the installed look.
