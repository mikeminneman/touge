# South bench • blade contact at 13,150 m

This is a local visual experiment. The lowered shoulder can diverge from collision by about 0.71 m. Keep the visual geometry and the thirty height corrections together. Neither is ready to drive.

## What changed

The signed variant in `.work/skyline/lab/civil-edge/bench` has index `f03a9e76…` and root manifest `9779d525…`. The control file is `582a60b7…` in the V7 proposal of the Detailed viewer. The verifier checks all 10,505 rows against the registered original and post-change digests. In tile `25_-66` only local up changes, by −4.5 to −499.3 mm at zero-based rows 7290, 7335, 9391–9413 and 9473–9477. East, north, rotations, scales, seeds, model identity, visibility ranges and all wind holds stay fixed.

The check reconstructs the extra meshes using the same browser functions as [Tufts](SKY_TUFTS.md) and [Roll](SKY_ROLL.md). The original blade option is available on the twenty skirt mats. The other options can also draw on the ten straw mats. All contacts below refer to the underlying triangle planes in ground slots 1 and 12, in the local east, north, up frame. Single points above holes or in overlapping surfaces with conflicting heights fail.

| Supplement | Bases checked | Shallowest base below trial ground | Smallest per-root maximum rise above ground |
|---|---:|---:|---:|
| Legacy blades | 4,160 | 8.00 mm | 43.07 mm |
| Broad | 3,800 | 11.53 mm | 37.44 mm |
| Fine | 1,920 | 11.53 mm | 32.55 mm |
| Rolled | 1,920 | 11.53 mm | 33.91 mm |

These counts include duplicate attachment vertices. Every moved plant retains at least one above-ground tip at rest in each applicable model. The rolled and collapsed ends share the exact basal positions. Wind does not displace the feet. The old heights on the new ground would expose 28 of the 30 Fine root groups by up to 483 mm and all twenty legacy blade groups by up to 488 mm.

Within the same plant packet, another eleven skirt mats and three straw mats reach the 331 changed source triangles when allowing their recorded radii plus 75 mm. Their heights stayed fixed, including rows 9414 and 9525. Minimum basal depth for these neighbours was 8.55 mm.

The supplementary volumes at both endpoint elevations, expanded for motion, produced zero candidate pairs against the 270,506 open road probes from the original 279,600-ray study. The test does not classify additional views exposed by lowering the bank. It also does not prove collision, final alpha coverage, shadow quality or a clear drive.

## Extended terrace

The independent second trial uses `civil-edge/terrace`, index `3aaa6a2c…`, roots `e2171d88…`. It includes original ground slot 13 and 697 changed parent ground triangles. The 39 shifts include the original thirty, six more skirt mats at rows 9315–9320, another skirt at 9440 and two straw mats at 9314 and 9322. Maximum lowering is 699.5 mm. All other registered bytes of the plant packet stay fixed.

The seated plants pass the same supplementary geometry checks. Shallowest depth is 8.00 mm across 5,616 legacy blade bases and 11.53 mm across 4,962 Broad, 2,496 Fine and 2,496 Rolled bases respectively. Each shifted plant retains a tip at least 32.5 mm above the trial ground. All sixteen nearby unchanged plants pass. Keeping the earlier root heights on the new bench would expose 36 of 39 Fine root groups by up to 666 mm. The expanded volumes still miss all 270,506 originally open road rays. The visual surface lies up to 709 mm below collision and remains preview-only.

## Repeat

Prepare the registered Detailed viewer, wind road probe files and private civil bench packet first. The procedure reads these without changing any source file.

```powershell
.work/tools/uv.exe run --frozen pytest tests/test_sky_tufts_bench.py
.work/tools/uv.exe run --frozen python -m integrations.sky_tufts_bench
.work/tools/uv.exe run --frozen python -m integrations.sky_tufts_bench --terrace
```

Results and per-variant holds are in `.work/skyline/lab/tufts/bench.json` (9a63f563…) and `terrace.json` (e7a55757…). Changed inputs require another registration and proof.
