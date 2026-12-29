# Silvergrass at Nagao and Minami · 4.VG.012–031

[Nagao first bend](http://127.0.0.1:8711/grass.html?pilot=nagao#bend) · [Nagao studio](http://127.0.0.1:8711/grass.html?pilot=nagao#studio) · [Minami](http://127.0.0.1:8711/grass.html)

The paired drive adds 5,983 patches in the opening 200 metres and 3,905 at timed 11.200–11.400 km. Both fields use the original Minami plant on Build 43. ACR launched with the six verified mod files installed and a separate rollback copy. The [nine drive frames and follow-up](NAGAO_DRIVE.md) confirm the first field renders. Minami, transitions and frame times need a drive check. The combined toll trial remains separate.

## Find the grass at Nagao

Run Skyline forward. The timing gate is about 250 m along the route guide. The first roots sit 55.36 m beyond the gate because the generator protects the hollow on both sides. Look left from 68 m through the bend at 98 m. Check again at 120 m for changes in detail. Compare those positions with the studio stills using the grass toggle.

The generator tested 42,376 locations. It allowed scrub and bamboo habitat with local ground support and raised laser returns. It excluded the mapped built-up edge, existing obstacles and protected views. The final 1,991 left and 3,992 right patches include 1,611 more than 20 m from the road. These are procedural placements. Neither the laser nor the historical habitat polygons establish the species.

The studio reload checked all 5,983 transforms and five road partitions. The game package uses a single component with 9,888 patches and 137 clusters. Readback preserved 4,852 earlier placements and collision. The distribution grew by 3,350,643 bytes. The checks cover package contents and offline geometry. They cannot establish final contrast, draw distance or frame pacing.

## Inspect the Minami field

1. Start on **Upper bank** and drag the divider. Build 43 stays on the left. The right adds the field over the same terrain, road and tree proxies.
2. Select **Driver** or **Bend**, then **After** and **Ride**. Pause or scrub to check the short shoulder, tall fringe and gaps. Use **Meadow** or **Close up** to inspect the stems. The camera can move 12 or 21 m to either side of the centreline. Turn it towards the road to inspect the return path. At 11.210 km, 21 m right and +13°, gaps remain visible under trees.
3. Set **Left view** to **Fixed LOD 0**. Compare the same roots at full detail against three levels of detail. Watch the pale heads and blade tips as the distance changes. **Time both passes** measures the cost.

## What was planted

The artist proposed Japanese silvergrass (*Miscanthus sinensis*) for the open banks. The [habitat map and laser returns](BRUSH_ECOLOGY.md) support low growth in this corridor. They do not identify the species at individual roots. The generator draws four original sprays of folded green leaves, dry basal straw and occasional silver panicles. Angled, overlapping panels keep depth from multiple directions. The unscaled patch reaches 1.05 m above ground with roots 10 cm below. Its meshes use 120, 56 and 24 triangles.

The [placement pass](../integrations/grass_field.py) sampled 42,453 points on a jittered 0.54 m grid, 1.1–32 m out from the respective road edges. It required local ground support and at least 12 raised returns across three or more quadrants. It shortened the shoulder, fitted root footprints to the terrain and shrank or rejected patches across sharp folds. It screened road furniture, existing vegetation, cables, openings, terminals, pavement and aprons. Summit checks used 69,960 eye positions. The lake-view sweep withheld a further 2,599 candidates.

| Field measure | Result |
| --- | ---: |
| Eligible samples after screening | 15,338 over approximately 4,473 m² |
| Patches left / right | 1,726 / 2,179 |
| More than 20 m beyond the road edge | 1,396 |
| Maximum reach / minimum pavement clearance | 31.97 m / 1.10 m |
| Median nearest neighbour / cover height | 1.03 m / 0.91 m |

Only 0.333% of **eligible sample points** fell outside a fitted planting footprint. That measure excludes held ground and says nothing about light passing between blades. The off-road camera follows terrain and can intersect objects. It cannot establish crash behaviour.

The outer field is dense but parts of the shoulder still look bare. At timed 11.280 km none of the 100 samples tested 1.1–2.5 m out on the right supported raised growth. The left bank at 4.5–8 m has more evidence, but taller blades would obstruct protected views. A separate feasibility pass suggests around 302 short tufts (22–30 cm) could fit across the two left approaches. Those tufts need their own contact and view checks. They are excluded from the current package.

## Browser cost

One local Chrome run alternated the two versions on three matched paths at 1280 × 720. All 120 paired frames had identical patch counts. The browser estimates screen size from the scaled patch, switching near 16 and 40 m at full scale with an 81° horizontal field of view. Both passes fade over 100–150 m.

| Nearest-rank measurement | Fixed LOD 0 | Three levels |
| --- | ---: | ---: |
| Median grass triangles submitted | 151,680 | 36,544 |
| Grass GPU median / p95 | 0.775 / 2.091 ms | 0.521 / 1.077 ms |
| Whole-frame interval median / p95 | 16.7 / 16.8 ms | 16.7 / 16.8 ms |

Triangle submissions fell 76% at the median. The frame interval stayed level. Browser lighting approximates the foliage response. Actual ACR rendering cost, mask shimmer, weather and interaction require separate validation. Private evidence lives in `.work/reviews/brush/grass/dashboard/`, including `timings.json`, `opening.jpg` and the paired views.

## Isolated native check

[GrassLab](../integrations/bamboo_lab/GrassLab.cs) reuses the cooked [MI_FallenLeaf configuration](BRUSH_SHADERS.md) with wind and interaction disabled. The new `/Game/TougeBrush/Minami/Mat/MI_susuki` resolves through `MI_Grass` to the two-sided, instancing-enabled `M_GrassNew`. The 0.10 alpha cut preserves about 35% atlas coverage down to 32². All three textures are original.

| Slot | Map and storage |
| --- | --- |
| ColorOpacity | Straight sRGB colour with dilated edges and linear opacity, 1024² BC3, 11 levels |
| NormalRoughness | Tangent RGB, roughness in alpha, linear 512² BC3, 10 levels |
| SpecularMask | Linear 512² BC1, 10 levels |

Mounted readback confirmed the texture bindings and formats, three mesh levels and 3,905 exact transforms in one hierarchical instanced static mesh component with 69 cluster nodes. The native comparison added five assets. Of the existing chunks, 245 were unchanged and only the container header and gameplay cell changed. Check `replay/summary.json` and `replay/hism.json` under the private evidence root. Channel interpretation and final appearance remain open until the game draws the material.

The lead independently checked the six-file comparison against archived Build 43. It grew by 2,532,447 bytes. All 17 original components and 4,852 placements, the registry, stage pak and baked data matched. The trial has 18 components and 8,757 placements. Rebuilding in a new directory reproduced all six files byte for byte. Leave the original archive available for rollback and keep this experiment separate from the toll build.

## Unreal studio

Open the [nine studio renders](http://127.0.0.1:8711/grass.html#studio) or use the `open` command below to work directly in Unreal. The [studio](../integrations/grass_unreal.py) is a standalone UE 5.6.1 project under `.work/reviews/brush/grass/editor`. The 18 inspection cameras include all five browser stops. Use the World Outliner to pilot a camera. The saved level is `/Game/Minami/L_Minami`.

The studio and native package share original plant geometry, texture sources and root transforms. The studio has a separate masked, two-sided foliage material, plain ground, asphalt, white paint and vermilion bands. It omits trees, barriers and distant scenery. The stills use additional fill lights, fog and full resident textures. They check the cutouts and silhouette in a controlled setting. They cannot establish ACR lighting, wind, streaming or performance. The Windows studio cook is for inspection only. Keep it separate from the ACR comparison.

* The exchange converts Build 43 local east, north, up in metres to east, south, up in centimetres about a rounded local anchor. Plant elevations enter as absolute heights on the survey datum. The exchange removes the survey height origin once. It retains the fitted embed depth.
* The editor first tried to simplify the high-detail mesh automatically. Setting each level to use its own geometry preserved all 120, 56 and 24 authored triangles. A second editor process read back all 3,905 transforms, the material binding and disabled collision.
* The first camera pass revealed holes in the lane where red bands replace asphalt. The corrected studio includes all 985 cropped band triangles with 861 matched asphalt edges. The lead independently projected the bands at timed 11,212 m and confirmed all 23,871 tested interior pixels were red-dominant. The original stage and native test were unaffected.
* The Windows cook processed 453 packages with no warnings or errors. The studio checks the map, five meshes, five materials and three textures, including their export payloads. No ACR game files are required for opening this studio.

At the upper bank, 21 m left at timed 11,369 m, a pixel counted as changed when any RGB channel differed from the bare frame by more than 12 of 255. The 120-triangle mesh changed 636,708 pixels. Of these, 99.21% still differed with the 56-triangle mesh and 97.90% with the 24-triangle mesh. Automatic detail retained 99.67%. This single camera test includes overlapping blades. Forcing the distant mesh near the lens reveals some ground in the lower centre. Check that transition at driving distance. The driver stop at 11,340 m also shows a sharp thinning at the shoulder. Leave the first trial intact for a paired drive.

## Reproduce locally

Run from the repository root with the locked environment, Node, local Skyline survey inputs, Build 43 camera and preview data, archived job and pinned builder tools available. Skip steps whose outputs already exist. The generators require fresh destinations.

```powershell
$study = ".work/reviews/brush/grass"
$manifest = ".work/acr/checks/85a6a4f4208c4d56b7610209066d4731/paths.json"
uv run --frozen python -m integrations.grass_assets "$study/assets"
uv run --frozen python -m integrations.grass_field $manifest "$study/field.json"
uv run --frozen python -m integrations.grass_review
uv run --frozen pytest -q tests/test_grass_assets.py tests/test_grass_field.py tests/test_grass_review.py tests/test_grass_native.py tests/test_grass_unreal.py
node --test site/grass.test.mjs
uv run --frozen python -m integrations.grass_native review-01
uv run --frozen python scripts/serve.py
```

The native step accepts a fresh review label and checks input hashes, transform registration and the package inventory. Its mounted directories contain hard links to read-only controls. Keep them private and leave those files untouched. Do not copy the review into a game directory. Survey and imagery credits are in [DATA_SOURCES.md](../DATA_SOURCES.md).

### Studio commands

For the existing studio, use `check`, `capture` or `open` directly. Close the interactive editor before automated work. The first build needs an empty project and the cook and dashboard export each use a fresh destination. The scripts keep the editor, game comparison and dashboard in separate directories. Use `--engine` with the UE 5.6.1 installation root if discovery fails.

```powershell
uv run --frozen python -m integrations.grass_unreal prepare
uv run --frozen python -m integrations.grass_unreal check
uv run --frozen python -m integrations.grass_unreal build
uv run --frozen python -m integrations.grass_unreal capture
uv run --frozen python -m integrations.grass_unreal review
uv run --frozen python -m integrations.grass_unreal cook
uv run --frozen python -m integrations.grass_unreal open
```

The studio uses [Epic’s LOD reduction settings](https://dev.epicgames.com/documentation/en-us/unreal-engine/python-api/class/MeshReductionSettings?application_version=5.6), [scene capture component](https://dev.epicgames.com/documentation/en-us/unreal-engine/python-api/class/SceneCaptureComponent2D?application_version=5.6) and [render target export](https://dev.epicgames.com/documentation/en-us/unreal-engine/python-api/class/RenderingLibrary?application_version=5.6). A fresh capture writes nine PNGs to `editor/Saved/GrassRenders`. The local dashboard export checks dimensions, duplicate frames and the registered field. The page checks the camera stops and image digests.

## Reproduce the paired trial

Use the same Build 43 manifest and original Minami assets as above. The paired native step also needs the registered private Minami review at `.work/reviews/brush/grass/native`, including its exact BambooLab build, comparison files and release-test view. A replay under another label does not supply that registration. The public source omits the game, tools, archives, local field data and generated packages.

```powershell
uv run --frozen python -m integrations.grass_field $manifest .work/skyline/nagao/field.json --pilot nagao
uv run --frozen python -m integrations.grass_review --pilot nagao
uv run --frozen python -m integrations.nagao_studio --render-only
uv run --frozen python -m integrations.nagao_studio --publish $nagaoStudio
uv run --frozen python -m integrations.nagao_native paired-01
```

Set `$nagaoStudio` to the fresh project directory printed by the render command after inspecting its ten frames. Publishing here writes only to the local dashboard. Each new native label produces a disposable verification view and a separate six-file `dist` under `.work/skyline/nagao-native`. Check the summary, original transforms, new roots and collision before any switch. Keep the mounted verification view private and read-only. No command above installs anything.
