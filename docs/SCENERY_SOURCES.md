# Scenery source register

Checked 2026-12-28. The local inventory deliberately keeps source geometry, inferred scenery and game-specific assets separate. Google Maps, Google Earth and Google Street View imagery are excluded from reconstruction. The pipeline does not upload user footage or raw geographic archives.

## Sources in the working pipeline

### Virtual Shizuoka

[AIGID](https://github.com/aigidjp/opendata_virtualshizuoka) publishes the surveys via the [AWS Open Data Registry](https://registry.opendata.aws/virtual_shizuoka/). The registry and publisher describe dual licensing under CC BY 4.0 and ODbL. Touge uses the [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) option for this source. The [G-Spatial Information Center](https://front.geospatial.jp/news/2020/05/334/) documents the eastern release and [confirms CC BY 4.0](https://front.geospatial.jp/news/2020/10/358/).

Credit 静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）, accessed 2026-12-28 via AIGID, cropped and processed by Touge. Preserve the dataset and licence links. Public S3 listing and range reads need no account. Cache responses by key and verify ETags. Use the original FY2019 tree consistently. Do not mix heights with converted releases without an explicit datum transformation.

The 34 route sheets in the original archive each list airborne LP Ground data for FY2019 and FY2020. The prototype uses FY2019 LP Ground and matched Ortho photographs. The class-1 and class-2 returns support canopy height estimates. Only four sheets list FY2019 mobile data. [The dedicated audit](MMS.md) describes the Kojiri overlap. Treat guardrails, walls, poles and road furniture away from that junction as unconfirmed without other evidence.

### OpenStreetMap

[© OpenStreetMap contributors](https://www.openstreetmap.org/copyright), [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Keep source IDs, snapshot date, visible attribution and licence information. If distributing a derivative database or public work based on one, review ODbL obligations including access to derivative data. Code licensing and data licensing are separate.

Two small Overpass requests support the [road](ROUTE.md) and scenery. The [operator's guidance](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html) discourages high-volume scraping and using the public instance as a public app backend. These scripts cache results, bound the area and accept alternate endpoints. Avoid repeated retries on overload. The dashboard reads local exports.

The 2026-12-28 21:13:52 UTC snapshot returned **77 clipped features** within 100 m of the alignment. These include three woodland relations, three parking areas, seven building or roof features, two viewpoints, two gates, a toll booth, one stop node, three crossings and a canal. The importer handles nodes, ways and multipolygons. A bounding box can miss surrounding polygons without vertices in the request area. There were no explicit guardrail, retaining wall, utility pole, traffic sign, ditch, cliff or paint tags in this sample. That does not establish absence on the ground.

### Ministry of the Environment vegetation

The [Biodiversity Center](https://www.biodic.go.jp/ikimonomap.html) lists the 2024 vegetation map by region. Bounded public [Chubu](https://svr-moej.gisservice.jp/arcgis/rest/services/Hosted/veg2024bk5/FeatureServer/0) and [Kanto](https://svr-moej.gisservice.jp/arcgis/rest/services/Hosted/veg2024bk3/FeatureServer/0) FeatureServer queries return GeoJSON without a token. The script checks for a truncated response, caches it and clips polygons in EPSG:6676. Do not request an entire region. The [Chubu item](https://www.arcgis.com/home/item.html?id=0d209199d8a2446cb88b805cc21844dc) and [Kanto item](https://www.arcgis.com/home/item.html?id=490a48eaae6d464f8feacc50ad5bf6e5) refer to the [Center's terms](https://www.biodic.go.jp/copyright/terms_of_service.html) and specify CC BY 4.0 compatibility. The Center applies Japan's PDL 1.0 subject to listed exceptions. Cite the source, URL or download date, and identify modifications. The import uses vegetation features only.

Credit 現存植生図2024 (環境省生物多様性センター), accessed 2026-12-28, clipped and interpreted by Touge. The 100 m corridor intersects 48 Chubu polygons with 13 distinct legends and 100% area coverage to six decimal places. Kanto returned zero features for the query envelope. **All 48 polygons carry a 2004 creation year.** Preserve these source years when transferring broad forest, plantation, bamboo or scrub context. Do not infer a present species, individual tree or exact forest edge from a zone.

## Investigated sources kept out of reconstruction

### GSI seamless photographs

The [GSI catalogue](https://maps.gsi.go.jp/development/ichiran.html) lists public `seamlessphoto` XYZ JPEG tiles at zooms 14–18. Three sampled zoom-16 URLs near the passes returned HTTP 200 and JPEG headers. The [coverage metadata](https://maps.gsi.go.jp/xyz/seamlessphoto_spec/11/1814/809.geojson) intersects about 1.49 km of the route with November 2019–January 2020 general aerial photography, 1.51 km with July 2019–March 2020 imagery, and 7.01 km with December 2022–January 2023 local-government imagery. These are campaign extents from approximate footprint polygons. Image quality under forest is unverified.

The [layer description](https://maps.gsi.go.jp/legend/seamlessphoto.pdf) identifies mixed suppliers. [GSI terms](https://www.gsi.go.jp/kikakuchousei/kikakuchousei40182.html) default to PDL 1.0 with third-party and survey-product exceptions. Real-time tile display rules do not by themselves establish rights for offline texture redistribution. Check the supplier and the [GSI usage procedure](https://maps.gsi.go.jp/help/use.html) for the intended product before use. Credit 国土地理院 and any required suppliers with links and identify edits. Touge currently uses Virtual Shizuoka Ortho for paint extraction. The separate GSI experimental road centreline check uses no photograph pixels.

### Mapillary

[Imagery guidance](https://help.mapillary.com/hc/en-us/articles/115001770409-CC-BY-SA-license-for-open-data) states CC BY-SA, including image and contributor links. Retain the exact applicable licence, indicate changes and review share-alike on adaptations. [Map features](https://help.mapillary.com/hc/en-us/articles/115002332165-Map-features) are separate predictions, potentially useful for signs and poles. Their positions depend on multiple captures and GPS quality. The [data download guide](https://help.mapillary.com/hc/en-us/articles/4407521157138-Downloading-map-data-via-the-Mapillary-web-app) directs users to the [Terms of Use](https://www.mapillary.com/terms), including commercial terms. The public terms page presented a login gate. The [official API demo](https://mapillary.github.io/api-demo/) requires a token and none was configured for the project. Hakone street-level coverage, feature counts and redistribution rights remain unverified. No API integration, image extraction or map-feature import is enabled.

### Wikimedia Commons

The [Kojiri category](https://commons.wikimedia.org/wiki/Category:Kojiri_Pass) and [Ashinoko category](https://commons.wikimedia.org/wiki/Category:Ashinoko_Skyline) contain landmark views. One verified example is [Kojiri Pass @ Hakone](https://commons.wikimedia.org/wiki/File:Kojiri_Pass_@_Hakone_(13777018644).jpg) by Guilhem Vellut, 7 April 2014, [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/). Preserve title, author, file link, licence and changes if using it. Licensing varies per file. The category listing or metadata licence cannot clear image reuse. Follow the [Wikimedia API guidelines](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_API_Usage_Guidelines/en), including identification, rate limits and backoff. Four [reviewed photographs](../DATA_SOURCES.md#downloadable-reference-photographs) are now available to the local build. Their dates and viewpoints limit what can be inferred about current conditions.

### Owner-supplied georeferenced driving video

No footage or associated rights declaration was supplied, so spatial coverage is unknown. This local source needs no API. Before use, record owner, permitted uses, redistribution limits and any required credit. Keep footage and GNSS traces private, handle faces and plates before sharing any frame, and exclude third-party overlays and audio. The [scenery schema](SCENERY.md) reserves metadata for synchronised 360° frames.
