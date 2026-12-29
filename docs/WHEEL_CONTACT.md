# Offline wheel contact review

Use `scripts.wheel_contact` to compare the outer edge of a prepared road with a proposed change to the adjoining terrain. It reads the full-resolution collision mesh, including pavement and paint. An optional replacement lives only in memory. The script prints JSON and writes no stage, game, profile or installer files.

## Run the comparison

From the repository root, replace `STAGE` with the local prepared stage directory. It must contain `stage.json` and a painted, triangulated `collision.glb`. Use zero-based collision row indices, inclusive. Display rows and guide distances differ.

```powershell
uv run --frozen python -m scripts.wheel_contact STAGE --rows 49646 49725 --side right
uv run --frozen python -m scripts.wheel_contact STAGE --rows 28013 28073 --side left --candidate NORTH
uv run --frozen python -m scripts.wheel_contact STAGE --rows 31530 31595 --side left --candidate SOUTH --radius 0.35 --width 0.235 --yaw 5
uv run --frozen python -m pytest -q tests/test_wheel_contact.py
```

`NORTH` and `SOUTH` stand for local numeric study folders. The examples correspond to one Skyline preparation. For another stage, locate its own rows, sides and candidate files. Without a candidate, the command still measures existing support.

## Data contract

Each optional folder supplies three files.

* `audit.json` contains `surface_digests.collision`, the SHA-256 of the exact original `collision.glb`.
* `control_collision.npz` contains only the original terrain patch. Each face must reproduce the corresponding collision triangle with its exact ordered vertices.
* `candidate_collision.npz` contains a replacement for precisely that patch.

Each numeric archive has an `east_north_height_m` array of shape `(N, 3)` and an integer `faces` array of shape `(M, 3)`. Use east, north and original survey elevation in metres. For projected stages, add back the stage easting and northing after converting east, up, south GLB axes to east, north, up. Use float64 for this conversion and keep every boundary coordinate exact. Local fixtures without a projected origin use zero offsets.

Each patch must be one continuous upward-facing triangulation without holes, overlapping faces or split edges. The original and replacement must have identical boundary edges in 3D. The reader checks these conditions and the stage registration before comparing. Only terrain faces are eligible. Display matching, roadside objects, plant footprints and licensing require separate review.

## Interpret the output

The default diagnostic wheel has radius 0.32 m and width 0.205 m. These are test assumptions. Set `--radius` and `--width` in metres. Positive `--yaw` rotates the wheel direction outward in degrees. The wheel centre moves from 0.32 m inside the selected road rim to 0.70 m outside in 1 cm increments. The rim is the pavement mesh boundary, which can differ from the painted line or measured asphalt edge.

For each sampled pose, the script clips the intersecting triangle edges to the tyre footprint and also checks both tread shoulders. In wheel coordinates, longitudinal position is x, surface height is z and radius is R. The lowest unobstructed axle height is the maximum of `z + sqrt(R² − x²)` over the footprint. The solver checks segment endpoints and the interior stationary point on each inclined segment. Since variation across the width of each triangle is linear, these boundaries suffice for a rigid cylinder with a horizontal axle.

The reference is a plane through the pavement rim, using the local outermost crossfall and longitudinal grade. Positive differences indicate a higher required axle position. Negative values indicate lost support relative to that extended plane. All distances are metres. Range arrays report minimum, median and maximum. The loss counts report how many sampled rows first cross 10 cm or 20 cm of lost support at some offset. Rows never reaching that threshold are excluded from its offset range. The two thresholds are diagnostics, with no implication of vehicle safety.

The model omits tyre deflection, suspension, speed, bodywork, guardrails and other objects. A patch can leave the road and all fully inboard wheel poses unchanged while sharply altering support just beyond the edge. Inspect the entrances and exits separately and compare the physical and displayed surfaces. This analysis cannot certify a drive.

## Skyline example

Offline controls used the 69,960-row stage. The first two ranges exclude the provisional 1.5 m end transitions of the local patches. The right side uses existing geometry only. These measurements use the default wheel and zero yaw.

| Guide area | Collision rows | Variant | Median offset at 10 cm loss | Median support change at +32 cm |
| --- | --- | --- | ---: | ---: |
| 5597 m left | 28013–28073 | Paired research patch | +20 cm | −38.1 cm |
| 6302 m left | 31530–31595 | Paired research patch | +22 cm | −24.6 cm |
| 9947 m right | 49646–49725 | Original terrain | +16 cm | −39.1 cm |

The two candidates improved agreement with withheld channel-floor points. They also introduced deep wheel traps and abrupt provisional exits. At the north site, agreement with withheld steep-face heights worsened. The south site had too few independent flight-strip returns on the face. The right drop appears to start too close to the modelled rim, with insufficient support for a specific barrier. None of these findings authorizes a road or physics change. See [survey sources and limitations](../DATA_SOURCES.md).
