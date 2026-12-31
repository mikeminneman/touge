# Summer clouds for the local sky preview

The sky is an original procedural study. I used the [WMO Cumulus definition](https://cloudatlas.wmo.int/en/definition-cumulus-cu.html) and [Cumulus mediocris](https://cloudatlas.wmo.int/cumulus-mediocris.html) for dark, nearly horizontal bases and uneven rising clusters. The existing private Hakone frames at [36:44](https://www.youtube.com/watch?v=CvvTgq8tEio&t=2204s) and [36:49](https://www.youtube.com/watch?v=CvvTgq8tEio&t=2209s) informed the cool undersides, breaks of sunlight and soft horizon. They depict an autumn drive and the summer sky is a proposal. Credit to Japan Riding, Food and Sightseeing, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See [data credits](../DATA_SOURCES.md). No photograph, game asset, recording or external texture entered the bake.

Guerrilla's [real-time cloudscapes](https://www.guerrilla-games.com/read/the-real-time-volumetric-cloudscapes-of-horizon-zero-dawn) and [Nubis³](https://www.guerrilla-games.com/read/nubis-cubed) motivated modelling shape and directional shadow together. Touge evaluates one static three-dimensional volume offline for all three preview suns, then stores a hemisphere for ground-level viewing.

## Rebuild

Run `node site/sky-cloud-bake.mjs review-b` with an unused private review name, then `node --test site/sky-cloud.test.mjs`. Output goes to `.work/skyline/lab/cloud/review-b`. The frozen `review` and rehearsal `light` produced identical metadata and bytes on Node 24.22.3. Compare raw SHA-256 for portability across zlib versions.

* Manifest `2d7be60c07ea30d0fcebc2f67b9f0696c1b60b6bab81f80affb7adda0f032ca3`.
* Deflate packet `6cf29b7f4f4d3b7078230facb56919fd7b276ed1d041271adec32183d4889d09`, 960,874 bytes.
* Raw `ab217d1180574377bb795f387971403c439a6ec2983f2b04565b8a7408e88401`, 4 MiB, one RGBA8 level.

The 640 × 640 × 64 volume spans 14.72 km across and starts 782 m over a nominal observer. Four channels at each cell record density and three premultiplied light estimates. For each light, optical depth propagates down the grid along the sun direction. Three rates of attenuation approximate light reaching the core. An 18 m integration step combines those fields into a 2,048 × 512 map. The first bake was too soft. Finer edge erosion helped and slower attenuation in the last version kept a readable underside at Mikuni.

The sky pass declares `uniform sampler2D cloudMap;`, includes `cloudShader` before main and calls `skyCloud(sky,d,mode)` only on the enabled candidate side. Mode 0 uses the original sun, 1 overhead and 2 low. Use linear filtering, repeat S and clamp T with no vertical flip, sRGB conversion or extra premultiplication. Rebind the unit for terrain. Rows rise from horizon to zenith. Azimuth starts at north, clockwise in local ENU. The shader leaves the original horizon unchanged through 4.76° elevation and touches no opaque surfaces or depth. Cost is one sky-only lookup plus colour arithmetic. No per-frame volume traversal.

Inspect Fuji at 3.43 and 6.84 timed km and Lake Ashi at 11.94 and 13.54 km. Look for summit contrast, the zenith seam, silvering and blocked-up shadows. The layer has no parallax, cloud motion, terrain shadows or automatic weather change. Recheck those assumptions and the sun directions on each new road. The CPU views are art checks only. GPU time and in-game appearance are unverified.
