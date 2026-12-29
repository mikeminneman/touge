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
./scripts/build-stage.ps1 @route
./scripts/build-stage.ps1 @route -Package
```

Check the package log for terrain clipping, visual triangle budget, marker clearance and vista warnings. Verify start, timing, corners, toll passages, recovery and finish in offline Free Practice. Package checks alone cannot confirm a drive.

Close ACR. Keep the previous verified distribution and receipt for rollback. Both stages share a registry and `.touge-hakone.json`. If the pilot is installed, preview and apply its removal first. Set `$dist` to the absolute verified output directory printed by the new build. Run these previews individually at the corresponding step.

```powershell
$mods = Join-Path $env:ACR_GAME_DIR 'acr/Content/Paks/~mods'
uv run --frozen python scripts/pilot_files.py remove --stage pilot --mods $mods
uv run --frozen python scripts/pilot_files.py install --stage skyline --source $dist --mods $mods
uv run --frozen python scripts/pilot_files.py remove --stage skyline --mods $mods
```

After reviewing each preview, repeat that command with `--apply --expect <receipt_sha256>` using its printed digest. To restore the pilot, remove Skyline, then preview and apply installation with `--stage pilot` and the saved pilot distribution. Stop on a conflict, changed hash or retained pending directory. Keep packages and mappings private.
