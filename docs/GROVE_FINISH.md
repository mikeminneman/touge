# Distant forest colour trial

Use this optional final pass to compare two colours on the same [distant forest](DISTANT_FOREST.md). All crown positions, UVs, normals, trees, material slots and collision stay fixed. The colour is an artistic choice. It cannot fix an abrupt silhouette, fill a missing slope or establish true canopy height.

## Reproduce the comparison

1. Keep the untreated colour package and the matched [white finish](WHITE_FINISH.md) package with their private `paths.json` manifests, reports, configurations, snapshots, prepared folders and package outputs. The white package is the grove control.
2. Repeat the entire control recipe, keeping `-Package -Grove`, the same `-WhiteReference` and all previous references. Add `-GroveFinishReference $control`. Use a fresh archive number for a saved review. The option takes one completed control manifest. Omitting it restores the original grove colour.
3. Compare the sequence locally. Each variable below names the corresponding private `paths.json`. The build script checks both comparisons before the optional review.

```powershell
.work/tools/uv.exe run --frozen python scripts/compare_stages.py $beforeWhite $control --white-only
.work/tools/uv.exe run --frozen python scripts/compare_stages.py $control $trial --grove-only
.work/tools/uv.exe run --frozen python integrations/visual_cost.py $trial
.work/tools/uv.exe run --frozen python -m pytest -q tests/test_grove_chunks.py tests/test_grove_finish.py
```

The optional producer is `integrations.grove_colour.finish(prepared, survey, output)`. It receives three local paths and writes just the specified DDS. Its module declares a short lowercase `PROFILE` and two distinct lowercase SHA-256 pins, `SOURCE_SHA256` and `TEXTURE_SHA256`. Without the matching source, profile and producer the trial stops. A new road or altered atlas needs its own reviewed registration.

## What to check

For the Skyline sequence, compare the same approach at Nagao and the reverse view toward Fuji in both archived previews. Match camera direction, speed, time of day and weather in any later driving review. Check distant colour separation, loss of small branch detail, the lower edge of the forest and shimmer during motion. Keep the control available. The web preview cannot certify game exposure, mip choice, frame time or visual improvement.

## How the trial stays isolated

- The original `ir/<stage>/render/touge_grove.dds` remains the source for planting and previous checks. Every prepared file must match the control byte for byte. Marker, planting and companion snapshots are compared by content. A new job holds `render/touge_grove_finish.dds` and `render/touge_grove_finish.json` **beside** `ir/`. Those two logical render keys in the audit refer to that job folder.
- Only the private builder's existing grove texture read changes. It checks the stage, grove mesh, original texture, new texture and register. The real package report retains the active DDS digest and the separate colour receipt. After verifying these, the adapter compares a copy with the original grove digest restored against the complete control report, including white paint. The underlying validators still see their registered inputs.
- The preview decodes the active DDS top level to RGB in stored row order using Pillow and saves a PNG at compression level 2. The audit and archive bind its hash to the active and source DDS hashes, mesh, stage and register. The preview uses the original mesh UVs.

## Byte checks

The 128-byte legacy DDS headers and lengths must match. A 512 × 512 BC1 atlas occupies 174,904 file bytes including 174,776 bytes of compressed blocks. The packed proof uses **every mip**, from 512 × 512 through 1 × 1. Each mip has at least one eight-byte block. The expected inline sequence contains a 32-byte PF_DXT1 header followed by ten level indices, the corresponding compressed blocks and each level's width, height and depth. That totals 174,968 bytes. A sampled pixel or a matching file length alone cannot pass.

The exporter may reorder chunks between runs. The checker accepts only the project's plain, indexed, single-partition v8 layout. It verifies the complete block map and directory, pairs chunks by unique ID, checks lengths and compares all bytes at their offsets within each chunk. Exactly one complete old chain and one complete new chain must occupy the same offset in the same named stage chunk. The old chain must disappear from the trial. Only that chunk's metadata tag may change. All registry payloads must match. Both PAKs and all six file sizes must match. Unsupported formats, missing bytes and duplicate IDs stop the comparison.

The audit reports control and trial file offsets, the within-chunk offset, changes in order, and the count of relocated chunks. `outside_identical` measures equality outside the texture after matching chunk IDs. `raw_outside_identical` additionally requires unchanged physical order. Add `--json` to the comparison for complete file digests. Keep generated textures, indexes, reports, archives and game files private.

Survey credit · 静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）, FY2019 LP Ground, processed by Touge, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Contains modified Copernicus Sentinel data 2023. Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). See [data sources](../DATA_SOURCES.md).

## Compare the forest from a moving camera

After both private previews are saved, refresh the [archive list](../scripts/skyline_history.py) and choose the later build at Nagao in the [drive log](http://127.0.0.1:8711/drive-check.html). The forest links open the same hill looking uphill and looking back toward Fuji. Drag the split across the canopy, then play the ride. The two build buttons show either side full width. The canopy switch hides both. Copy link preserves the camera and split. White paint has its own separate comparison.

The viewer looks up the old package by the trial's registered reference. It checks the two archive index hashes, prepared stage, collision and tree counts, grove mesh, source DDS and both decoded PNGs. Both PNGs have the same filename. The renderer keeps separate texture handles and draws only the distant forest twice with complementary scissor rectangles on one mesh. Shadows, haze, viewpoint and all other drawing stay common. The default preview does not load the extra image. This inspection adds no materials or bytes to ACR.
