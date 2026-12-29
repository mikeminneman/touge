# Reviewing a second approach

At Kojiri the main road, triangular island and short side road all have different boundaries. The first apron stopped partway across the access. Build 27 treats the two additional pieces as a separate review, retaining the earlier decisions. Its anchors and face identifiers only apply to the registered Skyline survey.

## Reproduce the check

1. Prepare the registered Skyline stage and the original reviewed branch as in [the landing review](LANDING.md). Keep the original FY2019 ground, orthophoto and mobile inputs local. The mobile tiles are 08MF8048 and 08MF8049. The first run reads both ZIP archives and validates their file digests. Repeats can use the derived grid in the survey's `junctions` directory. Every load checks its contents.
2. Add `-SlipRoad` to the existing `-BranchApron` recipe. It restores a small part of the original display terrain before cutting the two polygons in `routes/skyline.slip.toml`. It runs before approach paint. The change leaves the wheel surface, stage length and timing fixed. Rebuild any later controls tied to the prepared surface.
3. Run `python -m scripts.access_review <prepared-stage-directory>` from the repository root with the project environment. Open `access.html` on the local project site. The export contains the underlying outlines and every candidate, including rejected faces. The 3D link opens the corresponding baseline archive, Build 27. Click individual faces, use the arrow keys to inspect conflicts, or press Escape to return to the full map.
4. Run `uv run --frozen pytest -q tests/test_restore_landing.py tests/test_slip_road.py` and `node --test site/access-model.test.mjs`. The final browser data check runs only where the local survey export exists.

## What counts as support

The register fixes a local forward and left coordinate frame at guide station 4,973 m. Branch and repair file hashes, candidate locations, source classifications, mobile evidence codes, approved exceptions and final groups all have to match. A different stage needs its own measurements and review. The stable order is local to each section. Do not copy face numbers across cuts.

* For each occupied 4 cm mobile cell, average hits less than 45 mm above the local low. Require two such hits. The registered crop contains 336,034 retained cells. There is no fitted height offset.
* Check each triangle at its centroid and 60% of the way from the centroid to each vertex. At all four probes the nearest three retained cell centres must be within 70 mm. Compare each probe elevation to the median of those three cell heights. A maximum absolute difference over 100 mm vetoes paving. Insufficient coverage stays separate from agreement.
* Retain the airborne and image tests. The 34 steep and 27 raised exceptions also require mobile support. Eleven aerial colour exceptions cross an apparent yellow marking with supporting low ground. They lack mobile coverage. This review changes the material under that patch without drawing new paint.
* Require edge connectivity to approved paving, keep earlier rejections and protect the existing road, island and supports. Compare the new display against collision at triangle intersections, including interior edge crossings. Validate the shared terrain edges and original road attachment before publishing the display mesh.

| Section | Proposed | Added | With mobile readings | Added area | Peak display to collision difference |
| --- | ---: | ---: | ---: | ---: | ---: |
| Spur | 1,925 | 1,905 | 1,017 | 71.73 m² | 94.9 mm |
| Continuation | 728 | 705 | 367 | 135.87 m² | 90.3 mm |

The 43 withheld triangles include five vehicle-scan conflicts of 107–238 mm, three detached patches and 35 other unresolved faces. The map shows the residual at each disagreement. The default material remains on withheld ground. The arm stops 44 m left of the guide because the outer slope departs from the survey. The supported footprint does not establish road-width accuracy or safe off-route driving.

The packed control changed only the apron and underlying ground geometry in the local mesh comparison against Build 20. It retained 4,746,359 collision triangles with the same collision digest. The added 2,644 display triangles comprise 2,610 additional apron triangles and a net 34 ground triangles.

Survey adapted from [Virtual Shizuoka FY2019](https://registry.opendata.aws/virtual_shizuoka/) by Shizuoka Prefecture via AIGID, LP Ground, Ortho and MMS Ground, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
