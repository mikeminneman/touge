# Glass and colour at the toll buildings

The [registered facade atlas](SKY_LANDMARK.md) restores the materials of five buildings. Two optional viewer adjustments then address different questions. Does the viewer show the authored colours before lighting? Do the windows catch enough light as the driver's viewing angle changes?

Both adjustments apply only to the candidate with the registered atlas bound in slots 22–24. The toll canopy, lettering, pavement and background retain their original materials. The [building survey](TOLL_NEIGHBOURS.md) distinguishes measured forms from proposed details. The reflectance and horizon colours below are artistic choices. They are not measurements of local window glass.

## Why the atlas matters

At 450 m looking left, the old material put walls and windows within three luma levels of each other. At 12,700 m that separation fell below one level. The original [procedural facade palette](../integrations/toll_facades.py) gives shutters, windows, walls, metal and trim distinct responses. The viewer previously sampled 128 × 128 single-material tiles. The registered replacement has sixteen finishes in one 1,024 × 1,024 texture.

The checks below use 1,002 × 564 local captures. The camera is 1.4 m above the road, offset −1.45 m, with a 94° lens and −7° pitch. Left and right point −31° and +31° from the direction of travel. Dry poses are at phase 7 and wet poses at phase 20, both with wind 0.25. CPU depth and UV projection used the original display triangles with a one-pixel inset on the projected masks. Reported luma is 0.21 R + 0.72 G + 0.07 B on a 0–255 scale.

| Timed metres, left | Old median pane / wall | Restored atlas pane / wall | Pane samples |
| --- | ---: | ---: | ---: |
| 440 | 75.6 / 79.1 | 23.6 / 70.7 | 2,649 |
| 450 | 76.5 / 79.5 | 24.7 / 70.7 | 13,403 |
| 470 | 48.8 / 48.0 | 25.9 / 75.7 | 20,742 |
| 12,700 | 31.0 / 30.3 | 23.5 / 82.6 | 2,011 |
| 450 in rain | 77.6 / 80.6 | 28.6 / 72.6 | 13,403 |
| 12,700 in rain | 35.6 / 35.1 | 28.5 / 84.5 | 2,011 |

All 29 dry repeats in `office1` and `office1r` matched. Six of seven `office1wet` repeats matched. At 480 m one red channel outside the projected buildings changed from 52 to 51 at x=829, y=239 from the top left. The original and atlas frames agreed at that pixel. The visible wet changes outside the buildings on the approach include reflections of the restored material in the road. The 480 m left view has walls and shutters without any projected glass, making it useful for checking the separate window treatment.

## Restore the authored colour

The [native converter](../integrations/toll_neighbours_native.py) divides linear light by 1.5 before BC1 encoding to compensate for the target game's material. The display-space viewer samples decoded RGB without that gain. Multiplying RGB by 1.5 directly would brighten it too much. The optional `tollGain(rgb)` decodes the sRGB curve, restores 1.5 in linear space and re-encodes. Above the sRGB knee the two powers cancel, so common colours take a single multiply and add. The low end uses both branches of the curve.

Against the original generated palette, the mean absolute luma error across all 937,024 interior texels fell from 21.06 to 1.20. This excludes seven pixels of padding per edge in each 256-pixel cell. Peak restored channel was 0.888 on a 0–1 scale. The residual includes BC1 quantization.

| Material | Authored median | Decoded DDS | After gain |
| --- | ---: | ---: | ---: |
| Glass | 62.41 | 50.55 | 62.44 |
| Cream | 210.21 | 174.21 | 208.86 |
| Ribbed wall | 179.79 | 150.00 | 180.19 |
| Tin | 80.83 | 66.16 | 80.92 |
| Clay | 89.14 | 71.90 | 87.71 |

Apply this adjustment to the sampled atlas before illumination. It recovers the intended base colour. Local light, atmospheric haze and shadows will still change the displayed result. No extra exposure lift follows.

## Window reflection

The four-by-four atlas stores glass at column 2, row 3, counting from zero. All 140 glass triangles across the five buildings lie within this cell. All have horizontal normals. There are 52 in slot 22, 24 in slot 23 and 64 in slot 24. No facade triangle crosses a palette boundary.

Apply `tollLight(rgb,xyz,norm,uv,xyz-eye,foliageSun,shade)` after lighting and before atmosphere, independently of colour restoration. The existing normal and eye vector give the reflected direction. A smooth angular transition from olive ground to sky and a broad solar glow supply an approximate environment. This preserves the authored variation across sashes. The reflection coefficient starts at 0.048 and gains up to 0.15 at grazing incidence. The existing cloud cycle softens contrast and reduces the weight by up to 30%. The extra reflection tapers out between 49 and 110 m. No panorama, new texture, transparent geometry, light source or independent clock is added.

The CPU sensitivity test used 92,965 projected samples in 23 views. It estimated the effect of the reflection alone on the uncorrected atlas captures, using a representative sky exposure of 0.5 for dry and 0.74 for cloudy views. At 450 m left, mean pane luma rose 5.85 levels in daylight and 3.36 in rain. At the oblique 440 m right view it rose 8.16, and at 12,700 m left it rose 5.46. The largest change under all three solar directions and the tested exposure endpoints was 11.74. This estimate uses existing displayed pixels as input and omits the subsequent weather pass.

## Matched viewer results

The local `panes1`, `panes1r` and `panes1wet` trials use the registered atlas throughout. Each row shows median pane luma with the matching controls. The low-sun set uses a different camera bearing, so it cannot isolate the sun angle alone. The same left-facing cameras show a weaker reflection under the cloud deck. Restoring the gain brings back the authored contrast, and adding the angular reflection keeps the windows distinct from their frames. There is no further overall lift.

| Timed metres | Atlas | Gain alone | Both | Glass alone |
| --- | ---: | ---: | ---: | ---: |
| 450 left | 24.74 | 30.60 | 35.90 | 30.46 |
| 470 left | 25.88 | 32.04 | 37.67 | 31.81 |
| 12,700 left | 23.46 | 28.74 | 33.46 | 27.95 |
| 440 right, low sun | 37.90 | 46.53 | 52.62 | 44.32 |
| 450 left, shower | 28.60 | 34.04 | 36.25 | 30.67 |
| 12,700 left, shower | 28.46 | 33.53 | 35.53 | 30.67 |

All 16 daylight and nine low-sun restores matched the first frame exactly. Seven of eight wet restores matched. The 480 m wet restore retained the single red-level change at (829, 239) and introduced another at (953, 304), both outside the buildings. The dry 480 m camera shows the shutters without glass. Colour correction affected 221,655 pixels while enabling the glass treatment changed zero. A centre sample at (156, 240) in the 450 m dry view saw zinc but one subpixel probe saw glass. Mixed edge coverage is consistent with the one-level change there. No pane triangle crosses a palette boundary. The larger patches of changed pixels below the windows in rain include wet-road reflections.

## Local checks

Run `node --test --test-concurrency=1 site/sky-glass.test.mjs site/sky-landmark.test.mjs`. Set `TOUGE_GLASS_REPLAY` to the local registered growth folder to verify every triangle against the private buffers. That replay verifies content hashes, palette boundaries, slot totals and glass normals. Keep the original atlas, gain only, glass only, both and restored original as separate comparison frames.
