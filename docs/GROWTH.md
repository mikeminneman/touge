# Where the road meets the hillside

[Open the local comparison](http://127.0.0.1:8711/growth.html?m=8340&yaw=0&pitch=-3&mode=split&woods=1&fields=1&paving=1) · [Find a gap](http://127.0.0.1:8711/growth-atlas.html) · [Review twenty cameras](http://127.0.0.1:8711/generated/projects/skyline/growth-frames-v9.html) · [Workboard](http://127.0.0.1:8711/index.html#m/4/growth)

## Start with the drive

The route is 13.60 timed km. Select **Split** and drag the divider. Set **Ground only** to inspect the terrain beneath the vegetation. **Decisions** shows the first screening of candidate positions, including places revisited by later passes. Drive with Space, step with W and S and use Shift to take longer steps. **Copy view** saves a URL with the current camera and switches.

| Timed location | What to compare |
| --- | --- |
| [Nagao, 105 m](http://127.0.0.1:8711/growth.html?m=105&yaw=-22&pitch=-6&mode=after&fields=1&woods=1&botany=1) | Toggle plant colour. The silvergrass has two head colours. The unresolved depression near the start still has a clear approach. |
| [Hakone, 409 m](http://127.0.0.1:8711/growth.html?m=409&yaw=-25&pitch=-6&mode=after&fields=1&woods=1&paving=1) | Compare the parking surface before passing the gate. Once under the roof these bays are already behind the camera. |
| [5.70 km](http://127.0.0.1:8711/growth.html?m=5700&yaw=-16&pitch=-6&mode=split&woods=1&fields=1) and [8.34 km](http://127.0.0.1:8711/growth.html?m=8340&yaw=0&pitch=-3&mode=split&woods=1&fields=1) | Look across the cable, the short plants rooted on the slope and the darker tree line. Changing the field colour leaves root positions fixed. |
| [Minami, 11.25 km](http://127.0.0.1:8711/growth.html?m=11250&yaw=-39&pitch=-10&mode=after&habitat=thickets&fields=1&woods=1&botany=1) | Toggle **Measured thickets**. Inspect the mown inner shoulder and the taller bank. The exact plants are inferred. Look again 60 m farther on, where the sightline holds differ. |
| [Inside bend, 11.742 km](http://127.0.0.1:8711/growth.html?m=11742&pitch=-4&mode=split&woods=1&fields=1&habitat=thickets) | Look through the corner before judging density. The [corner wipe](http://127.0.0.1:8711/generated/projects/skyline/growth-frames-v9.html#19-0-thickets) isolates the change in visibility. |
| [South gate, 12.70 km](http://127.0.0.1:8711/growth.html?m=12701&yaw=-76&pitch=-25&mode=after&paving=1) and [near ridge, 13.54 km](http://127.0.0.1:8711/growth.html?m=13540&yaw=-50&pitch=-2&mode=after&woods=1&fields=1) | The two confirmed white segments stop at the unobserved gap. The shelf in front of Lake Ashi has stronger canopy evidence on its right. Keep the water opening. |

## What a field needs at speed

The question was why this landscape still looked empty once thousands of plants were present. At driver height a single blade can hide a large patch, while a clump with a generous radius can be almost transparent. Added trees kilometres away can be completely hidden behind the existing tree line. We separated plant placement, leaf opacity, the surface visible through those leaves and the shape of the distant skyline.

These production references informed the approach. They supplied no vegetation, photos, textures or executable assets.

- [Luuk Ouwehand’s Horizon 6 plants](https://luukouwehand.artstation.com/projects/ayNGA2) describe a library of detailed source art, lightweight assets, distance variants, billboards and placement presets. He also [painted foliage and dressed a mountain route against references](https://luukouwehand.artstation.com/projects/EYqvL8). [Carla Pessegueiro](https://carlapsgr.artstation.com/projects/O3qm2y) describes the combined work of shaping terrain and placing foliage in the plains and low mountains.
- [Zachary Allen](https://zacharyallen.artstation.com/projects/kwElPK) shows seasonal pampas grass and summer crops. [Ian Smith](https://iansmithartist.artstation.com/resume) describes regional terrain recipes, sculpting and material work. [Playground’s tree breakdown](https://simplygon.com/blog/f2a10dde-4ca7-44e1-9ee3-eaa8286f4d4e) explains how images captured around the tree can stand in for distant branches. The studio can tune the capture and transition per tree. The exact grass shader, patch dimensions and crop scattering algorithm remain unknown.
- [Guerrilla’s placement workflow](https://www.guerrilla-games.com/read/gpu-based-procedural-placement-in-horizon-zero-dawn) and [Sucker Punch’s grass presentation](https://gdcvault.com/play/1027033/Advanced-Graphics-Summit-Procedural-Grass) prompted separate questions about habitat constraints and what survives at distance. For Skyline the repeatable steps are a fixed survey grid, a plant palette, an independent road and view screen and a route review. The mountain and lake margins come from local evidence.

## How much changed

Detailed 4.201 remains the comparison control. The browser keeps all 26,632 displayed plants. Two other native placements are outside the browser set. The main layer adds 1,216,033 placements across 26 input layers. A separate, initially disabled trial adds 24,459. A placement can be a clump of many stems. The numbers do not estimate individual species or the percentage of land covered.

The [coverage explorer](http://127.0.0.1:8711/growth-atlas.html) uses only timed sections. It assigns each short survey interval by its midpoint, including four final metres across the finish. The comparison uses the same **572,753 visible, eligible sample positions** on both sides. The sample grid is anchored to the pavement every metre along the guide and every half metre across the verge. The reference asks whether a hypothetical small tuft would pass the conservative screen. Some parts of the scene are excluded. A blank cell means no qualifying samples.

| Timed sample test | Detailed | Main | Main with optional thickets |
| --- | ---: | ---: | ---: |
| Outside the reach of every low plant, including stock proxies | 554,833 | 49,277 | 46,164 |
| No opaque custom grass, hedge or mat directly above the point | 566,737 | 223,892 | 218,169 |
| No sampled forward view places an authored blade over the point | 552,954 | 23,095 | 19,949 |

The second row is a useful warning against overclaiming coverage. It ignores stock plants and reveals open space *inside* clumps. The [engineering review](GROWTH_AUDIT.md) includes the approaches, uses 587,588 reference points and reports an additional test counting stock low-plant boxes. Its totals differ deliberately. Every view still has uncertainty from tradeoffs between foliage geometry, transparency, viewing angle and rendering distance.

### A bend where density and visibility disagree

At 11,250–11,275 timed metres on the left, both survey flight strips show repeated returns 0.8–4 m above the ground in 175 of 175 sampled metre cells at 2.5–9.5 m beyond pavement. None has repeated upper-canopy evidence. This supports a low bank. A [drive by Japan Riding, Food and Sightseeing](https://www.youtube.com/watch?v=CvvTgq8tEio&t=2204s) shows a cut face, a green lip and a straw-coloured inside verge in the likely area. The camera alignment and date of mowing remain uncertain.

| Preview | What happened |
| --- | --- |
| V7 optional | The dense trial brought inner-bank leaf hits from 88 to 324 out of 416. Some previously visible road targets disappeared. |
| V8 optional | Holding 6,336 plants for summit and pavement checks restored those road-surface tests through 40 m. Inner-bank hits fell to 88. Two raised markers still disappeared around 39 m in WebGL. |
| V9 optional | Further testing kept 65 proposals out around six bends and reinstated 345 in a separate Minami study. Inner hits recovered to 248 of 416 and the outer band reached 308 of 416. |

The 345 retain their original summit warning. An independent test at 17 offsets found an ascending crossing of terrain or pavement half a metre above the original view line for at least ten continuous metres. This is a local comparison. The wider two-metre vertical margin still fails here. The option can alter the foreground even where the summit is already hidden. No change is made to the normal placement rule.

Across 2,802 sampled cameras the final option kept all 270,506 previously clear road targets through 40 m. There were 164 unsupported road references. In six focused WebGL views at two resolutions, all 1,114 previously visible raised targets through 40 m remained visible, with two already obscured. Changes beyond 40 m remain, including at 11.742 km. No blanket guarantee applies to different seats or cameras.

## Repeat on the registered workspace

The commands below require the private registered inputs. The public checkout contains code and small synthetic fixtures. It cannot recreate the proprietary scene, survey, artist review photos or recorded browser sessions from source alone. No command here launches or installs ACR.

~~~powershell
$uv = ".work/tools/uv.exe"
& $uv run --offline --frozen python -m scripts.growth_preview --build
& $uv run --offline --frozen python -m scripts.growth_preview
& $uv run --frozen python scripts/serve.py
~~~

Use the server command only when the loopback server is stopped. The first command prepares the signed selections and regenerates the comparison, atlas, gallery, diagnostic, plant colours, woodland masks, parking and field surface. It verifies all named outputs against the same frame before replacing their manifests. The second command checks the assembled scene in place. Use `--reset` instead of `--build` to regenerate the cached control too. Immutable content files are shared. Rebuilding requires the archived scene, source tiles, occupancy screens, V7 ticket, V9 decisions, regional and parking masks and registered capture sets.

### Build the placements for another route

Reuse the following order. Route-specific evidence, exceptions, timing and file hashes must be established for the new road.

1. Register the local east/north origin, vertical datum, guide and timing table. Keep the terrain triangles fixed. `growth_surface` and `GrowthSurface.cs` sample each position against the shared mesh. `growth_sites` samples fixed lattices, independent of camera or split order.
2. Build the [civil constraints](GROWTH_LIMITS.md), register drainage, structures, stops, events, manual overrides and uncertainty. Record the reason for each open strip. A missing laser return does not establish bare ground. Use `growth_field --limits-only` for the cached distances, then `growth_field` for the first layer.
3. Build original clumps and three distance levels with `growth_hedges` and `growth_mats`. Fit the [species and grove palette](GROWTH_SPECIES.md), `growth_banks`, and the [outer hills](GROWTH_HILLS.md). Recheck contact, tilt, vertical clearance and full-radius overlap. Never apply both sparse and dense variants of the same population.
4. `growth_mix` records explicit paths and digests. The V2 mix precedes `growth_mow --survey` and `growth_mow`. V3 adds the lip and undergrowth, plus the two additional hillside sets. Run `growth_weave --survey` and `growth_weave` to fit slope-aligned mats. V5 combines `growth_habitat`, `growth_verge`, companions, turf and compact hill selections with `growth_blend`. Resolve conflicting new centres without removing the parent plants.
5. Run the [independent visibility and clearance checks](GROWTH_AUDIT.md) as each mix is issued. V6 uses `growth_openings`, `growth_floor` and `growth_review` with both lawn trials. V7 uses the V6 interval report to target `growth_inset` and `growth_set`, including measured shrubs above the two stations. Public modules in this list run as `python -m integrations.<module>`. Use a new output directory for a new selection.
6. Review each shortfall against the survey before changing a rule. `growth_sightlines` consumes the V7 visibility reports. `growth_bend_review` accepts the separately recorded crest trial and checks additional browser targets. Recheck the result from scratch. `growth_atlas` aggregates the same observations. Keep [gallery notes](GROWTH_FRAMES.md) tied to the exact camera and content. They do not edit the placement files.
7. Match the ground to the vegetation. Half-metre field samples share a halo to keep adjacent tiles aligned. Shaded woods and dry patches use different responses. The [ridge study](GROWTH_RIDGE.md) separates short turf from high canopy. Two 10 cm parking masks mark roughly 920 m² of service surface, applying paint only along the two observed cores. Plant colour is a separate switch that preserves opacity at all eleven mip levels. These are display treatments only.

### Performance and limits

A warmed 982 × 552 browser pass with the optional study showed 16.8–16.9 ms p95 frame intervals at 8.34 and 11.25 km. One earlier split run reached 37.6 ms. The browser uses simplified stock plants, cached packets and its own shaders. Streaming, alpha overdraw, foliage culling and performance in the game remain open. The [native experiments](FOLIAGE_NATIVE.md) concern only the earlier trials. [Cost estimates](FOLIAGE_COST.md) are useful for selecting a smaller test. None of the later variants has been installed.

The Nagao depression, ambiguous paved areas, upper slope breaks, thin stems around Minami and partial ground visibility remain review items. The local [Milestone 4 board](http://127.0.0.1:8711/index.html#m/4/growth) tracks those checks separately from the private drive.
