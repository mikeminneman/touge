# Mikuni Pass • the two paved lookouts

At timed 6,840 m the route climbs towards an open shoulder on the right. The earlier preview applies an earth material where the aerial survey shows two paved pull-offs. The proposed correction changes the ground colour only. It preserves the view of Fuji and reserves the round island in the southern bay.

Try the local [approach](http://127.0.0.1:8711/growth.html?ref=v9&mode=after&m=6840&yaw=20&pitch=-4&mikuniChip=1), [north lot](http://127.0.0.1:8711/growth.html?ref=v9&mode=after&m=6880&yaw=66&pitch=-10&mikuniChip=1) and [south island](http://127.0.0.1:8711/growth.html?ref=v9&mode=after&m=6945&yaw=67&pitch=-11&mikuniChip=1). The original surface experiment uses `mikuni=1`, the subsequent aggregate test uses `mikuniChip=1`. Omit both to keep the reference ground.

## Reading the evidence

The [road operator](https://www.ashinoko-skyline.co.jp/service/) identifies Mikuni Pass as a viewpoint with parking. Its [August 2025 photograph](https://www.ashinoko-skyline.co.jp/2025/08/26/2025082602/) and [panorama](https://www.ashinoko-skyline.co.jp/ashinoko-20231117/images/2024/10/mikuni1.jpeg) provide context for the open foreground. These are viewing references only.

The evidence for the shape comes from the local FY2019 LP orthophotos, laser returns, civil turnout and mapped parking limits. The 20 cm imagery shows two light paved surfaces with a darker surround at the south island, a faint change in paving tone near the road and a narrow pale outer margin. No definite painted parking stalls, wheel stops or legible object markings can be resolved inside the bays. The prominent centre and shoulder markings, road text and arrows belong to the running road. This study leaves those features as they are. It adds no cracks, markings, parked vehicles or signs. The exact material mix, dates of repairs, curb profiles and the central object's shape remain uncertain.

The right-side 0–12 m band of the original civil audit at timed 6,870–6,880 m and 6,930–6,970 m has 1,200 samples. All 1,200 carry hard mapped parking holds. These are sequential tests, so absence of later sightline failure codes does not establish that a new plant would pass. Retain every existing civil, summit, lake and planting restriction.

One white post remains conspicuous at 6,880 m. The static view rays identify a pre-existing slot 3 delineator at local east 563.818, north −4,554.304 m. Within 0.25 m of that position the laser survey recorded 13 ground points over 0.06 m of vertical range. Within 1 m the 177 returns span 0.20 m. There is no clear upright signal. A narrow post can fall between shots or postdate the survey. The proposal preserves the post and a small collar of the original material around its base. Check against a dated roadside view before judging that placement.

## Survey and boundaries

The four registered LP sheets are `08MF8088`, `08MF8089`, `08MF8098` and `08MF8099`. East and north are metres in EPSG:6676. The analysis window starts at (43,530, −86,625) and steps east and south at 0.20 m. Preview coordinates subtract (43,072.823889, −82,134.174479, 907.927322) from registered east, north and survey height. No elevation correction is made.

1. Trace two separate outlines in the aerial frame. Retain only the union of permitted turnout and mapped parking areas inside those traces. The mapped southern access passes through the existing pavement. Keep it reserved against planting. Exclude obstacles and earlier openings. Leave the circular centre uncovered to a radius of 3.90 m at (519.5761, −4,608.0255) in local east and north.
2. Inset the allowed footprint by 72 mm before evaluating the 100 mm texel centres. Verify every full texel is inside the surveyed limit. The overlay resolution supports a gradual transition. The tracing accuracy remains limited by 20 cm source imagery, registration and human interpretation.
3. Require five class 2 ground returns within 1.20 m, spanning at most 0.45 m vertically. The 95th percentile fifth-neighbour distance was 0.322 m and all 206,891 candidates passed. Require local RGB mean above 95 and channel range at most 28 within 0.31 m. Exclude 36 unresolved samples and one isolated pixel. Feather inwards over 0.55 m.
4. The result has two connected areas, 603.45 m² north and 1,465.09 m² south. The 2D trace extends into the existing paved ribbon. The shader only reads original mixed ground and grass verge slots 1 and 12. These account for approximately 526.49 m² north and 1,327.11 m² south in projected terrain triangles. No changes to road, paint, hard edging, shadows, plants, sightline masks, mesh topology or physical surfaces are required.

The R8 mask starts at local (500, −4,651) and runs 896 cells east by 1,280 north. The material uses unfiltered texels in a half-open rectangle. It fades out from 185 to 300 m. Unit 8 is restored to its station binding before every pass, and the Mikuni version binds only in the proposed local ground view within 350 m. All control and distant passes retain their station maps.

## Matched browser views

The first experiment restores the two silhouettes in plan but looks soft across the road. The second adds three world-anchored aggregate bands, tapering the finest noise first as a pixel covers more ground. The survey's median RGB means were 145.0 north and 151.7 south on a 0–255 scale. The southern median falls to 136.3 in the first 5 m from the island centre and rises to 151.7 between 7 and 10 m. The chip treatment reflects these differences with restrained relative tones. A photograph's exposure is not a reflectance calibration.

The local `miku1` and `miku2` series use 1,002 × 564 hardware browser captures at 1.4 m eye height, lateral −1.45 m and 81° field of view. The first two images in each set agree pixel for pixel. For the table, count RGB changes from reference ground to the first experiment. Within that changed region, omit the outer four pixels and measure luma detail as the standard deviation of the difference from a one-pixel Gaussian blur.

| Timed m | Yaw / pitch | Reference to first, pixels | First to chip, pixels | First / chip detail, 8-bit |
|---:|---:|---:|---:|---:|
| 6,840 | +20° / −4° | 4,117 | 3,838 | 1.22 / 0.84 |
| 6,868 | +55° / −10° | 86,491 | 82,314 | 0.79 / 2.72 |
| 6,880 | +66° / −10° | 92,109 | 87,794 | 0.89 / 2.78 |
| 6,920 | +26° / −6° | 37,355 | 34,183 | 0.80 / 2.57 |
| 6,945 | +67° / −11° | 88,456 | 82,607 | 0.68 / 2.72 |

Prefer the chip treatment for close side views. The distant approach is slightly smoother. At 6,880 m the mean interior luma shifts from 95.82 to 93.27 and at 6,945 m from 96.76 to 97.00. Low sun casts a broad shadow across the north bay. The shower darkens both surfaces and retains the island. The stills cannot establish temporal stability or wet traction.

The signed static terrain projection uses a four-pixel stride and a 114 m limit. Across the five paired views, 106 of 81,509 pixel centres classified as road or paint changed at the raster boundary. All were exactly one pixel from an unchanged pixel, consistent with antialiasing. No interior road change was found. One pixel at 6,945 m changed in the chip treatment outside the first variant's changed pixels and was also on the margin. Both toll views and the 7,000 m control show zero changed pixels. Submitted triangles, plant counts and draw calls match across all variants. The check does not measure GPU time or certify a drive.

## Repeat locally

Prepare the registered Detailed V9 viewer, FY2019 sheets, civil R1 and selective studies. The first command creates private measurements. Add `--publish` to register exactly one local manifest and one compressed mask with the loopback viewer. The checks reject a different parent, changed mask or conflicting destination.

```powershell
.work/tools/uv.exe run --frozen python -m integrations.sky_mikuni --publish
.work/tools/uv.exe run --frozen python -m integrations.sky_mikuni_view
.work/tools/uv.exe run --frozen python -m integrations.sky_mikuni_view --chips
.work/tools/uv.exe run --frozen pytest tests/test_sky_mikuni.py
node --test site/sky-mikuni.test.mjs
```

The optional `--paired` check reads the original `miku1` captures. The `--chips` check also needs `miku2`. Receipts stay in `.work/skyline/lab/mikuni/`. The manifest `lab-mikuni.json` has SHA-256 `38a698f23d36d1c3f7eb7816574bef2c69f6ef638b4eed08e1f5052cd31c6109`. The single packet is 14,702 bytes compressed, 1,146,880 bytes resident. Neither input photographs nor captured textures are embedded.

出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）を加工して作成。 [Shizuoka Prefecture via AIGID](https://registry.opendata.aws/virtual_shizuoka/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Guide and mapped parking evidence © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), [ODbL](https://opendatacommons.org/licenses/odbl/1-0/).
