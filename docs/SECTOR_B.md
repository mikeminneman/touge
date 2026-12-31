# Skyline • Section B woodland

Section B covers timed 2,200 to just under 4,500 m. It keeps the existing V9 planting, including optional thickets, and supplies a separate local preview of 1,363 additional roots. The proposed forms are artistic interpretations. LiDAR supports occupied height bands and mapped habitat helps select candidates. Neither source identifies an individual bamboo or confirms a specific species.

## Where to look

| Timed distance | View | What changed and what remains open |
| --- | --- | --- |
| 2,350 m | Left | Retain the channel and wall toe. Review the triangular pale projection in the civil pass. |
| 2,450–2,550 m | Left | 106 additions on the sloping bank. The closest sits 4.75 m from the edge. Very steep or rock-class areas remain exposed. |
| 2,500–2,550 m | Right | 62 additions behind the existing fringe. Check massing through the rail. |
| 2,850–2,900 m | Left | The open flat stays clear. Of 3,200 samples, 2,452 are classified as other habitat. All three additions are at least 28.25 m from the edge. |
| 2,950–3,900 m | Right | No additions across the Fuji opening. Retain the existing unverified summit views. |
| 3,250–3,300 m | Left | 89 additions. Check the transition between low growth and tree crowns. |
| 3,700–3,800 m | Left | 187 additions. This was the largest concentration of visible background gaps on supported ground. |
| 4,000–4,150 m | Left | 85 additions starting at 4.25 m from the edge. Inspect the root contacts and the light across the bank. |
| 4,000–4,500 m | Right | The optional [horizon pass](SKY_HORIZON.md) recovers previously omitted corridor terrain. Test this independently of growth. |

The initial 92 notes address each side of every 50 m bin independently. They describe the paired original captures. The camera sits 1.4 m above the drive with a lateral offset of −1.45 m, yaw −31° or +31°, pitch −7° and a 94° horizontal field of view. The views are 982 × 552 pixels. The two captures in each pair use identical plant counts, strata, guide position and camera settings. Lighting, foliage and distant materials differ. Optional thickets were off. Stored observations stay separate from counts based on the neutral visibility audit.

## Local replay

Start from the registered V9 preview and paired camera sweep, original private LP crop, ground survey, registered civil exclusions, vegetation kits and coverage audit. The input file hashes are enforced. No downloads, game client, native build or shared viewer edit is needed. Run from the repository root with the committed lockfile.

```powershell
.work/tools/uv.exe run --frozen python -m integrations.sector_b_review
.work/tools/uv.exe run --frozen python -m integrations.sector_b --label replay01
.work/tools/uv.exe run --frozen python -m pytest -q tests/test_sector_b.py tests/test_sky_horizon.py
node --test site/sky-horizon.test.mjs
```

The first command verifies all 184 camera files and regenerates `.work/skyline/lab/sectors/b/review.json`. The next command writes to a fresh private subdirectory named `replay01`. Choose a fresh label for subsequent runs. The unlabelled handoff already lives in the sector directory and cannot be overwritten by the generator. A standalone `python -m integrations.sector_b_audit` writes the preliminary denominator and unplaced LP candidates for diagnostics. Keep all captures, placement rows, source observations and local receipts out of public source control.

| File | Contents |
| --- | --- |
| `review.json` | 92 paired camera notes, priorities and actions |
| `coverage.json` | Original sample counts, independent decision flags and proposed count for each side of all 46 bins |
| `screen.jsonl` | Evidence and all vision holds for 1,517 fitted and spaced candidates |
| `plants.jsonl` | 1,363 approved preview rows, SHA-256 `a827f6cc998885528c23c7f6dfb481a0d893496ba8120fcc059542325e9b48cc` |
| `receipt.json` | Source identifiers, output hashes, pass counts, spacing and independent pose checks |

Two runs produced identical placement, coverage and hold files. A geometry replay using the actual rounded Stage IR rows checks the orientation, heights, fit, clearances and sightlines. Browser shading, wind and apparent size at distance still require the visual comparison.

## Method and caveats

1. The common guide uses one-metre stations. Each side has 64 offsets from 0.25 to 31.75 m measured from its own edge. The first and last 4 m of the section are reserved for cross-boundary review. The 294,144 probes include all original warnings and exclusions. Of these, 117,543 were seen by the neutral audit. There were 2,696 low or middle return sites in visible, otherwise eligible gaps with no low or brush radius and no projected blade. With optional V9 thickets included, 2,243 remain, 2,187 of them at offsets of 16 m or more. These are probe counts with overlapping fields of view. They cannot establish missing vegetation area. Middle growth can also be absent where low leaves are present.
2. For the 46,746 screened locations, stream the original FY2019 Virtual Shizuoka class 1 points from the owner of each survey metre. Keep EPSG:6676 east and north, original survey heights, and the existing class 2 slope model. Never mix adjoining owners. Measure the third highest ground-relative return independently in [0.15, 0.8) and [0.8, 4) m. Exclude RMS at or above 0.135 m and fitted-ground error at or above 0.21 m. The crop replay permits one point of counting variation at band boundaries because the stored plane is float32.
3. The earlier broad thicket pass deliberately held cells with repeated returns above 4 m. This isolated interpretation considers shorter returns beneath them only with at least five low and fourteen middle observations in the original metre. Other taller options require three low and eight middle observations. The 1,007 new roots with upper returns deserve particular review. Trunks, non-plant obstacles and a canopy can contribute to these bands. The upper returns grant no extra height. Keep pre-existing exclusions, all earlier poses and the original summit and lake holds.
4. Read exact packed triangles in local east, north and absolute LAS elevation. A support triangle outside the signed soil set, an empty support or an overlap exceeding 3 cm rejects the contact. Reuse the original placement fits at every LOD. Include the original 15 mm bounds allowance, another 60 mm horizontally for movement and hard, soft and mowing exclusions. Roots keep at least 0.39 m to the old population and 0.881 m to one another in the final selection. Tip overlap beneath a canopy is intentional. Root spacing uses the registered template because a low mat conforming to a steep bank can span a metre vertically. The nearest remaining distance from a guarded envelope to paving is 1.843 m.
5. Test all 69,960 Fuji and 30,649 lake rays including their 0.25 m protection margins. The driver check adds 176,976 segments from both directions to points 10, 20, 30, 40, 50 and 55 guide metres ahead at three lateral offsets and two heights. A separate conservative test uses 60 m windows every 2 m and all 13 vertices across every original road cross-section. It keeps the complete planar convex hull clear at any elevation, with another 0.25 m allowance. Of 1,517 candidates, 99 touched summit protections, 10 lake protections, one a driver segment and 51 the road hulls. These decisions overlap. A total of 154 candidates remain held. All final envelopes cleared the tested lines and windows after rounding. Actual eye motion and alternate viewpoints remain open.
6. The opt-in output contains 932 coppice, 299 bamboo and 132 leafy patches from existing original kits. 1,152 are left and 211 right. Of the 1,363 proposals, 273 are inside 10 m from their edge and 735 are at least 16 m out. The handoff uses the existing 16-column Stage IR with local east, absolute FY2019 elevation and local south in metres. New IDs use `sector-b-`. The nearest root-to-root distance to the first Section C candidate set was 18.009 m. Recheck boundaries on any input change.

The dataset credits and use restrictions in [DATA_SOURCES.md](../DATA_SOURCES.md) remain in force. This local study concerns appearance only. It leaves alignment, pavement, collision, original growth and prior warnings unchanged.
