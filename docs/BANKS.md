# Forest edge and bank studies

**Use the quieter branch detail for the next motion check.** Keep the original texture available. A simpler alternative is the bank substitution alone, which reuses the recorded roots and costs 2,970 additional nominal LOD0 triangles on this control. Only use the fringe where the airborne survey and clearances still support it. Recheck the actual game before promoting either change.

## Three different questions

* [Did the original planting fill the gaps?](http://127.0.0.1:8711/trackside.html?v=v1&take=ash&split=.24) The Build 14/15 package pair grew from 733,546,229 to 733,743,301 bytes, an increase of 197,072 bytes. Merged geometry stayed at 2,911,774 triangles. The new plan used 1,416 low plants and nine inferred trees. Private stationary Build 15 clear midday footage showed pale repeating tufts and a bright strip below a rounded canopy. The browser trees were too opaque to predict this.
* [Can the existing plants take on a more natural rhythm?](http://127.0.0.1:8711/trackside.html?v=v3&take=start&split=.26) This pair applies two recipes to the same unplanted Build 16. The second changes 110 HighGrass instances to the small Willow form without moving any of the 1,416 roots or nine trees. It also adds eleven SilverBirch11 instances in front of the [right-hand strip](http://127.0.0.1:8711/trackside.html?v=v3&take=screen&split=.51). Two sites are local airborne maxima. The others are procedural proposals. This choice describes the available visual forms and makes no species claim. Estimated nominal LOD0 demand rises from 78,573 to 95,623 triangles. Of that increase 14,080 are the eleven trees. No new material slots. The [Ashinoko bank](http://127.0.0.1:8711/trackside.html?v=v3&take=ash&split=.34) checks the second survey area.
* [Can the soft canopy read as branches?](http://127.0.0.1:8711/trackside.html?v=v4&take=edge&split=.38) Here the second planting is held fixed. Only the grove texture and UVs change. Look up the slope at 324 m and back toward Fuji at 404 m. Both sides have the same 6,969 vertices, 12,775 faces and one 512 × 512 BC1 texture with ten mips, 174,904 bytes. The 0.93 colour file in this study matches the one in Build 19. Build 19 has different shoulders and no native planting pass. Both interactive pairs use approximate tree silhouettes, local lighting and a simplified shadow map.

The two bank requests cover 0–120 and 5,280–5,400 timed metres on the left. The fringe is a separate surveyed patch. Full-route clearance and skyline checks are required even for a small edit. The settings do not plant every exposed slope along the 13.997 km stage.

## Reproduction

Use an unplanted refined stage with the original grove, a matching preview and a registered survey. Keep each output separate. Start with the [planting recipe](PLANTING.md). Include the matching road configuration, both bank inputs, summit target, survey crops, `--stable-sites --check-feet --tall` and the same stand limits. Repeat in a new folder adding `--green-banks`. On Skyline the start stand uses `--stand -10 40 --side left --cap 12`. The fringe requires its own reviewed [route data](../routes/skyline.fringe.toml).

```powershell
uv run --frozen python integrations/visual_fringe.py $manifest $preview $survey "$green/lean.json" routes/skyline.fringe.toml --routes $routes --cap 11 --out $fringe
uv run --frozen python integrations/trackside_study.py $manifest $preview $survey $green $viewA --earlier "$original/lean.json" --fringe $fringe
uv run --frozen python integrations/leaf_study.py $manifest $preview $survey $green $viewB --earlier "$original/lean.json" --fringe $fringe
```

Choose unused numbered directories under `site/generated/trackside` for the views. The exported studies above are immutable. Regenerate with the same plan identity before comparing. Any new compact ground, survey, model, pad or strip calls for fresh checks. Omit both the green flag and fringe step to use the original recipe. Omit leaf detail to restore the original grove UVs and texture together.

The canopy layout gives more texels to road-facing slopes using the projected survey grid and road guide. It leaves the mesh and its crest fixed. Across 383,250 interior probes and 77,415 perimeter probes the maximum reconstructed horizontal position error was below 0.937 m. The original lower-detail treatment remains the reference. The new branch pattern is procedural. It cannot restore gaps in the actual silhouette.

## Cost and stability

The browser measurements used an RTX 3080 Laptop GPU, WebGL through D3D11, 1,280 × 720, trees and shadows enabled, air 0.65, the saved camera presets and one metre of travel per frame. Each view had 16 warmup frames and 72 measured intervals. Three passes on each side gave the following results. Counts are peak submissions. They include the browser's shadow work and proxy shapes.

| Pair | Frames per side | Peak triangles before / after | Peak calls | Median / p95 both sides | Worst before / after |
| --- | ---: | ---: | ---: | ---: | ---: |
| Bank and fringe | 1,080 | 2,048,565 / 2,050,545 | 795 / 803 | 16.7 / 16.8 ms | 18.6 / 33.5 ms |
| Grove material | 648 | 2,394,182 / 2,394,182 | 856 / 856 | 16.7 / 16.8 ms | 18.1 / 18.8 ms |

The three bank maxima were 17.7, 18.0 and 18.6 ms before, 18.5, 33.5 and 17.1 ms after. One interval exceeded 33.4 ms at 5,600.7 m. The grove maxima were 17.0, 18.1 and 18.1 ms before, 18.8, 18.3 and 17.6 ms after. The latter study had no interval over 33.4 ms. Preparation took 1,608 and 1,564 ms respectively in the test browser. Estimated shared buffers and textures for each pair occupied 129.1 and 130.8 MiB. The private local scenes total 91,390,515 and 92,068,571 bytes respectively. Stage download, in-game frame times, runtime residency and actual foliage draw cost remain unmeasured for these proposals.

A separate offline test followed 29,195 visible surface points across four 14-frame clips at 60 Hz, 72 or 96 km/h, 80° horizontal field of view, 1.32 m eye and 1,920 × 1,080. The clips start at 267.25 and 315.50 m forward and 413.75 and 441.25 m reverse. Out of 379,535 frame pairs, the share changing by more than two luma levels was 0.004% on the original, 2.21% at 0.93 and 1.09% at 0.73. In the worst reverse clip the respective p95 changes were 0.37, 1.88 and 1.51 levels. The 0.73 option retained 2.1–2.9 times the original spatial contrast in these crops. This test isolates sampling of the unlit texture away from silhouette edges. It omits temporal antialiasing and foreground trees.

**Drive check when available.** Hold camera, vehicle, exposure and weather fixed. Look for tree loss on approach, sparkling crests, exposed bright soil and repeated straw tufts at the start and 324 m. Inspect the reverse opening at 404 m, the 3,675 m Fuji view and the Ashinoko return around 5,600 m. Reject any new obstruction of a bend, marker, turnout or summit. Verify root contact at every terrain revision.

Survey © 静岡県 VIRTUAL SHIZUOKA FY2019 via AIGID, CC BY 4.0. Contains modified Copernicus Sentinel data 2023. Vegetation zones derived from 現存植生図2024 (環境省生物多様性センター), PDL 1.0. Water © OpenStreetMap contributors, ODbL. See [source details](../DATA_SOURCES.md). Keep survey archives, local render outputs, footage and game assets private.

## Four canopy peaks below Nagao

For the optional fifteen-site comparison use `routes/skyline.fringe15.toml` with `--cap 15` in the command above. The recipe step uses `fringe_profile = "nagao"`, `fringe_cap = 15` and `green_banks = true`. Keep the original eleven-cell register for the earlier comparison. Both start from a freshly checked dry project. Regenerate after a change to paint, utility, camera or roadside meshes.

In the reverse view near 404 m a continuous strip below the far stand looks unusually straight. Four additional 1 m cells coincide with local airborne canopy maxima roughly 37–49 m from the paving. The trial uses existing object references. The cell locations do not identify trunk centres, tree species or actual branch geometry. The local comparison uses approximate tree silhouettes. Check the view back to Fuji and all approach and replay clearances with the final plan. The estimate adds 5,120 referenced LOD0 triangles and 544 placement bytes, with no new texture or merged triangle requirement. Use package measurements to check actual costs.
