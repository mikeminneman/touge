# Hakone · southbound route

The [GeoJSON](../routes/hakone.geojson) and [GPX](../routes/hakone.gpx) contain the same 382 road vertices. The 2D length along the WGS84 ellipsoid is **10,016.38 m**. Values below identify the selected vertices. Their decimal precision says little about position accuracy.

| Checkpoint | OSM node | Longitude | Latitude | Distance |
|---|---|---:|---:|---:|
| Nagao entrance 長尾峠出入口 | [390300165](https://www.openstreetmap.org/node/390300165) | 138.9733689 | 35.2587335 | 0.00 m |
| Kojiri junction 湖尻峠出入口 | [392681416](https://www.openstreetmap.org/node/392681416) | 138.9787553 | 35.2309238 | 4,973.26 m |
| Shakushi 杓子峠 | [3805273008](https://www.openstreetmap.org/node/3805273008) | 138.9862943 | 35.1994585 | 10,016.38 m |

## Why these vertices

The [Shizuoka Road Corporation](https://siz-road.or.jp/road/hakone/) describes the roughly 5 km Hakone Skyline. Its [route map](https://siz-road.or.jp/img/panf/izuhakonefuji_2025.pdf) locates the entrance near Nagao. Starting at the road entrance avoids routing through the hiking saddle, which lies east of the road. At Kojiri the [Ashinoko operator](https://www.ashinoko-skyline.co.jp/company/outline/) distinguishes its main line from the spur to the lake. The route follows the main line to the [Shakushi viewpoint](https://www.ashinoko-skyline.co.jp/service/). The finish is the OSM road vertex by the viewpoint, approximately 7 m from the [MapFan point of interest](https://mapfan.com/spots/SCCWH%2CJ%2CLT).

The [original Assetto Corsa reference](https://www.overtake.gg/downloads/hakone-skyline-ashinoko-skyline-10-1km-lidar-scanned-alpha.89202/) describes the same passes and a nominal 10.1 km. It gives no exact timing coordinates. This selection falls 83.62 m short of that nominal distance. Endpoints, elevation and the sparse straight chords between OSM vertices can all affect length. The generator uses the selected road coordinates without stretching. No files from the reference track were used.

## Geometry and reproduction

The [route specification](../routes/hakone.osm.json) lists signed OSM way IDs. Negative IDs traverse a two-way road in reverse node order. [D29](https://www.openstreetmap.org/relation/12639322) uses ways 56759882, 936207227 and 936207231. [D11](https://www.openstreetmap.org/relation/12639382) continues via 936207225 and 936207232 into 327550662. The short positive ways follow the mapped southbound lanes through the divided junction. A northbound configuration needs the other connectors, 936207226 and 936207228.

```powershell
uv run python scripts/osm_route.py routes/hakone.osm.json --output .work/route/check
uv run python scripts/check_gsi.py
```

The first command fetches six ways through Overpass and validates shared node IDs, coordinates, landmark order and explicit one-way restrictions. Its output goes to a scratch location for comparison. Without `--output` it replaces the route files. The raw response is cached in `.work/route`. Use `--refresh` to request the current OSM state. The checked-in geometry pins the 2026-12-28 21:09:51 UTC snapshot.

## Independent map comparison

The second command checks the route against [GSI experimental road centrelines](https://github.com/gsi-cyberjapan/experimental_rdcl). It samples at one-metre intervals in JGD2011 Japan Plane Rectangular CS VIII (EPSG:6676) and measures distance to the nearest line tagged 有料 (toll). The 23 zoom-16 tiles contain 70 toll line fragments. For 10,016 samples the median separation was 0.56 m, p95 was 2.22 m and the largest separation was 4.86 m near station 789 m. This comparison can select another lane at a junction. Map agreement supports corridor selection. Accurate road edges still require survey and imagery. Projected lengths differ slightly from ellipsoidal figures.

Touge processed the experimental centrelines from [国土地理院](https://github.com/gsi-cyberjapan/experimental_rdcl) under the [GSI content terms](https://www.gsi.go.jp/kikakuchousei/kikakuchousei40182.html). Only comparison statistics are included.

The route data, including both exports, is [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright), available under the [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Keep this attribution visible on maps. These coordinates are intended for simulation research.
