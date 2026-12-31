# Reviewing the Skyline verge from the driver's seat

This private comparison uses original JPEGs from the local 4.201 growth viewer. Each wipe keeps the same camera and hand-drawn regions on both sides. Use it to decide where to inspect a harsh edge, isolated patch or obstructed view. [Growth audit](GROWTH_AUDIT.md) examines the geometry and exclusion rules. [Foliage cost](FOLIAGE_COST.md) estimates visibility and rendering load.

## Open and review

Open `.work/skyline/growth-frames/v9/index.html` locally. It starts at the 5,700 m bank. The buttons above the view jump to the bends at 8,340 m, the Minami brush, the plaza and two independent sightline checks. No server or network access is required. A local milestone link needs only this page in an ignored `site/generated/` subdirectory. Keep the file, source pictures and exported notes private.

1. Select a camera or use the arrow keys. Select the focus area. The divider follows the selected area until you drag it. **Split** recentres it. The two end buttons show one whole frame.
2. Compare both controls before judging a revision. The first label is on the left. On the 18 original cameras, select **V4 → V9** for the change between proposals. **V9 → + habitat** isolates a separate thicket proposal that still needs sightline review. The last two cameras have their own comparisons, including the previous thickets.
3. Toggle the outline with **O** and the zoom with **Z**. Check the whole view again before judging an isolated area. Often the largest change is outside the chosen patch.
4. Rate the selected area, record a concrete concern and **Export notes** before closing the page. The browser may store notes locally, where supported. Each note identifies its comparison, camera, timed distance and region. V9 scopes local notes by revision, capture ID and strict and optional image digests. Export includes the revision and source identifiers without images. It never writes to route overrides.

Append a fragment to the page URL to share the same local view. The format is `#camera-area-comparison`, using zero-based indices. The final part is optional and defaults to the current proposal versus its own 4.201 control.

| Fragment | Inspect |
| --- | --- |
| `#18-0-thickets` | Inside bend at 7,999.63 m, previous and revised thickets with ridge shading off |
| `#19-0-thickets` | Left turn at 11,742 m under the same conditions |
| `#19-0-matching` | Exact agreement of the two captures with thickets and ridge shading disabled |
| `#18-0-ridge` | Isolate the new ridge shading with the revised thickets held fixed |
| `#3-0` and `#14-0` | Check the two toll plazas and visible paving |
| `#7-0` and `#10-0` | Shaded bank and trunk contact above the drain |
| `#17-0-between` | Nearest soil at 11,222 m, V4 and the selected revision |
| `#12-0-habitat` | Same yaw and pitch 28 m farther on, with and without optional thickets |
| `#15-0-between` | Mat edge above the white line at 13,540 m |
| `#16-0-habitat` | Hedge behind the right bank at 13,597 m |
| `#10-1-control` | Pale trunk on the cut in both baseline images |
| `#13-2` | Tree feet against the lake at 11,940 m |
| `#6-0-v4` | Right crown and the Fuji opening at 3,430 m in the earlier trial |

## Comparing the two inside bends

The two extra cameras face forward at yaw 0° and pitch −4°. For both, the V7, V8 and V9 controls without thickets are byte-identical when the new ridge shading is off. **V7 thickets → V9 thickets** therefore isolates the change in the optional planting. Open the V8 archive to compare V7 with V8. The comparison with the ridge enabled is also available. There is no V4 capture at either of these precise poses.

Independently of the soil polygons, the local WebGL visibility sweep samples a point 0.4 m above the left lane every metre from 10 to 55 m ahead. Both passes have identical sets of points visible without thickets. The extra hidden counts below use only those visible points.

| Timed distance | Visible without optional growth at 982 × 552 | Extra hidden with V7 | Extra hidden with V8 | Extra hidden with V9 | V9 extra hidden at 2150 × 1209 |
| --- | --- | --- | --- | --- | --- |
| 7,999.63 m | 32 of 46 | 12 at 30–41 m | 3 at 39–41 m | 0 | 0 |
| 11,250 m | 46 of 46 | 16 at 39–53 and 55 m | 0 | 0 | 0 |
| 11,742 m | 45 of 46 | 25 at 31–55 m | 16 at 40–55 m | 12 at 44–55 m | 11 at 45–55 m |

The 25 m target at 11,742 m is already hidden without the optional thickets. Comparing the first missing point alone would miss the change farther around the corner. The higher-resolution control at 7,999.63 m sees 31 points, so each resolution uses its own control. At 11,250 m the gallery itself looks left. The table uses the independent forward test.

Other V9 forward probes at this target height still lose points around 11,708 m and 11,730.69 m. The 11,310 m probe loses none. The six sampled bends cannot establish visibility elsewhere. The screen for views of Mount Fuji’s summit remains provisional. Keep the habitat option separate while these checks remain open. None of these point samples establishes a safe stopping distance.

## Replay from archived captures

Run the following from the repository root in PowerShell. Use fresh output labels. The original V4 set is required for every comparison. Each folder must contain the exact viewer packet index and full 18-camera sets in the arrangement below. This repo intentionally excludes those private inputs. The synthetic tests run without them.

```text
.work/skyline/growth-view/
  v4/index.json
  v4/{before,after}{0..17}.jpg
  v5/index.json
  v5/{before,after}{0..17}.jpg
  v6/index.json
  v6/{before,after,habitat}{0..17}.jpg
  {v7,v8}/{index,captures,surface,woods,hardstanding}.json
  {v7,v8}/{before,after,habitat}{0..17}.jpg
  {v7,v8,v8-flat}/{after,habitat}{7999.63,11742}.jpg
  v8/before{7999.63,11742}.jpg
  v8/ridge.json
  v8-flat/{index,captures}.json
  {sight-v7,sight-v8}/{index,sights}.json
  v9/{index,captures,surface,woods,hardstanding,ridge}.json
  v9/{before,after,habitat}{0..17,7999.63,11742}.jpg
  v9-flat/{index,captures}.json
  v9-flat/{after,habitat}{7999.63,11742}.jpg
  {sight-v9,sight-v9-hi}/{index,sights}.json
```

```powershell
$uv = ".work/tools/uv.exe"
& $uv run --frozen python -m scripts.growth_frames --label baseline-review
& $uv run --frozen python -m scripts.growth_frames --label v5-review `
    --revision v5 --index-sha d48ae9741105298bf1499998690c544cc3defda87d52a9f52172d7e2bd53cc02
& $uv run --frozen python -m scripts.growth_frames --label v6-review `
    --revision v6 --index-sha 5c0ae3797a8df1021a8e556286d94b92a96f1c2ea63f99abb8bfe9124003d5f3 `
    --habitat-sha e105c41c5fb03f73d7a91949997fb7d2a27f6768fc3eb8f8904465ed5f209a67
& $uv run --frozen python -m scripts.growth_frames --label v7-review `
    --revision v7 --index-sha 5f1f9a5e669ccdbd346398b19e78cec69641da850c0887aed08463ec081c8dbb `
    --habitat-sha 754fe49458ba6e9c957388cfac57624c35ef7c3bf0feb846baee9b90deb857a7
& $uv run --frozen python -m scripts.growth_frames --label v8-review `
    --revision v8 --index-sha ea6dbc46ba4e27fdc572df4ca3eb481c729f6bfa97612e027fbbd4d554099db6 `
    --habitat-sha 99d5a2f653ce391929adcd6d904d13de07c5255c358bff402f3908909631578b
& $uv run --frozen python -m scripts.growth_frames --label v9-review `
    --revision v9 --index-sha fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03 `
    --habitat-sha c2805f2d3385ceb8d0c57b18f5a50c12acc2b68ebb5d4e0bbf7ac5ab7bc884a4
& $uv run --frozen python -m pytest -q tests/test_growth_frames.py
```

Omit `--habitat-sha` for the standard V6 review alone. Each run emits `review.json` and `index.html` under `.work/skyline/growth-frames/<label>/`. The V6 example with optional thickets produced 14,375,073 HTML bytes and SHA-256 `8ff597534df8b4b46f7d915eced125404085f1e9c5f8e5b53dd7b91958f1fdfd`. An in-memory replay produced identical bytes. Older pages remain standalone snapshots.

V7 adds field colour, the east-shore woodland and both plaza masks. At 12,670 m the station parking appears to the left. At 483 m the mask is enabled but has no visible effect from this particular camera. V8 keeps the same strict planting and revises the optional habitat. The new ridge shading is active in the main pass. The 18 original cameras still use five comparisons each. The two corner cameras offer seven comparisons each.

| Local review | HTML bytes | SHA-256 |
| --- | ---: | --- |
| V7 | 14,550,713 | `3ed260893976303a2e345878869dcf050448714225d80d5093b98e28cbde3a32` |
| V8 | 16,860,645 | `9dbf034051826d19c896c866c4917069d8dd98acd06e571aa9274683a1d0e8f5` |
| V9 | 16,882,198 | `a1e057936205c82ac8ff1bfbd4723404cf03a68744fa87118ca5fb6619e56362` |

These three pages replayed byte for byte. V8 and V9 each need the V7 corner sources, the matching comparison captures and their respective forward sweeps. V9 includes a higher-resolution visibility pass, an updated Minami parking line and 24,459 optional plants. It uses the same strict planting ticket as V7 and V8. The general 18-camera V4 reference is retained. V5 and V6 are optional historical reviews.

The V7 and V8 capture receipts record pose and renderer settings. Each uses `trees=1&air=1&woods=1&fields=1&paving=1` with the 1.4 m eye, −1.45 m lateral position and 81° horizontal field of view. The comparison with the old thickets adds `ridge=0` to the V8 sweep. The general V7 and V8 changes affect lighting, surface colour and proxies as well as planting. At 6,410 m the new crown shadows crossed the original left stripe, causing a false registration alarm. The later sweeps use the sunlit centre stripe at x 785–913 and y 286–379 instead. Thresholds, original V4–6 anchors and all soil polygons remain unchanged. A synthetic three-pixel shift with unchanged labels fails registration.

### Capture a later pass

1. Preserve the V4 archive. Choose a fresh revision folder such as `v7`. Save the exact `index.json` streamed by the approved local growth viewer in the folder. The expected release is 4.201 with frame `a4d5ebe7fbf8424ccc68` and the mesh digest in [the review script](../scripts/growth_frames.py). Keep a note of the renderer revision and lighting. The index identifies its packet. It cannot prove a JPEG came from that packet.
2. The reviewed setup used Chromium on Windows at device scale 1 with a 1050 × 780 CSS pixel viewport. Capture only the `#view` element at 982 × 554, RGB JPEG quality 91, retaining the badges. Preserve the exact zero-based `stations` array order from [the viewer](../site/growth-model.mjs). The script records the same timed distances in metres rounded as on the HUD, yaw and pitch in degrees. Keep the final 11,222 m close-up at index 17. Use the viewer's exact finish position before rounding. Do not substitute guide chainage.
3. Set the camera in `growth.html` for each station. Wait for streaming to settle with no pending sectors, WebGL errors or failed assets. Save `beforeN.jpg` in 4.201 mode, then `afterN.jpg` in candidate mode at the same pose. Allow at least two animation frames after switching each mode. Verify that the candidate has the optional layer disabled. Avoid crops, resizing and recompression.
4. For the optional trial, use a separate candidate sweep with the thicket checkbox enabled or the query parameters `mode=after&habitat=thickets`. Switching to the control disables this option. Verify the warning badge and archive all 18 `habitatN.jpg` files. The index must identify a default-off `summit-review` layer.
5. Independently inspect the files and record their digests before replaying with the new revision and index SHA-256. The optional digest is SHA-256 over the concatenated 32-byte SHA-256 values of the 18 original JPEGs in numeric camera order. Use the same definition to compare side digests with `review.json`. Example for the reviewed V6 set follows.

```powershell
(Get-FileHash .work/skyline/growth-view/v6/index.json -Algorithm SHA256).Hash.ToLowerInvariant()
& $uv run --frozen python -c "from scripts.growth_frames import CAPTURES,set_hash; print(set_hash((CAPTURES / 'v6' / f'habitat{i}.jpg').read_bytes() for i in range(18)))"
```

V4 source digests are fixed in the script. Additional JPEG sets have recorded digests. Only the matching reviewed captures receive their specific follow-up observations. Each camera also checks the thresholded position label and one independently selected, high-contrast landmark against the original V4 control. The mismatch fraction is the number of pixels on one side only divided by their union. It must stay below 6% for the label and 14% for the landmark. A failed check can indicate an occlusion, camera change or wrong capture. Inspect it before proceeding. A passing check can still miss a subtle camera shift.

## Interpret the numbers

The 18 soil polygons are separate from 17 visual-only areas covering shoulders, contacts or protected features. They remain fixed across revisions. They describe image locations. A new foreground object can hide the original soil. A flat area can represent an intentional turnout, drain, exposed cut or maintained edge.

- Both RGB crops receive a Gaussian filter with a 0.85-pixel standard deviation. The main figure is the share of polygon pixels changing by at least 12 of 255 in any channel. The range repeats the calculation at 16 and 8. The JSON order is 8, 12, 16. Shadows, lighting and JPEG variation can contribute.
- Islands are eight-connected changed components of at least 16 pixels. Largest island share uses all changed pixels as its denominator. The amber radius is the distance to the closest changed or out-of-polygon pixel from the most isolated unchanged pixel. It depends on polygon boundaries and perspective.
- Luma and green shifts use the entire polygon. Luma weights encoded RGB by 0.2126, 0.7152 and 0.0722. Green subtracts the average of red and blue. Edge contrast reports the 90th percentile of the largest absolute channel step between horizontally or vertically adjacent selected pixels.
- Habitat and differing-control checks also count visible changes on the full filtered frame between rows 60 and 499 inclusive. This excludes the top badges and bottom pose text. A change there can be on a distant slope or shadow outside the polygon.

These are screen-space diagnostics. They do not establish vegetation coverage, true colour, planting permission, geometric contact, native rendering speed or a passed drive. Do not use a change percentage as a target.

## What to inspect next

In the archived V4 and V6 controls, 16 camera JPEGs match exactly. At 0 and 8,340 m, peak filtered differences in the central band were 0.65 and 1.82 levels respectively. All 18 measured polygons stayed below the 12-level threshold in the control comparison. The following are visual proposals for further review.

1. **Minami transition.** At 11,222 m the nearest soil changes over 47.79% of its selected pixels from V4 to V6, with a mean luma shift of −7.63. At 11,250 m the near straw patch stays unchanged. Optional thickets change 92.95% of that patch and 159,040 of 432,080 pixels between the badges, hiding much of the view on the left. Check shorter, uneven growth against the protected sightlines before extending any tall hedge.
2. **Mat boundaries.** At 13,540 m the changed fraction relative to control rises from 38.13% to 76.09%. An obvious scalloped dark edge remains. Inspect shorter, interleaved tips and local colour transitions at the white line. Review the repeated pads at 5,700, 8,340 and 13,597 m separately from the exposed drain and underlying sawtooth geometry.
3. **Inherited silhouettes and contacts.** Compare the blunt tree tops at 3,430 and 13,540 m with the controls. Check the repeated bowl-shaped shrubs and pale trunk feet near 11,940 m. Verify the affected proxy shapes against the relevant native meshes before changing planting density.
