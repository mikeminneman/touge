# Mobile mapping evidence at Kojiri

**The full mobile scan confirms a local overlap at the junction around kilometre 4.97.** We have no evidence of a continuous mobile survey of either Skyline. The road fit uses airborne data. Another road crosses the route at Kojiri and its scan could also observe the junction.

## Coverage audit

The original [Virtual Shizuoka archive](https://registry.opendata.aws/virtual_shizuoka/) has four FY2019 MMS Ground files on the 34 sheets touched by this OSM route. An archive listed in a sheet can contain returns only in a corner. Reading the actual LAS headers narrowed the search.

| Sheet | Declared returns | Minimum horizontal separation from LAS bounding box | Route inside box |
|---|---:|---:|---:|
| 08MF8038 | 381,857 | 13.54 m | 0 m |
| 08MF8048 | 275,216,119 | 0 m | 308.67 m |
| 08MF8049 | 1,643,388 | 21.88 m | 0 m |
| 08MF8058 | 3,649,054 | 180.63 m | 0 m |

## Complete scan and comparison

Downloaded all 4,232,834,709 bytes of [08MF8048](https://virtual-shizuoka.s3.ap-northeast-1.amazonaws.com/2019/MMS/Ground/08/MF/80/08MF8048.zip) in resumable ranges. Streaming through the single LAS member verified the ZIP CRC32 (`868882de`), uncompressed size and count of 275,216,119 records. The LAS 1.2 format 3 header lacks an embedded CRS. We used the original survey's Zone VIII coordinates, EPSG:6676, and retained raw Z values. This coverage check addresses the original data tree only. The separately organized JGD2024 conversion tree is outside this check.

Each 1 m grid cell is assigned by its centre's horizontal distance from the OSM alignment. The 4 m subset is nested inside the 8 m crop. Counts include overlapping passes and objects above the road.

| Radius | Occupied cells | All returns | Class 2 returns | Projected station limits |
|---|---:|---:|---:|---:|
| 4 m | 276 | 3,365,303 | 1,055,297 | 4,961.70–5,026.69 m |
| 8 m | 642 | 7,603,497 | 2,283,752 | 4,961.09–5,047.19 m |

Most returns cluster at the intersection. Of the 3,365,303 returns in the narrow strip, 2,506,115 were in the 4,970–4,980 m bin. Only 1,293 were in the 5,020–5,030 m bin. The outermost observations greatly overstate the usable contiguous road span. The larger crop includes 5,075,421 class 3, 218,197 class 4 and 26,127 class 5 returns. Avoid assigning physical meaning to these codes without confirming the provider's classification convention.

The [pavement comparison](../scripts/compare_mms.py) matched the mobile crop to airborne ground returns in a manually limited paved area. The pilot paired 2,403 quarter-metre cells at stations 4,967.72–5,007.88 m and fitted five shared cross-sections.

| Mobile selection | Mobile minus airborne, median | p95 absolute difference | Median absolute crossfall difference |
|---|---:|---:|---:|
| All classes | +4.13 cm | 4.83 cm | 0.075 percentage points |
| Class 2 only | +3.86 cm | 4.57 cm | 0.048 percentage points |

Using only class 2 retains all 2,403 matched cells. These local differences do not establish absolute accuracy, a transferable vertical offset or the accuracy of the separate pilot section. No offset was applied to the stage.

## Reproduce the complete check

```powershell
uv run touge fetch --project hakone
uv run python scripts/probe_mms.py
uv run python scripts/fetch_mms.py
uv run python scripts/extract_mms.py
uv run python scripts/compare_mms.py --site
```

The first command supplies the route tile inventory. The header audit uses four 64 KiB reads. The fetcher resumes completed 16 MiB ranges, conditional on the S3 ETag. The extractor streams the archive, keeps a narrow subset and emits `data/processed/hakone/kojiri_mms.npz` with arrays `p`, `cls` and `intensity` plus the adjacent JSON inventory. The comparison produces `comparison.json`, `comparison.png`, `match.csv` and `sections.csv`. Use the full scan for the comparison.

## Optional low-bandwidth reconnaissance

Before downloading the archive we sampled two short windows. Each row is one 8 MiB compressed read. The extent uses one representative per occupied 1 m grid cell. This preliminary check applies 4 m to each XYZ coordinate directly, so its edge convention differs slightly from the full occupancy table.

| ZIP byte offset | Supported XYZ | Within 4 m | Occupied cells | Approx. route stations | Raw Z |
|---:|---:|---:|---:|---:|---:|
| 1,058,208,677 | 461,058 | 344,572 | 77 | 4,962.28–4,979.42 m | 849.824–851.576 m |
| 3,174,626,031 | 443,164 | 49,612 | 45 | 4,980.29–4,986.71 m | 849.793–850.580 m |

The windows were chosen after exploratory sampling. No density estimate, pavement classification, continuous coverage or vertical accuracy follows from these preliminary counts.

```powershell
uv run python scripts/probe_mms.py --sample --control
```

The probe writes `data/processed/hakone/mms.json` and caches the ranges in `data/raw/mms-probe/`. Optional sample and control reads cost 20 MiB in total. HTTP range checks prevent accidental retrieval of the full 4.23 GB ZIP. The sample offsets are tied to the FY2019 object ETag.

The archive contains a single DEFLATE stream. The probe searches for a dynamic block boundary and uses two different initial dictionaries to identify bytes that depend on earlier data. DEFLATE emits literal bytes or copies earlier bytes, so the decoder excludes every XYZ containing any byte that differs between the two decodes. It requires a unique LAS record alignment and at least 1,000 supported XYZ tuples, all inside the declared LAS bounds. See the [DEFLATE specification](https://www.rfc-editor.org/rfc/rfc1951).

As a control, the probe also decodes the first 4 MiB conventionally and tests recovery from one MiB inside the same prefix. **102,814 of 102,814** recovered XYZ triples were observed byte-for-byte in that direct decode. Interior sampling alone cannot validate the full ZIP CRC. All comparison metrics above use the complete, verified file.

Touge processed 静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ） via [AIGID](https://github.com/aigidjp/opendata_virtualshizuoka), accessed 2026-12-28, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Alignment [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright), [ODbL](https://opendatacommons.org/licenses/odbl/1-0/).
