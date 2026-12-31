# The opening below the ridge at 4,445 m

The thin white slash behind the roadside posts is exposed sky. It remains in
the same place with the [horizon cache](SKY_HORIZON_CACHE.md) disabled.
The [local comparison](http://127.0.0.1:8711/growth.html?m=4445&yaw=31&pitch=-7&fov=81&height=1.4&side=-1.45&width=1002&mode=split&ref=v9&rim=1)
adds a narrow vertical strip between exact pairs of edges. This optional
browser experiment leaves the original tiles, road, paint, contact surface,
native packages and V9 reference unchanged.

## What the data supports

The [upstream vista pass](https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/tools/acr-ref/Visuals.VistaCover.cs)
lowers covered vista vertices by one metre. The [earlier pilot](HORIZON.md)
describes the risk along the lip. These counts come from a separate inspection
of all final Skyline V9 display tiles. Coordinates are local east, north, up
in metres relative to the registered V9 frame. No additional elevation datum
or survey is introduced.

1. Remove shared XYZ edges of near terrain slots 1, 5, 12, 13 and 14,
   including coincident copies across tiles and material boundaries. Order
   the two endpoints consistently. Index the actual edges of vista slot 38
   by their two horizontal endpoints.
2. Of 101,000 near boundary segments, 93,655 lack an identical paired
   vista edge. That count also includes interior boundaries with the road
   and other materials. It cannot be interpreted as a count of holes.
   Another 1,936 already coincide and 315 have a different vertical offset.
   Leave all three groups alone, including near matches.
3. Require the drop to be exactly 0 or 1 m at each endpoint and exactly
   1 m at least once. Of 5,094 candidates, 452 border one vista triangle
   and 4,642 border two. Both incident faces must agree on XYZ. One
   horizontally continuous UV pair is copied from the first matching face.
   Normals, colour and that UV pair are repeated vertically. This extends
   the existing appearance at the join. It cannot establish real exposed
   soil or rock. At 343 retained edges two different valid atlas islands
   meet. The choice of the first is deterministic and can affect colour.
4. Reject an entire edge when its 3D bounding box expanded by 25 cm meets
   any finite protected sight segment. Check all 69,960 summit and 30,649
   water segments, including the older sets of 29 and 504. Hold 22 for
   the summit and 26 for the lake. Repeat all tests on the remaining
   5,046 edges. No hits remain. These tests protect the registered
   directions and say nothing about untested viewpoints.
5. Bound plan clearance using the nearest sampled point to each strip
   midpoint, less half the strip length and half the maximum sampling
   interval for a continuous path. The minimum is 57.56 m from the drive
   path. The separate nearest road **vertex** bound is 34.54 m, with no
   claim of that clearance to a full triangle.

The resulting 6,810 triangles use 10,126 vertices in 266 draw ranges.
Each group must fit entirely within 1,180 m in plan, reserving 40 m inside
the near-terrain limit for stream motion. Only the proposed colour pass
draws the strips. They do not cast shadows or enter the mirror or rain
geometry. Further distant openings and the protected and unmatched joins
remain possible. This experiment does not certify a closed stage mesh.

## Matched view checks

Use 1,002 × 564, 81° horizontal field of view, 1.4 m eye height, lateral
−1.45 m, yaw +31°, pitch −7° and phase 7 for the primary views. At 4,445 m
the half-open rectangle x 600–715, y 220–245 held 52 pixels with all three
RGB channels above 135. The cache on/off/on test changed 8,176 other pixels
and none in this rectangle. A CPU depth test of the static triangles
identified 70 sky pixel centres inside the rectangle. All 70 meet the
projected bridges. The CPU test leaves out plants, post effects and MSAA.

In the hardware preview the control exactly reproduced the previous cached
view. All 52 bright pixels cleared. Their median RGB changed from
(172, 179.5, 179.5) to (71, 78, 61.5). Of 233 changed pixels in that frame,
174 are in the target rectangle. The terrain remains visible below the road.

| Timed m | Added triangles submitted | Added draws | Changed pixels |
| ---: | ---: | ---: | ---: |
| 3,430 | 85 | 3 | 0 |
| 4,405 | 484 | 9 | 14 |
| 4,444 | 661 | 6 | 243 |
| 4,445 | 661 | 6 | 233 |
| 4,446 | 661 | 6 | 223 |
| 4,450 | 661 | 6 | 292 |
| 4,500 | 633 | 7 | 23 |
| 5,150 | 113 | 2 | 0 |
| 11,940 | 58 | 2 | 0 |
| 13,310 | 111 | 3 | 0 |

The Fuji control used yaw +33° and pitch +2°, the Lake Ashi control −66°
and 0° with 94° field of view, and 5,150 m used −31° yaw. All 30 off/on/off
captures repeated identically. Every restored frame matched its first
control. The footprint of each of the 1,028 changed pixels intersected at
least one projected bridge with positive area. No static road sample was
displaced in those ten CPU views. Occlusion explains why additional draws
can leave a whole image unchanged. These are preview results only.

## Replay

The private inputs are the original V9 terrain and drive packets plus the
registered [visibility archive](GROWTH_AUDIT.md). The generator validates
each registration and refuses to replace a differing output.

```powershell
uv run --frozen python -m integrations.sky_rim --local
uv run --frozen pytest -q tests/test_sky_rim.py
node --test site/sky-rim.test.mjs
```

Omit `--local` to keep the output under `.work/skyline/lab/paint-diagnosis`.
The flag also writes the local `growth/lab-rim.json` manifest and one
compressed packet. The browser validates both before upload. First load
returns the packed 169,767 bytes once. The resident buffer is 365,248
bytes. Neither figure includes the 32,553-byte manifest. The private
packet test runs when the local manifest is present.

| Record | SHA-256 |
| --- | --- |
| Manifest | `36418bd62532968fc7e0f26c1262796e768dbab0eae17110ac3558ae0342e7c7` |
| Packet | `25ce38b6b2000c0974a30cd02f0d49cce64ddcbd0f80024a1050598bb842dd9b` |
| Protected segments | `b420201b1f26008ec990d296f03a3d6c2f17cad0063a2c6404f36938b43a4c05` |
