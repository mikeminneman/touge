# Reviewing the southern red bands

[Open the local panel viewer](http://127.0.0.1:8711/panels.html) after preparing the survey evidence. It compares 22 Shakushi panels and 40 Minami panels with the FY2019 observations. No stage build or game installation is required.

## Generate the evidence

From the repository root, with the existing Skyline, Shakushi and Minami surveys available, run

```powershell
uv run --frozen python scripts/panel_evidence.py
```

The exporter reads the [reviewed register](../routes/skyline.vermilion.toml), the linked road and mesh, the two source roads, local ground crops and width review files, plus the two original orthophotos. It writes only `site/generated/projects/skyline/panels/index.json`. Keep this derived file and the original data local. The page and tests contain no survey imagery.

The optional arguments `--survey`, `--register` and `--output` accept the linked processed survey directory, TOML file and generated output directory. The input section folders must remain alongside the linked survey. Original orthophotos resolve under the corresponding local data tree. A failed replay leaves any earlier successful export in place.

## Inspect a panel

- Choose a numbered band, or focus a band and use the left and right arrows. The link records the selected panel. A guide link such as [11,449 m](http://127.0.0.1:8711/panels.html?m=11449) selects the nearest fitted centre. Distances refer to the forward guide in metres.
- [Panel 21](http://127.0.0.1:8711/panels.html?panel=21) shows how faint the aerial colour becomes near the end of Shakushi. The amber shortcut cycles through seven cases where the weaker half has under 7 levels of red contrast. The detector still requires at least 3.5 levels on each half.
- [Panel 40](http://127.0.0.1:8711/panels.html?panel=40) shows disagreement between the aerial and laser positions at Minami. The blue shortcut cycles through 12 cases at least 30 cm apart. Every accepted panel remains inside the detector’s 46 cm limit. These shortcuts only guide inspection.
- Turn off the outline to inspect the underlying signals. Show both lanes to check for a comparable opposite-lane peak. Isolate held returns to see what remained outside the fit. Held points share the same airborne acquisition.
- The table compares each half to both adjoining patches. It lists point counts in travel order. The ground checks retain all 376 warnings across the 382 half-metre rows. Expand the nearby road rows to inspect their original reasons. Each row belongs to the nearest panel on its bend for navigation, with ties assigned southward.
- **Driver’s view** starts 8 guide metres before the selected panel. **Overhead** centres on it. The page checks the current scenery index or a requested local archive with `?build=N&panel=21`. It distinguishes the matched panel pass, a preview without it and a different record. A missing or wrong-frame preview leaves the source inspection available. Check actual driving quality separately.

## What the plots measure

Both views use the same local tangent plane. Southbound travel points upwards. Positive lateral distances are to the driver’s left of the fitted axis. The fitted centre is evaluated at +1.40 m. The mint outline retains the measured skew and shows only the chosen half-metre display crop. True edge locations, material, wear, purpose and traction remain uncertain.

The aerial chart shows the red channel minus the mean of green and blue. Values are relative to neighbouring asphalt. Cells represent the detector’s sample grid, every 20 cm along and 10 cm across the road. Source pixels are 20 cm. Projecting both ends of each row preserves registration through the bend. The laser chart uses intensity relative to the stronger adjoining asphalt patch in the fitted lane. Display colours and dot sizes are illustrative. The numerical table uses the individual detector comparisons described in [Vermilion](VERMILION.md).

The exporter reruns the production detector and requires the original evidence digest. A second read must reproduce every panel record before extracting the local samples. The linked frame, source frames, coordinates, elevations, bank, crown and warning masks must agree. The section reviews must match the original distance and elevation rows. No output is used to change the detector, mesh or collision.

Run the synthetic checks with `uv run --frozen pytest -q tests/test_panel_evidence.py` and `node --test site/panels.test.mjs`. The Node suite also checks the complete local export when present.

Virtual Shizuoka FY2019 LP Ground and Ortho, sheets 08MF9150 and 08MF9173, Shizuoka Prefecture via AIGID, processed by Touge under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. Geographic calculations use JGD2011 EPSG:6676 easting and northing metres and the original survey elevations. Absolute vertical accuracy remains unverified.
