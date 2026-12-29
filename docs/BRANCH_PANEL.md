# The Ashinoko sign on the Kojiri side road

The blue board is on the island, 12.64 m left of the forward survey
at guide 4,975.44 m. It faces drivers approaching from the east.
The main legend reads **芦ノ湖スカイライン** in two vertical columns,
with a left arrow below. The smaller legend is uncertain. The
[optional panel](../integrations/branch_panel.py) leaves its area blank
and omits the associated arrow. Keep the [existing two signs](CIVIL_SIGNS.md)
and their supports in place.

## How to check the observation

Use FY2019 MMS Ground 08MF8048, source 116, in EPSG:6676 easting,
northing and the original LAS elevation, all in metres. Screen the box
E 43589.61–43590.30, N −85216.50 to −85215.70, Z 851.14–852.19.
There are 10,648 samples above intensity 12,500. Fit the dominant plane,
excluding the post and folded edges. Iterating with a 10 mm tolerance
on the inner region gives an outward normal of (0.881, 0.469, 0.069).
It points east and slightly up. On this plane 7,849 samples are within
14 mm, above intensity 10,000 and within the wider face window.
This is agreement within a single scan.

Plot the colour returns with increasing horizontal distance towards
the observer's right, (−0.470, 0.883, 0), and vertical distance along
the plate. This orientation makes スカイライン the left column. The
rectangle from the trimmed spread is 0.611 × 0.908 m, centred on
(43589.952, −85216.120, 851.650). The post follows the slight lean.
The median height of 34 nearby ground-class returns inside 16 cm of
the estimated foot was 850.132 m. No elevation correction was applied.

The [generator](../integrations/branch_panel.py) draws new lettering and
an arrow with the local [BIZ UDGothic Bold](https://github.com/googlefonts/morisawa-biz-ud-gothic/blob/main/OFL.txt)
font. The blue, 18 mm folded panel depth and 64 mm octagonal support
diameter are artistic estimates. The panel and post together use 40
triangles. The proposed foot at 849.70 m passes below the archived
Build 43 grass by at least 347 mm at all eight corners. The plan-view
envelope clears the island kerb by 322 mm and the branch apron by
522 mm. These checks use the local display model. Check visibility
in motion separately.

## Other checks

* At 4,968 m on the right, the shorter K2B blue face is a price table.
  No complete second support was resolved. Its partly observed neighbour,
  K2A and K3 remain open. Keep prices and incomplete boards out of the study.
* Near 4,967 m the two small orange discs appear consistent with island
  reflectors. Their support and kerb positions need a separate comparison.
* At about 5,016 m, 11 m right, a red-ring disc beside another road has
  opposing horizontal wedges consistent with maximum width (322) in
  [MLIT's sign chart](https://www.skr.mlit.go.jp/road/hyousiki/h_annai/roadsign/files/dourohyousikiichiran.pdf).
  Its lower panel is unclear. There is no basis for assigning that
  restriction to the through lanes.

Run `uv run --frozen python -m pytest -q tests/test_branch_panel.py` for
the facing, closed solids and buried-foot tests. Keep this visual
proposal separate from the base stage and the original survey.

Survey processed by Touge from [VIRTUAL SHIZUOKA FY2019 MMS Ground](../DATA_SOURCES.md),
Shizuoka Prefecture via AIGID, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
