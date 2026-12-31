# Understory lighting and wet leaves

The local Skyline viewer can shade nearby grass and low brush under the existing foliage canopy. At [5,700 m in a shower](http://127.0.0.1:8711/growth.html?m=5700&yaw=-25&pitch=-7&fov=94&mode=after&weather=shower&cycle=1&phase=15&rain=1&mirror=1&sun=overhead&wind=0.7&leaf=1&woods=1&fields=1&tufts=1&wetTips=1), watch the plant crowns above the wire barrier. At [8,340 m as the sky clears](http://127.0.0.1:8711/growth.html?m=8340&yaw=-30&pitch=-7&fov=94&mode=after&weather=shower&cycle=1&phase=34&rain=1&mirror=1&sun=low&wind=0.7&leaf=1&woods=1&fields=1&tufts=1&wetTips=1), look at the tips along the top of the bank. Use the same seat and phase for all three comparisons.

| URL switches | Appearance |
|---|---|
| Neither | Existing viewer |
| `understory=1` | Restrained contact shading and moisture |
| `wetTips=1` | Wider response on low plants, including their tips |

Both options are local and off by default. Only the proposed side changes. The weather studies affect display colour, with no change to tyre grip, drainage or collision.

## What looked wrong

At 5,700 and 8,340 m, dark foliage on the near bank lost separation as the sky clouded over. The original leaf lighting softened direct shadows with a shared overcast fill. The road also showed a wet surface, while short grass kept almost the same matte finish. The first treatment emphasised root contact. On short plants, much of the visible texture lay below its main highlight band. The second treatment moves that response lower on the same plant.

Small contact shadows and sky illumination can strongly affect how low vegetation sits on the ground. Unity's terrain team describes a combination of contact shadows and separate sky exposure for grass. Touge reuses the existing [sun visibility](SKY_SHADOW.md) and height within the authored clump for its local response. [Unity Terrain demo lighting](https://unity.com/blog/games/experience-the-new-unity-terrain-demo-scenes-for-hdrp-and-urp).

Ubisoft describes material-specific wetness for vegetation and relighting with cloud cover. Touge uses the [weather cycle](SKY_CYCLE.md) to let visible moisture linger after rain and fade as the sky opens. [Ubisoft on tropical weather in Far Cry 6](https://www.ubisoft.com/en-us/company/how-we-make-games/technologies/articles/simulating-tropical-weather-in-far-cry-6).

Wet foliage varies by species, leaf arrangement and direction of light. Field spectrometer measurements found different responses in two turfgrass canopies across wavelengths. The preview uses a restrained visible colour change with highlights that shift with the view. Its coefficients are aesthetic choices, without species-specific optical calibration. [Effect of wetness on turfgrass canopy reflectance](https://www.sciencedirect.com/science/article/abs/pii/S0168192300002306).

## How the trial works

- The gate accepts the project's authored susuki, low mats, hedge clumps and optional close blades on the candidate side. It excludes stock proxy vegetation, all trees, terrain, painted lines and the archived control. The colour correction tapers from 10 to 25 m.
- Height within each clump supplies a soft root shadow and slightly cooler fill above it. The existing folded detail and rounded clump profile provide a continuous reflection direction across cards. Extra blades use a wider, weaker highlight. Fine normal variation tapers by 18 m.
- Direct sunlight requires raw visibility. The ambient lift used to soften shadows under cloud cannot generate a sun highlight on a fully shaded leaf. Sky reflection can remain in shade. When shadow maps are disabled, the viewer has no directional occlusion evidence.
- At the rainy peak the film factor reaches 1. When drops stop at minute 22 it is 0.90 on open leaves. At minute 34 the film has diminished but can catch the returning sunlight. The final factor reaches zero before the loop repeats. The model represents wet appearance, with no individual droplets, roof exposure test or water transport on leaves.
- The fragment code changes RGB after the coverage test and leaf transmission, before atmospheric attenuation. It reuses existing inputs and adds no geometry, sampler, offscreen buffer or draw call. It does add arithmetic on nearby fragments. No per-frame timing guarantee follows from unchanged draw counts.

Run `node --test site/sky-understory.test.mjs` for the CPU response bounds, weather timing, controlled shader insertion and viewer URL checks.

## Local review

For the wet-road study, use **`wetTips=1`**. It improves separation between the lit ends and shaded bases of the grass. The restrained response is available for comparison.

A deterministic sample of 4,518 non-tree placements across the full proposal included 4,063 authored plants. Of these, 1,437 used the low skirt shape. On those plants, the median normalised height at the centres of the most detailed mesh triangles was 0.198 and the 95th percentile was 0.473. The first response used a tip band of 0.18 to 0.80. The second uses 0.07 to 0.47. The sample measures the support geometry before texture cutouts, perspective or occlusion.

Seven camera positions were checked under overhead and low sun in dry conditions, at peak rain and at minute 34 of the clearing cycle. Each of the 42 comparisons included the original material and both options. All three preserved draw, triangle, tuft and plant counts. All 84 original and restrained images reproduced byte for byte after adding the second option.

The table reports changes from the untreated image with overhead light at peak rain. Values use 8-bit display luma, weighted by 0.2126 red, 0.7152 green and 0.0722 blue. Only pixels that changed in each comparison are included. A brighter upper tail with little median change is consistent with selected highlights.

| Position | Treatment | Median change | 95th percentile |
|---|---|---:|---:|
| 5,700 m | Restrained | −3.64 | +0.07 |
| 5,700 m | Wet tips | −0.14 | +6.58 |
| 8,340 m | Restrained | −3.64 | +0.07 |
| 8,340 m | Wet tips | −0.21 | +7.65 |

Under low sun at 8,340 m the wet tip response still gave a 95th percentile change of about +5.9 at both minute 15 and minute 34. At 4,800 m several close plants retain a recognisable repeated fan shape. This shader leaves their silhouettes intact. The captures test the local renderer at selected seats only.
