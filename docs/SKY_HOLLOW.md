# Nagao approach, optional grass review

**All new roots are inside the legacy brush.guard start reserve. This trial is a review exception. Do not merge as ordinary eligible ground. The depression and possible crossing remain unresolved.**

The control is the original V9 planting and existing sectors. The separate proposal adds 33 static, unflowered `touge_mat_skirt` grass patches on the left. All are on surveyed mixed ground. No pure grass face survived the pavement test. Leave the route, ground, colour, brush rules, other roots and approach warning untouched. Keep added tufts and wind off on these rows. This study establishes neither the cause nor the continuity of the depression.

| Timed metres | Patches | Interpretation |
| --- | ---: | --- |
| 9.69–14.41 | 13 | Short patches on approach, outside the event and gantry clearances |
| 27.18–33.04 | 16 | Supported low vegetation beyond the held station |
| 40.24–42.29 | 4 | Discontinuous edge beyond the aerial utility hold |

No evidence here licenses a continuous strip to the start line. The closest foreground in camera 0 remains open. The 10 cm study grid covers timed −7.73 to 57.00 m and only its overlap with the original −15 to 55 m hold is eligible. The omitted earlier part remains unresolved. Keep the rest of the held area in the control.

## Evidence and exclusions

Source is the existing registered FY2019 08MF7047 LP survey and matching orthophoto. Coordinates are local east, north and up in metres. Convert the raw low returns from absolute survey coordinates once at the original Skyline origin. The display terrain is unchanged. Compact JSONL uses east, absolute elevation and south for the translation, then the existing Stage IR quaternion and scales.

* Start with the local 10 cm grid, including the original screen, low-point distance, extrapolation holds and parking layer. A class 2 plane needs at least nine original ground observations across at least three sectors, nearest within 42 cm. Fit RMS must be under 9 cm and disagreement with terrain under 16 cm. Slope magnitude stays below 0.44.
* Require at least two low class 1 observations between 7.5 and 75 cm, six total low or upper observations, vegetation tone and a green centre. A second fit checks distributed ground, varied raised returns in three or four quadrants and at least three green samples of five in a cross. The historical ledger field `aerial_green_votes` is a pass flag for that majority test. These tests support low cover without identifying a species or exact mowing height.
* Retain R1 hard and soft limits, 1.48 m pavement clearance, 2.005 m reserves for events, gantry and parking, 40 m road window hulls and the aerial utility exclusion. Account for the full fitted radius. Test V9 including the optional thickets and every sector planting file. Check centre separation, trunk clearance and the previous crown allowances both before and after packing.
* The 2,377 low returns include 70 left and 2,307 right. Of the left returns 36 are over 2.7 m down. Preserve the whole station hold centred at timed 21 m plus 6.05 m either way, expanded by 1.2 times the tested radius. Preserve 4.05 m around each low point plus radius. The minimum residual station clearance is 6.055 m and the nearest low point clears the fitted patch by 4.650 m. Every new site would be rejected by the previous plan-view hull test.
* Fit the original three levels of the short skirt on the exact display TIN. The maximum plant reach above the actual surface is bounded by the highest tip relative to the local tangent plane plus the largest drop of the terrain below that plane anywhere in the circumscribed patch and 1 mm extra. Clip each terrain triangle to the footprint. The plane difference is affine, so its extrema occur at clipped corners. Reject gaps and overlaps. Repeat for the quantized mesh and check 65 contact samples per patch per representation. The highest bound is 139.061 mm, with contact depth from 29.5 to 60.8 mm.

## Swept views

The old planar approach hull plus 1.8 m spans space where a viewer may be looking well above the ground. The alternative retains its warning and the actual shelf buffers. It checks continuous 3D line segments without claiming any occlusion benefit.

The timed −16 to 56 m approach is covered by 90 adjacent drive segments, including the vertices just outside its ends. At each route vertex a circumscribed regular polygon contains a horizontal disc of radius 1.802 m. Its elevation is 0.398 m above the centreline. This covers both directions and all intermediate lateral offsets through ±1.8 m for eye heights of 0.40 m and higher, using the viewer camera convention.

Join each eye group and low-return group with a convex hull. Retain the lower-facing planes and include the vertical walls of its horizontal projection. Allowing unlimited height above this hull covers the upper edge directly above every low return, all intervening heights, and higher eyes. Each segment between interpolated endpoints therefore lies inside the protected set. A plant passes only if a supporting plane separates the entire padded upright cylinder from that set. The horizontal support is its radius times the horizontal normal length. The vertical minimum against a downward normal occurs at the top. Apply a further 251 mm both horizontally and vertically, over 2 mm lateral and 0.5 mm vertical packing allowances. No camera, return or intervening ground geometry is deleted.

Use both partitions. One comprises five-segment runs and 1.5 m cells by side, giving 1,224 tests. The other uses two-segment runs and 60 cm cells by side, giving 14,445 tests. The cells are not nested. Results can differ because different supporting planes provide conservative certificates. Any disagreement holds the candidate. The smallest positive plane slack beyond the full cushion is about 0.055 mm. Treat this as little additional margin and repeat the audit on any registration or geometry change.

The 110,503 grid samples yielded 5,489 preliminary candidates, 2,204 after the early clearance tests, 1,802 after the second local survey and 550 after the first small-envelope check. Of these, 522 passed contact, height, civil and other view tests. The second partition held 147 more. Spacing reduced the remaining 375 possibilities to 33. The historical segment, raised road and toll checks passed. The independent original lake screen reports zero new contacts across 30,116 open rays, plus 29/29 and 504/504 at the two focus views.

## Private controls

The files are under `.work/skyline/lab/hollow/trial/`. Each original placement row and the full batch and exception ledger are bound by SHA-256. These are content checks, with no claim of an identity signature or deployment authorization.

| File | SHA-256 |
| --- | --- |
| `plants.jsonl` | `9b0bbf5ab8e837f090a370f4bef38f12fc6c821da0c66dd6aff91289d225e872` |
| `exceptions.jsonl` | `b1fbc3f1c77e7dfe51cf84b52688ae000e33a6d08ce0dbec5992478b93ec733b` |
| `receipt.json` | `32e9edcbf172890a34954d8d1ad71dc364e8a78b2cec695e186ecba06b245cbc` |

Use the locked environment. The synthetic tests need no private survey files. Regeneration requires the pinned survey, ground, tree and shrub registers, sector JSONL, view controls and local terrain query tool. Existing trial files are compared before any write.

```powershell
uv run --frozen pytest -q tests/test_sky_hollow.py tests/test_growth_species_start.py
uv run --frozen python -m integrations.sky_hollow_review
uv run --frozen python -m integrations.sky_hollow_check
```

## Driver review

A fixed wind of zero and a 94° lens exposed the original approach from timed 0 through 60 m at 12 forward and 8 reverse positions. Switching back restored every pixel in all 20 cases. At 0 m all 33 patches were submitted, with 665 changed pixels. At 8 m forward there were 3,399 changes. The reverse view at 32 m changed 2,466 pixels. The depression is still clearly visible and the adjacent grass reads as short rows. The effect ends by 43 m looking forward. Keep this as an optional comparison only. The separate Nagao drainage question stays open. Survey stationing on that project differs from the connected stage clock.
