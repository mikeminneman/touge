# Shakushi understory review

This optional local study covers the timed interval from 4,500 m up to 6,800 m. It adds only plants, leaving the terrain, collision, lighting, manual corrections and earlier V9 placements unchanged. The wind test uses all existing authoring options. The camera test uses the original card geometry in still air. No game or package is involved.

## Where to look

- Start at 5,786 m, looking ahead. Most new cover enters on the upper left as the driver approaches 5,800 m. Check the lip against the existing trees.
- At 4,550 and 4,600 m look right under the ridge. A strip of sky remains below the distant terrain in both input views. This needs a terrain review.
- At 4,700–4,800 m keep the paved approach and overlook open. The only two proposed clumps in this interval sit on the right bank at 4,793.8 and 4,798.9 m. Their centres are 5.58 and 4.68 m from the closest mapped pavement.
- At 5,050–5,150 m look left for exposed soil and sharp changes in the road lines. The left 5,050 m bin still has 154 of 746 eligible addresses with no projected custom foliage in any forward view. Retain the paint review and the bank material study separately.
- At 5,550 m the left face still looks sparse. Six small patches with repeated low returns passed in the 50 m bin. A taller hedge would conflict with the original sightline guard in much of this window.
- At 6,150 m and 6,650–6,800 m compare exposed gaps among the upper trees. The left rock and bank holds remain active. No continuous hedge was inferred from canopy alone.

The review ledger contains 92 individual notes, one per side of all 46 timed 50 m bins. A reviewer read 184 paired images from the V9 and Lab sweeps. These compare the earlier planting in both renderers. The views are at lateral −1.45 m, eye height 1.4 m, yaw ±31°, pitch −7° and 94° field of view. They are evidence of the original preview. They do not show the new plants. The separate CPU replay below assesses the proposed change.

## What changed

The study adds 1,865 pivots in 1,788 distinct 1 m² survey cells. Of those pivots 1,391 lie on the left and 474 on the right. Most of them, 1,566, are at least 16 m from the pavement. The inner group has 29 between 1 and 4 m, 75 between 4 and 8 m, and 195 between 8 and 16 m. There are none in the first metre. These distances refer to the nearest mapped pavement, including turnouts. The camera bands use the original lateral survey address from the road edge.

| Visual interpretation | Count |
| --- | ---: |
| Coppice | 1,041 |
| Bamboo | 104 |
| Leafy mats | 582 |
| Low grass cover | 123 |
| Cut grass | 15 |

The study uses the existing Virtual Shizuoka FY2019 airborne LP and Ministry of the Environment vegetation records. Preserve the original credits in [DATA_SOURCES.md](../DATA_SOURCES.md). The raw sheets, survey grids, transforms, camera data and images remain private. Class 1 returns include objects other than vegetation. A broad habitat label and repeat returns can support a plausible height and form. The exact species, plant counts, stems and orientations are proposals.

Local coordinates are east, north and up in metres, relative to the existing Skyline origin at 43,072.8238889594 east, −82,134.17447920142 north and 907.9273217012517 m up. Horizontal coordinates use EPSG:6676. Heights retain the source LAS vertical reference. JSONL uses local east, absolute LAS height, local south, Stage IR rotation, scale, radius, height, layer and role after the stable identity and template. The visual and physical queries both convert to relative ENU. A negative test catches an extra or omitted vertical origin shift.

## Generation and guards

1. Read signed packed Detailed ground, original and V7 strict vegetation, V9 supplement, both view masks, independent physical ground, civil limits and the route clock. Retain only known survey addresses visible from both comparison cases with a gap in at least one existing measure. Offset each pivot by at most 19 cm per axis using continuous world coordinates, then recompute the actual station and side. Include a root at the start and exclude a root at the end of each sector.
2. Reject old root conflicts, unresolved terrain, existing holds and unknown habitats. Require the physical and display elevations at each pivot to agree within 15 cm and the direct LP soil plane to agree with display ground within 25 cm. Of 38,749 initial addresses, 11,715 had space, 11,691 passed the civil shortlist, 10,785 passed local survey checks and 10,009 passed physical contact screening.
3. Reopen eleven verified LP sheets one at a time. Use only the sheet owning each projected metre. Compare every return to its fitted local ground plane, require three class 2 hits, soil RMS below 15 cm and absolute bias below 10 cm. Keep the third highest maximum from 16 distinct 25 cm squares in each 1 m cell. Test 0.15–0.80 m, 0.80–2.25 m, 0.80–4 m and 4–45 m separately, lower bound inclusive. Restrict shrub height using the 0.80–2.25 m band so canopy points cannot authorize a new hedge. A short second pass needs an independent lower signal.
4. Fit every authored foot to the packed surface. Reserve the union of all three detail levels and all current Edge, Broad and Bamboo alternatives. Keep a 22 mm radial and vertical margin, including quantisation headroom. Require each result inside its supported height, original cut exclusions, the unmodified R1 hard and soft limits, clear space beside older roots and all original summit and lake tests. No terrain-occlusion exemption applies. Keep the first accepted plants when fitting smaller ones.
5. Space new roots by at least 33 cm and 60% of summed radii. Against earlier low growth require 33 cm and half the summed radii plus 12.5 mm with a separate quantisation allowance. Mature trees retain a 68 cm trunk exclusion and additional radius-dependent separation. Test peer seams by planar distance to every candidate within 6 m rather than pairing stations by number.

The main pass tested 5,698 supported shapes, passed 5,032 at contact and 5,000 through civil controls. It withheld 430 on Fuji and 151 on Lake Ashi. Spacing left 1,687. The lower pass tested 493 alternatives, retained 482 after contact and civil checks, withheld 160 on Fuji and 121 on Lake Ashi, then added 178 after spacing. These rejection counts are attempts. A site rejected for a large form may qualify independently for low growth.

## Independent readback

The minimum clearances after accounting for full envelopes were 0.164 m to hard and 0.152 m to soft constraints and 1.569 m to pavement. The nearest earlier pivot was 0.330 m away, the nearest new pair 0.376 m. The adjacent D option at `8390d882…` passed with a closest pair at 0.882 m. Recheck seams whenever either file changes.

Across 147,840 raw and quantised foot checks, feet ranged from 13.8 to 319.5 mm below the visual surface, including the uphill side of sloping shrub bases. Maximum bank angle was 48.45°. Worst centre differences reached 0.150 m to physical ground and 0.250 m to the LP plane when rounded. These tolerances apply only to visual planting. The protected-volume checks preserved 69,960 Fuji segments, 30,116 lake sweep rays, 29 and 504 opening rays and 270,506 previously clear road lines. Each original Fuji diameter guard was also retained. The independent wind check evaluated 447,808 standard and 1,039,660 alternate corners with the [wind envelope](SKY_WIND.md).

For each baseline the registered 256 × 144 forward camera included 460 in-sector frames and 50 overlap frames, a 1.33 m centred eye and every fifth original guide station. The fixed denominator below counts sightline-eligible survey addresses visible from at least one sampled camera. Each pair counts addresses that never show an opaque custom card in front of that sample. An address can still show bare soil from other angles. Stock tree boxes are excluded from this projection. Depth bands may overlap across different views.

| Timed window | Eligible addresses | Strict before → after | V9 with supplement before → after |
| --- | ---: | ---: | ---: |
| Whole section | 113,043 | 4,355 → 2,196 | 4,113 → 1,987 |
| Left, 16–32 m from road edge | 23,838 | 3,265 → 1,176 | 3,209 → 1,150 |
| Within 25 m of camera | 46,761 | 2,195 → 2,174 | 2,013 → 1,992 |

For all 142,067 visible addresses including held ground, the corresponding strict count fell from 16,147 to 13,389. The stricter condition of unmasked ground visible from **any** frame fell only from 59,614 to 57,753. Eligible addresses alone went from 35,140 to 33,571 under that condition. A total of 283 of 460 frames gained custom foliage pixels. No previously clear pavement pixel was hidden in either comparison at the sampled resolution. Different eyes, lighting, wind, the live renderer and unsampled positions need separate review. The same station grid informed site selection and scoring, so this comparison measures change at known sample positions. The earlier board atlas groups whole 10 m intervals by midpoint. This replay clips individual timed addresses, so boundary counts differ slightly.

## Private replay

Use the registered [growth audit](GROWTH_AUDIT.md), V9 compact preview, original lab sweeps and their report, registered [wind rays](SKY_WIND.md), vegetation map and eleven local LP archives. Keep the original study and new outputs in separate directories. Run from the checkout root with the frozen environment and local .NET 10 SDK.

```powershell
$env:OPENBLAS_NUM_THREADS = "1"
$env:MKL_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
.work/tools/uv.exe run --frozen python -m integrations.sector_c_review
.work/tools/uv.exe run --frozen python -m integrations.sector_c_sites
.work/tools/uv.exe run --frozen python -m integrations.sector_c_returns
.work/tools/uv.exe run --frozen python -m integrations.sector_c
.work/tools/uv.exe run --frozen python -m integrations.sector_c_check
.work/tools/uv.exe run --frozen pytest -q tests/test_sector_c.py
```

The commands write only under `.work/skyline/lab/sectors/c/` for the study. `review.json` is the paired ledger, `review-evidence.json` holds the previous atlas values and `prospects.json` and `returns.json` retain input registrations. The revision folder holds the instrumented camera, contact results and obstruction logs. The final step rechecks available B and D files, preserving prior seam results in the original receipt. Missing peer files require a later joint check. The exact section stream is `plants.jsonl` with SHA-256 `255751bfc252c006f841fc1cf004132d3ffcadb536a55a15fa1ece0db7667740`. Review `receipt.json`, `verification.json` and `camera.json` together. Only the exact screened stream passes the handoff check. A new road requires fresh source registrations, section limits, imagery, regional habitats, support bands and clearances.
