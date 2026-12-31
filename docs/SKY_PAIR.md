# Two more passes through the same 544 cameras

The local [skyline gallery](http://127.0.0.1:8711/sky-review.html) keeps its original captures. Ridge drive and Moving storm have their own optional `sky-pair` directory. Each pair covers the two shoulders every 50 timed metres from 0 through 13,550 m. The road ends at 13,596.883 m. The cameras are 1.4 m up, 1.45 m left of centre, yawed 31° left or right and pitched 7° down, with a 94° horizontal field of view. Each JPEG is 982 × 552 pixels.

## Rebuild from complete private sweeps

The local builder uses the original gallery and its Tour and Storm reports, both new `report.json` files, their JPEGs and the registered scene data. Run from the checkout. The script reads existing captures offline. A smoke sample or an unfinished progress report cannot publish.

```powershell
uv run --frozen python -m scripts.sky_pair --ridge ridge01gallery --rainy rainy01gallery --rainy-rerun rainy03gallery
uv run --frozen pytest -q tests/test_sky_pair.py tests/test_sky_review.py
```

| New capture | Clock | SHA-256 of UTF-8 settings without the leading question mark |
|---|---:|---|
| Ridge drive | 7 s | `f6ea31584c1eea8747c34f5aed3850844d504fa6e57eb76cccc66bb13d14b392` |
| Moving storm | 10 s | `eba1f1c191a6cc90c0c0992acfbf5a04eb9957c5621d8225a31773f5e4f90349` |

The checks follow each camera by distance and side even if a sweep visits them in another order. They compare both V9 originals to the archived Tour and Storm controls at that address. These two earlier passes share all 544 control images. Only 20 of those match the first lighting study byte for byte. Reusing that first study for this comparison would silently swap 524 references.

### Repeated exposure at 1,300 m right

The first storm run had one different V9 image. At 1,300 m right, 52 pixels in a single 8 × 8 JPEG block differed by at most four levels out of 255. The full repeat matched the archived control there, with identical storm image bytes at that address. It had different controls at 5,600 and 8,950 m left, so those two pairs remain from the first pass.

Both images at 1,300 m right come from the full repeat. The builder requires those exact two reports, browser version, complete source digests, settings, poses and submitted draw counts. It checks every JPEG, including the unselected ones. The only permitted substitution is that single whole pair if the primary control fails and the repeat matches exactly. All 544 published storm controls must still match their archived references byte for byte. The add-on index records the file, both report hashes and all four image hashes in `rerun`. Keeping both complete captures makes this decision auditable.

The complete storm captures are not pixel deterministic. Across the two sets of 544 decoded JPEGs, 148,911 of 294,882,816 storm pixels differed in at least one channel (0.0505%). The largest channel difference was 8/255 at 8,150 m left. The frame with the most changed pixels was 12,500 m right, with 2,659. The controls differed in 143 pixels across the three addresses above. Compression can amplify small input differences. These comparisons cannot isolate the original renderer's numerical error.

The published add-on index digest is `b0937b659576584c322a4943b0b1615cbf5e072a9f2220ee0cd8490331c70b49`. The [daylight and storm comparison at the repeated camera](http://127.0.0.1:8711/sky-review.html?pass=latest#1300-R) shares the same poses as [Ridge drive against V9](http://127.0.0.1:8711/sky-review.html?pass=ridge#1300-R) and [Moving storm against V9](http://127.0.0.1:8711/sky-review.html?pass=rainy#1300-R).

The two new reports must agree with the archived guide position and submitted grass, shrub and tree counts in both cohorts, including additions, crest and extended trees. The new pair must also agree on submitted tufts, rolled clumps and branches. Plant counts describe submitted instances. They do not prove identical visibility through wet glass, fog, masking or terrain. The two phase settings freeze a single instant in each weather preset. Wind, light and water can all differ.

The builder checks registered data hashes, the recorded viewer sources common to both sweeps, camera settings, actual JPEG dimensions and file digests. New images have content-addressed names. The final operation atomically replaces only the add-on index. A failed check leaves the original index and any previous add-on index intact. Keep all reports, packets, photographs and generated directories private. The synthetic tests need none of them.
