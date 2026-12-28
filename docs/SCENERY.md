# Review roadside objects

The scenery inventory keeps detected geography, inferred asset choices and corrections separate. The [source register](SCENERY_SOURCES.md) records which sources actually contributed observations.

## Generate the inventory

Run these commands at the repository root with the project environment installed. The first two add context along the full road, 100 m on either side. The last command uses the current pilot crop and traced paint lines.

```powershell
uv run python scripts/fetch_features.py --route routes/hakone.geojson
uv run python scripts/fetch_vegetation.py --route routes/hakone.geojson
uv run touge generate --project hakone --site
```

The fetch scripts cache responses under `data/raw/`. Add `--refresh` for a new capture. A fresh clone without these optional fetches lacks both map inventories. Run `uv run touge scenery --project hakone` to rebuild the database and GeoJSON offline after editing corrections. Repeat the last command above to refresh the local web preview.

In `data/processed/hakone/`, open `scenery.geojson` in a GIS or use `scenery.sqlite` for full geometries. Geographic coordinates use longitude then latitude. Line and polygon candidates have a point for the diagnostic map and carry the full geometry in `properties.footprint`. Paint remains a LineString. The database uses a WGS84 GeoJSON geometry per row.

| SQLite table | Contents |
|---|---|
| `detections` | Original observations, source, confidence, attribution, optional dimensions and orientation. Filter out `source = 'Procedural'` to count observations. |
| `placements` | Logical asset family, or NULL if unknown, and whether the reviewer suppressed placement. A future game adapter must resolve these families to available assets. |
| `overrides` | Snapshot of the human-edited corrections file, including unmatched entries. |
| `video_frames` | Reserved camera records. Regeneration preserves this table. |

## Correct one item

Copy the feature ID from the diagnostic export into `routes/hakone.overrides.json`. This example suppresses a gate pending review and proposes an orientation for a building. It is illustrative and has no effect until saved.

```json
{
  "osm/node/4213814127": {
    "skip": true,
    "note": "Check whether this gate is on the access road"
  },
  "osm/way/953620519": {
    "asset": "structure/shed",
    "heading_deg": 37,
    "note": "Check the long axis against the photograph"
  }
}
```

The JSON file is authoritative. Preserve it in version control. Edits made only in the database are regenerated. Optional fields include `geometry` (GeoJSON geometry in WGS84), `category`, `height_m`, `width_m`, `depth_m`, `ground_z_m`, `heading_deg`, `skip`, `asset` and `note`. Set `asset` to null to clear the family. Attribution, source and confidence remain part of the original evidence. Unknown dimensions remain null. Distances are metres. Heading is clockwise from projected grid north. Polygon footprint orientation is ambiguous by 180°.

OSM and ministry objects use source IDs. Canopy peaks use absolute metre-grid indices. Forest edges use a geometry digest. Paint segments use role and route station. Changing the map, detector or survey can move or retire IDs. Inspect `unmatched_overrides` in the export to reconnect such edits. Removing a correction from the JSON restores the generated choice on the next run.

## Interpreting the candidates

Confidence values are review priorities on a 0–1 scale. They have no probability calibration against labelled roadside objects.

| Input | Method | Meaning and review risk |
|---|---|---|
| Airborne returns | One-metre grid, local class 2 mean ground, nearest support within 4 m. Require at least three class 1 returns between 4 and 45 m above that ground. Smooth cell tops with a 3×3 median and Gaussian filter. Search a 7×7 neighbourhood above 5 m. | A `tree` is an elevated canopy peak. A roof, steep slope or several crowns can yield one peak. Mapped building footprints have a 2 m exclusion buffer. Height and local crown-width proxy are estimates. Score 0.40–0.70 increases with crown support and proximity to observed ground. |
| Canopy boundary | Close gaps at the 4 m height threshold. Exclude exposed crop borders, keep lines at least 12 m long and simplify at 1 m. | Provisional `forest_edge` segments score 0.50. Check gaps under vegetation and steep terrain. |
| OSM | Retain mapped tags and calculate minimum rotated rectangles for intact polygons. | Score 0.65 indicates a tagged map feature. A crossing, stop point or gate need not be on the stage. Dimensions of clipped polygons are omitted. |
| MOE | Attach the containing map legend and its source year where unambiguous. | Score 0.35 reflects old vegetation polygons. In this pilot most peaks fall in historical bamboo or shrub areas. Never infer an individual tree species from those zones. |
| Orthophoto | Ingest `markings.geojson` from the road fitter. | Score is the fraction of samples with paint signal above threshold on each small segment. Traces can bridge dashes, occlusion and shadows. |

For the 860 m input section starting at projected station 3,910 m, the initial inventory found **261 canopy peaks**, **64 canopy edges** and **129 paint traces**. The 100 m full-route corridor adds 48 vegetation polygons and 23 mapped objects. The groups cover different extents.

Unmeasured decoration stays in `proposals.geojson`. The generator jitters a 25 m grid deterministically inside selected forest and shrub polygons. It excludes the measured cloud envelope plus 10 m and buffers mapped roads, parking and buildings by 12 m. A proposal scores 0.10. It must never create collision or override measured geography.

## Missing classes and future video

For guardrails and retaining walls, look for sustained linear returns parallel to road edges and confirm height across multiple sections. For poles, signs, drains and exposed rock, test vertical clusters, surface orientation and ditch profiles against mobile scans or multiple calibrated views. A mapped canal or a historic rocky-shrub polygon alone cannot confirm roadside drainage or a rock face. These classes currently load only when explicitly tagged. No automated barrier collision placement is enabled.

The reserved `video_frames` table keys local observations by sequence and frame milliseconds. Future ingestion should align presentation time with UTC GNSS samples, record clock offset and drift per sequence, and store camera longitude, latitude, altitude, vertical datum, pose, horizontal uncertainty, projection (for example equirectangular), calibration ID, local frame reference and usage rights. Correct the antenna-to-camera offset before triangulation. Associate each proposed object with its source frames and reprojection error. Require review when GPS is sparse or the camera pose is uncertain. Frame decoding and triangulation are future work.
