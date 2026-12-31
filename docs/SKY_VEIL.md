# Rain across the valley

The driver may already be in a shower while a ridge across Lake Ashi is still clear. This option samples the [moving shower](SKY_FRONT.md) at several points along the view. The densest part of a storm should obscure Mount Fuji before it hides the nearer slopes.

- Compare [Lake Ashi without the effect](http://127.0.0.1:8711/growth.html?m=11940&yaw=-66&pitch=0&mode=after&weather=shower&cycle=1&front=1&phase=14&rain=1&mirror=1&cloudDome=1&radiance=1&wind=.25) and [the same view with distant rain](http://127.0.0.1:8711/growth.html?m=11940&yaw=-66&pitch=0&mode=after&weather=shower&cycle=1&front=1&veil=1&phase=14&rain=1&mirror=1&cloudDome=1&radiance=1&wind=.25). Look between the nearby trees for the far shoreline.
- Watch [the final ridge](http://127.0.0.1:8711/growth.html?m=13540&yaw=-50&pitch=-2&mode=after&weather=shower&cycle=1&front=1&veil=1&phase=6&rain=1&mirror=1&cloudDome=1&radiance=1&wind=.25) from minute 6 to 14. The lake and forest recede in layers.
- Move from [heavy rain near Fuji](http://127.0.0.1:8711/growth.html?m=3430&yaw=33&pitch=2&mode=after&weather=shower&cycle=1&front=1&veil=1&phase=14&rain=1&mirror=1&cloudDome=1&radiance=1&wind=.25) through minutes 21 and 28. The summit emerges behind the closer ridge as the road loses its reflections.

## Why change the distant air

At the height of a shower, the original display fog transmits about 0.16% of a level surface's colour across 3.3 km. Much of the valley converged to a single grey. Adding another layer of fog would have left even less of that colour.

The optical model follows the distinction between attenuation and scattered light described by Sébastien Hillaire in [Physically Based Sky, Atmosphere and Cloud Rendering in Frostbite](https://media.contentapi.ea.com/content/dam/eacom/frostbite/files/s2016-pbs-frostbite-sky-clouds-new.pdf). Epic documents height falloff, different colours toward and away from the sun and start distance in [Exponential Height Fog](https://dev.epicgames.com/documentation/en-us/unreal-engine/exponential-height-fog-in-unreal-engine). Its [volumetric fog reference](https://dev.epicgames.com/documentation/unreal-engine/volumetric-fog-in-unreal-engine?lang=en-US) explains directional scattering by water particles.

The [preview shader](../site/sky-veil.mjs) uses a small illustrative approximation in display colour. The colour, propagation speed, density and height constants are design choices. No local visibility or atmospheric measurements support these values.

## Operation

The study requires `weather=shower&cycle=1&front=1&veil=1` on the candidate. The one additional four-component uniform carries the shared clock, the projected camera location and the two horizontal components of the current sun direction. No new sampler, geometry, depth readback or draw pass is used.

1. For ground and plant surfaces, leave existing air untouched through 100 m. Between 100 and 350 m ease into the new optical model. Dry settings and frames without cloud use the previous shader.
2. Evaluate the moving shower at four equal-interval midpoints along the first 4.8 km of each visible ray or the distance to its surface, whichever is shorter. Sample the same local east and north coordinates in metres as the driver. Combined cloud and rain set the optical thickness, with more attenuation toward low ground. Retain a weaker extinction term beyond 4.8 km so distant mountains can disappear.
3. Mix in blue-grey airlight. It darkens inside the shower and brightens in the sun's direction. Only the scattered colour uses the direction. The direct sun, ground lighting, shadow and surface controls stay intact.
4. Use the same calculation for a sky ray extending to 24 km. Let the existing lit [cloud dome](SKY_CLOUDLIGHT.md) and [sky radiance](SKY_RADIANCE.md) take over between vertical ray components 0.08 and 0.34. All three presets put the solar disk above this range.

The effect describes the air along a view, without transporting a volume of water or drawing remote individual drops. Nearby road reflections can show a changed distant sky. The original near air calculation remains in place on that reflective road. No GPU timing claim follows from keeping the same draw count.

## Verification

A private CPU projection of V9 static surfaces sampled eight cameras on 125 × 71 grids. The test excluded plant occlusion and used approximate coverage at silhouettes. For the lake camera at 11,940 m, 948 points hit distant terrain between 1.2 and 6 km. At minute 14, mean transmission over those rays rose from 1.1% to 7.4%. At minute 28 it reached 66%. Near the Fuji opening, 105 terrain hits beyond 20 km transmitted under 0.01% at minute 14 and about 27% at minute 28.

The private `veil1` review made 136 browser captures at eight cameras. Sixty-four paired views covered minutes 0, 6, 10, 14, 21, 28 and 42, plus low sunlight at minute 14. Each camera also repeated the disabled minute 14 view. Draw, triangle, plant, tuft, addition and reflection counts agreed across every pair and repeat. All sixteen dry or fully cleared pairs and eight repeated controls matched byte for byte.

At minute 14 the share of pixels within two levels in each channel of the previous air colour fell from 25.8% to 0.2% at the final ridge and from 16.3% to 1.8% at the lake. This count includes sky and only measures the previous colour plateau. The visually useful difference was the faint shore behind the trees in the lake view, while the distant summit remained hidden at the Fuji opening.

A separate comparison sampled five projected grids against minutes 6, 14 and 28. Of 31,923 nominal points within 90 m outside the mirror materials, 21 differed at ambiguous edges. All 28,023 interior points with all eight neighbours inside that same range and outside the mirror materials matched. All 2,133 upper sky samples above vertical component 0.345 matched. At minute 14 near Fuji the wet road showed the changed scene at 2,003 of 2,649 sampled near road points. The largest difference was ten 8-bit levels.

```powershell
node --test site/sky-veil.test.mjs
$env:TOUGE_VEIL_REPLAY='1'
node --test --test-concurrency=1 site/sky-veil.test.mjs
```

The optional replay evaluates 435,136 atmospheric paths from registered driver positions in both directions at 72 km/h and 20 Hz. It tracks a fixed neutral target over four world bearings at 750 m, 3 km, 24 km and the horizon. The largest 50 ms change in the modelled green channel was 0.01033 on a 0–1 scale. These checks measure weather continuity. A moving browser test is still required to assess the displayed result in motion.
