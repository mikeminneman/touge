# Contact shadows at Nagao and Minami

[Inspect the entrance at 450 m](http://127.0.0.1:8711/growth.html?mode=after&m=450&yaw=-31&pitch=-7&fov=94&landmark=1&gain=1&glass=1&footing=1) · [Look along the garage slab at 480 m](http://127.0.0.1:8711/growth.html?mode=after&m=480&yaw=-31&pitch=-7&fov=94&landmark=1&gain=1&glass=1&footing=1) · [Check the far bay at 12,675 m](http://127.0.0.1:8711/growth.html?mode=after&m=12675&yaw=-31&pitch=-7&fov=94&landmark=1&gain=1&glass=1&footing=1)

Switch **Step shadows** off to inspect the same [buildings and windows](SKY_GLASS.md) without contact shade. This local preview option requires `landmark=1&footing=1`. The [worn surface](SKY_THRESHOLD.md) remains a separate experiment.

## Does the slab float?

The step in front of the small gable at 450 m can appear detached. On the registered V9 mesh its top stands 213–250 mm above the local terrain and the bottom extends at least 231 mm into it. The side landing stands 112–130 mm above ground with 590 mm or more below it. Daylight and rain both show a hard join with very little shade near the lower edge.

The review compared the generated [wall and landing profiles](../integrations/toll_facades.py) with the displayed triangles. It intersected each top panel with the original terrain in east and north and checked the vertical difference at every vertex of each intersection. For the foundations it sampled full wall perimeters at terrain triangle boundaries. The figures are rounded model distances. Door locations and wall offsets remain [interpretations of the lidar roof envelopes](TOLL_NEIGHBOURS.md). No field survey of concrete steps is claimed.

| Building | Wall skirt embedded at least | Landing top above terrain | Scope |
| --- | ---: | ---: | --- |
| N2 approach gable | 1.091 m | 112–130 mm | Side landing, door step and walls |
| N1 three shutters | 1.151 m | 18–352 mm | Protected bank and utility areas excluded |
| S1 open bay | 1.107 m | 49–436 mm | Entirely withheld due to overlap with the vehicle reserve |
| S2 side office | 1.048 m | 113–397 mm | Front landing and walls |
| S3 small office | 0.948 m | 94–280 mm | Front landing and walls |

## How the shade is calculated

The [shader](../site/sky-footing.mjs) works in local east, north, up metres. It rotates the receiver into the building frame, measures the distance to the nearest wall or landing and estimates the loss of diffuse sky light. For a very long ledge of height `h` above the receiver at distance `r`, the blocked fraction of a uniformly lit, cosine-weighted sky hemisphere is `(1 − r / sqrt(r² + h²)) / 2`. The shader uses twice this fraction as a contact weight. Finite edges and corners use distance to the nearest point of the rectangular footprint. This is an approximation at corners.

The existing sun visibility changes the maximum darkening from 19.5% in direct light to 26.5% in shade. The weight uses the strongest blocker at each point, preventing double darkening where adjacent panels meet. The effective height is capped at 37 cm. The effect fades between 0.55 and 1.05 m from a footprint and between 29 and 55 m from the observer. The geometry, normal, alpha, texture coordinates, direct shadow pass and collision remain untouched.

Only terrain slots 1 and 12 on the candidate side receive the effect. The camera and phase have no influence on the registered footprint. An inward exclusion around each nearby protected rectangle leaves 115 mm or more clear. The closest occupied parking centre is 4.24 m from any active footprint. Paving and its measured paint have final priority. There are no added samplers, texture fetches, vertex attributes or draws.

## Matched day and rain views

The first pass kept the existing worn surface and facade settings fixed. At each of 13 daylight and seven rain cameras the disabled image matched the earlier threshold trial. All 20 returned exactly to that image after enabling and disabling the effect. The recorded branch, plant, triangle and draw counts also stayed constant. This comparison does not measure time on the GPU.

At 450 m, a left-facing 94° camera showed a more convincing contact at the wall and the two entrances. The table covers the projected terrain within 12 cm of each edge, choosing the nearest edge in overlap areas. The values are median display luma in eight-bit code levels.

| Feature | Samples | Day, off → on | Rain, off → on |
| --- | ---: | ---: | ---: |
| N2 wall | 835 | 49.18 → 38.74 | 44.74 → 37.81 |
| Front step | 118 | 67.92 → 57.59 | 47.60 → 41.02 |
| Side landing | 218 | 47.46 → 41.46 | 44.60 → 40.60 |

At 12,650 m only the far S2 building should contribute. One rainy pixel at column 506, row 235 darkened one red level even though its centre projected into the reserved foreground. Subpixel rays sampled the distant S2 ground beyond the reserve in that same pixel. All tested rays hitting the reserve had zero shade. The dense replay cannot identify the exact hardware sample pattern.

At 450 m one pixel at column 672, row 248 near a grazing-angle triangle had a small unexpected change. The triangle covered part of that pixel, but projecting its plane to the centre extrapolated a point roughly 11 cm higher than the adjacent slab. This is a limit of evaluating illumination once per fragment with multisample coverage.

The revised calculation fades the slab term to zero as the receiver rises from the top of the slab to 35 mm above it. The [regression test](../site/sky-footing.test.mjs) exercises the extrapolated point. Its contact weight drops from 1 to 0.0073, retaining a small amount from the nearest wall. The same point lowered by 18 cm keeps full contact. All seven camera-centre projections checked from the driver position changed by less than 0.00005 in contact weight.

Replaying the 13 daylight and seven rain cameras changed only that pixel in the two 450 m views. It returned to its original RGB of (90, 93, 88) in daylight and (78, 83, 81) in rain. Every other candidate pixel and every disabled and restored frame matched the first run exactly.

## Replay

```powershell
node --test --test-concurrency=1 site/sky-footing.test.mjs
$env:TOUGE_GLASS_REPLAY = 'site/generated/projects/skyline/growth'
node --test --test-concurrency=1 site/sky-footing.test.mjs site/sky-glass.test.mjs
```

The public tests cover [building registration](../routes/skyline.toll-neighbours.json), heading, the contact falloff, exclusions and the split control. The private test additionally reads the signed packed mesh, verifies exposed wall corners and landing edges within 0.26 mm of the authored geometry and tests the full extents of every occupied parking texel. It leaves the original inputs unchanged.

Processed by Touge from Shizuoka Prefecture VIRTUAL SHIZUOKA FY2019 LP via AIGID, CC BY 4.0. Guide © OpenStreetMap contributors, ODbL. See [source terms](../DATA_SOURCES.md).
