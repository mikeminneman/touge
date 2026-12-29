# Nagao replay and the fifth utility pole

This optional companion to [Utility spans](UTILITY_SPANS.md) moves one replay camera to clear a measured run of wires. Normal `-UtilitySpans` keeps four poles and the builder's cameras. The trial places five poles and ten conductors. It leaves the road, collision, driver camera, start position, gates and pace notes alone.

## Why change the replay

Replay camera 2 (counting from zero) stood about 1 m from the withheld pole. A single check aiming at the camera's own station missed foreground obstacles earlier and later in the shot. On the baseline, a tracking ray toward the centre of the car passed through the proposed shaft around 361.5–363.8 m. The hillside also cut off the end of the shot. These are 3D centreline chord metres from the beginning of the prepared route, including the approach before the timing line.

The [reviewed plan](../routes/skyline.utility-camera.toml) keeps the 361.682 m anchor, moves that lens 7.4 m right of centre and 2.5 m above the centreline, and switches cameras at 264 and 412 m. The stock camera fields of view and zoom model remain in the builder. The trial lens is 2.454 m outside the pavement and 1.957 m above the collision terrain. All 92 other camera locations and all 93 anchors must survive placement. Replay starts use gate metres in the IR, chord metres when positioning the camera and spline metres in the builder's report. The adapter converts between these references and checks the placed results.

Two Virtual Shizuoka flights supplied nine lower shaft returns each. A robust circle fit at 1.2–5.4 m above ground gave a radius of 0.207 m and a median absolute radial residual of about 24 mm. The trial models a vertical cylinder with a 0.21 m radius, 0.08 m east and 0.08 m north of the measured cap point. The cap and all three measured wire ends lie inside that cylinder. The shaft axis remains an estimate. Wire endpoints and the original cap measurement stay unchanged. The two flights contribute 18 and 17 shaft returns at the refined location. The nearest road edge clears the pole envelope by 1.036 m in the trial. This is a model clearance, not a survey accuracy claim.

## Repeat the trial

1. In the private wrapper, use `-UtilitySpans -UtilityCameraControl $control -Package -SlimMarkers -CompactSurface` with the other established Skyline settings. Supply a verified, original automatic replay `paths.json` such as B20. The adapter checks the builder, collision, gate and camera geometry, and existing plaza hazard. It rejects authored replay controls or existing camera files in source, target or variants. Only a fresh prepared stage receives `replay/cameras.json`.
2. Keep the original pre-utility wall control. Make a fresh dry build with the replay option before deriving planting or a flank reference. Reuse those exact options and the original camera control for the dependent build. Dropping only `-UtilityCameraControl` restores the four-pole configuration. Regenerate dependent plans after switching.
3. Run `uv run --frozen pytest -q tests/test_utility_spans.py tests/test_utility_camera.py`. Verify the actual placed stage with `uv run --frozen python integrations/utility_spans.py $prepared $report --markers $markers`. Review the first two bends and the toll approach in replay.

## Limits and remaining review

An offline trial used the prepared control and a simulated placement report. The five-pole version costs 29 non-solid strips and 984 triangles, adding eight strips and 232 triangles over the four-pole version. It reuses both utility materials. A new package and in-game replay still need verification.

The check samples the three affected active camera windows from timing start, every 0.2 m or less. It tracks points 0.75 m above the road on the centre and 1.45 m either side with crossfall from the gates. It tests compact mesh surfaces, authored strips and marker boxes. Of 5,304 rays, six intersected the existing plaza hazard post near 598.4–598.8 m on the right and 601.6–602.0 m in the centre. That warning remains in the report and verified preview. Only the exact original post, unchanged shot, offset and bounded ranges are accepted. Other triangles are tested separately, even behind that post. There were no new hits. Minimum projected clearance from a tracked ray to a pole envelope was 0.844 m. The test covers sampled points, not the whole vehicle or view. Foliage, lens transitions, fine cable shimmer and the rendered image still warrant inspection.
