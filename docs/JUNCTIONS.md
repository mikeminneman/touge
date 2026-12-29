# Joining Hakone and Ashinoko Skylines

The `skyline` project follows one southbound path from Nagao to Hakone Pass. The [guide and six surveys](SKYLINE_ROUTE.md) use the plural name `skylines`. The 14,006.40 m guide, 13,996.76 m exported road and 13,596.88 m timed stage measure different paths or intervals. Timing excludes about 250 m of approach and 150 m of runoff.

## Rebuild and inspect

From the repository root, follow [survey setup](SKYLINE_ROUTE.md#rebuild-locally) through the six section builds and aerial strip. Refresh any edited section first. The join checks guide identity, survey receipts and road frames, then crops full-resolution Virtual Shizuoka ground returns around the joins.

```powershell
uv run --frozen touge plan --project skyline
uv run --frozen touge generate --project skyline --site
uv run --frozen touge validate --project skyline
uv run --frozen python scripts/serve.py
```

Compare the [local ride](http://127.0.0.1:8711/pass.html?project=skyline&view=high) with the [aerial strip](http://127.0.0.1:8711/skylines.html?m=750). Use `--view-only` to refresh the ride from an existing fit. Review `data/processed/skyline/report.json` for transition support, flags, grid steps, sheet crossings and open interior edges. The ride simplifies the mesh. The collision export lives in `build/skyline/stage`.

## Make a correction

* Edit [lane anchors](../routes/skylines.lanes.toml) for Nagao, Hakone toll, Kojiri, Hakone Pass toll or the final junction. Each row gives guide distance from Nagao, signed offset toward the left, right extent and left extent from the shifted path. Use projected metres in JGD2011 / Japan Plane Rectangular CS VIII (EPSG:6676). Keep the LAS height datum. Record the evidence with each lane.
* Check complete coverage against the [section manifest](../routes/skylines.stages.toml). The generator refits elevation, bank and crown near each connector and the shared rows at 7,900 and 10,300 m. The [20 m transitions](../routes/skyline.toml) preserve the surrounding survey fits. One continuous vertex grid replaces the separate section meshes.
* Review the [plaza layout](../routes/skyline.plazas.toml) against changed lanes before refreshing its guide and lane SHA-256 hashes. Gate canopies, booths and divider islands are non-colliding visual approximations. The builder checks side and overhead clearance. Only the through lane is reconstructed. Other toll lanes, turn pockets and side roads remain outside the driving surface.
* Keep scenery corrections in route overrides. The join transfers observations by guide station and rechecks placement. Gutter traces remain review evidence without dedicated channel collision.

Both roofs obscure ground. Heights at guide 743.5–755.5 m and 12,936.5–12,943 m use interpolation. Keep warnings visible. The first fit flagged 91.2% of stations for review. Its 24 mm height residual at the 95th percentile comes from held-out points in the same survey. Independent width accuracy remains unknown.

## Private build and rollback

Follow [ACR setup](ACR.md) and use PowerShell 7. Run placement first, then package only after checking the fit report. The 15 km limit applies to this invocation.

```powershell
$route = @{
    Ir = 'build/skyline/stage'
    Id = 'TougeSkylinePilot'
    LocationRow = 'TougeSkyline'
    MaxLengthM = 15000
}
./scripts/build-stage.ps1 @route -WorldMarginM 600
./scripts/build-stage.ps1 @route -Package -Review -WorldMarginM 600 -SlimMarkers -CompactSurface -Aprons -Ridge balanced -Walls lean -Relief lean -Foothills
```

For this route, also use `-WorldMarginM 600` on the fit-only invocation. The stock 400 m boundary lost 2,199 terrain triangles behind the [service park](PARK_PLACEMENT.md). The selected 600 m boundary preserved the surveyed road and the expanded ground. Inspect each future road's own footprint and fit. Raising the length cap or margin does not guarantee a playable route.

### Rebuild the view from the road

* Use [reviewed rail spans](RAIL_REVIEW.md) for bounded roadside corrections. The join recomputes the two southern candidates from the point cloud. Three inferred rails are still in the inventory with placement disabled. Check both the detection and placement reports.
* The [building file](../routes/skyline.landmarks.toml) is optional per route. North and south eaves, slopes and heights come from FY2019 LP Ground and Ortho. Each footprint uses metres in the local guide tangent and left axes. The adapter checks the guide and lane hashes, tests roof clearance against the pavement and other canopies, and grounds each inferred wall independently. Wall setbacks, foundation details, glazing, siding and roof colours are proposals. The game strips have no collision. Check sightlines and the three material counts against the package report.
* Use `-Foothills` on a long route with a registered lake and satellite layer. This reads the same ground sheets as the collision mesh. A shared 8 m lattice beyond the rim becomes a 16 m lattice beyond 80 m and ends at 192 m. Local class 2 fits with enough support set elevations through 96 m. Corrections taper into the regional elevation model through 144 m, with a separate fade where coverage ends. Never snap the wheel surface to this background. The original rim must match exactly.
* The foothill check reserves one 1 m square in each 4 × 4 m block from the new fits. Read sample count and vertical error at median, 95th percentile and maximum in `validation.horizon.foothills.reserved` in the prepared stage. Both bands compare returns from the same survey. The unchanged rim already used the full ground source. Inspect large differences in the outer band where coarse data resumes. Never use these numbers to certify road width.
* To reproduce a visual issue, save local captures from an authorized single-player session. The [drive log](http://127.0.0.1:8711/drive-check.html) reads the three Build 8 files `start.jpg`, `intro.jpg` and `park.jpg` under ignored `site/generated/projects/skyline/drive/b8/`. Keep later captures in separate, correctly labelled folders. Compare at the same guide station, heading and light. Start-line stills cannot establish pace, contact, recovery, timing or frame rate on the descent. The ten checkpoint results stay in this browser and export as JSON. No captures travel with the public code.

### Inspect the private build

The following switches change the prepared scene. Run a fresh control without planting whenever a new building, cable, support, apron or surface changes the candidate footprint. Keep that control in a separate folder.

| Optional step | Input and checks |
| --- | --- |
| `-Aprons -ApronEdges` | Refine eligible triangles along the reviewed approach outline. Share each edge cut between its two neighbours. Keep accepted faces, rejections and uncertainty labels. Only the newly eligible pieces can change material. Check `render/touge_apron.json` for evidence classes and maximum error. |
| `-Fixtures` | Read [surveyed fixture profiles](../routes/skyline.fixtures.toml) and check the anchor frame, support clearance and replay sightlines. The Kojiri panels have blank faces. Lamp arms and unlit heads are estimates. A support can extend below surveyed ground where an island is missing from the stage. |
| `-Relief refined` | Compare the extra summit samples and snow band with the lean version using the identical terrain core. Keep the measured elevation frame. |
| `-PlantPlan` followed by a private JSON file | Use only with the matching compact surface and apron. The script saves the plan in the private job and checks it against the scene and final package. No trees or plants add physical collision. |

Generate low growth with `integrations/visual_native.py` using the prepared control, processed project folder, matching local web scene and reviewed planting proposals. Use `--tall` for supported grass clumps and `--out` with a fresh local path. An optional `--allow-refined` directory must contain the verified comparison from `integrations/visual_skyline.py`. For a measured canopy gap, `integrations/visual_woods.py` additionally requires the plant plan, the matching cloud, a bounded span, side and placement cap. A vegetation proposal is distinct from an observed tree peak. Preserve survey exclusions even when the resulting slope looks sparse.

The preview uses approximate crowns and low growth at registered locations. The game draws its own vegetation by reference. The placement check inspects template IDs, counts, culling, ground hashes and the absence of copied meshes. Triangle totals for these full-detail instances are separate from the merged surface count. Only a drive measures the actual frame rate.

To retain a matched viewer before the next review replaces the current scene, choose an unused local build number and run the following command from the project root. Set `$manifest` to the private `paths.json` printed by the matching build.

```powershell
uv run --frozen python integrations/archive_view.py $manifest site/generated/projects/skyline/stage 8
```

The command checks the report and the registered mesh, texture and stage hashes. It copies only the listed web files. It refuses to overwrite an earlier review. Open the [Build 8 comparison](http://127.0.0.1:8711/pass.html?project=skyline&vs=8&layer=stage&m=250&yaw=15&pitch=4&map=0&clear=1) or use your new number for `vs`. Switch builds at the same camera. Only compare scenes registered to the same survey. The [drive log](http://127.0.0.1:8711/drive-check.html) uses Build 8 as the game-tested baseline.

Run `touge generate --project skyline --site` before `-Review`. Each successful package command prints a private `paths.json` next to its stage checks. It records the prepared inputs, game report, package directory and builder options. The review reads all six packages, checks the prepared texture blocks, samples the driving line and camera sightlines and exports a local WebGL scene. Its default target is the current build. Save an older verified run as a reference once and compare builds at the same station, yaw and pitch. Use separate paths for the two runs.

```powershell
uv run --frozen python integrations/skyline_preview.py --manifest $firstManifest --reference
uv run --frozen python integrations/skyline_preview.py --manifest $currentManifest
uv run --frozen python -m touge.drainage_review --project skyline --out site/generated/projects/skyline/drainage
$paths = Get-Content -Raw -LiteralPath $currentManifest | ConvertFrom-Json
uv run --frozen python -m touge.rail_evidence --project skyline --placements $paths.prepared --out site/generated/projects/skyline/rails
uv run --frozen python integrations/horizon.py $paths.prepared $paths.report --cover-check
```

The private `paths.cost.json` and `paths.clearance.json` sit beside each manifest. A reference may exceed the 3 million merged triangle target. Publication of a current candidate stops above that limit. Both require zero cropped collision triangles and a completed builder verification. The local viewer never reads the game installation. Compare the [toll approach](http://127.0.0.1:8711/pass.html?project=skyline&layer=stage&m=700), [Kojiri](http://127.0.0.1:8711/pass.html?project=skyline&layer=stage&m=4930) and [Fuji sightline](http://127.0.0.1:8711/pass.html?project=skyline&layer=stage&m=3675&clear=1&map=0&pitch=3&yaw=30). Clear horizon changes browser haze only.

### Keep surface evidence separate

* `-CompactSurface` retains all collision geometry and reduces only the displayed grid. Compare the six paint boundaries and each source row with an 8 mm horizontal and 2 mm vertical limit at the same station. Consecutive retained rows are at most 1.2 m apart. The rebuilt terrain shares the road rim and preserves the outer vista boundary. Error limits on discarded terrain samples increase with distance from the road. These are representation checks against the input grid, not independent width or elevation accuracy claims.
* `-Aprons` reads [editable outer bounds and island exclusions](../routes/skyline.aprons.toml). Each is tied to the route and through-lane revisions. Classify adjoining ground using registered laser returns and FY2019 Ortho. The three visually paved areas are non-racing terrain. Opposing lanes still have the ground physics material. The adapter refines shared visual edges and assigns selected triangles to a single generated paving material, without stacking a second surface over grass. Check `render/touge_apron.geojson` and `render/touge_apron.json` for shadow, roof and rejected areas.
* The north approach has a separate island around 716–731 m. The [plaza profile](../routes/skyline.plazas.toml) records guide offsets, measured LAS top elevations and six upright returns. The endpoints, shaft dimensions, colours and purpose are uncertain. A taller isolated return near 733 m is excluded. Geometry is decorative.
* Open the [drainage review](http://127.0.0.1:8711/generated/projects/skyline/drainage/index.html) and [rail review](http://127.0.0.1:8711/generated/projects/skyline/rails/index.html) before changing any edge. Both use separate subsets of the same flight. The experimental `integrations/drainage_lining.py` creates an isolated material study. It is outside the package workflow. Neither airborne data nor a dark photo stripe establishes an open channel. An apparent raised band against a cut can be a bank, a wall or a barrier. No automatic gap filling is applied to those cases.

The [marker adapter](../integrations/marker_builder.py) fits 15 cm posts beside the selected gates. With `-Aprons`, it reserves both sides of each divided approach. It checks the mesh, gate corridor, walls, rails, plaza strips and mapped gutters before sampling terrain under each base. Gutter traces without measured widths get a provisional 15 cm buffer on each side. Inspect `touge-markers.json` in the private build folder. An unsupported post stops the build.

Check the package log for terrain clipping, visual triangle budget, marker clearance and vista warnings. Verify start, timing, corners, toll passages, recovery and finish in offline Free Practice. Package checks alone cannot confirm a drive.

Close ACR. Keep the previous verified distribution and receipt for rollback. Both stages share a registry and `.touge-hakone.json`. If the pilot is installed, preview and apply its removal first. Set `$dist` to the absolute verified output directory printed by the new build. Run these previews individually at the corresponding step.

```powershell
$mods = Join-Path $env:ACR_GAME_DIR 'acr/Content/Paks/~mods'
uv run --frozen python scripts/pilot_files.py remove --stage pilot --mods $mods
uv run --frozen python scripts/pilot_files.py install --stage skyline --source $dist --mods $mods
uv run --frozen python scripts/pilot_files.py remove --stage skyline --mods $mods
```

After reviewing each preview, repeat that command with `--apply --expect <receipt_sha256>` using its printed digest. To restore the pilot, remove Skyline, then preview and apply installation with `--stage pilot` and the saved pilot distribution. Stop on a conflict, changed hash or retained pending directory. Keep packages and mappings private.

### Optional details and private review

The [distant forest](DISTANT_FOREST.md), [Kojiri splitter](KOJIRI_ISLAND.md) and [gutter lining](GUTTER_LINING.md) are separately selected. The geometry, costs and package checks belong to the road's private job. Use the same options when generating the unplanted reference and the matching [planted stage](PLANTING.md).

* `-Island` replaces the reviewed generic median. Include `-Fixtures -Aprons`. The support check permits the two attached signs inside this island only.
* `-Gutters` requires `-SlimMarkers -CompactSurface -Aprons`. A second face partition after the forecourt pass preserves every selected apron triangle. Only the six reviewed runs receive a flush material. No hidden trough, cover or grate has been inferred.
* `-Grove` adds one forest section before object budgeting. Include `-Foothills -Ridge balanced -Aprons`. The forest uses its own colour map and stays out of the ground coverage mask.
* `-Package -Review -ArchiveNumber 14` saves a new local build for comparison. Choose an unused positive archive number. Add `-CompareInstalled` for a read-only receipt check when a previously archived Skyline package is installed. The game stays closed. The [drive log](http://127.0.0.1:8711/drive-check.html) shows the last match and links each archive to the selected checkpoint. Local screenshots, survey caches and generated packages remain outside Git.

To refresh the matched build after changing an installation, run the following with `$mods` pointing to the game's mod directory. It rechecks the receipt and six local files. The published local JSON omits machine paths.

```powershell
& $uv run --frozen python scripts/skyline_history.py --mods $mods
```

### A road crossing has two independent finishing passes

The vehicle survey at Kojiri shows pavement under two groups of airborne returns. It also shows two openings in the white edge markings. Replaying either finding on another road requires a new local register and measurements. The current switches deliberately reject missing or stale evidence.

* Use `-ApronReview` together with `-CompactSurface -Aprons -ApronEdges -Fixtures -Island`. The [pavement review](APRON_REVIEW.md) runs after approach alignment and before the gutter pass. Verify that all previously accepted faces survive. Compare the aerial image with the mobile surface on the [local drive log](http://127.0.0.1:8711/drive-check.html?m=4915).
* Use `-ForkPaint` together with `-CompactSurface -Aprons`. The [edge review](FORK_PAINT.md) selects white triangles on the final compact surface and transfers them to tarmac in the private renderer after edge generation. Check that the 65 faces leave one section and enter the other. Collision, forecourt and gutter geometry stay in place.
* Review the [approach](http://127.0.0.1:8711/pass.html?project=skyline&layer=stage&m=4966&vs=14&yaw=-26&pitch=-5&map=0) and [turn](http://127.0.0.1:8711/pass.html?project=skyline&layer=stage&m=4974&vs=14&yaw=-70&pitch=-12&map=0). Compare against the unedited archive at the same pose. A white cap can stop short of a measured endpoint because whole triangles must transfer. Inspect visual edge quality separately from the physical driving test.

### A surveyed run of dashes

Add `-CenterDashes` with `-Aprons -CompactSurface` to apply the reviewed
[Shakushi gaps](CENTER_DASHES.md). Add `-ForkPaint` to include Kojiri in the same
transfer. The preview must match the combined report. Compare the
[approach](http://127.0.0.1:8711/pass.html?project=skyline&map=0&layer=stage&vs=16&m=8222&pitch=-5)
against the previous continuous line. An ambiguous intensity drop elsewhere
on the route stays in the review queue.

### Registering private game captures

Use the same car, camera, time of day and weather when comparing builds. Check that the installed package matches the selected archive before and after the session. Save only the corresponding views in `site/generated/projects/skyline/drive/bN`, where N is that verified archive number. Keep the original JPEGs local. Use `start.jpg`, `park.jpg` and `intro.jpg` when available. The latter two views may use moving cameras.

In that folder, `captures.json` contains the archive's `hashes.report` value under `report` and a `views` object keyed by available view names without extension. Each view needs `sha256` of the original capture and a short `caption`. Rerun `uv run --frozen python scripts/skyline_history.py --mods $mods`. The viewer compares only registered views and keeps the 20 manual checkpoint results separate. The hashes guard against swapped files after registration. Matching an image to the game session remains an operator check.

For a fresh capture set use the importer below in place of creating that folder by hand. Keep the original images in the private input folder. Supply the archive number and as many named views as you have from the same session. The importer creates the local registration once, verifies the six live files against the archive, then refreshes the review index. It leaves the installation alone. It requires a 1920 × 1080 start view for the built-in comparison. Other sizes can still be reviewed outside the fixed sampling areas. It rejects repeated images and existing capture folders.

```powershell
uv run --frozen python scripts/skyline_capture.py --mods $mods --build $number `
  --view park "$photos/park.jpg" "Service menu with bonnet open" `
  --view intro "$photos/intro.jpg" "Rear view before the countdown" `
  --view start "$photos/start.jpg" "Clear noon, bonnet view, zero timer"
```

Read the registered [stationary comparison and drive guide](DRIVE_REVIEW.md#six-stops-on-the-morning-drive). Retain the original full-resolution files for review. Avoid resizing an unmatched capture to fit a test.
