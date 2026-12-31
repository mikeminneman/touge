# Section E · North approach to Minami

This is an optional, additive viewer study on V9 `bceeb93f22d4a11d`, frame `a4d5ebe7fbf8424ccc68`. It changes no road, event, stock plant, V9 baseline or thicket option. Remove the extra packet to compare. There was no editor, ACR or frame-time test.

## Review

The 45 half-open bins cover timed 9,050 to 11,300 metres with both shoulders judged in the direction of travel. I compared the 180 individual V9 and Lab frames and another 16 in the 100 m overlaps. The Lab sweep used Broad, high sun and the main field. It predates Edge-screen. The camera at the bin start can see a different bin ahead. Each note describes the image, while each sample count belongs to its registered survey address. No footage was imported.

Local results are under `.work/skyline/lab/sectors/e/`. See `sheets/`, `review.json` for the 90 decisions, `evidence.json` for independent offset counts and `audit.json` for width warnings. This joined stage uses a timing link and width audit, with no generic section book. In the width report 35 survey review runs and one shared join cross this interval. Their union contains 5,225 proposed centres. The shared join alone includes 47 between timed 10,040.89 and 10,050.86. Conversion goes from road arc to guide to timing. Flags remain open. A road width warning does not establish bare ground or certify a plant.

| Timed reach | Field decision |
|---|---|
| 9,050–9,450 | Keep the openings and posts. Use broken low cover on the shelves. D packet 8390d882 has a minimum 1.347 m root separation and 0.626 m radial gap to E. |
| 9,450–10,150 | Favour understory on the left and irregular leaves above abrupt cuts. At 9,750 the three-dimensional test retains 18 near left roots above the road sight corridor. The plain vertical faces still need a material treatment. |
| 10,150–10,650 | Preserve the open outer ridge. Join the lower edge below the tree groups. |
| 10,650–10,950 | Keep the turnout, water views and ambiguous habitat open for review. The first 50 m has 79 new left roots beyond 8 m and none closer. Five of 90 shoulder bins received no additions, including both at 10,700. |
| 10,950–11,150 | Tie the separated dark mats into short leafy groups on the right. Verify at 11,050. |
| 11,150–11,300 | Keep the Minami inside bend clear. Of 248 near left attempts at 11,250, 107 met summit rays, 2 met water rays and 139 intersected the conservative road volumes. Fifteen farther left additions only. Coordinate the mown surface across the boundary with F. |

## Placement and proof

The generator uses registered V9 main and optional coverage, the existing three Touge mats, the project LP grid and MOE polygons. A third-metre jittered grid is fixed in survey coordinates. Seeds are within 0.45 m of an eligible, seen gap lacking low coverage in both controls. Every root has three or more local lower or middle returns, repeated support nearby, at least four ground cells in its 3 × 3 neighbourhood and under 0.265 m absolute height disagreement. The returns indicate structure and may include non-plants. The individual species, heights and patch shape are proposals.

We vary width, vertical scale, yaw and type continuously across bins with depth, slope, habitat, mowing and a staggered cluster pattern. The selection favours actual opaque hits at exposed addresses. Slopes use narrow fans oriented along the contour. The exported 5,403 original mats consist of 4,092 Leaf, 971 Skirt and 340 Straw. The pavement distance bands 0–8, 8–16 and 16–30 m contain 2,011, 1,552 and 1,840 roots. All full footprints stay inside 30 m of the centreline. Roots use local east and north metres internally. Stage IR uses local east, absolute LAS height and local south, followed by XYZW and scale in IR order.

R1 checks use rotated bounds, with a further 4 mm reserve. The closest full reach is 0.855 m from pavement. The all-LOD feet are embedded 0.0077–0.1716 m. A packed check rejected another 146 attempts on footprint or contact. The V9 simulation includes int16 rotations and half-float scales, all 26,632 parent, 1,216,033 main and 24,459 optional entries for spacing. Minimum new root separation is 0.427 m. A 1.5 mm allowance before packing keeps the tightest pair 1.89 mm over its radius-dependent spacing rule. No edits to D or F.

Of 27,038 eligible tested volumes, the strict ray rules retained 24,312. All summit intersections are excluded, including behind terrain. The independent replay kept all 30,116 open lake rays and the 29 and 504 at the left focus views. Road checks use a horizontal hull and smaller 3D volumes across the entire road with height allowances. Six raised-marker approaches were screened through 55 m. The final registration is `plants.jsonl` SHA-256 `21f21c313ee6d745fbf9035bd647942d8e915740a5a617b68590035b53953c83`. The site ledger and source pins are in `sites.npz` and `receipt.json`.

The LOD0/1/2 vertical masked hits cover 6,458 / 6,221 / 5,607 of 24,151 supported clear addresses. The same samples informed selection. Only 190 / 186 / 165 of 1,866 fully exposed addresses gain a direct hit. Those numbers are useful for placement and overstate the change a driver sees.

A separate 256 × 144 CPU raster check uses the original V9 card sets and the packed additions, selecting geometry detail by projected size. It excludes stock opaque proxies, lighting and wind. Across 1,007 neutral frames it found no additional hit in 13,994,585 pavement pixels through 40 m. In 503 interleaved frames outside the placement camera set, 417 gain visible cover with the optional thickets. The new leaves cover 23,119 of 3,703,744 visible terrain pixels, a gain of 0.62 percentage points. The peak added submission was 574 roots and 9,988 triangles. The strongest views are around timed 9,615 and 10,031 m. The improvement is local. Check `raster/proof.json` and `raster/raster.csv` and review the residual cut faces in the live preview.

## Independent bank surface option

The matched sections02 images still show long, smooth faces between the planted ledges. On the steep parts at 9,550 and 10,050 m left, median soil weights are about 0.54 and rock weights about 0.20. Standard cover falls to about 0.04 even where field strength is 0.82–0.95. This explains why just increasing the contribution of the ordinary ground tint misses these patches.

`site/sky-cutface.mjs` generates one original periodic 512 × 512 RGBA8 texture of curled blades, lance leaves, fallen stems and branching runners. Two signed slope channels supply the light response. A third encodes raised tissue and the fourth gives shadow where the tufts meet the ground. World-space projections keep leaves upright against the slope. Both use explicit mip gradients and vary their phase to interrupt repeats. The base texture is 1 MiB, approximately 1.33 MiB including ten mip levels. There are two filtered tile lookups on active fragments, in addition to field sampling. This work adds no terrain vertices, opacity tests, draw calls, colliders or roots.

Use `createCutfaceTexture(gl,10)` once and bind its handle on terrain unit 10. Restore the plant specular texture on that unit for plant draws. Insert `cutfaceShader` after the field and bank helpers. It reads the existing interpolated `shares.a`. Pass the result of both tints to `cutFace(rgb,xyz,norm,foliageSun,xyz-eye,dist,cover,pixelStep)` inside the trial half of the fields-on branch for slots 1 and 12 only. Preserve the control program. Field support, slope and rock weight control the blend. All six bank reserves fade to zero. The effect also vanishes on flat ground and by 82 m.

The CPU scope check at 982 × 552 counts eligible terrain pixels ahead of gradient fade and plant occlusion. At 9,550 L, 10,050 L and 11,350 L the weight exceeds 0.5 on 158,578, 125,655 and 66,871 samples. No close sample qualified at 11,250 L. These are possible treatment areas only. See `cut/scope.json`. Check the real shader in the viewer for repetition, contrast in shade and fine-line shimmer in motion.

## Reproduction

Run from the same registered Windows checkout with the local survey, project viewer and audit inputs present. The sampler uses the existing terrain and independently excludes the 334 reclassified apron faces through R1. The road reader compiles in the private E directory, with one CPU worker. It reads the pinned V9 files. No GPU jobs are needed. After registration, add `--viewer` to the audit command to verify the packed viewer output. Packet 4a73f58a contains all 5,403 original E records across 27 cells, 194,508 bytes decoded. All records matched including their multiplicity.

```
uv run --frozen python -m integrations.sector_e_notes
uv run --frozen python -m integrations.sector_e
uv run --frozen python -m integrations.sector_e_audit
uv run --frozen python -m integrations.sector_e_raster
uv run --frozen python -m integrations.sector_e_cutface
uv run --frozen pytest -q tests/test_sector_e.py tests/test_sector_e_cutface.py
```

## Lead's dry browser review

I compared dry frames 0 and 1 in the project lead's `.work/skyline/lab/wet3/` run. The local `cut/wet3.json` records their hashes, colour changes and the standard deviation of luminance minus its Gaussian blur (1.8 pixel sigma), measured wherever any colour channel changed by more than two levels. All twelve pairs had identical triangle, plant and draw-call counts. The captured frames are 1,002 × 564. The separate eligibility and footprint estimates above are 982 × 552.

| View | Changed pixels | Fine contrast before and after | Read |
|---|---:|---:|---|
| 7 | 24,005 | 4.05 → 4.35 | Restrained on the dark lower ledge |
| 10 | 41,550 | 1.91 → 2.69 | Bent leaves clearly visible near the bottom |
| 9,550 left | 54,233 | 2.48 → 2.76 | Smooth rock toe remains distinct |
| 10,050 left | 85,647 | 3.10 → 2.85 | Green, slightly blurred incline, needs filtering review |
| 11,350 left | 41,602 | 3.75 → 4.17 | Detail under the upper row |
| 11,600 left | 0 | — | Water-facing view. Compare right at +31° for the cut |
| 13,500 left | 982 | 5.54 → 5.79 | Small peripheral difference |

At 10,050 left the dominant tile projection has a median major axis of 6.42 texels and median anisotropy of 4.12 across 111,002 inclined samples. These estimates use the pixel derivatives and interpolated normals before plant draws. They explain a likely source of blur at an oblique angle. Frame timing and motion still require separate review.


## Optional finer filter

The first and finer studies have identical texture bytes, projection, six reserve gates and terrain slots. The original GLSL export retains SHA-256 `4e14b84f8c9025acd692471069967ef71c20abde37ec9a75e47bf4059e360034`. Append `cutfaceShaderFine` after `cutfaceShader` to use `cutFaceFine` with the same arguments. Both read `cutfaceTex` on the same terrain unit. Each draw calls only one function.

Use the distinct handle returned by `createCutfaceTexture(gl,10,true)` on the finer draw. Only this handle requests anisotropic filtering. The limit is the smaller of four and the device maximum. An unsupported device retains trilinear mip filtering. Two resident handles use approximately 2.67 MiB together. The fine lighting uses the tangent component of the relief to avoid darkening both sides of a blade. It reduces the average contact shadow as the terrain footprint grows. No change was made to plant positions, wind or surface geometry. The shader-only tests exercise the cap at 2× and 4×, no extension, default filtering, state restoration and the exact original shader digest.

## Fine and Small surface comparisons

I compared all thirteen matched 1002 × 564 bank views in `bankfine` and `bankright`. The first trial, Fine and the control kept identical triangle, plant and draw counts in these frames. The Fine option brings back blades at 10,050 L and adds definition at 5,000 R, 11,600 R and view 10. Large, repeating fans remain at view 10 and 9,800 L. Sharp polygon edges at 5,100 L are already visible in the control. The dry, flat shoulder at 5,400 R lies outside this slope treatment. Matched crops in `.work/skyline/lab/sectors/e/cut/matched{0,1}.png` run from control to first trial to Fine.

The Small option uses `cutfaceShaderSmall` after the existing exports. Call `cutFaceSmall` with the same arguments as `cutFaceFine`. It shares the Fine sampler, contact shading, original periodic texture, both projection axes and all exclusions. The neutral leaf lengths are 75.3% and 73.1% of Fine on the two planes. The coordinates vary smoothly with both lateral position and elevation, and the same local derivatives control texture filtering and relief. Two texture samples per shaded fragment remain. The four phase calculations add arithmetic. Frame cost needs a moving check.

Run `uv run --frozen python -m integrations.sector_e_cutface_spread` for the planar test in `cut/spacing.json`. On the original isolated tissue channel, shifting one nominal period gives correlations of 0.014–0.034 across both axes of the two warped planes. This is a synthetic test of exact repeats. It cannot establish how often a person will notice particular leaf shapes in the viewer. The determinant stays above 0.65 of the neutral projection across all phases. Tests cover derivative agreement, negative coordinates, boundaries, discontinuity detection and exact previous shader hashes.
