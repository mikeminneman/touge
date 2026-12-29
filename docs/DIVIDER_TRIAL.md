# Try a different position for a divider

This is an opt-in local browser study. No files in the archived scene, game,
builder, surveys or collision surface change. A new road needs its own
departure register and check of the proxy geometry before this example applies.

## Reproduce the study

1. Retain the approved survey inputs, the Skyline mesh and road arrays, and
   the matching [archived stage](STAGE_RECIPE.md). This study was first checked
   on the Build 38 archive. The dataset and flight-level checks are in the
   [survey review](DEPARTURE.md). Run these commands from the project root.
   Choose a new output name for the first command if the file exists.

   ```powershell
   uv run --offline --frozen python scripts/review_median.py routes/skyline.departure.toml --output .work/skyline/departure.json
   uv run --offline --frozen python scripts/divider_trial.py .work/skyline/departure.json --archive 38
   ```

2. Open [the Hakone exit at 764 m](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&map=0&vs=38&m=764&yaw=20&pitch=-6&study=divider).
   Uncheck **Surveyed alignment** for the original view with its generic
   striped post. Toggle back while approaching the bend. The proposal omits
   the marker because its location is tied to the old geometry. The airborne
   returns suggest other objects, but their identities are unresolved.
3. Inspect the [possible break at 789 m](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&map=0&vs=38&m=789&view=high&pitch=-84&study=divider).
   Keep 788–791 m open. The display width of 52 cm is a conservative central
   treatment of a wider raised feature. Check the individual flight estimates
   at 780.5 and 781 m. The two warnings concern millimetre-scale excursions
   beyond a single estimated edge. They give no such precision to the survey.
4. Use **Copy link** to preserve both the camera and the comparison. For an
   ordinary archived view, omit `study=divider`. A later build requires its
   own review and archive number. The optional aerial and cross-section page
   is a separate local evidence exhibit.

## How the comparison works

The generator previously placed a standard kerb 30 cm outside the conservative
right edge. At 772 m its centre misses the surveyed rise by about 3.68 m. It
approaches the real strip as the apron narrows. Moving the entire upright
mesh would add height where the terrain already rises. The
[clearance analysis](HAKONE_CLEARANCE.md) evaluates the through path separately.

- Recreate the registered survey fit and require an exact match to its JSON,
  including the per-flight support, warning stations and source hashes.
- Rebuild the original proxy using the prepared terrain coordinates. Match
  every corner in both directions before hiding the 800 original kerb
  triangles and the 40 triangles of its two marker components. Ambiguous or
  shared corners stop the comparison.
- Clip each strip to the terrain triangles already in the browser archive.
  Use their own elevations, preserve adjoining paving and test every projected
  footprint against the road, line paint and approach markings. Check the
  union for missing or duplicate coverage, then repeat the clearance and
  plane checks at binary32 precision.
- Bind the local study to the archive index, touched mesh buffers and overlay
  with SHA-256. The viewer verifies source bytes before its normal paint UV
  adjustment. Display the new material using a small depth bias. This leaves
  the supporting terrain intact. Costs in the normal viewer remain those of
  the unmodified archive.

On Build 38, 2,117 ground faces support 3,144 new overlay triangles. The
proposal covers 39.64 m² of a 39.75 m² footprint. The other 0.104 m² of
existing apron remains visible. The closest projected road or marking is
35.45 cm away. Small differences from the station-only minimum follow from
checking the entire triangle boundaries. The largest rounded vertex-to-plane
residual is 0.007 mm. That value describes mesh arithmetic only.

The study leaves existing material exclusions visible where the old kerb
prevented paving. It cannot establish true width at the hatch marks, true
kerb height, sign identity or the response of a tyre striking the median.
The [left toll island](EXIT_KERB.md) has a separate ground-intersection issue.
Any game version would need integrated material and surface review, deliberate
treatment of the previous exclusions and marker, UV and edge checks, a paired
private package comparison and a drive.

## Compare the old paving exclusions

For Build 38 only, run the independent [proxy audit](PROXY.md) using the
same fit. Supply its output to the viewer export. The B38 surface, guide,
flight review and exact ordered corner digests are required.

```powershell
uv run --frozen python -m scripts.review_proxy $prepared --fit .work/skyline/departure.json --output .work/skyline/proxy-audit.json
uv run --frozen python scripts/divider_trial.py .work/skyline/departure.json --archive 38 --proxy .work/skyline/proxy-audit.json
```

Open [the trimmed comparison](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&map=0&vs=38&m=764&yaw=20&pitch=-6&study=divider&paving=clip).
The **Apron** selector applies only when the old divider is hidden.

| Option | Action | Visible area added |
| --- | --- | ---: |
| Original surface | Keep all old exclusions | 0 |
| Exclude 13 whole faces | Preserve a grass triangle wherever the two road edges differ | 16.47 m² |
| Include 13 disputed faces | Show the full material proposal, including 0.007804 m² over the collision edge in plan | 21.83 m² |
| Trim to both road edges | Retain the 306 clear faces and clip the 13 other faces against both boundaries | 21.81 m² |

The material comparison reuses the visual apron on existing support. The
trimmed overlay adds 78 small triangles on the disputed faces in the viewer.
A 0.1 mm numerical inset keeps the rounded vertices inside their footprint.
Their final polygons must be disjoint from both road outlines. The selected
coverage changes by 0.01171 m² from the full candidate. The old ground stays
under every alternative. This is a check of numerical fit. Geographic
uncertainty is far larger.

The lab preserves restrictions on raised surfaces, the split between lanes,
existing paint, other obstacles and unsupported samples. The green strip
around the new proposal therefore remains partly visible. No option
changes the collision mesh. Recheck orthophoto alignment
and the exit hatching before a separate export trial.
