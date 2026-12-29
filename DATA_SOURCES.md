# Data and attribution

## Sources used

| Input | What Touge uses | Credit and conditions |
| --- | --- | --- |
| [Virtual Shizuoka on AWS](https://registry.opendata.aws/virtual_shizuoka/) | FY2019 LP Ground LAS, 20 cm Ortho TIFF with world files, MMS Ground at Kojiri. Clipped, resampled, fitted and plotted. | 出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）. Shizuoka Prefecture via AIGID, accessed 2026-12-28. [Provider documentation](https://github.com/aigidjp/opendata_virtualshizuoka) lists dual licensing. This project credits the survey under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). |
| [OpenStreetMap](https://www.openstreetmap.org/copyright) | Route geometry, tags and nearby mapped features. | © OpenStreetMap contributors, [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The derived [GeoJSON](routes/hakone.geojson) and [GPX](routes/hakone.gpx) are available under ODbL. Snapshot, adjustments and scripts are in the [route notes](docs/ROUTE.md). |
| [GSI experimental road lines](https://github.com/gsi-cyberjapan/experimental_rdcl) | Independent guide check across 23 tiles. Only summary distances are included. | 国土地理院, processed by Touge under [GSI terms](https://www.gsi.go.jp/kikakuchousei/kikakuchousei40182.html). |
| [Japanese vegetation map](https://www.biodic.go.jp/ikimonomap.html) | Clipped 48 geographic zones to the route corridor. All 48 source polygons date to 2004. | 現存植生図2024 (環境省生物多様性センター), accessed 2026-12-28, [PDL 1.0 terms](https://www.biodic.go.jp/copyright/terms_of_service.html). |
| [Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) | Overview relief and elevations for the regional mesh beyond the survey. | US Geological Survey SRTM via Mapzen, accessed 2026-12-28. [Source attributions](https://github.com/tilezen/joerd/blob/master/docs/attribution.md). |
| [Sentinel-2 L2A](https://registry.opendata.aws/sentinel-2-l2a-cogs/) | [Two adjacent tiles](docs/SATELLITE.md) from 2023-05-17 via Earth Search. Balanced, masked, graded and resampled 10 m colour for distant terrain. | Contains modified Copernicus Sentinel data 2023. [Licence](https://ewds.climate.copernicus.eu/licences/ec-sentinel) and [legal notice](https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice). Preserve attribution. |
| Driver's own screenshots | Local diagnosis of clipping, terrain and rail continuity. | Private review only. Game imagery and selected copies stay outside the public tree. |

Virtual Shizuoka, 3D Point Cloud Data was accessed on 2026-12-28 from [the AWS registry](https://registry.opendata.aws/virtual_shizuoka/). The [full route sheet inventory](docs/tiles.json) records object keys, lengths and ETags. All 34 centreline sheets list airborne data. The FY2020 entries often have the same byte lengths as FY2019. We do not count them as independent repeat surveys. Four sheets list MMS. Only 08MF8048 has a mobile bounding box intersecting the road. See [coverage](site/reports/coverage.png), [pilot headers](docs/cloud.json) and the [mobile audit](docs/MMS.md).

## Datum and measurement limits

[The provider](https://github.com/aigidjp/opendata_virtualshizuoka) specifies JGD2011 Japan Plane Rectangular CS VIII, EPSG:6676. Measured XY bounds and TIFF world files match that grid. The downloaded LAS 1.2 headers contain no embedded CRS. The prefecture [describes the LP product as elevation data](https://www.pref.shizuoka.jp/_res/projects/default_project/_page_/001/029/078/kannseihuroku1.pdf) and [GSI describes national heights relative to Tokyo Bay mean sea level](https://www.gsi.go.jp/sokuchikijun/datum-main.html). We retain the original Z as survey metres. The precise vertical realization and absolute accuracy of these particular sheets remain unverified against control points. No geoid adjustment, JGD2024 conversion or global mobile offset is applied. A 1 mm LAS scale describes encoding precision.

## Inputs kept separate

[Scenery source notes](docs/SCENERY_SOURCES.md) record actual extent, access terms and unresolved constraints for GSI seamless photographs, Mapillary, Wikimedia Commons, and potential owner-supplied driving video. No Google Maps, Earth or Street View imagery enters this project.

The [original Assetto Corsa release](https://www.overtake.gg/downloads/hakone-skyline-ashinoko-skyline-10-1km-lidar-scanned-alpha.89202/) credits Virtual Shizuoka airborne scanning and aerial photos, OpenStreetMap, Copernicus WorldDEM-30 and some Poly Haven textures. We used its route description for comparison. Touge independently processes public geographic data and includes none of that track's files. The distant DEM and textures from its credits have not been integrated.

[ACR Map Generator](https://github.com/icq4ever/ACRMapGenerator) provides builder compatibility checks. See [tool credits and terms](docs/ACR.md) before sharing any downstream work. No game assets, scanned archives, user video, game packages or third-party stage definitions belong in Git. Data licences are independent of any future source-code licence.

## Driving footage reviewed in the YouTube player

The [MOBY drive from 0:34](https://www.youtube.com/watch?v=tzHEpGGybvU&t=34s) shows a warning sign, right curve around 0:39, left turn around 0:44 and wall by 0:49. A [second drive by もっさん ch. from 0:48](https://www.youtube.com/watch?v=RgzMf3HBz8k&t=48s) shows a similar transition. Both appear to head uphill from the Kojiri approach. The junction shape, cable posts on the valley side and bank on the opposite side are consistent with the sequence around 680–800 m on our southbound survey axis. Treat that association as approximate. No frame has a verified survey station.

The white edge stripe, narrow paved strip beyond it, lip and barrier appear at distinct positions. This supports keeping separate evidence layers. A perspective view cannot establish centimetre distances. Only visual observations and links are recorded. We viewed the clips through the normal player under [YouTube's terms](https://www.youtube.com/static?template=terms). No video, frames or audio were copied into the project. A future georeferenced video input requires its own permission and camera calibration.

[Japan Drive+ at 15:48](https://www.youtube.com/watch?v=0tRaf0sMR3g&t=948s) shows the turn onto Hakone from Kojiri, uphill against the pilot direction. At [16:20](https://www.youtube.com/watch?v=0tRaf0sMR3g&t=980s) pale posts carry thin dark cables on the driver's left. At [16:48–16:51](https://www.youtube.com/watch?v=0tRaf0sMR3g&t=1008s) a sloping block face with diagonal joints stands on the right. The [white beam at 14:46](https://www.youtube.com/watch?v=0tRaf0sMR3g&t=886s) is on adjacent Ashinoko Skyline. These are visual references for separately generated materials. No video frame was used as a texture or certified as a location.

The Drive 04 art review added three downhill comparisons in the player. [G10★ドライバー, 4:36–5:11](https://www.youtube.com/watch?v=t8QqWWLHZyM&t=276s) and [saso0000, 3:37–4:12](https://www.youtube.com/watch?v=ixwybNtUDGM&t=217s) show the left bend, double summit and cable run from the pilot direction. [CT9AEVO09 at 3:23](https://www.youtube.com/watch?v=hai5xIM_NM0&t=203s) offers an overcast comparison. These are approximate sequence matches only. Recording dates, survey stations and absolute colours are unverified. Only links and review observations are retained.

## Downloadable reference photographs

The [Hakone reference manifest](routes/hakone.references.json) records direct Wikimedia Commons files, authors, per-file terms, source links and expected SHA-256 values. Reviewed on 2026-12-28. The full-resolution local gallery uses the original JPEGs.

* [Kojiri Pass @ Hakone](https://commons.wikimedia.org/wiki/File:Kojiri_Pass_@_Hakone_(13777018644).jpg) by Guilhem Vellut, 7 April 2014, [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/). Touge crops and resizes the image for the menu and location tile. It shows the junction, not a calibrated forward view from the timed road.
* [Lake Ashi from Kojiri Pass](https://commons.wikimedia.org/wiki/File:Lake_Ashi_from_Kojiri_Pass_01.jpg), [Ashinoko Skyline 01](https://commons.wikimedia.org/wiki/File:Ashinoko_Skyline_01.jpg) and [Ashinoko Skyline 02](https://commons.wikimedia.org/wiki/File:Ashinoko_Skyline_02.jpg) by Σ64, 12 September 2012, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). The lake, ridges and adjoining road give landscape context. They do not locate individual retaining walls.

## Background elevations and water

### Optional Skyline relief toward Fuji

The [route manifest](routes/skyline.relief.json) pins 30 zoom-12 Terrain Tiles and three additional windows of the same 17 May 2023 Sentinel-2A pass. SRTM data courtesy of the U.S. Geological Survey via [Mapzen Terrain Tiles](https://registry.opendata.aws/terrain-tiles/). Contains modified Copernicus Sentinel data 2023. [Earth Search granule 54STE](https://earth-search.aws.element84.com/v1/collections/sentinel-2-c1-l2a/items/S2A_T54STE_20230517T013459_L2A), [54STD](https://earth-search.aws.element84.com/v1/collections/sentinel-2-c1-l2a/items/S2A_T54STD_20230517T013459_L2A) and [54SUE](https://earth-search.aws.element84.com/v1/collections/sentinel-2-c1-l2a/items/S2A_T54SUE_20230517T013459_L2A) supply resampled, masked and colour-adjusted TCI. Preserve the [Copernicus notice](https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice). Class 11 snow is accepted only within the reviewed upper slope footprint. Retain each source attribution when exporting the combined texture.

The [GSI summit list](https://cyberjapandata.gsi.go.jp/3d/mountain/mountain.html) gives the Kengamine bearing check and approximate region of finer sampling. 出典：国土地理院. Coordinates projected into the survey grid by Touge under [the GSI terms](https://www.gsi.go.jp/kikakuchousei/kikakuchousei40182.html). Terrain heights come solely from the sampled DEM beyond the survey. No elevation correction. Visual references only, no image redistribution or texture extraction, include [Mount Fuji 20101204](https://commons.wikimedia.org/wiki/File:Mount_Fuji_20101204.jpg) by Batholith, public domain, [初秋、夕日に染まる富士](https://find47.jp/ja/i/n6Xj6.html) © m_someya, FIND/47, and [乙女峠からの富士山と御殿場の街並み](https://find47.jp/ja/i/uKv4A.html) © Makoto_Lab, FIND/47, both [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Snow dates, season, visibility and framing vary.

### Regional terrain and Lake Ashi

SRTM data courtesy of the U.S. Geological Survey via [Mapzen Terrain Tiles](https://registry.opendata.aws/terrain-tiles/). The [Lake Ashi polygon](routes/hakone.lake.geojson) derives from [relation 10349338](https://www.openstreetmap.org/relation/10349338) © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), distributed under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). See [coverage, transformation, cache and attribution](docs/HORIZON.md). These layers only supply visual scenery.
