# The Kojiri lake opening

[Move the divider on the left glance](http://127.0.0.1:8711/kojiri.html) or [inspect the sign in the forward view](http://127.0.0.1:8711/kojiri.html?m=4972.4&view=road). Start with **Before** and **After**. The tree passes behind the indigo sign and reappears quickly. Look left at 4,982 m to see the water, then continue to 4,987 m to catch the largest overlap.

This is a display comparison on the unplanted Build 23 archive. The optional tree is separate from Build 24. An actual tree silhouette, shadows, visibility from the game camera and frame cost remain open. Use the comparison to review location, scale and sightlines.

## What the measurements support

Most of the exposed ground at the turnoff is a landing or path. The upper returns come from the slope beyond. The FY2019 airborne survey supports one possible crown at the southeast lip. It establishes neither species nor a trunk position. In a newer mobile analysis, pavement researchers found 14 posts on the northeast 17 m of a longer elevated line. Treat the continuation as unresolved. Keep the entire corridor clear.

| Measurement | Result |
|---|---:|
| Proposed cell centre, EPSG:6676 east, north metres | 43602.5, −85235.5 |
| Upper return p95 on three separate strips above display ground | 8.37, 8.54, 8.61 m |
| Median height in a 5 × 5 m patch | 8.47 m |
| Assigned height and trunk seat in original survey Z | 8.47 m, 847.469 m |
| Clearance to mapped path after allowing for the crown | 4.96 m |
| Display and local survey slopes | 21.8° and 27.0° |
| Minimum burial at 18 cm test radius | 33 mm |
| Maximum ground difference under the two test rings | 33 mm |

The position is a procedural proposal over a registered 1 m cell. Scale cannot exceed the existing fringe limits, the height of that cell, the median of its neighbourhood or the second-highest per-strip estimate. At least two separate flight strips must support upper returns and the underlying soil. The solver checks ground on both surfaces in 24 directions. It retains the prior, larger clearance envelope for the earlier fringe, road, service area, marker and summit checks. The changing grade beyond the footing still warrants review.

## View protection

The browser test uses one eye 1.4 m above the joined single lane, an 81° horizontal field of view, yaw −70° and pitch −12° relative to the road. It compares each visible lake pixel against the extent of the proposed tree, then checks four separate browser shape assignments along the approach. At 4,982 m it also tests a 1.32 m eye offset 45 cm right and a 1.5 m centre eye. The original screen at 1.05 m can show no lake even at the nominal 4,974 m stop. Actual vegetation may screen the real-world opening. The protected view is a review choice.

* **4,966–4,982 m.** All 60,351 visible water samples clear the envelope with 25 cm extra allowance, including the two end views. The standard camera sees 1,504 pixels of lake at 4,974 m and 9,295 at 4,982 m in a 1,920 × 1,080 frame.
* **4,983–5,000 m.** The full bounding cylinder starts to overlap. Four proxy assignments retain at least 97.91% of visible water in every measured frame. The largest fraction lost is 404 pixels out of 19,312 at 4,987 m. Reject proposals falling below 95% on any of those passes. This threshold is an art review rule, not a survey observation.
* **Alternative.** A second, taller tree improved coverage on the first frame but left as little as 73.92% of the water farther along in the preliminary Build 20 study. The single tree costs 1,280 nominal LOD0 triangles, reuses the existing tree template and needs no new texture or collision. It still reads as isolated on the open slope.

## Reproduce locally

Start with the [green bank recipe](BANKS.md) on a verified control, retaining the registered green plan and its 11-tree extension. Keep the separate upper input below as a sibling of the 11-tree pass. The archive and survey must correspond to the same manifest. Use a new output directory for every later trial.

```powershell
$cell = "routes/skyline.kojiri-tree.toml"
$archive = "site/generated/projects/skyline/history/b23"
$ride = "site/generated/projects/skyline/ride"
$study = "site/generated/kojiri/v1/index.json"
uv run --frozen python integrations/visual_fringe.py $manifest $preview $survey "$green/lean.json" $cell --routes $routes --cap 1 --out $single
uv run --frozen python integrations/visual_lip.py $manifest $preview $survey $fringe $single $cell $archive $ride $study --routes $routes
uv run --frozen pytest -q tests/test_visual_lip.py tests/test_visual_fringe.py
node --test site/lake-opening.test.mjs site/kojiri-model.test.mjs
```

The second command checks the two parent plans, measures the tree and runs `scripts/lake_opening.mjs` using the pinned camera interval. It exports a viewer record only. To evaluate an approved combination on a different control, rerun both fits against that control and supply a fresh private `--plan-out` path. Never use the single-tree intermediate as the combined plan. Changes to paving, ground, other objects or the guide require a new registration.

The page adds 25,066 bytes of local evidence and camera data to the existing Build 23 archive. At 902 × 507, three passes on each side gave a 16.7 ms median, 16.8 ms p95 and zero of 207 intervals over 33.4 ms on either side. Browser frame intervals include display synchronization. The main viewer has no additional tree draw call unless explicitly supplied a comparison.

## Combined route costs

The Build 23 to 24 pair keeps the 32 static preview meshes, 2,970,321 merged triangles, 40 sections, 4,746,359 collision triangles and 502 selected markers. It adds 1,414 low plants and 20 proposed trees across the bank passes, 95,542 nominal decor triangles and 198,280 package bytes. The whole planted package measures 743,339,529 bytes. The exact proposal scan preserved the preceding Fuji results at 23,802 camera positions on the same control. Eleven added forest-edge trees intercepted zero sampled high rays. Lower cover still masks a small number of samples already screened in the previous planted comparison.

Source credit goes to 静岡県 VIRTUAL SHIZUOKA FY2019 LP Ground and Ortho via AIGID, processed by Touge, CC BY 4.0. This review uses LP sheets 08MF8048 and 08MF8049. Mapping and water © OpenStreetMap contributors, ODbL. Vegetation zones derive from 現存植生図2024 (環境省生物多様性センター), PDL 1.0. See [data sources and licences](../DATA_SOURCES.md) for the full archive and terrain credits. All generated registers remain local.
