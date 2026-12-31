# A closer look at Nagao earth

Compare the [existing Nagao clearing](http://127.0.0.1:8711/growth.html?ref=v9&mode=after&woods=1&fields=1&paving=1&m=0&yaw=0&pitch=-4&fov=81) and the [soil study](http://127.0.0.1:8711/growth.html?ref=v9&mode=after&woods=1&fields=1&paving=1&soil=1&m=0&yaw=0&pitch=-4&fov=81). The left hollow stays open. The change is a little extra texture within the existing ground colour. The pattern is procedural and carries no evidence of individual grains or vegetation.

The local viewer applies this trial only to mixed earth (1) and the grass verge (12). It fades out toward rocky patches, steep faces and distances of 38 m. All other materials, including asphalt, paint, dedicated gravel, rock, buildings, barriers and markers, bypass it. Both forecourt replacements run subsequently and write their own independent colour. The treatment changes no vertices, plant marks, shadow geometry, silhouette, depth, civil or visibility holds, weather inputs or package.

## Approach

Ubisoft's *Far Cry 4* presentation describes controlling near terrain with layered material masks. Its *Far Cry 5* follow-up discusses choosing projection and blending methods by distance. [Ka Chen, GDC 2015](https://media.gdcvault.com/gdc2015/presentations/Chen_Ka_AdaptiveVirtualTexture.pdf#page=8), [Terrain Rendering in Far Cry 5, GDC 2018](https://media.gdcvault.com/gdc2018/presentations/TerrainRenderingFarCry5.pdf#page=102).

Mikkelsen describes converting procedural noise on surfaces into gradients for shading. [Surface Gradient–Based Bump Mapping Framework, JCGT 2020](https://jcgt.org/published/0009/03/04/).

Here four fixed, oblique projections in local east, north, up metres give colour variations and their analytic slopes at approximately 52, 15, 5.8 and 2.4 cm spacing. Coarser fields modulate the amount of fine grit. The actual pixel derivatives in all three dimensions control the filters. At grazing angles two samples along the projected long axis retain some fine detail and smoothly fade when the footprint becomes too large. No additional texture unit is used.

The combined slope is projected onto the existing tangent plane and limited to length 0.24. A diffuse approximation follows the selected sun. A scalar factor preserves hue and limits the contribution to ±19.5% before material and range attenuation. This approximates visual roughness. No soil type, normal map or physical contact is inferred from the effect.

## Verification

The source is the registered Detailed mesh `6eca7610…`, frame `a4d5ebe7fbf8424ccc68`. A controlled 12 × 47 mm footprint at 7 m screened all 978,129 mixed and 169,360 grass verge centroids. Of these, 22,304 mixed centroids remained held. The standard deviation of the fractional response across the two materials was 4.53% and 4.52% respectively. The average changes were −0.04% and −0.08%. The other 1,838,288 visible triangles have no route to this shader function.

An independent static depth check samples eight registered views every four pixels. At Nagao looking forward, 5,531 samples hit eligible sections and 12,757 hit other materials within 38 m. The median long screen-axis footprint was 27 mm within 8 m, 100 mm at 8–16 m and 404 mm farther out. The respective standard deviations were 5.11%, 3.41% and 1.33%. The static check excludes instanced plants, additional colour overlays and filtering across triangle edges.

All 17 matched hardware pairs in the initial study had unchanged submitted draw, triangle and tuft counts. 70,008 pixels changed by at least eight 8-bit levels in a channel. None changed by 32 levels. At 1,002 × 564 in the start view, the clearing sample at x 0–112, y 330–411 moved from mean luma 69.67 to 68.72. The standard deviation remaining after subtracting a 4-pixel Gaussian blur rose from 3.51 to 3.98. The road and paint region at x 400–619, y 365–550 and the trees and sky at x 100–599, y 140–189 remained identical. These stills cannot establish shimmer in motion or GPU timing.

## Local replay

The full study requires the private V9 preview, signed source receipt and the [Fine camera poses](SKY_TUFTS.md). The final comparison also requires the local `soil1` capture folder. Confirm all new registrations before changing any digest.

```powershell
.work/tools/uv.exe run --frozen pytest tests/test_sky_soil.py
node --test site/sky-soil.test.mjs
.work/tools/uv.exe run --frozen python -m integrations.sky_soil
.work/tools/uv.exe run --frozen python -m integrations.sky_soil_view
.work/tools/uv.exe run --frozen python -m integrations.sky_soil_view --pairs
```

Results stay under `.work/skyline/lab/soil` as `surface.json` (b8af6e64…), `views.json` (dea2faac…) and `hardware-soil.json` (ab7618d0…). The study makes no claim about in-game rendering.
