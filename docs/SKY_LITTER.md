# Skyline road-edge material study

The local viewer can add a broken soil surface, pale stems, dark forked twigs and curled leaves on supported ground within 40 m. The material affects the colour of terrain already on screen. It cannot add silhouettes or hide a missing wall. All placements, triangles, survey observations, normals, shadows, landmarks, collision and manual controls remain unchanged.

## What to compare

Use [the Minami bank at 11,350 m](http://127.0.0.1:8711/growth.html?mode=after&woods=1&fields=1&paving=1&bank=1&cutface=1&litter=1&m=11350&yaw=-31&pitch=-7&fov=94). Hold the camera still and toggle **Leaf litter**. Fields must be enabled. When the other lab studies are active, the V9 split compares all of them at once. For a one-feature comparison toggle only litter in the same After view.

* At 4,800 m left, check the spaces between the low plants above the gutter. Existing foliage and the mowing hold leave very little visible surface here.
* At 5,400 m right, the broad bare area belongs to the turnout and mowing controls. A separate civil investigation can address its surface. The litter treatment leaves that area clear.
* At 5,700 m left, follow the soil uphill behind the cables. Observe the unchanged strip by the road, low rails and posts.
* At 10,050 m left, 11,000 m right and 11,350 m left, compare the amount of warm leaf colour on the steep cuts. Large ochre marks are a known weakness of the first study.
* At 11,600 m right, the straight silhouette remains visible. A colour treatment alone cannot break the edge of that bank.
* Revisit Nagao and both tolls. These protected views provide visual controls.

## Approach and sources

The project separates artist-authored rules from the small details generated at runtime. Guerrilla’s account of its environment tools describes procedural rules controlled by artists and integrated with roads. Here the rules govern a surface mask only. [Guerrilla Games, GPU-Based Procedural Placement in Horizon Zero Dawn](https://www.guerrilla-games.com/read/gpu-based-procedural-placement-in-horizon-zero-dawn)

Steep banks stretch a flat horizontal projection. Three fixed world-space planes let the surface direction control their blend, following the principle in Ryan Geiss’s terrain chapter. The smaller fragments fade as their screen footprint grows, guided by the filtering discussion in GPU Gems. [Generating Complex Procedural Terrains Using the GPU](https://developer.nvidia.com/gpugems/gpugems3/part-i-geometry/chapter-1-generating-complex-procedural-terrains-using-gpu) [High-Quality Filtering](https://developer.nvidia.com/gpugems/gpugems/part-iv-image-processing/chapter-24-high-quality-filtering)

All art is generated locally from original equations. No photographs, rendered game assets or third-party material maps enter the textures. The existing survey and civil controls define where the effect is permitted. The small objects shown in the texture, including their quantity and colour, are artistic estimates. They do not represent observations of individual leaves or local maintenance conditions.

## How the mask works

The ground mask follows the exact V9 field page order. Each of 191 pages describes a 128 m square in local east and north, with 256 × 256 half-metre sample centres and row zero to the south. The two texture studies share a single screen.

1. Read the signed V9 surface, verify the live parent, then select its existing positive support within 25 m of a registered drive sample. A half-metre texel controls only eligible material slots 1 and 12 in the field pass. Its area says nothing about vegetation placement.
2. Protect all four bilinear taps. Their centres can lie up to 0.70711 m from a shaded point, so use a 0.71 m sample radius and the existing stricter clearance class with both hard and soft holds. This leaves at least the original 0.65 m mowing strip. The unmodified exclusion register includes the road, parking, turnouts, water, fixtures and roadside structures. The six bank reserves also exclude the two original verge windows, gantries, event areas and plazas. Existing selective lawn openings never enter this screen.
3. Of 2,133,105 screened sample centres, 2,025,911 passed. Additional plan projections protect both experimental civil alternatives. The 3,716 plinth triangles removed eight centres and the 6,622 stone triangles removed five more. The final mask has **2,025,898** eligible centres. The minimum distances to the two trial footprints were 0.81031 m and 0.81319 m. Vertical faces are retained as lines or points in plan. The separate wall-toe check also screened 6,028 original and revised triangle footprints and found a minimum of 0.86265 m, with no additional holds needed.
4. At a page edge the shader resolves each of the four taps against its own signed world page. A missing page contributes zero. The field strength, interpolated rock share, inclination, reserve fade and camera footprint can further reduce the result. Only the already eligible pixels receive colour.

## Material and costs

The seed is 711703 for forest debris and 711704 for straw. The forest pattern contains 869 curled leaves, 406 thin straws and 132 twig segments. The drier pattern uses 84 leaves, 1,210 straws and 84 twig segments. Each stamp has a curved axis, tapered outline, contact shade and independent tone. The pattern wraps in both directions. Two channels per print carry signed tonal variation and a warm tint. Their different periodicities and gently bent coordinates reduce repeated shapes. Neither channel displaces vertices.

The V9 verge already uses texture unit 7 for terrain. The combined 2,048 × 2,048 R8 texture retains all 682,560 original verge bytes at their old addresses. The original unfiltered level-zero fetches are unchanged. A CPU readback compared every original byte and decoded all 12,517,376 support bits. The art is beside the verge with 48 texels of wrapped border and four smaller mip levels. The 191 support pages occupy rows 1,264 through 2,027, each compressed to one bit per texel. The remaining 20 rows must be zero.

The litter packet is 857,686 bytes. The loader also requests the original 79,403-byte verge packet and signed manifests. It allocates 5,586,944 bytes of R8 image levels. The stand-alone verge texture can remain resident independently when both options have been tried. A near eligible fragment may sample three pairs of planes and four mask taps with additional page lookups. The treatment adds no new sampler, draw call or surface geometry. Actual GPU time and frame pacing still require device measurements.

The first pass uses the interpolated terrain normal to estimate the screen footprint. Its printed forest and straw spans are 3.60 and 3.13 m. The finer shader shares all masks and both original prints. It uses the screen derivatives of the actual XYZ surface, taken before the terrain branch, and adjusts its projection toward the physical face. Its spans are 2.37 and 2.06 m. Slope reduces the warm broadleaf contribution. Both versions fade away between 18 and 40 m.

## Replay

Run from the repository root with a fresh label. The private V9 survey and published local V9 preview are prerequisites. The exact plinth and stone study packets are also needed. The additional toe screen requires the separate local wall-toe study. There is no connection to the game or any public service.

```powershell
.work/tools/uv.exe run --frozen python -m integrations.sky_litter replay02
.work/tools/uv.exe run --frozen python -m integrations.sky_litter_review replay02
.work/tools/uv.exe run --frozen python -m integrations.sky_litter_review replay02 --toe
.work/tools/uv.exe run --frozen python -m pytest -q tests/test_sky_litter.py
node --test site/sky-litter.test.mjs
```

The labels `first` and `replay01` independently reproduced the same material and mask under `.work/skyline/lab/litter/`. Only the registered manifest and its single compressed packet are required for staging alongside the existing local files. Keep all generated files local.

| Input or result | SHA-256 |
| --- | --- |
| V9 field register | `816d8528d09363ee56717357311ccc7ab3c2060c81860e9a361fe7ef8d143d87` |
| Clearance screen before trial wall footprints | `85180e2c4fad90f34480ea1667a5921f44a42e1fdb74e0a1894b8d31f61c7018` |
| `lab-litter.json` | `9960a571ac44d161227b2b8faea39db72e383e0a28883a72a3360bb760bdc26c` |
| Litter packet | `9c6cea71d8878131ec45b91a136fe5709e035245ea24d9d0a57b7a2607d32786` |

## Review evidence

The independent CPU screen uses horizontal 94° cameras at half-size 491 × 276. It checks nearby terrain before plant occlusion, lighting and actual shader fades. Rays crossing the near clipping plane can be absent. The counts describe potential coverage on the visible ground mesh. A positive count does not predict how many pixels will change in the final view.

| Pose | Nearby soil samples | Eligible before shader fades | Main held area |
| --- | ---: | ---: | --- |
| 4,800 left | 86,149 | 72,662 | 6,432 mowing samples |
| 5,400 right | 14,133 | 1,702 | 9,279 turnout and 2,200 mowing samples |
| 5,700 left | 67,473 | 47,102 | 9,327 mowing, 2,304 low rail and 229 post samples |
| 11,350 left | 39,892 | 31,903 | 3,408 mowing samples |
| Nagao start | 21,888 | 0 | Start and verge reserves |
| Hakone at 483 m | 41,055 | 0 | Plaza and approach |
| Minami at 12,670 m | 8,197 | 0 | Plaza and approach |

The first local GPU review, `litter1` and `litter1r`, captured 18 matched pairs. Each retained the reported triangle, tuft, plant and draw counts. Six controls were byte-identical, covering Nagao, the Hakone approach and both sides near Minami. In the 5,400 m right view, only 1,002 pixels changed, all within columns 0–119 on the opposite slope. The largest channel difference was seven levels. At 4,800 m left only 168 pixels changed by more than five levels. At 5,700 m left the main change was behind and above the cable barrier. At 11,350 m left the first pass produced overly bright warm fragments. The finer alternative was designed to address this. These checks concern only the local preview.

For archived private GPU captures, these optional commands compare the two rendered variants and their draw counters. They reject mismatched views, tuft counts, triangle counts, plants or draw calls. PNG differences include all channels. The local capture directory and study log establish the camera settings. The captures and their outputs remain private.

```powershell
.work/tools/uv.exe run --frozen python -m integrations.sky_litter_review litter1 --frames 0 1
.work/tools/uv.exe run --frozen python -m integrations.sky_litter_review litter1r --frames 0 1
```

### Finer material review

The second GPU comparison used the same 18 views with three states per view. State 0 disables litter, state 1 uses the first treatment and state 2 uses the finer one. All observed geometry and plant counts still matched. Six protected controls remained byte-identical. The signed surface map and material data stayed fixed.

| View | Pixels changing by over 15 levels, first / finer | Peak channel change, first / finer |
| --- | ---: | ---: |
| 5,700 m left | 616 / 151 | 27 / 24 |
| 10,050 m left | 3,918 / 1,486 | 41 / 28 |
| 11,350 m left | 9,782 / 1,882 | 59 / 33 |
| 11,600 m right | 2,064 / 380 | 44 / 35 |

These differences are relative to the matching untreated image. The finer material is preferable in the steep-bank views. Its short fragments blend with the soil, with much less of the first version’s oversized amber pattern at 11,350 m. The same choice gives a subtler treatment on the gentler bank at 5,700 m. At 5,400 m the protected turnout still receives no treatment and the opposite bank differs by at most five levels. The remaining abrupt crest near 11,600 m needs a separate geometry or vegetation decision.

```powershell
.work/tools/uv.exe run --frozen python -m integrations.sky_litter_review litter2 --frames 0 2
.work/tools/uv.exe run --frozen python -m integrations.sky_litter_review litter2r --frames 0 2
```
