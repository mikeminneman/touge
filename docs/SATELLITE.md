# Satellite colour for distant terrain

[See the local material](http://127.0.0.1:8711/roadside.html#satellite) · [Source register](../DATA_SOURCES.md) · [Terrain and UV checks](HORIZON.md)

The [Hakone manifest](../routes/hakone.satellite.json) selects two Sentinel-2A Level-2A granules from the same 17 May 2023 pass. [54SUD](https://earth-search.aws.element84.com/v1/collections/sentinel-2-c1-l2a/items/S2A_T54SUD_20230517T013459_L2A) and [54SUE](https://earth-search.aws.element84.com/v1/collections/sentinel-2-c1-l2a/items/S2A_T54SUE_20230517T013459_L2A) have centre times 14.3 seconds apart. Both cover parts of the 27.0 × 26.8 km source window. The regional terrain spans 24.576 km on each side.

**Contains modified Copernicus Sentinel data 2023.** [Copernicus terms](https://ewds.climate.copernicus.eu/licences/ec-sentinel) · [Legal notice](https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice) · [Earth Search on AWS](https://registry.opendata.aws/sentinel-2-l2a-cogs/). Preserve the notice in the stage and alongside any views that use the imagery. No endorsement is implied.

## Select and check a pass

1. Review the rights and coverage for the new location. In [Earth Search](https://earth-search.aws.element84.com/v1), use the `sentinel-2-c1-l2a` collection and the full terrain extent. Inspect the true-colour image for haze, snow and shadows over the actual route. A low cloud percentage for the entire scene can hide a cloud over one valley.
2. Copy the manifest format into a scratch file. Use one or two adjacent tiles with the same platform and acquisition token, their STAC item IDs and UTC timestamps. Set the northern UTM EPSG code and absolute west, south, east, north in metres on a 20 m grid. Leave a margin around all projected terrain corners. The current survey adapter uses EPSG:6676 in Japan. The 40 km limit applies to each crop dimension.
3. For a new candidate omit each `sha256` field. Run the inspector below with that file. It reads only the relevant COG blocks, reports candidate hashes and quality, and leaves the draft untouched. With existing pins it verifies the local crops or downloads them once if absent. A changed digest stops the import.
4. Review the proposed values against the source records. Save the approved `candidate` object as `routes/ID.satellite.json` and record the decision in the section notes. Keep the cache in `data/raw/sentinel` private. Run [generate, prepare and package](IMPORT.md) with the regional terrain enabled. Generation records the sidecar digest. Stage preparation requires pinned images. Without the sidecar the regional material uses deterministic procedural colour.
5. Run the [cover audit](HORIZON.md#reproduce-the-diagnostics) and refresh the local demo. Compare the north-up preview, sourced from the compressed texture, with the summit, shoreline and survey boundary. Check for double shadows and clipping on the next drive.

```powershell
uv run --frozen python -m touge.satellite --inspect routes/hakone.satellite.json
```

## Pixel and quality checks

The importer checks the projected GeoTIFF grid, tie point, pixel sizes and compressed layout. The digest covers decoded 10 m TCI RGB followed by the 20 m SCL classification bytes of the requested window in row-major order. The build also verifies the array shapes. We sample from pixel centres with north at the top, after transforming absolute survey coordinates into UTM. A sample outside the crop fails.

SCL classes 2, 4, 5, 6 and 7 are eligible. Class 7 is unclassified, so the mask cannot guarantee a cloud-free view. The two pilot windows contain 1,336 and 13,572 class-7 cells respectively, with overlap. Missing source coverage fails outright. At most 0.25% of cells can need substitution and the nearest eligible cell must be within 240 m. Hakone substituted **163 of 1,809,000 cells** with a maximum distance of 28.28 m. Each substitution copies the neighbouring 2 × 2 RGB block.

The common ground supplied 2,640,448 RGB pixel pairs. Median channel differences of +6, +7 and +11 were split between the two images before blending across the overlap. The median absolute discrepancy fell from 8 to 2 on a 0–255 scale, with a residual 95th percentile of 10. These figures compare corresponding pixels before grading. They cannot establish whether a seam is visible in game.

A shared contrast and colour adjustment moderates baked lighting. The terrain blends to local ground over 60 m. Satellite colours supply context at a distance. The survey still controls the road geometry, the regional elevation model controls the hills, and the lake has a separate water surface. Never use a 10 m pixel to move a road edge or locate an individual rail.
