# July light on the summer clouds

The [July afternoon study](SKY_JULY.md) places the sun a little north of west at 16:30 JST on 15 July 2025. The [summer cloud volume](SKY_CLOUD.md) already had a low light from the east. Reusing that light would shade the wrong side of a cloud. This study calculates the optical depth again along the July direction and keeps the original cloud shapes, sky projection and weather controls.

This is a local WebGL preview. The location and time determine the direction toward the sun. The summer cloud field, its motion and the afternoon hour are artistic choices. No observations establish what the cloud cover was on that date. A single precomputed hemisphere approximates the volume throughout the drive. It cannot reproduce three-dimensional changes in the visible cloud interior as the observer moves.

## What to look for

These links require the local July option and the registered texture packet. Check that the viewer selects the July preset before comparing images. Earlier versions ignore this sun setting.

Compare [the Nagao rise](http://127.0.0.1:8711/growth.html?scene=tour&mode=after&sun=july&clouds=1&cloudDome=1&phase=7&wind=.25&m=105&yaw=-22&pitch=-6&fov=81) and [the lake opening](http://127.0.0.1:8711/growth.html?scene=tour&mode=after&sun=july&clouds=1&cloudDome=1&phase=7&wind=.25&m=11940&yaw=-66&pitch=0&fov=81). The July sun ray passes through a gap near the start. The same cloud layout puts the later road and Lake Ashi beneath a bank of cloud on the western side. A blue patch overhead can coexist with cloud between the road and this low sun.

At phase 7 s, wind 0.25 and clear weather, the CPU replay sampled the driver every 5 timed metres from 0 to 13,595 m. At 1.4 m eye height and −1.45 m lateral offset, 2,566 of 2,720 rays toward the sun had opacity greater than 0.95. After [the existing near-field filter](SKY_CLOUDLIGHT.md) the count was 2,556. The last sample at or below 0.95 was at 815 m. At phases 0, 7, 16, 32, 48 and 63 s that last sample fell between 805 and 815 m. Cloud attenuation alone left an average direct factor of 0.581 at phase 7. This uses the preview’s 44% ceiling. Terrain shadows, trees, exposure and atmospheric haze also affect the image.

Changing sun direction can move cloud shadows on the road. To isolate the additional texture, compare both fields using the **same** July direction. At that fixed direction, 72 synthetic camera and weather settings gave identical dome or plane frames, near opacity grids and distant illumination controls with the two maps. The checks covered two eye positions, six phases, clear sky, mist and a cycling shower.

## Browser comparison

The private `july1` review used 24 fixed cameras at 1,002 × 564, the dry `scene=july` preset, phase 7 s and wind 0.35. Each camera switched from Low east to July and back. All 24 restored PNGs matched their originals byte for byte. The recorded draw, triangle, branch, tuft and plant counts stayed fixed. This checks the complete lighting switch, including shadows, atmospheric scattering and the sun-dependent dome projection. The same opacity map can appear slightly shifted on screen.

At [Hakone, 483 m](http://127.0.0.1:8711/growth.html?scene=july&mode=after&m=483&yaw=0&pitch=-4&fov=81&phase=7&wind=.35), the roof shadow fell onto the left bank as expected for afternoon sun from the right. Mean 8-bit luma on the exposed bank rose from 50 to 108. A patch inside the shadow stayed at 47. These samples use the rectangles beginning at (76, 191) and (257, 258) from the top left, sized 46 × 33 and 38 × 21 pixels respectively.

The cloud tops brightened over Lake Ashi. Fuji’s snow looked cooler at 3,430 and 6,840 m. The [existing mountain and snow mask](../site/sky-distance.mjs) stayed fixed. Only the sun direction is tied to the stated date and time. Snow extent, clouds, visibility and dry weather remain illustrative. These stills cannot establish moving performance or in-game appearance.

## Rebuild and verify

Run from the repository root. The bake needs the registered original summer packet in the private V9 preview. The first two tests also run with synthetic data on a source-only checkout.

```powershell
node scripts/sky_july_cloud.mjs
$env:TOUGE_JULY_REPLAY = '1'
.work/tools/uv.exe run --frozen pytest -q -s tests/test_sky_july_cloud.py
```

The [generator](../scripts/sky_july_cloud.mjs) writes only under `.work/skyline/lab/july-cloud/`. It will reuse matching files and refuse to overwrite other contents. The frozen summer packet stays in place.

1. Rebuild the original procedural 640 × 640 × 64 volume. Integrate its optical depth downwards along the local east, north, up unit direction (−0.8748725619475716, 0.11061277711292504, 0.4715536171960288). The grid bearing is 277.2058446741921° and the elevation is 28.135192531766926°.
2. March the same 18 m steps into the same 2,048 × 512 hemisphere. Check all 1,048,576 opacity bytes against the existing summer packet before exporting any light. The new premultiplied illumination occupies the logical blue channel. 281,732 blue values changed. The red, green and opacity bytes match exactly in an independent full three-light rebuild.
3. Load the new plane only for July. Its 455-byte manifest and 202,455-byte deflate packet add 202,910 bytes to the private transfer. Form an RG8 texture with July light in each even byte and the original opacity in each odd byte. Use the same sky sampler on unit 0, with linear filtering and repeat in longitude. The July texture adds 2 MiB when present. It requires no extra texture unit or sky sample. The original, overhead and low-light presets retain the earlier RGBA8 image.
4. In July mode the sky shader reads R as the existing low-light brightness input and G as opacity. The original colour response, angular fade, dome and weather remain in use. The CPU shadow fields use the unchanged summer opacity and the new solar direction.

A local CPU bake took about 6.73 s after reading the original, including 1.80 s for density, 0.39 s for light, 4.46 s for integration and 0.08 s for validation and packing. The browser never performs the volume bake. These times do not measure the graphics frame cost.

## Registration

| Item | SHA-256 |
| --- | --- |
| Summer packet | `6cf29b7f4f4d3b7078230facb56919fd7b276ed1d041271adec32183d4889d09` |
| `lab-july-cloud.json` | `2f41db881b94e2a9cafc8448aa8d50e967132325909fb5d660cf235d50a5ec35` |
| July packet | `bdf66052606b3e825be7ed547aa4afdfd13d19f91902ec22629113494500359b` |
| July light plane | `ecf179e0936498c7ae632b611ac6ea55deeec16c63d035e981faf743b424a411` |
| Original opacity | `03ca3ca0620dff600c3a6c7a2c2c846de0dfaf0a5f699a0ab327802be5b5c7e6` |
| Complete RGBA8 reference | `ec333c7fc47c46c29de9113193c869833ada5aed8e40c966e5c122d81b88c2f8` |
| RG8 upload | `bbb50c0b066e8d7eba22e177b0a7d192dfca5e344d9e091a62108e14d3603f5e` |
