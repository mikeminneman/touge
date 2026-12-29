# Signs on the two skylines · 4.CE.007

[Open Route signs on the workboard](http://127.0.0.1:8711/index.html#m/4/route-signs).
The left side of the divider is the archived Build 43 preview. The right side
includes the [road study](CIVIL_STUDY.md) plus these signs. Each viewpoint
looks at the approach the sign serves. The stop sign at Kojiri remains
available as a comparison. The seven new camera views cover five sites.
The morning game captures describe the earlier build. Real sign content
comes from the survey and dated photographs.

## Reading the road

Distances below follow the forward Nagao to Hakone Pass guide in metres.
Reverse means towards Nagao. Plan coordinates use EPSG:6676 easting then
northing, with the original LAS height in metres. The study combines 2019
geometry with later reference views. Precise lettering, colour, dates and
supports are estimates.

| Guide | Direction and finding | What the viewer shows |
| --- | --- | --- |
| 638.1 | [Nagao parking in October 2018](https://fuji3po.com/gotemba/tourist/nagao.html). [Reverse view](https://fuji3po.com/gotemba/img/nagao2.jpg) and [approach from the other side](https://fuji3po.com/gotemba/img/nagao1.jpg) place the small dark board on the median beside the opening. | [Parking camera](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=signs&view=parking&map=0). Reverse drivers see the right turn, P and facilities pictograms. Six airborne returns span about 1.08 by 0.41 m. The face is estimated at 1.16 by 0.50 m. Icon details and the two post positions are approximate. |
| 749 | [The operator’s view towards Fuji](https://siz-road.or.jp/img/top_cate1.jpg) and the forward Nagao view show the lettering on the sloping fascia. | [Forward](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=signs&view=hakoneSign&map=0) and [reverse](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=signs&view=hakoneBack&map=0) read HAKONE SKYLINE. Left and right bands meet at the existing roof ridge. The simplified gate and its higher clearance remain. |
| 4,975.44 | [Kojiri island](BRANCH_PANEL.md). A further blue board faces the branch, 12.64 m left of the through route. The mobile scan gives 10,648 central points on its face. | [Side road](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=signs&view=lakeBranch&map=0). The main vertical legend reads 芦ノ湖スカイライン with a left arrow. The faint second legend stays blank. The earlier K4 and K5 still appear to its right. |
| 7,065.7 | [Operator’s 26 August 2025 Mikuni view](https://www.ashinoko-skyline.co.jp/2025/08/26/2025082602/) shows a red-bordered warning at the first rail end and two yellow diamonds beyond the gap. The 40 is upside down in the opposite lane. | [Reverse warning](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=signs&view=mikuni&map=0). 危険 and この先急カーブ warn of a sharp bend ahead. The position and dimensions are provisional. Check the post at the outside of the rail and its clearance before any native use. |
| 12,939.5 | [Operator’s 26 September 2025 gate photograph](https://www.ashinoko-skyline.co.jp/2025/09/26/2025092602/). The [full view](https://www.ashinoko-skyline.co.jp/ashinoko-20231117/images/2025/09/DJI_0503-2048x1152.jpg) shows separate blue characters on pale panels and a dark-on-light hanging board. | [Hakone Pass](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=signs&view=southSign&map=0) and [distance board](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=signs&view=distances&map=0) face arriving reverse traffic only. The name is 芦ノ湖スカイライン. Distances are 河口湖 60 km, 東名御殿場 23 km and 湖尻（芦ノ湖）10 km. |

## How strong is the location evidence?

The existing Skyline scenery inventory has no traffic sign class populated.
The linked preview cloud is thinned to one point in sixteen. Instead, inspect
the six original project clouds and the connector crop, splitting them at
the project limits. A first screen covered about 23.94 million nearby points
within 12 m of the fitted axis and between −2.1 and +7 m of road height.
The original source coverage varies. It can miss a plate seen edge-on.

The local review scripts in `.work/reviews/roadsigns` group elevated
unclassified points using a 13 cm grid. The screen uses the median of three
nearby ground heights and rejects broad, deep or poorly supported groups.
It returned 170 shapes before identification, including rails, poles and
vegetation. That number is a search result, never a count of real signs.
A tall, narrow plate can also be lost inside a canopy cluster. Only the
Kojiri area has dense mobile coverage. No generic signs were repeated at
fixed intervals.

For Nagao, the bounding centre of the six returns is
(43096.805, −82480.125, 956.065). The first principal axis sets the
orientation. The [generator](../integrations/route_signs.py) checks that
the six samples, alignment and extent still match the registered site.
The plate at 681 m remains unidentified. The small object seen farther
down the median is insufficient reason to repeat the parking sign.

For Mikuni, project the original Ashinoko airborne points onto the linked
road. Use positive offsets on the left in forward travel. The near cluster
has 14 returns at guide 7065.46–7065.94, offset −4.72 to −3.80 m and height
1.15–2.75 m above the local road. Their actual vertical range is 1.36 m.
The two groups of low rail returns end around 7067 and 7055 m. Bright
returns near 7054.1 m include two separate height bands more consistent
with the pair of diamonds. The proposed tall face is 0.55 by 1.65 m at
(43696.20, −86666.47, 1020.82). Its visible road clearance in plan is
0.146 m. Trees, grass and the six-year gap between photo and survey limit
certainty. The open frame-checked draft is
`.work/reviews/roadsigns/ashinoko.json` at local stripe 1950.3365–1970.3387 m.

## Still held for review

* The 2.0 m width disc near 5,016 m faces a different road. It conveys no
  speed limit or width rule for the Skyline. The smaller fee panel there
  has uncertain supports. See [branch survey notes](BRANCH_PANEL.md).
* The two yellow warning diamonds, the 7.0 marker and the possible road
  numeral near 7,055.5 m stay out pending better registration. A single
  road photograph does not establish all their positions.
* The [operator’s service page](https://www.ashinoko-skyline.co.jp/service/)
  and [Fuji board photograph](https://www.ashinoko-skyline.co.jp/ashinoko-20231117/images/2024/10/melodypave2.jpeg)
  show a blue and green メロディーペーブ board reading 200 m ahead.
  That distance is from the sign to a feature. The sign station,
  spring turnoff panel and Shakushi stone marker still need checking.
* Toll prices, temporary closure messages and signals stay out. The
  [Hakone operator changed prices in December 2024](https://siz-road.or.jp/news/4269).
  The study depicts no active traffic controls or gameplay rules.

## Rebuild and inspect

Use the original private Build 43 review, linked road, connector cloud,
local BIZ UDGothic Bold and the earlier road comparison. Run from the root.

```powershell
.work/tools/uv.exe run --frozen python -m integrations.route_signs
.work/tools/uv.exe run --frozen python -m pytest -q tests/test_route_signs.py tests/test_branch_panel.py
node --test site/civil-study.test.mjs
```

The add-on contributes 508 display triangles in a single fixture batch
with one 2048² atlas. Each face has a metal back or a closed backing.
The [viewer](../site/civil-study.mjs) checks the matching archive, frame,
orientation, layer names and hashes. Tests project each camera onto its
target and check that the panel corners fit. The low signs clear the
archived road surface in plan by 1.143 m at Nagao, 10.794 m at the branch
and 0.146 m at Mikuni. At Mikuni the original white line forms the outer
edge. Measuring asphalt alone gives 0.158 m on Build 43. The revised
asphalt reaches the rim and the paint sits inboard. Comparing the complete
surface gives the same 0.146 m clearance on both. The branch apron is
0.522 m away, closer than the through road.
See the [branch checks](BRANCH_PANEL.md). These are preview checks.

Use `build/skyline/route-signs/skyline-signs.glb` alongside the existing
civil GLB. The add-on uses local east, up, south in metres with the same
origin. Keep the companion JSON alongside it. The preview lives separately
under `site/generated/projects/skyline/route-signs`. The earlier handoff
remains unchanged. No collision, manual scenery or game files are edited.

Survey processed by Touge from Shizuoka Prefecture, VIRTUAL SHIZUOKA
FY2019 LP and MMS Ground via AIGID, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
[Source and artwork credits](../DATA_SOURCES.md).
