# Skyline terrain and Lake Ashi · 4.VQ.025–028

[Cutbanks and the original drive](http://127.0.0.1:8711/cutbank.html#34) · [Deep Blue at Lake Ashi](http://127.0.0.1:8711/ashi.html?view=south&tone=deep) · [Left overlook](http://127.0.0.1:8711/ashi.html?view=bank&tone=deep)

The next build has three independent visual options. The selected water is **Deep Blue**. Test it with both the smoother rock boundary and the stony soil. The baseline stays available with all three options off. The project lead owns the caller and build. The trials do not alter the driving surface, hand-placed scenery, masonry, asphalt or vegetation.

## Why the banks have teeth

White line centres in morning drive frames 11, 12 and 34 give estimated bonnet poses. They leave median image residuals of 0.27, 0.24 and 0.39 pixels. The bank itself was excluded from fitting. At these poses the projected 55° material transition overlapped 85.7%, 75.6% and 81.4% of the union of the predicted and pale regions. Predictions at 50° and 60° had lower overlap. All sampled ground edges met adjoining terrain, road or paint. Other folds can persist where the measured ground itself is angular.

The solver interpolates the rock crossing on each welded edge once. Two simultaneous passes move it towards the adjacent contour, damping the step by using 55% of the projected displacement. Travel is limited to 35% of that edge and 24.9 cm, reserving 1 mm for rounding. Ties, open ends, ambiguous connections and edges meeting the 35° grass boundary are held. The shared fraction drives position, UV and normal on the original triangle. No original vertex moves. Additional passes brought back sharp corners on the second bank.

| Guide window | Retained segments | Turns sharper than 60° before | After | Rock area before → after |
|---|---:|---:|---:|---:|
| 1,194–1,250 m left | 370 | 72 | 9 | 94.51 → 95.80 m² |
| 6,653–6,683 m left | 135 | 53 | 8 | 67.02 → 67.29 m² |
| Entire display ground including those banks | 14,959 | 4,015 | 690 | 9,010.46 → 8,985.71 m² |

The bend angle measures the outline in 3D. The 55° threshold classifies slope. The two banks have the same 467 eligible turns before and after. A turn needs two segments longer than 5 mm. Across the full route 13,665 turns met this condition before smoothing and 13,664 afterwards. The display replay uses welded local east, north, up in metres. The independent C# solver uses centimetres and agreed within 0.286 mm over 17,415 candidate intersections, including fixed ties. Reversing the face order and winding produced identical C# fractions. The largest observed displacement was 24.911 cm. Reclassification from the archive approximates native cutting.

The dark diagram illustrates a contrast target. The export trial uses the existing stony soil component at the original 4 m repeat. This affects the rock class throughout Skyline, including verges. The control has 31,891 ground rock triangles and 6,292 rock verge triangles. No new texture or material slot is requested for the banks. The actual shader and native triangle counts require review after export.

## Why Deep Blue

For bright conditions compare Batholith’s [western panorama](https://commons.wikimedia.org/wiki/File:Hakone_volcano_20101204_a.jpg) and [northern shore](https://commons.wikimedia.org/wiki/File:Lake_Ashi_and_Hakone_volcano_20101204.jpg), 4 December 2010, public domain. Cloud reflections vary considerably in [Ashinoko Skyline 02](https://commons.wikimedia.org/wiki/File:Ashinoko_Skyline_02.jpg) and [Kojiri Pass](https://commons.wikimedia.org/wiki/File:Lake_Ashi_from_Kojiri_Pass_01.jpg) by Σ64, 12 September 2012, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/).

On 960 px wide reference previews, open-water patches gave approximate luma ranges of 89–117 in the sunny panorama and 68–72 in the northern view. In the 2012 views, reflections reached about 210. Build 43 morning frame 59 had three open-water samples around 131–141. These values use weighted sRGB channels on a 0–255 scale. Exposure, sky, position and season differ. They support testing a darker blue without predicting a single correct screen value. The photographs supplied no texture pixels.

| Texture | Mean decoded luma | Use |
|---|---:|---|
| Build 43 | 87.08 | Original control |
| Slate | 57.75 | Lighter comparison |
| Deep Blue | 43.06 | Selected for the next build |

These are base texture values before lighting and haze. Each texture uses 43,832 bytes, 256 × 256 BC1 with nine mip levels. The wind pattern, 96 m repeat, 723 m lake elevation in the existing stage datum, 306 strips, 1,224 triangles and material binding stay fixed. Only one texture is bound. The original lake outline comes from [OpenStreetMap contributors](https://www.openstreetmap.org/relation/10349338), ODbL. See [data sources](../DATA_SOURCES.md) for the original survey and terrain credits.

The vegetation artist checked both final v5 alternatives. All 30,116 open rays survived at 1,346 poses. The two left-facing views at yaw −101° retained 29 of 29 and 504 of 504 rays at guide 11,691 and 13,793 m. This checks visibility against padded plant envelopes. It cannot predict separation between a shadowed shore and dark water.

## Reproduction and acceptance

Run at the project root with the private Build 43 archive, registered ride path and pinned local BC1 codec. Keep the survey, generated review assets, original frames and all game files private.

```powershell
.work/tools/uv.exe run --offline --frozen python -m scripts.review_cutbank
.work/tools/uv.exe run --offline --frozen python -m scripts.review_lake_finish
.work/tools/uv.exe run --offline --frozen python -m pytest -q tests/test_cutbank_edge.py tests/test_visual_cutbank.py tests/test_visual_lake.py
node --test site/ashi.test.mjs
```

For a fresh disposable build use the following independently.

* Read the Build 43 native-ground configuration and report. Merge only the result of `visual_cutbank.stage_override(raw_bytes, native_ground)` into the new settings. Run `verify_generated` on the regenerated file.
* Apply `cutbank_edge.adapt(text)` once to the private copy of NativeGround.Borders.cs. The helper lives in integrations/CutbankEdge.cs. Keep the standard 35° and 55° classes.
* Run `visual_lake.write_tile(output_dir, prepared=prepared)` in the new job and `visual_lake.adapt(text)` once on its Visuals.Strips.cs. Require `visual_lake.verify(visual, prepared=prepared)` including the original material, matching placement and `deep` receipt. The selected DDS SHA-256 is `ca39d52713283e3097a805ceaad1794d1ad61ac738f37f6121f1ebd06191894b`.

For 4.VQ.028 compare matched dry and overcast views on both cutbanks and near the two lake windows. Check for thin seams, residual ground folds, unexpected verge darkening and loss of shoreline contrast. Recheck wheel and display geometry, native material and triangle counts, package size and frame timing before adoption. The browser images and standalone solver tests are offline evidence only.
