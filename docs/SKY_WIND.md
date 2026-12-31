# Wind in the Skyline preview

Try the [Minami bank with gentle wind](http://127.0.0.1:8711/growth.html?m=11250&yaw=-39&pitch=-10&fov=66&mode=after&trees=1&woods=1&fields=1&paving=1&habitat=thickets&wind=.55). Compare [the same gust at 1.25 seconds](http://127.0.0.1:8711/growth.html?m=11250&yaw=-39&pitch=-10&fov=66&mode=after&trees=1&woods=1&fields=1&paving=1&habitat=thickets&wind=.55&phase=1.25) with [4.75 seconds](http://127.0.0.1:8711/growth.html?m=11250&yaw=-39&pitch=-10&fov=66&mode=after&trees=1&woods=1&fields=1&paving=1&habitat=thickets&wind=.55&phase=4.75). These links intentionally show the optional V9 thickets. Remove `habitat=thickets` for V7 alone. Set `wind=0` to turn motion off.

This is a local browser experiment. The wind direction, speed and stiffness are art decisions. There is no historical weather measurement here. No installation, collision, route edits or changes to a plant's saved transform are involved.

## Design

Sucker Punch's account of *Ghost of Tsushima* describes a common travelling gust, smaller movement in the grass and separate responses among the trunk, branches and leaves. It also distinguishes modeled pampas tufts from procedural grass. [PlayStation, 12 January 2021](https://blog.playstation.com/2021/01/12/how-stunning-visual-effects-bring-ghost-of-tsushima-to-life/). Crytek describes large-scale bending, leaf detail, world-space driving forces and stiffness controls in *Crysis*. [GPU Gems 3, chapter 16, section 16.1](https://developer.nvidia.com/gpugems/gpugems3/part-iii-rendering/chapter-16-vegetation-procedural-animation-and-shading-crysis). These influenced the design. The wave parameters, implementation and measurements below are Touge's.

`site/sky-wind.mjs` evaluates position directly from the original vertex, root, plant type and time. Travel direction is 0.8 east, 0.6 north in the local projected frame. Three coherent fronts move at 3 m/s. A fourth ripple depends on the plant seed and the vertex offset. All repeat in 64 seconds. No clock reads, camera-dependent phase or per-frame feedback occur inside the model. The same root retains its phase through cell and LOD transitions. Different geometry at a transition can still change the outline.

The height response follows a cantilever curve. Gust strength enters quadratically. A small transverse flutter and a second-order downward displacement prevent a rigid sideways translation. The tips of leafy cards move farther than their feet. Silvergrass flowering cards use lower forcing and flutter. Wood has the longest response delay and weak motion near the trunk. The preview uses the card UVs to distinguish flower surfaces. It cannot animate each painted stalk independently.

| Family | Nominal deflection scale relative to envelope height | Scale ceiling |
| --- | ---: | ---: |
| Leafy grass | 11.2% | 120 mm |
| Silvergrass flower surface | 4.5% | 120 mm |
| Short mats | 12.8% | 38 mm |
| Hedges and shrubs | 5.6% | 92 mm |
| Wood | 1% | 130 mm |

These are forcing scales. Instantaneous lateral travel also depends on phase, tip weight and geometry. At maximum strength it is bounded by 1.311 times the scale, 16% of the available free height and 19% of root radius. Arc shortening never exceeds 9.6% of horizontal travel. Tufts and mats keep the first 105 mm of local height fixed. For broad stock foliage and hedge cards a slope allowance rises with distance from the pivot. These limits protect the base of the mesh. A narrow bank or rock at the side of an individual plant still needs inspection.

The original 26,632 plants and the reference half of a split remain static. The visible pass follows continuous time. Affected shadow maps use ten fixed samples per second, rounded to the nearest sample. With the same controls and phase the cached result is deterministic. At speed the camera can cause other changes in shadow coverage.

## Protect the road

The [independent survey](GROWTH_AUDIT.md) records the original 279,600 driver probes. Replaying them with both endpoints recorded reproduced the original line file byte for byte. Of these, 270,506 probes were open. They target the centre, both lanes and both outer edges at 5, 10, 15, 20 and 25 through 40 metres along the timed route. The remaining probes include static obstructions and unknowns. This check does not establish continuous visibility between the sampled positions, under arbitrary steering or in a game.

An early sweep of 640 wind phases found four additional opaque intersections at the left edge in individual LODs of optional skirt plants. A different LOD could already touch the same line at rest. Rather than rely on a particular alpha mip or camera distance, the final procedure conservatively tests every triangle as opaque.

1. Match each packet row to the 3-D root in the independent survey within 1 mm. Verify the original digests. The packed display uses local east, north and up in metres. The ray probe and signed terrain use the same horizontal frame with absolute survey height.
2. Check all three levels of the authored meshes against their envelopes. The affine image of the convex hull suffices for radial and vertical extrema. The V7 and V9 runs cover 173,423,960 and 4,394,760 authored vertex instances respectively. Some stock tree placeholders already exceed native radii by up to 4%. Their outside corners stay fixed. For the road check both visual versions are enclosed in expanded cylinders.
3. Intersect the ray segments with cylinders, accounting for position rounding. Test potential authored contacts again using 16 planes perpendicular to each ray. Each triangular face must be separated in at least one direction after adding the worst-case movement of every corner. This can retain extra holds. No transparent cutouts are used to eliminate a contact.
4. Freeze each remaining instance on every LOD, including overlapping layers behind another leaf. V7 holds 2,518 roots including 48 stock proxies. V9 holds 45 more. The generated `site/sky-wind-pins.mjs` indexes 91 content-addressed packets by zero-based row. The renderer negates the copied radius only in the GPU bin. Its magnitude retains the original envelope. Source packets remain immutable.

The wind envelope never raises or expands authored plant volumes beyond the signed plan. This preserves the existing cylinder-based exclusions and every prior warning, including the separate V9 summit exception. It does not certify the exact shape of a native tree or a lake view between sampled eyes.

## Replay and future changes

The first two commands use synthetic data. For the full check, prepare the private [growth review](GROWTH.md), the V7 and V9 survey outputs, the V9 road probe and the local growth viewer. Run from the repository root. The optional last command also needs the three local shrub experiment manifests and Node.

```powershell
node --test site/sky-wind.test.mjs
.work/tools/uv.exe run --frozen pytest -q tests/test_sky_wind_pins.py
.work/tools/uv.exe run --frozen python -m integrations.sky_wind_pins --check
.work/tools/uv.exe run --frozen python -m integrations.sky_wind_pins --reuse-rays --lab --check
```

The private generator writes `.work/skyline/lab/wind/register/`. Its summary and generated module are disposable. The check compares the result with the source module without replacing it. Reusing rays requires the registered line and endpoint digests. The current LF module SHA-256 is `45d880369cc83ae3346fc0b205a6defa6a736cefcb4ccf7cc97f6f053e1845da`.

For a new mesh, keep the original root and metric orientation, supply all three LODs, and register its scale, material class, motion allowance and any UV distinctions. Rebuild its envelope and assess the stationary mesh before enabling movement. Revise the JS and Python bounds together if the model reaches beyond a current limit. Run the negative tests for shifted roots, altered masks and a single problematic intermediate LOD. For changed placement, generate a separate survey and road registration for the new candidate, then bind the actual digests and new model order. Produce a separate mask, inspect changes and compare parked and moving views before adopting the new rows. A row number must never be carried to a different packet.

## Evidence and limits

At 982 × 552 on the local RTX 3080 laptop, seven matched camera checks reproduced the archived V9 image exactly with wind off and the original shader path. Zero changed pixels were observed on the earlier side of a split, after disabling wind, or when adding exactly 64 seconds. An independent GPU transform-feedback check at 37,120 synthetic vertices had a maximum CPU difference of 0.137 mm, with 13,044 stationary positions unchanged. These GPU checks preceded the tighter ground collar, so they establish the clock, original-program comparison and initial shader agreement. They do not measure final integrated frame cost.

The initial soil check tested 1,272 sampled roots across available LODs and both proxy families at rest and at six phases. Sixteen corners moved from more than 1 mm above to more than 1 mm below the ground. The stricter local collar and slope response eliminated those crossings in the CPU replay. Of 920,784 vertices, 703,597 had complete ground support across all seven poses. 460,519 of those moved. Already buried corners were retained, and 217,187 vertices lacked complete ground support. No global terrain or physics guarantee follows from the sample.

The optional edge, broad-leaf and bamboo replacements cleared the same open road probes after their respective placement holds. Four broad contacts were possible for the near skirt detail within its 12 m fade range. All four separated at the triangle test. These results apply to the tested shape and hold digests only.
