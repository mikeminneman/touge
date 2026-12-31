# Rounded blades at driver height

The [Fine grass study](SKY_TUFTS.md) puts a single crease near the high point of each blade. A side view can make those creases look like rows of elbows. The **Rolled** preview spreads each large turn across two or three shorter sections. Roots, tips, attached leaflets and the distance limit remain in place. The original Fine version is still available for comparison.

Compare [Swept](http://127.0.0.1:8711/growth.html?ref=v9&mode=after&fineTufts=1&feather=2&m=4800&yaw=-31&pitch=-7&fov=94) and [Rolled](http://127.0.0.1:8711/growth.html?ref=v9&mode=after&roll=1&feather=2&m=4800&yaw=-31&pitch=-7&fov=94) at 4,800 m with [soft ground edges](SKY_FEATHER.md) in both versions. At 4,850 and 7,150 m look at the taller blades on the bank. At 5,250 m only seven simulated ground samples changed from bare to planted in either version. Thin spots at this location need separate attention.

## Shape and transition

Each main blade retains the two vertices of its basal chord. The new sections begin and end the same distance along both sides of the original joint. Short bends have two equal turns in model space. For a large bend through angle A, the intermediate pair uses a fraction 1 / (1 + 2 cos(A / 3)) of each offset to give three equal turns. Small side leaves share the actual middle pair. The shader applies the offsets in unscaled model metres before the plant transform and the existing wind limit.

The offset has full strength through 6 m and falls smoothly to zero at 10 m. At zero every extra joint pair coincides exactly with its original pair, including both UV components and brightness. The remaining triangles equal the Fine mesh in the same order. After a 1 cm numerical buffer, the renderer uses the original lower triangle count. Each root appears once. The same signed V7 wind holds, eleven additional blade holds and individual distance fades apply throughout.

Triangle orientation was checked over the entire transition. For a linearly moving triangle, its oriented area vector is quadratic. Project its three Bernstein coefficients onto the final face normal. A nonnegative first coefficient and positive remaining two keep the projection positive for every nonzero weight. Only deliberate collapsed joints may have a zero first coefficient. Both endpoint meshes also fit the same convex plant volume with the full wind allowance. This geometric continuity check covers the still mesh. It does not certify the absence of temporal aliasing or self-intersection in an animated frame.

## Measured tradeoffs

The bend check measures the largest successive centre-line turn of each main shoot, after its own nonuniform scale, at full strength without wind. The signed V7 proposal includes 984,595 eligible roots and 27,563,624 such shoots. The count reaching 60° drops from 16,667,782 to 183,210. The count reaching 90° drops from 1,654,448 to 29,253. Extreme compression still produces some conspicuous bends.

| Model | Fine triangles | Rolled triangles | Fine turn p95 | Rolled turn p95 |
|---|---:|---:|---:|---:|
| Skirt | 96 | 168 | 78.0° | 43.3° |
| Leaf | 132 | 180 | 87.1° | 30.0° |
| Straw | 96 | 174 | 76.8° | 38.8° |
| Low cover | 120 | 280 | 95.6° | 33.8° |
| Cut silvergrass | 120 | 276 | 102.9° | 41.3° |

All 3,938,380 basal positions reproduce Fine and are at least 8.50 mm below registered visual terrain. Minimum local hull reserve after wind is 10.91 mm before scale. The 270,506 original open road probes yield 1,550 possible plant and ray pairs within the Fine fade. None reach a candidate root within 10.02 m. The original Fine triangle checks passed for the entire set. A synthetic regression test exercises an intermediate moving-triangle road intersection even though the close tier has no such candidates on this registration.

### Camera evidence

The CPU replay uses the [Feather camera inputs](SKY_FEATHER.md) in 816 fixed 640 × 360 views with no wind. It counts private visual terrain within 22 m that remains exposed after original foliage at the half-coverage threshold. Of 20,919,339 exposed ground samples, Fine covers 463,527 and Rolled covers 451,691. The latter gains 48,934 and loses 60,770, a net reduction of 2.55% relative to Fine. The largest difference is at 4,800 m looking left, with 1,395 losses and 1,335 gains. No new open road samples were masked at the original, half-coverage or Feather thresholds, including faint tufts and blades behind other tufts.

Of 302,463 root appearances, 81,322 were submitted at close range. The additional triangle count in paired frames was 8,992 at the median, 16,740 at p95 and 23,928 at maximum. The tier can add one draw per species, up to five draws. These are CPU estimates using the registered camera frustum and instance radii. They do not measure GPU cost, perceived quality at speed or an in-game run. The measured terrain, physical surfaces, mark extents, manual overrides and original placement warnings are unchanged.

### Hardware review

**Prefer Rolled in close-ups.** All 15 paired views from `roll1` and five repeat views from `roll1b` kept the same plant and tuft counts. The conspicuous green blades beside the 4,800 and 4,850 m banks follow a visibly softer arc in both sets. A smaller improvement repeats at 5,700, 5,750 and 7,150 m. The large rigid dark fans nearby remain, and some brighter clumps still repeat. At 5,250 and 11,250 m only 556 and 72 pixels changed by at least eight 8-bit levels in any channel.

Across the first 15 matched views at 1,002 × 564, 131,587 pixels changed by at least eight levels and 8,954 by at least 32. The five repeats recorded 91,374 and 6,557 respectively. The first set adds 2–5 draws and a median 13,758 triangles. Its peak of 23,928 extra triangles was at 4,800 m, matching the CPU replay. These are selected views with many nearby plants. The full route sweep above provides a better measure of typical geometry counts. The captures are stills and cannot verify handoff under motion.

## Reproduce the checks

The independent model and synthetic tests use the repository's own procedural shapes. For the full proofs first prepare the private Fine inputs as described in [Sky tufts](SKY_TUFTS.md). All positions share that study's visual frame and vertical reference. The camera comparison checks the archived Fine geometry and signed instance stream before rendering.

```powershell
.work/tools/uv.exe run --frozen pytest tests/test_sky_roll.py
node --test site/sky-roll.test.mjs
.work/tools/uv.exe run --frozen python -m integrations.sky_roll
.work/tools/uv.exe run --frozen python -m integrations.sky_roll_view
```

Receipts stay in `.work/skyline/lab/roll`. Geometry and clearance are in `proof.json` (5f42990a…), paired measurements in `views/frames.csv` (37bcbffa…) and any road hits in `views/contacts.csv` (996d418e…, header only). A different blade profile, stem list, camera registration or surface needs a fresh proof.
