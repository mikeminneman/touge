# Daylight over the pass

[Compare the clear sky near Fuji](http://127.0.0.1:8711/growth.html?ref=v9&mode=split&m=3430&yaw=33&pitch=2&radiance=1). [Add drifting clouds](http://127.0.0.1:8711/growth.html?ref=v9&mode=after&m=3430&yaw=33&pitch=2&radiance=1&cloudDome=1&wind=0.25&phase=7). These links use the private V9 data on the same computer as the preview server.

## Approach

Polyphony Digital describes building tables for atmospheric rendering under varying light in [Rendering Technologies behind Gran Turismo 7](https://cdn.polyphony.co.jp/SIGGRAPH2023_RenderingTechBehindGT7.pdf). The idea worth borrowing for the driver is to make the changing sky continuous and cheap to look around. The viewer uses an original, much simpler single-scattering calculation. Background on optical depth and plausible vertical scales is available in [Bruneton's atmospheric functions](https://ebruneton.github.io/precomputed_atmospheric_scattering/atmosphere/functions.glsl.html) and [demo parameters](https://ebruneton.github.io/precomputed_atmospheric_scattering/atmosphere/demo/demo.cc.html).

The centre of the road is represented at 950 m above a sphere of radius 6,371 km. A ray runs up to 80 km altitude, integrated in 36 segments with shorter steps near the eye. Two exponentials describe air and aerosols, with scale heights 8 and 1.2 km. The calculation uses three representative wavelengths and an approximate solar path. All three sun settings share the corresponding preview shadow direction.

A page has 128 bearings and 80 elevations for each of two aerosol loads. The shader blends these layers, applies a separate display transform, keeps some of the high cloud and transitions at the skyline. The cloud and weather passes follow. The colour transform, diffuse fill, altitude and aerosol amounts are artistic choices. There is no surveyed atmosphere, direct weather feed, multi-scattering solver, HDR calibration or change to game lighting.

## Cost and review

The sky pass uses one 128 × 160 RGBA16F texture on unit 8, 163,840 bytes. The ground rebinds the parking layer before drawing. The browser caches a CPU page of 327,680 bytes per solar direction it visits. Tables are generated on first use, so switching solar direction can cost more than a steady frame.

* Compare the original sun, high sun and low sun at Fuji, the lake and the stations. The first dry study had 21 positions with nine combinations each. Wet checks covered 10 positions and three shower phases with and without the sky treatment.
* The original plane cloud warp compressed detail near Fuji. The optional [dome comparison](SKY_CLOUDLIGHT.md) preserves the measured scene and changes the cloud lookup. The new run retained the previous still and plane results in all 84 shared image checks.
* The numerical check uses 108 integration steps as a reference for the same equations. Peak relative change across all table entries stays under 1.2%. This tests numerical convergence only.

Run `node --test site/sky-radiance.test.mjs site/sky-cloudlight.test.mjs site/sky-lab.test.mjs`. The archived V9 ground and leaf shader hashes must remain exact.
