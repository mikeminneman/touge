# Both Skylines · Nagao to Hakone Pass

The [14.007 km guide](../routes/skylines.geojson) follows Hakone Skyline south to Kojiri, then Ashinoko Skyline to Hakone Pass. [Fun2Drive’s Ultimate Hakone Drive](https://fun2drive-japan.com/car-tours/st4/) lists those roads in that order before lunch. Southbound travel and the endpoints are our interpretation. The itinerary leaves the precise route, stops and connecting roads open to change.

The [original guide](ROUTE.md) ends at Shakushi, a [viewpoint partway along Ashinoko](https://www.ashinoko-skyline.co.jp/service/). The extension preserves all 382 original vertices and adds 3,991.09 m along the ridge. This matches the operators’ descriptions of [5 km on Hakone](https://siz-road.or.jp/road/hakone/) and [9 km on the Ashinoko mainline](https://www.ashinoko-skyline.co.jp/company/outline/). The separate 1.7 km Kojiri lakeside spur is excluded.

## Where to review

Distances start at Nagao. The [GeoJSON](../routes/skylines.geojson) stores longitude, latitude and landmark distances along the WGS84 ellipsoid. Use **projected metres** in JGD2011 Japan Plane Rectangular CS VIII (EPSG:6676) for section settings. Both columns follow the same 2D road guide. The digits identify mapped vertices, without implying survey precision.

| Mapped feature | WGS84 m | Projected m |
| --- | ---: | ---: |
| [Nagao entrance](https://www.openstreetmap.org/node/390300165) | 0 | 0 |
| [Hakone toll booth](https://www.openstreetmap.org/node/710541108) | 750.59 | 750.53 |
| [Southbound lane splits](https://www.openstreetmap.org/node/710540800) | 4,923.84 | 4,923.46 |
| [Kojiri junction](https://www.openstreetmap.org/node/392681416) | 4,973.26 | 4,972.87 |
| [Carriageways rejoin](https://www.openstreetmap.org/node/8675100692) | 5,026.22 | 5,025.83 |
| [Shakushi approach](https://www.openstreetmap.org/node/3805273008) | 10,016.38 | 10,015.61 |
| [Hakone Pass toll booth](https://www.openstreetmap.org/node/710540412) | 12,940.17 | 12,939.19 |
| [Hakone Pass exit](https://www.openstreetmap.org/node/710540370) | 14,007.47 | 14,006.40 |

Inspect both plazas for islands and lane widths. The [six-way specification](../routes/skylines.osm.json) follows four one-way links through Kojiri, respecting the mapped [entry](https://www.openstreetmap.org/relation/12639324) and [exit](https://www.openstreetmap.org/relation/12639325) restrictions. A northbound guide must take [936207226](https://www.openstreetmap.org/way/936207226) then [936207228](https://www.openstreetmap.org/way/936207228) through the junction.

## Reproduce the guide

Run from the repository root. The first command rebuilds the [GeoJSON](../routes/skylines.geojson) and [GPX](../routes/skylines.gpx) in a scratch folder using the local Overpass cache or current OSM data. The second checks the committed guide offline.

```powershell
uv run --frozen python scripts/osm_route.py routes/skylines.osm.json --output .work/route/check-skylines
uv run --frozen python -c "from touge.survey import route; print(round(route('routes/skylines.geojson').length, 2))"
```

The committed GeoJSON and GPX use the 2026-12-28 21:09:51 UTC snapshot. Later OSM edits may split ways or move landmarks. Route data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/).

## Continuous southbound road

[Ride the combined survey](http://127.0.0.1:8711/pass.html?project=skyline&m=710) or [inspect the fitted toll lane](http://127.0.0.1:8711/skylines.html?m=749). The [junction generator](JUNCTIONS.md) connects all five reserved windows on one pavement grid. It keeps the six individual projects available for review and corrections. The private build has 13,996.76 m of road including approach and runoff. Its first pass covers all 2,706 candidate gutter samples with terrain. That surface sits a median 117 mm above their detected floors, with a 315 mm absolute difference at the 95th percentile. Do not assume they are covered drains.

## Six independent sections

[Explore the map and aerial strip](http://127.0.0.1:8711/skylines.html?section=koji) with the local server running. Select a section to open its survey ride, cross sections or [notes](SECTIONS.md). Use the left-lane camera for direction and the overhead camera for drainage. The ride simplifies the surface and nearby ground for WebGL. The full-resolution collision export is checked separately.

| Local ride | Projected guide m | Exported road m | Timed m | Height residual p95 mm | Stations flagged | Gutter runs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Nagao entrance](http://127.0.0.1:8711/pass.html?project=nagao&s=31&view=high) | 45–535 | 489.42 | 393.96 | 27.7 | 84.7% | 9 |
| [Hakone to Kojiri](http://127.0.0.1:8711/pass.html?project=koji&s=237&view=high) | 920–4880 | 3960.65 | 3726.34 | 26.9 | 78.8% | 12 |
| [Ashinoko climb](http://127.0.0.1:8711/pass.html?project=ashinoko&s=2280&view=high) | 5100–7900 | 2797.06 | 2617.14 | 23.6 | 95.2% | 136 |
| [Shakushi](http://127.0.0.1:8711/pass.html?project=shakushi&s=2112) | 7900–10300 | 2394.48 | 2151.51 | 24.1 | 98.1% | 53 |
| [Southern ridge](http://127.0.0.1:8711/pass.html?project=minami&s=2189) | 10300–12800 | 2494.10 | 2249.63 | 22.0 | 94.3% | 59 |
| [Hakone Pass](http://127.0.0.1:8711/pass.html?project=hakonepass&s=328&view=high) | 13120–13970 | 849.01 | 650.14 | 21.0 | 96.0% | 11 |

The guide coverage totals 13,000 m. The independently fitted roads total 12,984.72 m along their exported midpoints. The independent sections exclude both ends, two toll areas and Kojiri. Each export has its own approach, timed run and runoff. The fitted stripe measures distance from the beginning of that section, including the approach. Grade and banking remain in the fitted road frame. Heights retain the original LAS datum.

**Limits of the checks.** The six exports passed 9,495,755 shared edge comparisons with zero open interior edges. Maximum change in adjacent height increments was 2.39 mm on the nominal 20 cm grid. The height column compares 701,784 reserved ground returns from the same airborne survey across the six fits. Width, absolute height and registration accuracy need independent controls. No 20 cm pavement-width claim follows from this comparison. Flags include missing paint, sparse returns, reviewed priors and uncertain shoulders.

**Why the two internal joins were refitted.** At 7900 m the last and first rows have 51 and 47 vertices. At 10300 m both have 47 vertices but their right edges differ by 1.466 m horizontally and 0.128 m vertically. The two heights refer to different positions. The map compares all three positions on each row and records an exact all-vertex equality check. The continuous export refits overlapping windows onto a common grid. The differences remain visible for comparison.

## Five windows handled by the junction generator

The five windows reserve 1,006.40 m. They include ordinary approaches for overlap with the next fit. These approximate transitions come from the FY2019 aerial strip. The as-built island limits need closer review.

| Guide m | Why the section stopped | Lane review notes |
| ---: | --- | --- |
| [0–45](http://127.0.0.1:8711/skylines.html?m=22) | Route 401 junction and an [inbound slip](https://www.openstreetmap.org/way/421632536) near 33 m | Fit the common approach after the slip. Trace the island and turn separately. |
| [535–920](http://127.0.0.1:8711/skylines.html?m=750) | Islands, [access near 627 m](https://www.openstreetmap.org/way/986806773), parking, roof, exit taper | Continue the normal road back to about 880 m. Trace one southbound toll lane. The probes are empty from 745 to 754 m. |
| [4880–5100](http://127.0.0.1:8711/skylines.html?m=4973) | Kojiri split, lake spur, triangular islands and merge | Extend to the split near 4923 m. Check the painted merge beyond 5026 m and the southbound path using the [mobile comparison](WIDTH_MMS.md). |
| [12800–13120](http://127.0.0.1:8711/skylines.html?m=12939) | Widening, booth canopy and shadowed exit | Inspect the ordinary approach up to about 12845 m and the narrower exit after roughly 13020 m. The probes are empty from 12937 to 12941 m. |
| [13970–14006.40](http://127.0.0.1:8711/skylines.html?m=13995) | Markings and the Hakone Pass junction | Check the final turn and choose an endpoint with a safe run-off. |

The map samples three 75 cm radius discs at the middle of every metre of these windows, including the last fractional metre. The middle disc follows the projected map guide. The other two sit 1.8 m to either side. Only 13 of 1,007 sample rows have zero class 2 returns in all three discs. Ground in a disc could be an island or shoulder. The count alone cannot establish a passable lane. Confirmed [vehicle survey overlap](MMS.md) is concentrated near the Kojiri crossing. Keep the roof gaps flagged and seek a ground-level reference before assigning heights or placing toll objects.

## Registration and drainage

The registration step can follow an outer stripe where centre dashes fade. Near 8710 and 8925 m the first Shakushi fit picked up the slope beside the road and failed the triangle check. After reviewing paint, intensity and ground profiles, local fit residuals fell from roughly 110 and 125 mm to 5 and 6 mm. Near 8510 m the measured cross slope of −12.9% remained. At 7495 m the two sides of a source sheet boundary disagree by 32–38 mm. Eight stations from 12495 to 12498.5 m needed interpolation. [Review notes](../routes/ashinoko.sections.json) preserve uncertainty.

The optional `centre_priors` in [Shakushi’s TOML](../routes/shakushi.toml) constrain where to look for paint. Pairs give projected guide metres and offset in metres, positive left, relative to the smoothed guide. Each interval has a source and returns to zero at its ends. The SHA-256 of the exact guide must match. With `sparse_photo_prior` enabled, gaps in intensity contribute a weak photographic vote to the horizontal alignment. Both changes preserve measured evidence and add review flags. The road is fitted anew against the returns. Review every stored interval when moving to another survey.

[Gutter detection](../src/touge/gutters.py) starts from the width detector's candidate troughs. It removes grade, crossfall and crown locally. A 20 cm floor band must sit at least 4 cm below both flanking 30 cm bands, with five training returns per band in a 2.5 m window. A run needs four consecutive samples on one side. Breaks and sudden lateral jumps stay separate. The geographic database keeps the survey frame, side, projected samples, WGS84 line, source, depth estimate and review score. A saved scenery exclusion removes the line from the ride. Moving a line invalidates its old samples.

Across the six sections 280 runs span about 1,211 m of stripe distance counted per side. A second split with at least two unused returns per band supports a dip of at least 4 cm in 1,697 of 2,168 testable windows. These windows overlap. Blue traces show possible centres through the terrain, with no assumption about covers. At [Nagao](http://127.0.0.1:8711/pass.html?project=nagao&s=31&view=high) the median dip is 22.9 cm. At [Kojiri](http://127.0.0.1:8711/pass.html?project=koji&s=237&view=high) it is 7.8 cm. Check a roadside view before labelling a kerb, open trough, grate or flush cover. Verify wheel response separately.

## Rebuild locally

Use the [import environment](IMPORT.md). Survey inputs come from Shizuoka Prefecture, [Virtual Shizuoka FY2019 LP Ground and Ortho](https://registry.opendata.aws/virtual_shizuoka/) via AIGID, processed by Touge under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The full guide survey spans 58 sheet footprints at 35 m reach. Allow space for about 19 GB of compressed data plus working files and exports. The overview uses [Mapzen terrain](https://github.com/tilezen/joerd/blob/master/docs/attribution.md). See [source register](../DATA_SOURCES.md).

```powershell
foreach ($project in 'nagao','koji','ashinoko','shakushi','minami','hakonepass') {
    uv run --frozen touge generate --project $project --site
    if ($LASTEXITCODE) { throw "Survey failed for $project" }
}
uv run --frozen python scripts/skyline_photos.py
uv run --frozen python -m touge.corridor skylines --inspect-gaps
uv run --frozen touge generate --project skyline --site
uv run --frozen python scripts/serve.py
```

To preview one section, run only its generate command, then refresh the corridor. Omit `--inspect-gaps` to reuse a matching probe report or just show annotations. Projects without generation receipts remain guide-only. A stale guide, build input, mesh or published notes frame stops publication. Refresh edited books with `uv run --frozen touge notes --project koji --site`. Regenerate after width or scenery edits. The 69 local aerial tiles follow the guide even in the gaps. Straightening distorts bends. Use the registered cross sections for distances. To refresh the tracked background run `uv run --frozen python site/relief.py --skylines`.

## Private game check

Follow [ACR setup](ACR.md) for the private environment. Use `build/koji/stage` with stage ID `TougeKojiPilot` and location row `TougeKoji`. The stage uses the Hakone region for lake, satellite and menu references. It has its own road edits. At kilometre-scale offsets each GLB coordinate rounds to float32. Paint preparation requires exact stored positions and bounds the width comparison by the two endpoints' local rounding error.

The 396-gate build passed offline placement and produced six files. It has 1,061 tree references and 156 posts. Inspect the 7.44% start, service area cut and fill, and roadway clearance. The builder reported 5,264,952 visual triangles against a 3 million budget and 79 post triangles beyond the clearance limit. The vista starts at 74.9 m against a 50 m minimum. There has been no in-game validation of this longer package.

Run `uv run --frozen python scripts/check_gutters.py PREPARED_IR data/processed/koji` against the prepared stage directory containing the terrain. All 80 samples on its 12 runs had terrain underneath. Terrain minus trough floor had a median of +22 mm and a 95th percentile absolute deviation of 63 mm. No explicit channel geometry or additional wheel collision was inserted. Rerun after preparing terrain changes.

## Beyond the ridge

The afternoon itinerary lists [Hakone Turnpike](https://www.htpl.co.jp/) downhill and uphill, then Lake Ashi. Map those legs separately. [Kanagawa’s FY2019 western airborne survey](https://catalog.opendata.pref.kanagawa.jp/dataset/ba875d33250b44c6d5ecb5d87ce551eb) names Hakone and Odawara. Check actual pavement coverage, intensity, coordinate system and height datum before use. The catalogue specifies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) and requests the credit “データ提供：（神奈川県環境農政局緑政部森林再生課）”.
