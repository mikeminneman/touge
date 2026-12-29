# Skyline low cover and original plants

[Six sections](http://127.0.0.1:8711/brush.html#ashinoko) · [Light](http://127.0.0.1:8711/brush.html?budget=light#minami) · [Original plants](http://127.0.0.1:8711/plants.html) · [Instanced bamboo](http://127.0.0.1:8711/brush.html?bamboo=1#minami) · [Morning frames](http://127.0.0.1:8711/drive-frames.html?run=morning43#58)

**Use Full for the next placement review.** Light is a second candidate if the game struggles with covered pixels or shadows. Both keep the 1,417 original low plants and 3,433 trees in Build 43. The 64 original bamboo replacements are a separate graphics experiment. Nothing here installs a package.

## Where the cover goes

The [field study](BRUSH_ECOLOGY.md) compares local observations, historical vegetation and the owner's drive. The four recovery views are near the rounded readings in frames 30, 58, 62 and 68. A recovery camera stands 12 or 21 m to the left or right of the road centre at the local display height plus 1.6 m. It can cross buildings, rails and trunks. These are inspection positions, independent of the actual crash trajectory.

The six full-density laser crops cover the guide intervals below. Fixed transects sample both sides every four metres at 1.75, 4, 7, 11, 16 and 22 m from the edge. A hit requires a local ground plane and repeated lower returns. A separate set of irregular proposals uses the same test. Counts are clumps, each represented by one root. Guide metres include the approach. The HUD starts at the timing gate.

| Section | Guide m | Supported probes / total | Light additions | Full additions | Full ≥10 m | Full ≥20 m |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Nagao](http://127.0.0.1:8711/brush.html#nagao) | 45–535 | 1,013 / 1,464 | 276 | 481 | 223 | 62 |
| [Kojiri approach](http://127.0.0.1:8711/brush.html#koji) | 920–4,880 | 7,481 / 11,880 | 2,713 | 5,150 | 3,109 | 963 |
| [Ashinoko climb](http://127.0.0.1:8711/brush.html#ashinoko) | 5,100–7,900 | 5,432 / 8,400 | 1,819 | 3,394 | 1,882 | 558 |
| [Shakushi](http://127.0.0.1:8711/brush.html#shakushi) | 7,900–10,300 | 4,120 / 7,200 | 1,632 | 2,971 | 1,870 | 523 |
| [Minami](http://127.0.0.1:8711/brush.html#minami) | 10,300–12,800 | 2,509 / 7,500 | 1,449 | 2,189 | 1,110 | 343 |
| [Hakone Pass](http://127.0.0.1:8711/brush.html#hakonepass) | 13,120–13,970 | 894 / 2,544 | 538 | 740 | 423 | 98 |
| **Total** | | **21,449 / 38,988** | **8,427** | **14,925** | **8,617** | **2,547** |

At 22 m, 3,678 of 6,498 probes passed. These are support rates. They cannot measure the area covered by foliage or identify a particular stem. Build 43 had no low roots beyond 20 m by this edge measure. New clumps reach roughly 26 m where clear. Full fits 712 within 3 m of the edge. Both candidates add 48 in the 100 m window around 11.3 timed km. The downhill side remains open in places. From a crash far beyond the crops the ground can still look bare.

### Evidence, spacing and sightlines

* Local coordinates are east, north, up in metres, relative to the stage origin in EPSG:6676 with the original laser elevations. Each original point crop must match the corresponding decimated joined sample. Root heights come from the registered Build 43 display surface. No terrain or collision correction is applied.
* A local plane requires at least eight class 2 returns within 1.15 m. Unclassified lower returns in a 0.96 m neighbourhood must be 0.23–3.4 m above local ground, sufficiently numerous and distributed around it. See [the support test](../integrations/verge_banks.py). The [extended vegetation clip](../DATA_SOURCES.md) supplies a broad habitat class. Rows of unobserved lawn, pasture, developed land and ambiguous polygons are ineligible.
* Three patch widths and a seeded mix break up repeated spacing. Short tufts favour the lip. Taller masses favour bamboo zones. Broader clumps appear under woodland and on scrub banks. Exposed Shakushi gets some silvergrass. Shelter, plant age, mowing and seasonal colour remain estimates. Exclusions include road and toll floors, plaza openings, the Nagao hollow, existing roots, drains, utility and fixture envelopes. The left rock studies at guide 1,194–1,250 and 6,653–6,682 m stay exposed.
* Root centre and four rotated corners are checked against the display surface. Minimum clearances after root allowances include 0.841 m to paving, 0.371 m to cable and 1.474 m to the original gutter. A separate check found over 6.44 m to the 191 changed faces in the extended gutter. The surface and collision can differ. Check foot contact and moving leaves on steep faces.
* The Fuji screen uses 69,960 road eyes at 1.32 m and finite cylinders padded by 25 cm. Rays far below an elevated shelf no longer exclude its entire surface. Test both top and bottom, including tilted rays. Of 30,812 proposals left before the lake test, 1,089 were held out. The two final sets each kept every one of the 30,116 previously open lake rays across 1,346 poses and 718 targets. A separate view left at −101° kept 29/29 at guide 11,691 m and 504/504 at 13,793 m. These checks cover the sampled rays. They cannot predict wind, a new terrain mesh or another eye position.

## What actually renders

The Build 43 stage references ACR's silver birch (2,692), black maple (725) and black pine (16) trees. The additional low layer uses three existing [ground-cover references](../integrations/visual_native_check.py) with their own materials. Full adds 1,604 GrassTall, 3,353 Willow and 9,968 HighGrass. The grass references belong to the Greece set. These approximate the shape of the vegetation. All species names in the new library describe the intended art. No asset geometry, texture or photograph was extracted from the game or from a reference image.

| Option | Low plants including previous | Added nominal LOD0 triangles | Limit per aligned 100 m of guide | Browser p95 ms |
| --- | ---: | ---: | ---: | ---: |
| Build 43 | 1,417 | 0 | — | 16.8 |
| Light | 9,844 | 346,158 | 68 roots / 3,200 triangles | 16.8 |
| Full | 16,342 | 605,786 | 136 roots / 6,200 triangles | 16.8 |

The table compares a theoretical sum over the entire route with a browser test of the same locations. The browser uses original crossed sprays, contact shading and a 100–150 m fade. Its atlas occupies 2,796,192 bytes plus 40 bytes of GPU instance buffer per root. On the local RTX 3080 Laptop, Chrome with ANGLE D3D11 at 1280 × 720 measured three paired passes at 60 Hz. Each used six stops on the road, 12 m left and 21 m right, with eight warmup and 32 measured frames per stop, 576 measured intervals per version. Full median / p95 / worst were 16.7 / 16.8 / 18.3 ms versus 16.7 / 16.8 / 17.7 ms. Light measured 16.7 / 16.8 / 17.4 ms versus 16.7 / 16.8 / 18.7 ms. Refresh pacing hides small differences. No game FPS, shader cost, VRAM or load time was measured.

[Unreal foliage](https://dev.epicgames.com/documentation/en-us/unreal-engine/foliage-mode-in-unreal-engine) clusters instances, with fade dependent on the material. [Epic's rendering guidance](https://dev.epicgames.com/documentation/en-us/unreal-engine/performance-guidelines-for-artists-and-designers?application_version=4.27) also warns about masked overdraw. The actual drive needs paired GPU frame times at the same weather, camera and quality settings, including a slow recovery, low sun shadows, motion and the transitions between detail levels.

## One original plant, many placements

The [collection](http://127.0.0.1:8711/plants.html) contains two forms at two detail levels for each of six plants. Choose a form, rotate, zoom and save the selected GLB. The assets are original procedural geometry with linear vertex colour, opaque two-sided materials and Y up in glTF. The authoring frame is ENU metres. The models are static. The conifers are broad silhouette studies for more distant slopes. The grass blades, branch rhythms and colours are artistic interpretations. Shape references include [Hakone bamboo](https://www.ffpri.go.jp/fsm/business/jumokuen/06_ha/hakonedake.html), [susuki](https://miscanthus.cfans.umn.edu/identification/miscanthus-sinensis), [creeping skimmia](https://www.rinya.maff.go.jp/hokkaido/komagatake_fc/guide/098_turusikimi.html), [Japanese holly](https://landscapeplants.oregonstate.edu/plants/ilex-crenata), [sugi](https://www.ffpri.go.jp/kys/business/jumokuen/jumoku/zukan/sugi.html) and [hinoki](https://www.ffpri.go.jp/kys/business/jumokuen/jumoku/zukan/hinoki.html).

The [Minami trial](http://127.0.0.1:8711/brush.html?bamboo=1#minami) replaces 64 proposed HighGrass positions in mapped bamboo within 100 m of 11.3 timed km. It fits both bamboo models inside the previously screened cylinders. Collision stays off. The WebGL viewer draws the same mesh repeatedly per detail level, switching at 22 m. The close model has 2,912 triangles, the reduced model 952. All 64 in view would cost 186,368 or 60,928 triangles respectively. Inspect clump spacing and the abrupt detail change before expanding this trial.

* The pinned builder's actual CPU tree builder and bounds checks accepted 64 transforms using the source mesh's 4,060 vertices. There were 16 leaves and 17 nodes total. The 8,192 matrix bytes, 1,088 tree bytes and 512 index bytes total **9,792 bytes**, excluding the prototype, headers and materials. The probe uses a synthetic east/south/up centimetre frame. Counts can change when the editor splits vertices. This proves clustering only.
* An opaque fallback using just seven reduced clumps baked both windings into 13,328 faces and 39,984 vertices. The builder's section estimate was 4,078,429 bytes before texture or package compression. Its separate BC1 palette used 2,872 bytes and seven mips. The pinned readers accepted both outputs and all 24 individual GLBs. The fallback needs its own renderer adapter to preserve the downward-facing triangles. It is excluded from the stage. Build 43 had 46,646 remaining merged triangles before parallel changes.
* For [actual Unreal instancing](https://dev.epicgames.com/documentation/en-us/unreal-engine/instanced-static-mesh-component-in-unreal-engine), the builder reads a cooked static mesh, bounds, LODs and each material slot from its package provider. The current provider sources game assets. An original mesh needs a separately mounted, compatible [cooked asset](https://dev.epicgames.com/documentation/en-us/unreal-engine/cooking-content-in-unreal-engine), an instancing-capable material and explicit support during build and readback. The local probe did not serialize a game component or exercise shader loading.

The final browser trial with contact shade moved the Minami timing stop to 11.3 km and repeated the 576-frame test for each option. Median / p95 / worst were 16.7 / 16.8 / 17.8 ms with the new cover and 16.7 / 16.8 / 19.6 ms for Build 43. Inspect the bare spaces between the culms, especially when looking down the slope. The dark patches at their feet approximate contact with the ground. They can clip on changes of slope.

### Minami density comparison · 4.VG.010

[Slide between the two stands](http://127.0.0.1:8711/brush.html?bamboo=thick#minami) or [rotate the denser model](http://127.0.0.1:8711/plants.html?form=thick#bamboo). The [Forestry and Forest Products Research Institute photograph](https://www.ffpri.go.jp/fsm/business/jumokuen/06_ha/images/hakonedake1.jpg) shows overlapping fans of fine leaves. The first model's 14 exposed lower stems read as individual canes. The trial adds short leaning culms around a taller core, brings the first branches down from 37% to 19% of each cane's height and fills the centre with overlapping sprays. The same 64 positions, rotations and scales keep this test independent of patch spacing. Both detail levels fit inside the previous cylinders. Wide openings remain where root spacing exceeds the foliage spread.

Across 12 horizontal directions at 15° increments the original and new opaque meshes filled 12.8% and 56.5% of the lower band (0.15–0.55 m) and 24.9% and 62.9% of the middle band (0.55–1.2 m). The fixed two-metre-wide central window samples the model at 600 pixels per metre. It excludes the outlying tips of the wider sprays. Values describe projected silhouettes only. The 36 canes are an art choice, independent of any surveyed stem count.

Close detail rose from 2,912 to 3,528 triangles. At 22 m the cheaper model takes over with 900 triangles, down from 952. The builder grouped the 8,136-vertex source mesh into 32 leaves, 35 nodes and 10,944 array bytes. A paired Chrome test used six starts between 11.202 and 11.352 timed km with the same 576 measured intervals per option. Median / p95 / worst were 16.7 / 16.8 / 17.6 ms for the first model and 16.7 / 16.8 / 17.7 ms for the thicket. The divider submits both models when between the end stops. Timing uses each end stop separately. This is an optional browser study. The existing game-reference layout and UE importer still use their previous inputs.

To regenerate after the commands below, run these from the root. Serve the new GLBs beside the other plants and the new instance file as `thicket.json` there. Preserve the original `instances.json`.

```powershell
uv run --frozen python -m integrations.brush_thicket "$out/pilot2/instances.json" "$out/v5/full/plant-plan.json" "$out/thicket2"
pwsh -NoProfile -File scripts/brush_cluster.ps1 -Thicket -InputFile "$out/thicket2/instances.json"
uv run --frozen python scripts/brush_density.py "$out/pilot2/bamboo-0-0.glb" "$out/thicket2/thicket-mesh.glb" "$out/thicket2/thicket-reduced.glb"
```

### Joining patches at Minami · 4.VG.011

[Grove rendering](http://127.0.0.1:8711/brush.html?bamboo=grove#minami) opens on the bank at 11.205 timed km. Compare **Original spacing** with the denser stand, then select **Same grove in 3D** and **Time grove**. The second comparison uses identical roots and cameras on both sides. Try moving the inspection eye into the stand and looking back along the hill.

The 64 large stands gain 49 unused bamboo sites from the earlier screened pool and 151 smaller groups within 63 of the existing visibility cylinders. All additions passed the local laser screen, and 7,200 foot samples cleared the visible terrain. Main roots fall in the 11,200–11,400 m study interval. The first smaller offset falls 0.55 m before its start. The new groups soften boundaries and connect neighbouring clumps. Longer unsupported gaps remain open. The earlier ground-cover plans and production registrations are unchanged.

The camera controls detail, including off-road. Full geometry uses 3,528 triangles, switches to 900 around 8 m and gives way to two crossed leaf cutouts totalling 8 triangles around 19 m. Transitions are staggered by up to 1.5 m among groups. Watch for a visible change between levels and from high viewpoints. The masked foliage fades from 112 to 150 m. The four azimuths on a single shared 2048 × 512 texture come from the original detailed model. The WebGL path uses premultiplied colours for mip filtering, coverage sampling with MSAA, depth writes and hard clipping without MSAA. It renders the opaque plants first. The [mask](https://dev.epicgames.com/documentation/en-us/unreal-engine/material-blend-modes-in-unreal-engine) leaves holes between leaves, while overlapping translucent planes can cause [overdraw](https://dev.epicgames.com/documentation/en-us/unreal-engine/performance-guidelines-for-artists-and-designers?application_version=4.27).

| Same 264 groups | Median submitted triangles | GPU median | GPU p95 | GPU maximum |
| --- | ---: | ---: | ---: | ---: |
| Previous two 3D levels | 59,452 | 0.119 ms | 0.281 ms | 0.667 ms |
| Camera-relative 3D and cutouts | 1,448 | 0.032 ms | 0.234 ms | 0.880 ms |

The GPU query covers the bamboo pass and contact shade for additional roots. The common scene is excluded. Both passes submitted identical visible root counts across all 576 matched intervals. There were 562 and 561 positive GPU samples respectively. The browser used a 1280 × 720 buffer, 4× MSAA, Chrome ANGLE D3D11 and the local RTX 3080 Laptop. Whole-frame p95 was 16.8 ms on both sides. The hybrid strategy changes both switch distances and the far representation. The smaller improvement at p95 and the slower worst sample warrant checking foliage close to the camera in the game. These figures do not predict game performance.

The standalone glTF sources use straight alpha, a two-sided mask at 0.40 and a shared texture design. The four-triangle alternative has larger transparent corners and was checked for file compatibility only. The pinned reader accepts the geometry and UVs. The production opaque material cannot use the cutout mask. The previous editor script still targets the original opaque model. A separately cooked masked material with instancing enabled and a verified package are still needed.

Reproduce with the private B43 stage JSON and the reviewed files under `.work/reviews/brush`. Use a new output area when preserving the earlier study. The grove placement script checks the exact private sources and refuses to replace its output.

```powershell
$trial = ".work/reviews/brush/grove"
uv run --frozen python -m integrations.brush_grove $stageJson
uv run --frozen python -m integrations.brush_cards "$trial/cards.png"
uv run --frozen python -m integrations.brush_masked "$trial/cards.png" "$trial/stand.glb"
uv run --frozen python -m integrations.brush_masked "$trial/cards.png" "$trial/stand-far.glb" --far
```

The local dashboard uses the registered `grove.json` and `cards.png` in `site/generated/projects/skyline/brush/grove/`.

### Editor experiment

There was no local UE cooker available for this review. The [import script](../integrations/brush_unreal.py) targets the [UE 5.6 Python editor](https://dev.epicgames.com/documentation/en-us/unreal-engine/scripting-the-unreal-editor-using-python?application_version=5.6) and [Interchange GLB support](https://dev.epicgames.com/documentation/en-us/unreal-engine/importing-gltf-files-into-unreal-engine?application_version=5.6). Its input and refusal tests ran offline. In a disposable empty 5.6 project with Interchange, Python Editor Script and Editor Scripting Utilities enabled and no source control, the editor Output Log in Cmd mode takes absolute paths.

```text
py "…/integrations/brush_unreal.py" --create "…/TougeBrushLab.uproject" "…/site/generated/projects/skyline/brush/plants/bamboo-0-0.glb"
```

The intended targets are `/Game/TougeBrush/Bamboo/SM_HakoneBamboo` and `M_HakoneBamboo` in that test project only. Discard any unsaved incoming imports. Verify scale, pivot, vertex colours, material shader usage and orientation. The first trial imports only the close model. The distance model is a separate file. After a successful Windows cook the lead still needs to test additive mounting, read the actual cooked metadata, compare component counts and inspect the material and shadows in an isolated build.

## Reproducing the local review

Use the matching untouched Build 43 manifest and history for the display, and the unplanted Build 35 manifest and history for the Minami replay. The original map clip was produced by running `scripts/fetch_vegetation.py --route <absolute path to routes/skylines.geojson>` in a separate private working tree. Use the reviewed clip and fresh output folders. The two Minami parent digests only apply to this exact layout. A changed survey, stage, species, budget or input file needs a new review.

```powershell
$history = "site/generated/projects/skyline/history"
$folder = "data/processed/skyline"
$zones = ".work/brush-survey/data/processed/skylines/vegetation.geojson"
$ride = "site/generated/projects/skyline/ride/index.json"
uv run --frozen python -m integrations.brush_survey $b43 $folder "$history/b43" $zones "$out/survey"
uv run --frozen python -m integrations.brush $b43 $folder "$history/b43" "$out/survey" "$out/v5"
uv run --frozen python -m integrations.brush_views $b43 $folder "$history/b43" $ride "$out/views.json"
foreach ($tier in "full","light") {
  $set = "$out/v5/$tier"
  uv run --frozen python -m integrations.minami_plan $b35 "$history/b35" $folder "$set/plant-plan.json" --out "$set/minami-stand.json"
}
uv run --frozen python -m integrations.brush_assets "$out/models"
uv run --frozen python -m integrations.brush_assets "$out/pilot2" --full "$out/v5/full"
pwsh -NoProfile -File scripts/brush_cluster.ps1 -InputFile "$out/pilot2/instances.json"
```

Here `$out` is a fresh private directory under `.work`. The dashboard serves the generated views, the Full and Light brush files as `brush.json` and `light.json`, and the models plus pilot `instances.json` in `plants/`, all below `site/generated/projects/skyline/brush/`. Keep this local. Replaying the two companions checked 773 camera screens each. Both attached in separate scratch stages with every original vegetation instance retained, the stale pairing rejected and collision unchanged. Re-register downstream markers, gutters, finishes and matched controls before packaging. The project lead owns that pass.
