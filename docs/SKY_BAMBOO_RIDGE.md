# Ridge shrubs · timed 4,000–7,000 m

**Use Ridge as a local comparison on top of [Edge with Edge-screen](SKY_BAMBOO.md).** The most useful shot is 4,800 m right, where four small groups have similar upright outlines against the sky. The trial fills the lower branches and carries a less even line of shoots through the bend. The 4,200 m right view tests a deeper bamboo stand. The tall pointed trees at 6,200 and 6,400 m remain on their existing summit protections.

## Evidence and design

The 4,800 m clusters project to registered Coppice rows in packet `a9761d5…`. Six of the seven focal rows switch. The 4,200 m foreground projects to Bamboo. These are the names of the rendering models. The individual height of each bent stem and its species identity are an art proposal. At 4,800 m the same 26 × 36 pixel patch beginning at (515, 230) in the two dome study renders had median display luma 58.5/255 in both. Median red minus blue changed from 19 to 27. This is a small matched image observation. Warmth alone left the repeated outline visible.

The design keeps a regional family of plants. Sucker Punch describes how limiting varieties helps an area read as a whole in [Crafting the world of Tsushima](https://blog.playstation.com/2020/07/09/crafting-the-world-of-tsushima/). The rooted branch groups follow the principle of simplifying individual plant parts described in [Guerrilla’s vegetation presentation](https://media.gdcvault.com/gdc2018/presentations/gilbert_sanders_between_tech_and.pdf#page=72). Ubisoft’s [Far Cry 4 presentation](https://media.gdcvault.com/gdc2015/presentations/McAuley_Stephen_Rendering_the_World.pdf#page=69) illustrates the importance of checking cluster continuity from multiple angles and distances. All meshes here are original procedural work. No outside textures or geometry entered the project.

Each bent spray keeps its attachment, wide knee and unequal tips from near to middle distance. Four surviving sprays carry the far silhouette. Every level retains the Edge triangle count of 144, 56 and 16 respectively. The registration reuses the two original colour and normal atlases and the same alpha test. UV coordinates change within the original species tiles. No new roots, terrain edits, trees, global lighting changes or package changes.

## Selector

All local receipts live under `.work/skyline/lab/bamboo/ridge/`. Treat `select.json` → `packets` as an **include list**. Look up packet filename and original zero-based row before filtering. For both shadow and visible passes, draw V9 on every existing hold. Of the remaining Edge rows only, switch included model 24 or 25 to the corresponding Ridge model at the same LOD. Other V9 models, added sector rows, culling and wind rules remain unchanged. Allow six extra draw bins.

| File | SHA-256 |
|---|---|
| `kit/hashes.json` | `7699d4e536645745f59616250fb779cc170afe01a42cfc8333f0f8091beedd68` |
| `select.json` | `f7293b2e4e8d0e3733e86d001394fdb5dc3af2348819c0f8b467e166e180725e` |
| `receipt.json` | `74536ddfd7821d114f78be9e06765b5d26188f615b83a4e63090a28c1d8caa62` |

The selector projects local east and north onto the nearest horizontal segment of the pinned drive, then interpolates timed metres. The interval includes 4,000 and excludes 7,000. Of 9,006 hedge roots there, 171 retain V9 for original warnings, 831 retain Edge for possible raised sightlines and 1,139 retain Edge for variety using a stable one-in-seven seed test on the remainder. The 42 selected packets contain 4,408 Bamboo and 1,775 Coppice in the main proposal, plus 679 Bamboo and 3 Coppice in the optional thickets. All 829 stage-wide Edge holds remain intact.

## Independent checks

The base frame uses JGD2011 zone VIII with local east, north and up relative to survey height 907.9273217012517 m. Model axes are east, south, up in metres internally, exported in centimetres. Original and packed rotations and scales both pass. The 120 original support samples per model are identical. Every transformed top matches Edge at each LOD. On the selected rows the minimum registered radial margin is 46.64 mm and the top margin 14.13 mm. The shape stays inside the old waist in plan and the original convex envelope above 0.97 model metres. Low branches can fill more of the original volume. Existing exclusions based on full cylinders remain applicable.

Both directions use 1.4 m eyes offset 1.45 m towards the driver line at half-metre stations, with targets 10–55 m ahead at 0.4 and 1.2 m high and lateral offsets −1.45, 0 and +1.45 m. Convex hulls group 5 m of eyes with each 5 m distance interval. A possible intersection with a root cylinder padded by 12 cm keeps Edge. This deliberately covers some space between sampled rays. See `receipt.json` for those rows.

The independent three-geometry replay in `mixed/replay.json` reproduces the full V9 road table byte for byte. Of 279,600 targets, 270,506 were clear and 164 unsupported. The two paired pavement passes each tested 39,190,373 samples within 40 m across 2,802 cameras. The main pass has 5,605 masked samples, the optional pass 5,618. Neither opened or closed a sample versus Edge.

## What to look for

`proof/driver.png` compares main hedge masks against terrain depth in the 982 × 552 sweep lens at +31° yaw, −7° pitch and 94° horizontal field. The crop includes roots within 56 m and forward depth above 4 m. It omits other planting, wind, scene lighting and filtered texture sampling. The 4,800 m band uses x 380–536 and y 243–266 inclusive.

| 4,800 m right | Edge | Ridge |
|---|---:|---:|
| Lower opaque pixels | 1,408 | 1,721 |
| Empty columns | 46 | 24 |
| Longest interior gap | 27 | 17 |

In the remaining 17-pixel gap, columns 402–412 are outside even an opaque prism over the original horizontal footprint at full height after terrain depth. Column 473 is outside the footprint alone. These are limits on this static group and lens. Revisiting the rest of the gap would require separate placement evidence. In the six crops together, hedge pixels decreased from 121,936 to 119,383. Pre-depth triangle samples increased from 2,380,201 to 2,449,606 (+2.9%). This is a CPU workload proxy. GPU time and moving appearance require separate checks.

`proof/profiles.png` shows individual shapes. `proof/steps.json` measures mean silhouette intersection over union at 24 azimuths, at the actual projected switches for a unit-scale plant, 13.06 and 31.88 m. Each pair shares the same lens and root. A larger value means less outline change.

| Model and width | Near to middle, Edge → Ridge | Middle to far, Edge → Ridge |
|---|---:|---:|
| Bamboo, 982 | .841 → .846 | .759 → .747 |
| Bamboo, 2,150 | .841 → .845 | .756 → .749 |
| Coppice, 982 | .802 → .892 | .784 → .845 |
| Coppice, 2,150 | .801 → .892 | .785 → .847 |

The farther bamboo switch needs moving review. Two leaders separate strongly in some views. Coppice improves at both switches. These results alone do not certify the in-game drive.

## Reproduce privately

Use the pinned V9 packets and previous Edge-screen readers. The first command refuses to replace any differing kit or selector.

```powershell
uv run --frozen python -m integrations.sky_bamboo_ridge
uv run --frozen python -m integrations.sky_bamboo_ridge_road
uv run --frozen python -m integrations.sky_bamboo_ridge_proof
uv run --frozen python -m integrations.sky_bamboo_ridge_steps
uv run --frozen pytest -q tests/test_sky_bamboo.py tests/test_sky_bamboo_sector.py tests/test_sky_bamboo_ridge.py
```
