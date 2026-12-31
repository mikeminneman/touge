# Drops on the road film

[Pause a shower at 7.35 km](http://127.0.0.1:8711/growth.html?scene=storm&m=7350&yaw=31&pitch=-13&fov=94&phase=10&impacts=1). Switch **Raindrop ripples** off and on while paused. Look at the nearest few metres of reflected sky. The splash motes are visible either way.

[The wet-surface notes by Sébastien Lagarde](https://seblagarde.wordpress.com/2013/01/03/water-drop-2b-dynamic-rain-and-its-effects/) describe animating ripple normals and varying the response with wetness. This preview uses an original analytic profile driven by the falling drops already in the scene.

## How the contact works

* The rain draw provides its existing 640 × 640 shelter map, wind shear and clock to the mirror draw. It keeps the original air and splash passes. A valid point must be on road material. A neighbouring obstruction over 55 mm higher vetoes the contact.
* A pixel looks up the same 1.125 m wind-aligned column as a falling streak. Two four-metre slabs suffice because a drop in this setup travels less than four metres during the wave lifetime. The profile runs for 0.32 s. Its central radius starts at 14 mm and expands at 0.32 m/s.
* The mirror pass adjusts the reflected direction. The profile is a signed slope, with opposite tilts on the near and far sides of the crest. A projection of the pixel onto the radial direction determines how strongly to blur the crest. This preserves detail across the road even where a pixel covers several centimetres along it. An additional fade near the edge of each column trades part of a ring for continuity.
* The calculation fades out between 7 and 13 m. A wide footprint, dry film, missing hit, missing map or inactive shower disables it. The extra texture uses an existing unit and is unbound before returning. There is no new texture allocation, geometry, depth or material assignment.

## What was checked

The first filter used the broadest footprint. The second follows the crest and has a slightly stronger tilt. On 28 matched 1002 × 564 paused views, the controls agreed across both iterations and every off/on/off comparison returned exactly. The second changed 5,429 pixels in all, up from 3,200. Only ten deviated by more than eight levels in any channel. The result is subtle and largely confined to the nearest wet pavement.

A separate six-clip run at 25 km/h and 30 samples/s used 13 moving frames per clip. All 156 first repeats, 156 settled repeats and both sets of twelve split comparisons passed. No local motion flags fired. A fixed-camera alternating test gave a median paired increase of 0.054 ms over 36 groups on the local GPU. The two measurements use different sampling protocols. Neither measures native game performance.

```powershell
node --test site/sky-impact.test.mjs site/sky-rain.test.mjs site/sky-mirror.test.mjs
node scripts/sky_motion.mjs --name impact-replay --base 'scene=storm&impacts=0' --variant 'impacts=1' --phase 10 --at 4000,4400,7350,8450,11450,12650 --pitch=-13 --frames 13 --fps 30 --yaw 31 --speed 25 --advance --settled
```

The historical isolated timings predate the building and steep-bank changes. A current replay holds the current scene fixed for both draws. This is a browser study. Driving physics, tyres, wipers, native precipitation and the underlying depth buffer stay unchanged.
