# Bamboo and cut hedge shape study

**Use Edge geometry with the Edge-screen exceptions for local review.** Keep the original shape on the protected rows, the original atlas bindings in both modes and the existing seasonal colour toggle. The strict planting and the optional thickets remain independently switchable. The study leaves the game, package, old kits and placement packets alone.

## Art direction

The left face in the [Minami ride at 36:44](https://www.youtube.com/watch?v=CvvTgq8tEio&t=2204s) has a leafy irregular cap, dark upright stems, a lighter straw bench and a narrow green lip. The reference by Japan Riding, Food and Sightseeing is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The bend is identified from road features, with no solved pixel registration. No reference pixels entered the artwork. Local return counts support a tall layer above nearly level ground. They do not establish an exact cut height or identify individual species. See [the habitat evidence](BRUSH_ECOLOGY.md) and [data credits](../DATA_SOURCES.md).

Gilbert Sanders' [Guerrilla presentation on Horizon Zero Dawn, component and LOD construction](https://media.gdcvault.com/gdc2018/presentations/gilbert_sanders_between_tech_and.pdf#page=72) describes building simpler forms for individual parts of a plant. I applied that principle to rooted sprays. Several asymmetric leaders carry the far outline. At closer ranges, shorter shoots break up the face, with the ankle recessed between them. Four bent ribbons take over for the distant eight straight cards at equal triangle count. All artwork is original to this project.

## What changed

The study computes local geometry in metres east, south, up and exports centimetres. Both viewer and independent audit bases are checked at every root in local east, north, up. V9 frame `a4d5ebe7fbf8424ccc68` is relative to JGD2011 zone VIII and survey height 907.9273217012517 m. All 52,359 transforms map one-to-one. Soil contacts are exact originals at the first two LODs and an exact subset at the third. Both species retain 144 / 56 / 16 triangles. Near and middle use 192 / 84 vertices. Distant Edge uses 24 instead of 32. There are two shared silhouettes, with variation from the registered orientation and scale.

| Study | Lower profile | V9 protection |
| --- | --- | --- |
| First | Every point inside the original 3D convex hull. The narrow attachment still reads as a tuft. | Retain 2,692 originals in a plan-view envelope. |
| Broad | The waist extends downwards inside the original plan footprint. Broadest vertical faces sometimes appear cylindrical. | Same 2,692 originals. |
| Edge | Recessed stems, six shorter outward sprays per species and uneven elbow heights. | Eight separate 5 m road sections, cylinder checks at six bends. Retain 814 originals. |
| Edge with Edge-screen | Same meshes as Edge. | Eight more originals on near pavement rays and seven optional originals in the 11,708 m view. Retain 829, switch 51,530. |

Edge and Broad remain inside the original waist cross-section in plan and inside the original 3D hull above 0.97 model metres. They deliberately fill more space low down. Every transformed vertex of every LOD remains inside its previous all-LOD radial cylinder and vertical limits in both coordinate readers. Minimum registered radial and top margins are 44.6 mm and 13.5 mm. This preserves the existing cylinder-based civil, lake and summit exclusions. All original warnings remain, including the separate Minami crest study. A new physical contact fit was unnecessary because no new foot is introduced. Local ground clipping of a leaf or a stem is still possible. See [V9 audit scope](GROWTH_AUDIT.md).

### Measurements

For each model, average 24 orthographic azimuths at 128 pixels per metre. Count the length occupied on each horizontal row by decoded V9 alpha >25/255, after trimming below the local root plane. Count dark pixels using unlit display luma below 65/255. This is a repeatable art comparison with the same colour atlas, independent of camera exposure. It cannot measure observed species density.

| Occupied width, in nominal model metres | V9 | Edge |
| --- | --- | --- |
| Bamboo, 3–33 cm above ground, near / middle / far | 0.68 / 0.52 / 0.39 | 1.14 / 0.99 / 0.82 |
| Coppice, same band | 0.71 / 0.56 / 0.39 | 1.09 / 0.80 / 0.62 |
| Dark lower face at 33–77 cm, near, bamboo / coppice | 0.41 / 0.31 | 0.45 / 0.53 |
| Upper face at 110–162 cm, near, bamboo / coppice | 1.23 / 1.07 | 1.23 / 1.08 |

In the 11,222 m left view, eligible hedge centres within 16 m cover 163,732 → 177,167 pixels. In the 11,250 m thicket view the change is 75,634 → 79,223. Nagao 105 m holds at 5,289. These are hedge-only projections at 982 × 554 with root-plane clipping, before terrain, other occluders, mip filtering or lighting. The actual viewer shows the largest change on the nearer stalks at 11,222 m. At 11,250 m the main setting preserves the open foreground. Compare the **same** thicket setting on both sides. Distant leaves thin out. Remaining repetition, the brighter coppice tips, transitions and GPU cost warrant a moving check.

## Reproduction and safety

All receipts below are private under `.work/skyline/lab/bamboo/`. The original content packet names are SHA-256 digests. The selected pair is `edge/kit/hashes.json` (0ac01286…) with `edge-screen/holds.json` (fe99a6b5…). The guard pairs each packet filename with sorted zero-based **original packet rows**, before view filtering. See `holds.csv` for the reason at each original root. Retain original bindings 24 and 25 and load the alternative LOD record through the viewer's separate option. Do not replace the V9 packet or its own hash.

With private V9 inputs and the local audit reader installed, run from the checkout root in an isolated development window. The initial discovery step deliberately reports the three first-pass conflicts and exits nonzero. Preserve its receipt for the next command.

```powershell
uv run --frozen python -m integrations.sky_bamboo_guard --edge
uv run --frozen python -m integrations.sky_bamboo_proof --edge
uv run --frozen python -m integrations.sky_bamboo_road --edge
uv run --frozen python -m integrations.sky_bamboo_pixels
uv run --frozen python -m integrations.sky_bamboo_screen
uv run --frozen python -m integrations.sky_bamboo_road --screened
uv run --frozen python -m integrations.sky_bamboo_pixels --screened
uv run --frozen pytest -q tests/test_sky_bamboo.py
```

The unguarded first trial hid 35 previously clear targets. The final mixed replay matches the V9 line receipt byte for byte across 279,600 queries, retaining 270,506 clear and 164 unsupported targets. A separate isolated screen of **only** switched hedges raised one residual warning at station 11,970 after screening. The paired replay reinstates the original retained hedges in both views, where that pixel was already hidden. Across 2,802 neutral cameras at 256 × 144, all 39,190,373 pavement samples within 40 m of the eye agree in each mode. The main hedge mask covers 5,605 and the optional combination 5,618. The line tests use distance along the road.

The project lead independently replayed the six raised-marker views at 982 × 552 and 2150 × 1209. Edge-screen retained all 1,114 previously visible samples through 40 m at each resolution. The two previously obscured targets remained obscured. No visibility gains or losses remained through 55 m in either the main or optional thicket comparison. These offline and viewer checks cover the recorded cameras only. In-game appearance, movement and frame cost remain untested.

## Nagao • optional Section A pair

The 350 m left sweep shows **Coppice** on the low shoulder. The upper line above the roof at 450 m is **Bamboo**. Those names identify the registered rendering models. The original survey supports stands and height ceilings. The forks, cut shoots and species silhouettes are a local art proposal.

Use only the Section A packet `d0fe5d47b449035b7879bfb076cb20cceebb35b790d01265fe51892af8c9bf5c.bin`. The model selector maps 335 Bamboo (24) and 176 Coppice (25) instances before any stage-wide hedge option, in both normal and shadow passes. Keep all 210 Skirt (26) rows as authored. No individual exceptions. This option is static. The two-model kit lives at `.work/skyline/lab/bamboo/sector-a/kit/` with `hashes.json` SHA-256 `a61268af4f9309cf339c324ea1a798b14b9d480aa9703081dc1faefb2d2ad73e`. It shares the original texture bytes. The receipt and comparisons are local to the parent folder.

Both models turn the original fan into asymmetric low sprays with offset branch tips. Coppice carries three uneven forks. Bamboo has separated upright shoots and shorter side leaves. LODs keep 144, 56 and 16 triangles per plant. Every remaining foot vertex uses an existing buried point. At distance four bent ribbons replace eight straight ones. The combined set of sampled support edges across LODs is identical. As for Edge, branches below 0.97 m can occupy the width of the original waist, inside the existing horizontal outline. The upper shoots stay inside the original convex hull. Both the packed and source transforms fit each original **combined** all-LOD radius, top and bottom. This permits fuller bases inside the old volume.

All 721 anchors passed the original Section A survey and placement checks in the new replay. These include 74,970 support samples per precision, R1 exclusions, the hollow, both road directions, Fuji and lake screens and 5,640 station segments. No transform, texture, atlas mask or protected opening changed. The raw and packed inputs, all minimum margins and ray counts are recorded in `receipt.json`.

| Lower band at 982 × 552 | V9 | Edge | Nagao |
|---|---:|---:|---:|
| 350 L, x 305–568 y 235–251, opaque pixels | 1,823 | 2,034 | 2,684 |
| Empty interior columns / longest gap | 66 / 23 | 56 / 21 | 33 / 15 |
| 450 L, x 0–394 y 91–107, opaque pixels | 4,700 | 5,161 | 5,500 |
| Empty interior columns / longest gap | 51 / 17 | 38 / 21 | 29 / 20 |

See `selected/comparison.png` and `selected/comparison.json` for the final shape. The static CPU projection uses the sweep lens, Section A models of the named species within 56 m, viewer LODs, original colour and an alpha threshold of 25/255. It clips at the root plane and terrain depth. Buildings, other planting, lighting and filtered sampling are absent. The longest gap at 450 m grew by three pixels against V9 even as smaller holes closed. No extra roots were added to bridge it. The comparison estimates projected coverage only. Browser checks and in-game performance are separate.

Run with the pinned private Section A survey, evidence, `first.npy`, placement, receipt and viewer packets available. The first command verifies the anchors in their original order and checks all 721 encoded packet records before writing the isolated kit.

```powershell
uv run --frozen python -m integrations.sky_bamboo_sector
uv run --frozen python -m integrations.sky_bamboo_sector_proof
uv run --frozen pytest -q tests/test_sky_bamboo_sector.py
```


As a supplementary guard, `integrations.sky_bamboo_sector_proof` checked 861 driver stations at half-metre intervals from 290 to 720 timed metres in both directions. Targets span 10–55 m ahead at half-metre spacing, three lateral offsets and 0.4 and 1.2 m heights. None of the 940,212 sightlines crossed the approved 511 combined hedge cylinders padded by another 55 mm vertically and horizontally. The result concerns the tested hedge envelopes alone. It makes no claim about occlusion by buildings or terrain.
