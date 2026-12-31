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
