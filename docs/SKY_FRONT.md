# A passing shower on Skyline

Hold the same moment at two ends of the route. At [Hakone, 489 m](http://127.0.0.1:8711/growth.html?m=489&mode=after&weather=shower&cycle=1&front=1&rain=1&wind=.25&phase=21&mirror=1&runoff=1&wetAprons=1&paving=1) rain is still falling and the asphalt reflects the sky. At [Minami, 12,684 m](http://127.0.0.1:8711/growth.html?m=12684&mode=after&weather=shower&cycle=1&front=1&rain=1&wind=.25&phase=21&mirror=1&runoff=1&wetAprons=1&paving=1) the drops have stopped. Water on the ground takes longer to clear. The two local pictures belong to one illustrative storm.

Use **Play cycle** to watch from a fixed position. Pause and move along the road to compare the front's arrival. Remove `front=1` for the original simultaneous shower or keep the front and seek to phase 0 or 64 for a dry start. Each second represents one weather minute. The slider sets the shared time, while the readout shows the local minute at the camera.

## What to compare

The values below are rounded controls with wind set to 0.25. The reflection column measures local surface film before the material, exposure and viewing angle affect the result. None of these percentages is a rain gauge or a fraction of the image.

| Shared minute | Camera, timed m | Rain | Film | Look for |
| ---: | ---: | ---: | ---: | --- |
| 10 | 489 | 1% | 0% | A darkening sky, barely wet pavement |
| 10 | 9,537 | 100% | 96% | Active drops, wet left gutter |
| 10 | 12,684 | 100% | 85% | The softer apron next to the wet lane |
| 21 | 489 | 86% | 100% | Full reflections where the pavement is exposed |
| 21 | 9,537 | 0% | 71% | Residual film after rain |
| 28 | 489 | 0% | 65% | A retreating reflection |
| 28 | 12,684 | 0% | 23% | Damp, darker paving with little gloss |

[Runoff and the station aprons](SKY_RUNOFF.md) vary a surface's response to exposure and drainage. The [original cycle](SKY_CYCLE.md) separates the advancing clouds, drops, surface film and lingering moisture. Local time drives all four, including the strength of the [road reflection](SKY_MIRROR.md). Wind animation, cloud drift and individual [droplets](SKY_RAIN.md) keep the shared clock so turning back through a bend cannot rewind them.

## Why use a geographic delay

Ubisoft's account of regional weather describes changing controls as the player moves and making individual materials respond to exposure. [Simulating Tropical Weather in Far Cry 6](https://www.ubisoft.com/en-us/company/how-we-make-games/technology/articles/simulating-tropical-weather-in-far-cry-6). iRacing distinguishes rain, surface moisture, standing water and drying through drainage and evaporation. [Tempest release notes](https://support.iracing.com/support/solutions/articles/31000172630-2024-season-2-release-notes-2024-03-05-01-). Polyphony describes gradual wetting, water collecting in low areas and vehicle passes changing the drying line. [Gran Turismo 7 weather](https://www.gran-turismo.com/us/products/gt7/).

Skyline uses a simpler, repeatable visual model. The [front function](../site/sky-front.mjs) projects the camera onto the wind direction in the viewer's local east, north and up frame, in metres. Height is intentionally ignored. A camera on a nearby switchback gets the same time as the driver below it at the same horizontal position. Two unrelated bends never switch weather abruptly at a route section boundary.

```text
projected metres = 0.8 × east + 0.6 × north
delay minutes    = clamp((projected metres + 1580) / 390, −4, 4)
local minute     = shared minute − delay minutes × loop envelope
```

The centre and propagation speed of 390 metres per weather minute are choices for this stage. The wind slider still controls leaf animation and drying independently. The envelope eases in over minutes 0–8, stays at full strength through minute 42 and eases out over minutes 42–64. Cubic smooth steps give a continuous rate at both joins. The steepest timing adjustment at a fixed eye is 0.75 minutes per minute. Driving at the preview maximum of 150 km/h adds at most about 0.107 on level ground. Even at that speed the local clock continues to advance.

The camera samples one weather state for surface wetness and nearby drops. With the [optional distant rain](SKY_VEIL.md) disabled, the distant hills also share that local weather. This study has no local meteorological inputs, tyre history, grip or game changes. The base front reuses the existing uniforms, with no new sampler, draw pass or stored per-surface state.

## Private replay

```powershell
node --test site/sky-front.test.mjs
$env:TOUGE_FRONT_REPLAY='1'
node --test --test-concurrency=1 site/sky-front.test.mjs
```

The optional replay verifies the compressed drive and cloud packets by SHA-256. It uses the registered V9 camera, 1.4 m height, −1.45 m lateral offset, the original sun and the [cloud dome](SKY_CLOUDLIGHT.md). The stationary pass covers 64 seconds at 9,537 m. The other two sample the same driver positions in each direction along the 13,596.883 m trace at 72 km/h. The return is a reverse traversal of the trace. No turn manoeuvre is simulated.

Largest change per 50 ms, in percentage points of the normalized control, at 20 Hz

| Trace | Samples | Loop crossings | Rain | Dampness | Film | Filtered sun |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Stationary | 1,281 | 1 | 1.78 | 2.81 | 1.33 | 0.22 |
| Out | 13,598 | 11 | 1.64 | 2.62 | 1.21 | 0.40 |
| Return | 13,598 | 11 | 1.77 | 2.82 | 1.32 | 0.41 |

Across 28,477 samples the full-strength delay ranged from −3.5735 to +3.5842 minutes. The local clock advanced through all 23 loop boundaries. Four stationary positions returned identical weather, cloud beam and filtered sun controls after seeking 64 seconds ahead. These CPU checks measure the inputs to rendering. They do not measure displayed pixel differences or frame time.

## Matched browser views

The private `front1` run covered ten cameras at 1,002 × 564. Each compared a simultaneous shower to a passing shower with the same cloud dome, sky radiance, wind, planting, rain, runoff, wet aprons and reflections. The last draw at each position repeated the simultaneous shower at minute 10 after switching the front on and off and crossing the seam.

| Minute | Mean absolute RGB difference, 8-bit levels |
| ---: | ---: |
| 0 | 0 |
| 10 | 4.62 |
| 14 | 0.42 |
| 21 | 1.00 |
| 28 | 3.47 |
| 42 | 1.12 |
| 64 | 0 |

Both dry endpoints matched byte for byte with the option on or off and across the loop. Every repeated minute 10 draw matched its initial PNG and draw counts. Plant counts, tufts and additions stayed constant at each camera. Across the 150 images the renderer reported 92 traced reflections. The submitted triangle counts showed 64 rain passes. Both totals and every individual activation agreed with the expected local film and rain values. No reflection or particle pass appeared at either dry endpoint.

At minute 10 the Hakone approach has a brighter, matte surface, while at 9,537 m individual streaks cross a reflective lane. At Minami the yellow and red island remains reflected in the road at minute 21 after visible rain stops. At minute 28 it has faded, while the road is still dark. At minute 42 the pull-off has lightened too. These observations test a set of held views. They cannot rule out a transient artefact between the sampled frames.
