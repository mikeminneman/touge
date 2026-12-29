# Review a Skyline drive

[Open the local drive](http://127.0.0.1:8711/drive-frames.html?run=morning43#49) · [Morning checklist](http://127.0.0.1:8711/morning.html) · [Timing](../scripts/skyline_timing.py)

Use the topic menu and arrow keys. Frame numbers always refer to capture order, even after filtering. Select the large photo for the original. To share a finding with another worker on this machine, copy the local address including the frame number after the #. It requires the same private archive.

## Build 43 observations

All 69 captures came from the morning Free Practice session identified by the operator. The HUD clock advances across the set. The screenshots leave gaps between observations. Frame 69 shows FINISH, the S3 time 11:42.957 and a separate +113.000 penalty. An earlier S1 is visible at the junction. The captures do not resolve every penalty, the second split time or sustained frame rate.

| Frames | What to check | Action |
| --- | --- | --- |
| [3–10](http://127.0.0.1:8711/drive-frames.html?run=morning43#7) | Grass on the Hakone apron in the wrong-way sequence | Test the paving around the islands independently of lane validity and the exit kerb. |
| [14–21](http://127.0.0.1:8711/drive-frames.html?run=morning43#17), [34–37](http://127.0.0.1:8711/drive-frames.html?run=morning43#36) | Brown points interrupt a narrow strip along the wall base. Light facets repeat across exposed cuts. | Compare terrain classification and wall contact in section before changing the finish. |
| [22–25](http://127.0.0.1:8711/drive-frames.html?run=morning43#25), [62](http://127.0.0.1:8711/drive-frames.html?run=morning43#62), [69](http://127.0.0.1:8711/drive-frames.html?run=morning43#69) | Grey-blue hill, thin blue slivers and pale patches on the far slope | Compare terrain coverage, material boundaries and level of detail. The second view is off the road. |
| [27–29](http://127.0.0.1:8711/drive-frames.html?run=morning43#28) | Kojiri fork, adjacent pale pavement and a return warning | Check the main line, directional cues, pace call and recovery boundary. The branch being paved says nothing about timing eligibility. |
| [49](http://127.0.0.1:8711/drive-frames.html?run=morning43#49) | Grassy shoulder beside the red bars at 9.7 km | The view cannot reveal the profile below the lip. Keep the [right bank warning](RIGHT_DROP.md). |
| [50–52](http://127.0.0.1:8711/drive-frames.html?run=morning43#51) | Several centre and edge line bends persist between captures | Check guide 10,400 to 10,700 m in the Minami survey, including road support and the path of the visual paint. Preserve genuine changes of width and crossfall. |

## Import another run

Keep a selection under an ignored path such as `.work/reviews/my-drive/selection.json`. Choose a new, simple run ID and the original archive number. Copy its `manifest` digest from the matching row in `site/generated/projects/skyline/builds.json`. Supply JPEG base names and full lowercase SHA-256 digests in the private selection. The example uses placeholders. Never commit the selection or game images.

```json
{
  "id": "my-drive",
  "build": 43,
  "manifest": "<registered package manifest sha256>",
  "frames": [
    {
      "file": "first.jpg",
      "sha256": "<original jpeg sha256>",
      "km": 0.0,
      "clock": "00:00.000",
      "penalty": null,
      "context": "start",
      "tag": "Start",
      "note": "Stationary at the start line."
    }
  ]
}
```

Use one capture per advancing clock reading. Split restarts into separate selections. Use a whole number of seconds for a displayed penalty or null for no indicator. Keep decreasing distance in a reverse sequence. Use `lane`, `reverse`, `off`, `uncertain`, `start` or `finish`. Read these values manually from the original. The importer checks identity and structure. The operator associates the drive with the selected build.

```powershell
.work/tools/uv.exe run --frozen python scripts/drive_frames.py --selection .work/reviews/my-drive/selection.json --photos $photoFolder
```

Set `$photoFolder` to the directory of originals. The import creates an immutable numbered set under the ignored local site tree and refuses to replace it. Open `drive-frames.html?run=my-drive#1` on the local dashboard. If the stage, collision or survey frame no longer matches the timing file, the viewer keeps the photos without 3D jumps. These jumps estimate a forward camera location from rounded HUD distance and the archived gate curve. No photo changes survey data, stored driver responses or installed game files.
