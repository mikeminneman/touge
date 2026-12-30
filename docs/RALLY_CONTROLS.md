# Skyline rally controls and scenery · 4.191–198

The private `rally` release is the parent of [Skyline Detailed](DETAIL_DRIVE.md). Its six files total 754,097,278 bytes. The [control plan](http://127.0.0.1:8711/rally-controls.html) shows the placements shared by both releases.

## Where to look

| Timed distance | Drive check |
| --- | --- |
| Start | Look for the timing desk, timer, start sign and four crew around the existing gantry. Check the cut shoulder and the field beyond the 200 m join. |
| Hakone | Inspect the raised name on both approaches, the two nearby buildings, the paving under the supports and the shaped exit kerb near 754 m. |
| 10.71 km | Look left at the [Lake View bay](LAKE_VIEW.md). The parked security car follows the angle of a visible space. Two figures stand between the car and the road. Detailed adds pavement over the original grass physics. |
| Minami | Check the other three [new buildings](TOLL_NEIGHBOURS.md), toll canopy, tall field, low cover, lake colour and shadowed tree line. |
| 13.597 km and the following stop | Three people stand beyond the flying finish. A further three stand near the stop sign and equipment desk. Check the cones, signs and whether the figures appear early enough. |

These are staged visual placements. Twelve fixed poses use installed crowd meshes, per-level materials and custom clothing colours. Crew members have no timing or signalling logic. The other 19 references include a parked car, desks, laptops, radios, a timer, signs and cones. The release does not add any original ACR character, vehicle or prop packages. The existing trigger and timing logic remains in place.

The selected locations are editable in [the route register](../routes/skyline.events.json). Road-relative rows contain the model, side, timed offset in metres, distance beyond the edge in metres, angle left from travel in degrees and optional clothing colour. Finish and stop offsets use the flying finish. Lake View uses local east, north and clockwise bearing from north. The common stage format is east, absolute survey elevation and south, in metres.

## Evidence and limits

* The [grass and toll baseline](NAGAO_DRIVE.md) has two stations, both paving corrections and a visual exit cap. Collision beside the kerb retains its earlier profile. The field has 21,782 patches, including 6,090 low patches. The 461 unresolved survey samples remain open.
* The building pass changed four of 39 visual sections and three texture packages. The other 35 sections matched exactly. The revised fascia and five buildings add 14,134 triangles. A separate comparison against the station geometry checked the retained gate parts and the new vertices, triangle order and texture coordinates.
* [Darker stone and Deep Blue](CUTBANK_LAKE.md) changed two material packages and one texture. The guarded rock pass moved 2,239 distinct boundary points by at most 24.93 cm. One extra vertex stores a texture coordinate split. The road, road edges, paving and buildings survived byte comparisons. The conservative guard leaves the two previously flagged banks visibly jagged in the proxy review. Inspect them in the game.
* The ground survey tested the 27 ground footprints at their original and padded sizes. Four smaller objects sit on desks. We rejected one finish position on its narrower footprint and moved the figure to 12 m beyond the finish on the left, 1.86 m outside the edge. The closest changed terrain face is 36.49 m from the selected placements. Vehicle wheel supports and human foot supports are approximations.
* The second clearance survey reads tree height before radius and low cover radius before height. The previous survey had used brush height for horizontal clearance. Sixteen readings changed. The smallest conservative brush gap is 0.775 m at the start, above the 0.15 m buffer. All 27 padded footprints passed again. The 31 placement records and the local control diagram stayed byte-identical. Use the new survey for clearance and retain the original for historical comparisons.
* Independent readback resolved all 31 placements. Maximum translation error was 0.481 mm relative to the input transforms. This measures serialization accuracy only. The earlier 25 vegetation components and 26,634 instances and all 856 collision bodies were preserved. The crew and props are collision-free. Check visible stance, shadows, the fronts of the timer and desks, and actual rendering cost. A few groups include objects at opposite ends of the route.

## Reproduce locally

Use the locked project environment, the approved private two-gate and building trials, the original vegetation inputs, the installed game and the pinned mapping and tool versions. Each package run needs a fresh output label. The building and scenery approval checks compare against archived controls and fail if the inputs drift. The default build script still generates the two-gate control. Use `-Buildings` for the neighbouring buildings or `-Environment` for the buildings and environment together. The comparison uses the registered building release as a reference.

```powershell
pwsh -File scripts/build-toll-trial.ps1 -Control $control -Game $game -Usmap $mapping -Buildings
pwsh -File scripts/build-toll-trial.ps1 -Control $control -Game $game -Usmap $mapping -Environment
```

Use the verified scenery ticket printed by the second run. Confirm the comparison before continuing. The first field and the approved source hashes remain local controls.

```powershell
$label = 'scenery-review'
$ticketSha = (Get-FileHash $ticket).Hash.ToLower()
$field = '4dad64dbf17cde32c4ac26e3dedbc705744bd47f633f6e09479f232a2a7d2fa5'
uv run --frozen python -m integrations.sward_native $label $field --buildings $ticket --ticket-sha $ticketSha
uv run --frozen python -m integrations.sward_packed ".work/skyline/sward-toll/$label" --buildings $ticket --ticket-sha $ticketSha
uv run --frozen python -m integrations.sward_readback $label $field --successor
uv run --frozen python -m integrations.event_ground --references
uv run --frozen python -m integrations.event_plan
uv run --frozen python -m scripts.rally_controls
$parentSha = (Get-FileHash ".work/skyline/sward-toll/$label/summary.json").Hash.ToLower()
$events = '.work/skyline/rally-controls/reviewed-v2/events.json'
$eventSha = (Get-FileHash $events).Hash.ToLower()
uv run --frozen python -m integrations.event_native rally-review --parent $label --parent-sha $parentSha --events $events --events-sha $eventSha
uv run --frozen python -m integrations.event_readback rally-review $eventSha
```

Keep a separate copy of the prior six files in a backup `dist` folder with the prior receipt at the backup root. Use only the standalone distribution from the verified release. Never install from a mounted test view. The [switch](../scripts/switch_skyline.py) defaults to a dry run. It verifies both distributions and the live receipt before the switch. With ACR closed, use `--apply` only on a verified selection. The same arguments with `--rollback --apply` restore the previous copy.

```powershell
uv run --frozen python -m scripts.switch_skyline $mods $backup $priorReceiptSha $releaseFolder $releaseSummarySha
```

Keep survey inputs, editor studies, linked test views, screenshots, generated geometry and packages private. See [data sources](../DATA_SOURCES.md) for attribution.
