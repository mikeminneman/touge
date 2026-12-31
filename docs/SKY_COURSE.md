# Following the asphalt through a bend

Compare [the long bend at 7,920 m](http://127.0.0.1:8711/growth.html?scene=tour&mode=after&asphalt=1&course=1&m=7920&yaw=0&pitch=-7&fov=94&phase=7) and [the same view without the variation](http://127.0.0.1:8711/growth.html?scene=tour&mode=after&asphalt=1&course=0&m=7920&yaw=0&pitch=-7&fov=94&phase=7). The broad shaded patches on the inside of the bend follow the direction of the asphalt. At [450 m approaching Hakone](http://127.0.0.1:8711/growth.html?scene=tour&mode=after&asphalt=1&course=1&m=450&yaw=0&pitch=-7&fov=94&phase=7), check where they break up at the plaza. A V9 split compares several changes at once. For this review use the same candidate twice and switch only `course`.

The effect is a procedural suggestion in the local browser. It gives the grey surface broken, directional variation and adds a little warmth towards the outside. The route guide supplies alignment. It does not establish the actual pavement edge or identify specific wheel tracks, wear, damage or repairs. The original surface data, paint, drainage, physical grip, collision, elevation and vehicle paths stay as supplied.

## References

[Fazeel Zaffar's interview at DMU](https://www.game-art-dmu.uk/news/bringing-japans-roads-to-life-alumni-interview-with-fazeel-zaffarnbsp) describes creating road surfaces across different settings and dressing them with local detail. [Michael McDonald's material breakdown](https://michael_mcdonald.artstation.com/projects/xzAwg4) illustrates separate controls over asphalt and its margins. These are artistic references. No textures, marks or geometry from those games enter the preview.

[Shizuoka's road design schedule](https://siz-road.or.jp/cms/wp-content/uploads/2024/06/%E8%A8%AD%E8%A8%88%E6%9B%B8.pdf) describes a 50 mm dense recycled asphalt surface on the lane and shoulder in a specific 790 m contract. It supports using related material responses. It does not establish every finished surface on this route. The filtering approach follows the principle in [GPU Gems on estimating a pixel footprint](https://developer.nvidia.com/gpugems/gpugems/part-iv-image-processing/chapter-25-fast-filter-width-estimates-texture-maps).

## Why use another coordinate

The V9 lane is material 2. Its first texture coordinate usually represents about 2.3 m per repeat across the driving line. Comparing triangle edges at identical 3D endpoints found 9,830 of 766,065 matched edge pairs where the first coordinate disagreed by over 0.001 repeats after discounting integer wraps. Twelve of those crossed tile boundaries. These are texture differences, not openings in the mesh. The shoulder in material 11 uses another scale and reverses direction on the opposite side. Aligning broad bands with these texture coordinates could reveal the joins.

1. The offline generator uses the local east and north plan coordinates of every road and shoulder vertex. It tests candidate guide segments within the closest guide vertex distance plus half the longest segment length, using segment midpoints. The closest point on a segment determines distance, positive towards the driver's right. The original elevation is untouched.
2. Each unique pair of horizontal coordinates gets the same byte everywhere. Divide the signed distance by 0.04 m, round and add 128. Zero is reserved for all other surfaces. Refuse overflow, material shares already in use, any changed pavement vertices or indices on replacement cells and any interpolated triangle centre discrepancy of 5 cm or more.
3. The pinned parent contains 692,360 road and shoulder vertices at 557,349 unique horizontal positions. The 823,404 triangle centres gave errors of 5.2 mm median, 14.0 mm at the 95th percentile and 33.5 mm maximum against direct projection on the same guide. These describe interpolation error at the tested locations. They do not measure survey accuracy.
4. The loader checks the manifest digest, frame, mesh, cell ordering and packet size and digest. It supports 144 road cells and eight registered alternate cells across the plinth, toe, stone, rubble, bench and terrace options. The manifest and compressed byte packet total 334,422 bytes. The CPU field is 692,360 bytes. For loaded road cells within 225 m the extra vertex buffer takes one byte per vertex, including zeros for unrelated materials. Each buffer is released when the corresponding tile is disposed.
5. The optional normalized byte uses attribute 10. The original surface shares remain in attribute 3, runoff uses 5 and the wire program uses 6 through 9. Only the enabled road vertices with a verified zero source mask put this coordinate in the temporary red varying. Only slots 2 and 11 on the candidate side can shade with it, after aggregate and before the existing paint pass. There is no new sampler, draw or geometry.
6. Smooth world-space fields interrupt variation across the guide. The higher-frequency field fades from a 6.4 cm to a 29 cm pixel footprint, the broader field from 24 to 92 cm. The larger screen derivative and the local vertical normal component set this footprint. The whole effect fades from 42 to 104 m. The 2.55–3.83 m lateral blend is an artistic choice and can fall inside a widened area or beyond a narrow edge. It never changes material assignments.

## Reproduce

Run the tests from the repository root. The normal tests use synthetic inputs. A private replay requires the pinned V9 index, drive, terrain and six alteration manifests already present in the local growth preview.

```powershell
.work/tools/uv.exe run --frozen pytest -q tests/test_sky_course.py
node --test site/sky-course.test.mjs
.work/tools/uv.exe run --frozen python -m integrations.sky_course
$env:TOUGE_COURSE_REPLAY = '1'
.work/tools/uv.exe run --frozen pytest -q tests/test_sky_course.py
node --test site/sky-course.test.mjs
```

The generator writes only under `.work/skyline/lab/course/` and refuses to replace a different file. The approved `lab-course.json` SHA-256 is `23473f48128b7ab991ad3079306a7087104c5ee18e229ae1b23738a504b802ef`. Keep the generated manifest, packet, view captures and performance logs private.

## Browser checks

The WebGL 2 checks used three captures from each settled camera at 1,002 × 564 pixels, switching the effect off, on and off. The common preset cameras were start, toll approach, Fuji opening, S bends, lake opening and final ridge with 81° horizontal field of view. Additional timed cameras at 450, 4,400, 6,840, 7,920, 8,970 and 11,940 m used 0° yaw, −7° pitch and 94° horizontal field of view. Daylight also included Nagao rise, shaded bank and the timed 1,420, 3,430 and 13,540 m cameras. The driver sat at −1.45 m lateral offset and 1.4 m eye height.

| Private set | Views | Changed RGB pixels in all views | Largest channel change out of 255 | Byte-identical restores |
| --- | ---: | ---: | ---: | ---: |
| `course1` daylight | 17 | 2,827,482 | 13 | 17 |
| `course1low` low sun | 12 | 1,860,733 | 12 | 12 |
| `course1wet` rain | 12 | 1,708,166 | 8 | 5 |

All recorded draw, triangle, plant, branch and tuft counts agreed. In seven wet restores a total of 211 pixels differed by one level, with a peak of 84 pixels at 7,920 m. A separate repeat of wet reflections also showed one-level differences. The wet comparison leaves their origin unresolved.

An independent CPU projection used the V9 terrain triangles within 250 m and the same cameras with the rasterizer from `integrations.sky_distance_raster`. Across 316,021 paint samples where the entire surrounding 3 × 3 footprint projected to slot 6, none changed. The daylight, low-sun and rain checks found 22, 15 and 11 changes respectively outside the asphalt and shoulder masks expanded by one pixel. The CPU pass tests single pixel centres and omits plants and multisampling. Do not claim exact edge isolation from that comparison.

The separate `coursecost` run at 3,430, 4,400, 6,840, 7,920, 11,940 and 13,540 m used 36 counterbalanced groups with 72 GPU samples per setting. The paired median difference was +0.0115 ms, with 23 of 36 positive and a range of −0.487 to +0.465 ms between the 5th and 95th percentiles. The unpaired 95th percentile went from 3.270 to 3.345 ms. These measurements cover this machine and these still views only. Check for flashing or repeated bands in motion before increasing the contrast.

## Daylight motion

Nine clips centred at 450, 1,420, 3,430, 4,400, 6,840, 7,920, 8,970, 11,940 and 13,540 m compared Ridge drive with just its asphalt grain switched off. At 100 km/h and 60 samples per second, all 198 frames and 18 split checks repeated exactly on the first and settled passes. No local motion flag was raised across the 90 consecutive steps. The individual clips cover about 4.63 m each. These short checks support retaining the current strength. For cost use the interleaved measurement above.
