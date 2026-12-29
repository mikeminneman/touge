# Fuji through the windscreen

[Play the Ashinoko approach](http://127.0.0.1:8711/fuji-drive.html?view=N6200). Start here for a forward-facing view north. At 72 km/h a driver would have about 5.6 seconds to see most of the upper cone. Southbound the best supported pick is a [brief look at the right edge](http://127.0.0.1:8711/fuji-drive.html?view=S3675). Leave the intervening vegetation in place.

## What to look for

The first [relief study](FUJI.md) tested a ray to the official summit. A clear ray can be misleading. At [3,721 m southbound](http://127.0.0.1:8711/fuji-drive.html?view=S3721) only ten of 2,061 high terrain pixels remain visible, even though the ray reaches the reference point. Four metres later the hill obscures the whole top. At the [toll plaza](http://127.0.0.1:8711/fuji-drive.html?view=N12939) the centre view hits the building. Switch to the two lower eyes. Counting the glazing as opaque, the left eye sees 99.91% of the upper cone and the right 65.98%.

Each metre in the table follows the road guide, including approaches. The distance decreases when driving north. The window requires the highest rendered point and at least 75% of the cone above 3,200 m to appear at **all three eye positions**. The pixel check is a separate 1,920 × 1,080 projection at the centre of the selected view. The last column counts earlier 5 m survey checks along the window that have no nearby or higher ambiguous class 1 returns on the ray. All five selected centres are unflagged. Scattered returns can indicate unmodelled vegetation. They cannot certify a clear sky.

| Driving north | Centre high pixels visible / total | Three-eye window | At 72 km/h | Unflagged |
| --- | ---: | ---: | ---: | ---: |
| [Nagao, 620 m](http://127.0.0.1:8711/fuji-drive.html?view=N620) | 1,533 / 1,533 | 745 → 562 m | 9.15 s | 26 / 37 |
| [2,080 m](http://127.0.0.1:8711/fuji-drive.html?view=N2080) | 1,508 / 1,508 | 2,151 → 2,033 m | 5.90 s | 22 / 24 |
| [Ashinoko, 6,200 m](http://127.0.0.1:8711/fuji-drive.html?view=N6200) | 1,278 / 1,278 | 6,260 → 6,148 m | 5.60 s | 20 / 23 |
| [Shakushi, 9,335 m](http://127.0.0.1:8711/fuji-drive.html?view=N9335) | 1,530 / 1,530 | 9,404 → 9,289 m | 5.75 s | 18 / 23 |
| [10,630 m](http://127.0.0.1:8711/fuji-drive.html?view=N10630) | 1,067 / 1,085 | 10,675 → 10,588 m | 4.35 s | 16 / 18 |

Southbound, 3,675 m retains 2,441 of 2,749 pixels with no earlier survey flag. The model opens up again at 3,705 and 3,750 m. Hundreds of unclassified returns near the sightline make both openings uncertain. Keep them for checking **missing vegetation**, without assuming a postcard view exists on the real road.

## What the percentages mean

The dashboard trace uses angular samples at one metre intervals. Its estimate can differ from the higher resolution pixel check. It counts the fraction of high terrain in the lens after intervening triangles and tree envelopes. Gaps skip positions more than 46.5° off the summit bearing. Eye height is 1.32 m on the centreline or 0.965 m at 1.10 m either side. The lens is 80° horizontal at 16:9 and pitch is −3° relative to the road. The atmosphere slider changes the appearance independently of the geometric score.

The Build 19 viewer draws its 3,393 tree locations and the registered road, terrain and roadside objects. The proposed percentage uses earlier [Build 16 planting trials](BANKS.md) in a separate visibility calculation. It adds the nine earlier trees, eleven proposed fringe trees and 1,416 low plants at their original test positions. Six of those roots need new heights for Build 19. The new fringe intercepted no upper cone samples in either direction at any eye position. Recheck the final regenerated plan before release.

At the 80° lens, 2,371 northbound and 28 southbound metre samples passed all three eye tests. At 65° the counts fell to 2,109 and one. The difference matters when comparing with driver footage. There is no guarantee of a matching in-game culling distance or a clear day.

## Replaying the study

Use the frozen local inputs with a fresh output path. The scan reads the whole route in both directions. The packer stores the guide and eight short sections of the visibility table. It reuses the archived meshes and textures and never changes them. The viewer uses the versioned result under `site/generated/fuji-drive/v2`. The study adds 1,193,491 local bytes and no new game asset or geometry.

```powershell
$archive = "site/generated/projects/skyline/history/b19"
$a = "site/generated/trackside/v3"
$b = "site/generated/trackside/v4"
$scan = ".work/fuji-scan-replay"
node --v8-pool-size=1 scripts/fuji_scan.mjs $archive $a $b $scan --target 20674.427934839438,-70886.67185253251,3776
uv run --frozen python scripts/fuji_windows.py $scan $archive $b .work/fuji-clips-replay N6200 N620 N2080 N9335 N10630 S3675 S3721 N12939
```

Target coordinates are absolute E, N and height in metres. Horizontal reference JGD2011 Japan Plane Rectangular CS VIII, EPSG:6676. Original LP heights are preserved. The Kengamine reference is 3,776 m above sea level. The sampled peak reaches 3,753.63 m and is offset in plan. Preserve that difference as a check on resolution and vertical references. Source credits include 出典：国土地理院, Shizuoka Prefecture VIRTUAL SHIZUOKA FY2019 CC BY 4.0, USGS SRTM via Mapzen and © OpenStreetMap contributors ODbL. Contains modified Copernicus Sentinel data 2023.

[Mamusi Taka’s Mikuni Pass photograph](https://commons.wikimedia.org/wiki/File:%E5%AF%8C%E5%A3%AB%E5%B1%B1_-_panoramio_%289%29.jpg), 15 September 2011, [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/), gives a regional reference about 970 m along the guide from the Ashinoko control. It looks sideways from near the pass. It does not validate the precise driver camera. See the [source ledger](../DATA_SOURCES.md).
