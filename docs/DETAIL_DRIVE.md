# Skyline Detailed · 4.199–202

This drive follows [the rally controls release](RALLY_CONTROLS.md). Its six private files total 762,582,542 bytes, up 8,485,264 bytes. It retains the 21,782 grass and low cover placements, the Nagao hillside, both stations, five neighbouring buildings, Deep Blue, twelve crew members and nineteen props.

## Drive checks

Use the in-game distance from the timed start. Compare similar weather, lens and time of day with the last drive. Keep the road and visibility holds open.

| Timed km | What to look for |
| --- | --- |
| 0.00–0.65 | Start desk and crew, grass and the transition across the Nagao hillside |
| 0.95 and 6.41 | Stone cut edges, especially the two jagged banks |
| 5.70 | Light and shade across the steep bank and grass verge |
| 10.71 | Pavement under the security car and two crew on the left |
| 11.25–11.94 | Minami mowing, open lake views and hill detail at distance |
| 13.54–stop | Last lake opening, flying finish and control crew |

The [terrain comparison](http://127.0.0.1:8711/art-pass.html?m=12202&yaw=-66&pitch=0&mode=detailed) shows the artist's target. The [placement plan](http://127.0.0.1:8711/rally-controls.html#layby) shows the installed group. Check shadows, texture streaming, pop-in and frame times in ACR.

## Native changes

- The [art study](ROUTE_ART.md) provides the regional colour, eight survey-supported hill charts and the roadside masks. The existing vista material now samples one 4096-square BC1 atlas with 13 levels. The 1024-square hill chart covers 7,268 triangles. Another 946 vertex records carry UV splits. All 1,132,548 vista triangle corners keep their positions and shading.
- The native ground blends use the available grass, soil and stone layers at 401,131 vertices. Lighting changes use 1,219 matched normals and tangents. The browser's second colour projection, camera-dependent tint and procedural plant tiles cannot be reproduced exactly with this material. No additional plants were placed.
- The [Lake View bay](LAKE_VIEW.md) uses the existing paved material on 334 whole triangles. Rebinding checked the ordered corners within 0.084 mm and the three padded footprints with over 1.92 m to the edge. Grass physics remain under the new finish. The paving edge follows existing terrain triangles.
- No new draw section. The package comparison preserves 251 chunks and 1,891 other exports in the gameplay cell. The stage texture and visual mesh were read back after packing. Driving behaviour and appearance remain for the in-game check.

## Repeat the private build

Start with the verified local rally distribution, reviewed-v2 survey, [Lake View apron](LAKE_VIEW.md) and the matching [route art outputs](ROUTE_ART.md). The named run must be new. The command stops on changed geometry, versions, atlas or placement inputs. It does not install anything.

```powershell
uv run --frozen python -m scripts.detail_drive detailed-repeat
```

The material ticket is in `.work/skyline/detail-review/detailed-repeat`. The checked output is under `.work/skyline/detail-native/detailed-repeat`. Keep all generated inputs, test views, game files and outputs local. Use only the six standalone files under `dist` with the [guarded switch procedure](RALLY_CONTROLS.md) and an independently verified prior release. The reverse dry run checks the saved distribution without switching the installed stage.
