# Minami field comparison

Use the local [density trial](http://127.0.0.1:8711/fieldmatch.html?study=result) to switch between mature grass alone, fitted and full low cover. The [four-view test](http://127.0.0.1:8711/fieldmatch.html?study=video#clip-side) shows the failed video estimate. [Registration](http://127.0.0.1:8711/fieldmatch.html?study=video&run=video) uses one moving test image. [Model checks](http://127.0.0.1:8711/fieldmatch.html?study=models) and [photographs](http://127.0.0.1:8711/fieldmatch.html?study=photos) show the labels. The [road player](http://127.0.0.1:8711/fieldmatch.html?study=drive) loads externally only on request. Its grass comparison uses two studio renders. No road movie has entered the analysis.

## Real Minami screenshots

[Open the five stills](http://127.0.0.1:8711/fieldmatch.html?study=stills). Select a timestamp and a sample below the images. The two model views show individual classes. The agreement map shows both models detecting vegetation in green, both predicting other surfaces in blue and unknown, excluded or disputed pixels in grey. The camera credit remains visible on each original. Only the screenshot enters these counts. They do not measure land cover in metres or species accuracy.

The 20 polygons are visual spot checks selected before looking at predictions. At 36:40 the models see vegetation on 181,415 of 184,273 pixels in the left bank sample, mostly labelled trees. The vertical face becomes brown near the base by 36:44. The apparent straw mat at 36:45 has 146,550 of 159,139 pixels unclassified or disputed and no joint plant detections. Preserve the distinction between tall leafy cover, the clipped edge, the matted surface and the narrow green lip beside the drainage channel. Neither a mowing operation nor a species or height can be inferred from the labels alone.

We projected the centres of the 40 B43 red panels into all seven available Minami driver cameras. For each camera, the test considers every consecutive set of four projected centres inside the image, including potentially occluded ones. The smallest unwarped RMS gap against four visually picked centres is 225.5 px at 36:44 and 400.3 px at 36:45, both with the 11,212 m forward camera. This is a check for direct overlays only. The film's field of view, motorcycle roll, station and exact panel identities remain unknown. The comparator stays unregistered. A separate future pose fit needs independently checked landmarks, such as verified dash ends or the channel edge. The 36:49 camera faces the outside rail and has no equivalent existing studio view.

The screenshots in `data/raw/vegetation-video/minami-ride` use their displayed time as the filename, for example `3644.jpg`. See the [credits](../DATA_SOURCES.md). From the isolated environment described below, run `Invoke-VergeVision integrations.verge_vision.stills minami-review` with an unused name. View it at `fieldmatch.html?study=stills&run=minami-review`. The still importer verifies each file and never creates a mock video or assigns a synthetic timestamp. The camera check runs independently with `Invoke-VergeVision integrations.verge_vision.panel_check`.

## What the experiment establishes

The fixed B43 Minami and Nagao studios contain an unlit road, ground and grass. Hide the plants from the same camera and threshold the maximum channel change above 12 on the lossless captures. This is an approximation of visible cover. There is no native engine stencil, lighting match, full forest or ACR performance measurement. The dashboard uses JPEG copies for display and lossless masks for counts. Pixel overlap means intersection divided by union. The 32 paired bars use the 5th and 95th percentile image rows in each 60 px strip of the 1920 px image. At least 100 plant pixels are needed per bar. They describe the image silhouette, without inferring physical plant height.

The low layer has 3,395 eligible roots. Sorting by SHA-256 of each stable root ID gives nested subsets and preserves all original holds. The known target uses 2,071 low patches. We estimated a fraction from the area difference between mature-only and full passes, using a least-squares line through zero on bend, side and approach. The fit saw no target count. The new 55.9% pass verified 1,898 low patches and rendered all eight views with and without plants.

| Independent camera | No low layer | Fitted | Full |
| --- | ---: | ---: | ---: |
| lane | 1,930 | 242 | 1,803 |
| bank | 374 | 76 | 156 |
| shelf | 5,140 | 83 | 2,236 |
| recovery | 288 | 66 | 40 |
| inside | 3,933 | 21 | 408 |
| Total mismatched pixels | 11,665 | 488 | 4,643 |

This is a controlled recovery test with the same root ordering, geometry and rendering system on both sides. Full does better on recovery. Density is nonlinear in visible area. A low pixel error can coexist with the wrong density. Neither fitted fraction is a setting for the stage.

### Why video recommendations are held

The CPU baseline runs two registered SegFormer ADE20K models. Predictions below 0.5 softmax confidence and unmapped classes become unknown. Model checks count these as no detected vegetation. On 20 original Unreal views, median broad vegetation overlap is 79.3% for B0 and 57.4% for B1. The four resized, attributed road photographs test label plausibility only. Grass, bushes and tree crowns can be confused.

The clip pipeline requires agreement on presence versus absence of vegetation and excludes unknowns and ignored areas. The single-frame synthetic test decodes the frame at 0.5 s, with 3.2° roll and 86° horizontal field of view. The 19 fit and 9 check landmarks are exact synthetic correspondences projected from the studio paint. The maximum check error after alignment is 0.012 px. That tests the maths only. Agreement covers 73.34% of the region and overlap with the known plant mask on this subset is 93.35%.

The second synthetic movie uses four independently projected views and explicit keyframes, including terrain and road points. It is a test reel with cuts. Only pixels that change when the low layer switches on can vote for its density. Three fitting views suggest 97.5% for a 61% field. The separate lane check has just 142 usable pixels out of 3,707 changing. At the side camera, broad overlap is 91.9% but 13,023 of 21,293 usable changing pixels disagree with the actual target. Broad vegetation labels fill the little spaces inside the grass.

We flag fewer than 128 usable changing pixels, less than 25% usable support, or more than 10% error against a known control. These are conservative trial thresholds. All real clips require independent labels. Flagged estimates stop before automatic rerendering. The diagnostic switch applies only to synthetic trials. No command packages, installs or launches ACR.

## Run locally

Run in PowerShell from the repository root. Use a fresh shell to keep this environment separate from the main project. The existing private height, groundcover and corrected four-surface studio captures, camera records, survey and credited photo files are required to rebuild the demonstration. See [data sources](../DATA_SOURCES.md) for rights, model revisions and credits.

~~~powershell
$env:Path = "$((Resolve-Path .work/tools).Path);$env:Path"
$env:UV_PROJECT_ENVIRONMENT = Join-Path $PWD '.work/reviews/brush/vision/env'
$env:UV_PYTHON = '3.12'
uv sync --project integrations/verge_vision --frozen
function Invoke-VergeVision { uv run --project integrations/verge_vision --frozen python -m @args }
Invoke-VergeVision pytest -q integrations/verge_vision/checks.py
node --test site/fieldmatch.test.mjs
~~~

Fetch pinned ONNX weights explicitly once. Inference stays local. The studio run reads photographs and 20 pairs. Coordinate editor time with the lead before the benchmark. It uses UE 5.6.1 under the user profile, four cores, offscreen rendering and an isolated studio copy. It checks the game and editor are closed and has memory guards. The other steps do not need the editor.

~~~powershell
Invoke-VergeVision integrations.verge_vision.masks
Invoke-VergeVision integrations.verge_vision.studio pilot-new
Invoke-VergeVision integrations.verge_vision benchmark minami-new
~~~

The benchmark creates a private directory under `.work/reviews/brush/vision` and publishes only to the ignored local dashboard tree `site/generated/projects/skyline/brush/fieldmatch`. Use fresh lowercase names. Inspect `fieldmatch.html?study=result&run=minami-new-clean`, `?study=video&run=minami-new-reel` and `?study=models&run=pilot-new`. The registered runs used for the dashboard are result, audit, video and pilot respectively. The first trial ran the individual commands before the combined command was added.

## Optional continuous video

Start with a creator-supplied or otherwise authorized silent, rectilinear export. The [36:40 ride](https://www.youtube.com/watch?v=CvvTgq8tEio&t=2200s) is an approximate reach match. Seek 36:20–37:10 with known field of view and no overlays. Do not infer a time-to-station mapping from those links. A virtual pan or motorcycle roll may move the eye too far to register. An independently marked frame or another camera pass is preferable to forcing a bad match.

Put one continuous southbound shot and an adjacent JSON manifest directly in `data/raw/vegetation-video`. Split edits and stops manually. Document the actual permissions before setting the two authorization fields. Keep the media, annotation files and derived outputs private. The importer reads only video from a single local MP4, MOV or MKV at up to UHD. It never fetches the credit URL.

| Manifest field | Meaning |
| --- | --- |
| file, sha256 | Local basename with lowercase hexadecimal SHA-256 of the source |
| title, creator, license, source, scope | Original credit, license or permission, source URL and permitted uses |
| analysis, local_review | Both true only with the corresponding rights |
| frame, site, direction | `a4d5ebe7fbf8424ccc68`, Minami or Nagao, 1 for increasing timed metres |
| anchors | Increasing pairs of seconds from first presented frame and **timed** route metres, bracketing each view |
| views | One record per distinct camera and timestamp |

Each view needs a registered camera key, size as [width, height], hfov in degrees, a region polygon and optional ignore polygons in source pixels. Supply landmarks as objects with enu_m, pixel and hold. Coordinates are east, north, up metres relative to the B43 Minami studio anchor [2205, −7254, 39] in stage-local ENU. Use the corresponding studio anchor for other sites. Preserve the survey vertical reference. Pixel coordinates are [x, y] from the upper left, x right, y down. Hold is a Boolean. Use at least eight distinct well-spread fit points and four additional independent check points. A full synthetic format example lives in `.work/reviews/brush/vision/bench/camera.json`. Never transplant its correspondences or permissions.

The nearest presentation timestamp must be within 60 ms. The camera solver assumes a rectified pinhole and known field of view. It uses robust PnP, refinement, a rotation-only warp and checks on held points. Eye separation above 0.40 m, held reprojection error above 0.3% of the source width or residual warp above 7 px fails the comparison. Capture another studio view if parallax is excessive. The solver needs supplied landmarks and timed anchors. Automatic landmark identification and cut detection remain open.

~~~powershell
Invoke-VergeVision integrations.verge_vision register ride.json ride-review
Invoke-VergeVision integrations.verge_vision plan ride-fit ride-review
Invoke-VergeVision integrations.verge_vision evaluate ride-fit ride-check
~~~

Inspect `fieldmatch.html?study=video&run=ride-review` first. Registration can use a single view. Fitting requires bend, side, approach and lane from Minami. The last command holds uncalibrated real estimates. Next, mark the boundary of mown ground, grass tufts and woody cover on independently reviewed frames, explicitly excluding vehicles, distant canopy and unsupported ground. Retain Fuji, water, cable, booth, drainage and pavement holds. Each unresolved bare patch needs a reason or further inspection. Any native candidate requires a separate lead review, route and package checks, rollback source and a timed ACR drive.
