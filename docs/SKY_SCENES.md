# Driving the Skyline preview

Open [the local workboard](http://127.0.0.1:8711/index.html#m/4/sky-drive) with the private Skyline data available. Pick a view or drive at a fixed speed. The light and weather buttons preserve the camera, travel position and display width.

| Preview | What to look for |
|---|---|
| [Daylight below Fuji](http://127.0.0.1:8711/growth.html?scene=daylight&m=3430&yaw=33&pitch=2) | Tree outlines on the ridge, the snow and the shaded upper branches. |
| [Low sun](http://127.0.0.1:8711/growth.html?scene=evening&m=4800&yaw=-31&pitch=-7) | Dry vegetation at the bank foot and the contact with the verge. |
| [Passing shower](http://127.0.0.1:8711/growth.html?scene=shower&m=5700&yaw=-24&pitch=-5) | The film over the road, individual wet leaves and the changing sky. |
| [After rain](http://127.0.0.1:8711/growth.html?scene=clearing&m=450&yaw=-31&pitch=-7) | Reflections through the gate and the changed silhouette above the buildings. |
| [Low cloud](http://127.0.0.1:8711/growth.html?scene=mist&m=13540&yaw=-50&pitch=-7) | Whether the nearer ridge still separates from the lake. |
| [V9](http://127.0.0.1:8711/growth.html?scene=v9&m=3430&yaw=33&pitch=2) | The previous planted preview. The detailed installed game has a different population. |

Use the split view with V9 selected to check the same camera twice. A copied link expands the settings so it also records changes made after picking a scene. The [shower timeline](SKY_CYCLE.md) can be paused for a stationary comparison. The scene buttons respect reduced motion. The weather is a visual study. The road surface, tyre behaviour and vehicle physics are unchanged.

## Reading a result

The [section review](SKY_LAB.md) records the problem on each shoulder. The [motion checks](SKY_MOTION.md) hold the camera path and speed constant. Frame counts and triangle counts help compare drawing cost. Loading, readback and offline checks affect timing. These are local WebGL measurements.

The driving scenes use the [finer grass](SKY_TUFTS.md) and [soft edges](SKY_FEATHER.md), the revised [ridge and crown colours](SKY_FOLIAGE.md), the [weather response of the low plants](SKY_UNDERSTORY.md) and [fine asphalt](SKY_ASPHALT.md). They retain the old hollow warning and the protected view across Minami. The [wall and stone alternatives](SKY_CIVIL_EDGE.md) have separate switches because the visible bank and collision can disagree. New tree shapes also require a check at each distance transition.

## Ridge drive, directional light and a moving storm

Open [Ridge drive at 4.4 km](http://127.0.0.1:8711/growth.html?scene=tour&m=4400&yaw=31&pitch=-7&fov=94), [Low east at the start](http://127.0.0.1:8711/growth.html?scene=sunset&m=80) or [Moving storm over Lake Ashi](http://127.0.0.1:8711/growth.html?scene=storm&m=13540&yaw=-50&pitch=-7&phase=14). These settings use the original driving cameras. You can still select V9 or Daylight for comparison.

Ridge drive combines the [stand and treeline](SKY_STAND.md), [soft meadow colour](SKY_MEADOW.md), [grass foot](SKY_COVER.md), [leaf edge correction](SKY_CARD_EDGES.md) and [horizon cache](SKY_HORIZON_CACHE.md). The extra trees on the far return have the same roots as before and remain visible farther away. The cache can increase initial loading time when jumping to a new view.

The moving storm uses a shared clock for the [rain front](SKY_FRONT.md), road water, reflections and [distant rain](SKY_VEIL.md). Pick the same phase and two stations to see the shower arrive at different points along the road. [Runoff](SKY_RUNOFF.md) varies across the road and the parking areas. This is an original local rendering experiment. It makes no change to vehicle grip or the game's weather.

## Full-course presets

* [Ridge drive at Hakone](http://127.0.0.1:8711/growth.html?scene=tour&m=450&yaw=-31&pitch=-7&fov=94) shows the [registered buildings](SKY_LANDMARK.md), [window reflections and facade colour](SKY_GLASS.md). Check the edge of the grass against the white lane stripe.
* [Valley mist](http://127.0.0.1:8711/growth.html?scene=inversion&m=13540&yaw=-50&pitch=-7&phase=14) adds [height-dependent haze](SKY_MIST.md). Low cloud remains available for comparison.
* [Autumn near 6.8 km](http://127.0.0.1:8711/growth.html?scene=autumn&m=6800&yaw=31&pitch=-7&fov=94) carries the surveyed [broadleaf colour](SKY_SEASON.md) onto distant slopes. [Low east](http://127.0.0.1:8711/growth.html?scene=sunset&m=13540&yaw=-50&pitch=-7&fov=94) is also a useful [lake reflection](SKY_LAKE.md) check.
* [Moving storm at 7.35 km](http://127.0.0.1:8711/growth.html?scene=storm&m=7350&yaw=31&pitch=-13&fov=94&phase=10) uses [wet aggregate](SKY_WETGRAIN.md) and [rain impacts](SKY_IMPACT.md). The impacts require both visible rain and a reflective road.

The driving presets also use [entrance surfaces](SKY_THRESHOLD.md), [contact shade](SKY_FOOTING.md), [shrub shading](SKY_BRUSH.md), [steep soil textures](SKY_SOILFACE.md) and [aligned terrain seams](SKY_RIM.md). The wire, wall geometry, Nagao exceptions and [three sparse clumps](SKY_BRANCHCUT.md) stay separate.

[July · 16:30 JST](http://127.0.0.1:8711/growth.html?scene=july&m=3430&yaw=33&pitch=2&fov=81&phase=7) uses the [solar direction](SKY_JULY.md) at the recorded stage location and a [corresponding cloud illumination map](SKY_JULY_CLOUD.md). The date controls the direction of sunlight. The cloud shapes, historical terrain colours and mountain textures stay fixed. The older `scene=sunset` link retains its original 110° light and is labelled Low east.

The driving presets include [cloud shade on distant hills](SKY_CAST.md), [asphalt that follows the bends](SKY_COURSE.md) and [distant marking coverage](SKY_INK.md). Moving storm also uses the wet-edge correction. Its strict redraw check has a [known one-level discrepancy](SKY_MOTION.md#31-december-matched-drives). The [ground-cover check](SKY_READINESS.md) remains a separate diagnostic.

The [gallery](SKY_GALLERY.md) keeps the exact settings used to make each pair. Its fixed images are independent of later adjustments to the live driving buttons.

## Share one moment

**Copy view** records the current camera and weather phase, even while the drive or rain is running. The original view keeps moving. A copied link opens with the clock paused to the nearest millisecond. Press Play to continue the wind or weather. The address bar while navigating a live scene can omit the phase. Choosing a preset preserves the camera and uses that preset's starting time. For instance, reopening July from the scene buttons starts at zero, while the July gallery link starts at seven seconds. Use the saved link or match the time slider to compare identical wind and cloud phases.

The [shoulder gallery](SKY_GALLERY.md) includes the 982 px limit of the comparison captures in its dry and storm links. The width selector retains that value even on a narrower screen. A July link opens with the same camera and a 1,440 px limit. Changing camera settings while a July light map loads preserves the requested sun direction.
