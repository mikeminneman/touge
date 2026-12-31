# Valley mist on the Skylines

[Look toward Fuji at 3.43 km](http://127.0.0.1:8711/growth.html?scene=tour&weather=mist&valley=1&m=3430&yaw=33&pitch=2&fov=81&phase=7) and [look across the lower hills](http://127.0.0.1:8711/growth.html?scene=tour&weather=mist&valley=1&m=4400&yaw=31&pitch=-7&fov=94&phase=7). In the scenery controls, switch **Mist in the valleys** off to see the ordinary low cloud with everything else held. Turn on wind to watch the boundary move. All heights describe an illustrative scene.

## How the weather follows the hills

Above the cloud, a driver can see the distant peak but may lose sight of the lower shore. Farther down, even the next ridge can disappear. [Epic’s height fog documentation](https://dev.epicgames.com/documentation/en-us/unreal-engine/exponential-height-fog-in-unreal-engine) explains the relation between altitude, density and distance. [Sucker Punch’s landscape article](https://blog.playstation.com/2025/10/23/ghost-of-yotei-tech-deep-dive/) discusses the way local fog gives depth to varied terrain. This WebGL study implements a separate, original approximation of that behaviour.

The ordinary response stays in effect through 64 m. A gradual change over the next 96 m exposes the valley model. The same ray calculation runs for plants, surfaces and distant sky. It has no additional texture, mesh or draw pass.

- Use east, north and up metres relative to Skyline's origin. The average cloud top is 14 m above the local zero at 907.927 m. Broad variations remain anchored in the landscape. The shorter component drifts with wind over the existing 64 second cycle.
- Divide the next 3.54 km at 200, 480, 1,120 and 3,600 m from the eye. Each interval samples the cloud top at its fixed centre, even for a partially traversed interval. This prevents a farther surface on the same ray from moving the earlier samples.
- For each range use a smooth 26 m height scale. The mean density follows the integral of the vertical profile. It stays finite even for a level view. Weaker background extinction continues beyond the last interval. Light scattered toward the eye varies with sun direction.
- Apply this only to the candidate in Low cloud. The moving shower has its own atmospheric response. The private V9 reference retains its own original programs.

## Evidence and limits

The original and low sun series contained 17 and 12 static comparisons. All 29 image restores were exact, with identical submissions. The 95 km/h pass used 13 short clips spanning the time wrap, 338 repeat checks and 26 split checks per stage. Both initial and settled comparisons passed. There were 30 local difference flags at 98, 1,440, 3,420 and 7,450 m. No whole-frame jump or reversal was flagged. Near silhouettes can move across a very different distant background in those clips. Keep these as review locations.

Six alternating blocks per camera at seven positions gave a median paired change of roughly +0.009 ms on this browser. Variation between draws is larger. This does not predict game performance. Tests cover monotonically accumulated optical depth, interval boundaries, the loop, the disabled state and an invalid ray. The study has no measured meteorology or vehicle response.
