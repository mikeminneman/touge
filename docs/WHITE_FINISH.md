# Muted white road paint

Use `-WhiteReference` on a second, otherwise identical private package. Give it the first build’s `paths.json`. Keep `-Package`, `-CompactSurface` and the same stage, survey, placement, control references, geometry, native ground and planting choices. The control must have passed the additive checks, use one two-metre white paint lining with relief, and have no previous white finish. Omit the option for the original finish.

## Compare locally

Re-run the same build command with `-WhiteReference $control` appended. These checks can also be run independently on completed controls and trials.

```powershell
.work/tools/uv.exe run --frozen python scripts/compare_stages.py $control $trial --white-only
.work/tools/uv.exe run --frozen python integrations/visual_cost.py $trial
.work/tools/uv.exe run --frozen python -m pytest -q tests/test_white_finish.py
```

Both variables point to private `paths.json` files. Keep their prepared folders, reports, generated configuration files and packages available for replay. The ordinary comparison accepts other material studies. The stricter option requires a single added white BC1 texture, the corresponding terrain colour binding and a matching white registration. It checks geometry, placement, camera, timing, surveyed controls when archived, recipe, other textures and material counts. Container sizes and hashes can change as a result of adding the texture.

## What changes

The final white colour applies to all triangles already in `terrain:lining_paint`, including any approach arrows, cross-hatching and Kojiri stop lettering. Ochre flanks stay separate. The adapter uses the existing `MI_lining_paint` slot, UV projection, tangents, occlusion, roughness, metallic and normal references. Each colour field uses the same deterministic, periodic integer filter on every road. All eight levels of the 128 × 128 opaque BC1 tile add 10,936 bytes of block data plus package metadata. The DDS and its register remain in the prepared render directory.

The original pigment contains no survey pixels or game texture samples. Its mean decoded RGB is about 192, 190, 184. The local viewer decodes the top level of the generated BC1 pigment and projects it on the same two-metre grid. It regenerates the smaller levels in WebGL. Use the paint slider on an eligible archive to put the earlier flat preview colour on the left and the new textured option on the right. The wipe keeps the lens, geometry, sky and tree shadows fixed. It is a preview comparison. The earlier game material is represented by its original browser approximation. The game uses the texture, its filtered levels, engine lighting and existing relief. The underlying survey constrains the marking outlines. Aerial brightness, mobile colour and laser intensity cannot establish paint albedo, present-day wear, or retroreflectivity.

## Audit and limits

The preparer compares every prior prepared file by SHA-256, including the full stage, collision, display geometry, all transfer registers and all source textures. Marker and planting snapshots may have new paths with identical bytes. The private adapter checks three pinned builder files and verifies the stage, pigment, register and exact white triangle count at material creation. The final comparison normalizes generated configuration paths to file digests and removes the explicit colour addition before matching the complete control report. The cost audit requires all eight encoded levels in the stage container.

For the first drive compare the same direction, weather, exposure and camera at Nagao and Kojiri. Check the near stripe, continuity through shadows, white versus ochre separation, distant sparkle, the broken arrow and the internal spaces of the stop lettering. Retain the original if the white becomes indistinct. White paint alone cannot correct stripe width, placement, missing marks or uncertain surface geometry.

Kojiri validation outlines derive from Virtual Shizuoka FY2019 LP Ground, Ortho and MMS Ground, Shizuoka Prefecture via AIGID ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)), processed by Touge. Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). See [road paint](PAINT.md) and [approach evidence](APPROACH_PAINT.md).
