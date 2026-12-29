# Nagao under daylight · 4.181–186

[Drive photos](http://127.0.0.1:8711/drive-frames.html?run=nagao-grass#6) · [Hillside comparison](http://127.0.0.1:8711/grass.html?pilot=slopes) · [Distant ridgelines](http://127.0.0.1:8711/worlddem.html#hakone)

## What the drive showed

The nine private, unedited images show the Nagao and Minami trial on the original Build 43 stage. [Frame 3](http://127.0.0.1:8711/drive-frames.html?run=nagao-grass#3) confirms individual panicles and layered foliage in ACR. [Frame 4](http://127.0.0.1:8711/drive-frames.html?run=nagao-grass#4) shows separated clumps, similar pale heads and a bare verge. Frame 6 puts a dense bank in front of a nearly uniform hill. The field stops at timed 200 m. The HUD is rounded and the car is off the road in that frame. No exact world location for an individual pixel follows from the display. [Frame 9](http://127.0.0.1:8711/drive-frames.html?run=nagao-grass#9) shows the original canopy and broken paving. There is no evidence of a failed load of the revised station. It was absent from this build.

**Cover rule.** Every visibly bare patch needs an explanation. Record the source or deliberate clearance, its extent and the affected layer. A ditch may exclude tall grass and still support low fringe. Unsupported or missing survey evidence stays unresolved. A broad exclusion against tall plants cannot certify bare soil. Keep exposed rock, maintained areas, lanes, structures, drains and necessary sightlines clear where evidence supports them. Use deterministic low growth and shade on suitable ground, then a separate mix of taller forms with irregular flowering. Check the silhouette in motion and cap work by what the camera actually draws.

## What the other track does well

The [OpenRoadLiDARCommunity release](https://www.overtake.gg/downloads/hakone-skyline-ashinoko-skyline-10-1km-lidar-scanned-alpha.89202/) describes a 10.1 km road to Shakushi, with both directions and 16 grid spots each way. Its generator uses the same regional survey family and OSM, with WorldDEM for the distance and some Poly Haven textures. It requires Custom Shaders Patch and was tuned with Pure. The page does not disclose a grass algorithm, draw distances or how shadows were made. No game files were downloaded for this comparison.

| Public reference | Difference visible in our drive | Test for Touge |
| --- | --- | --- |
| [Roadside gallery view](https://www.overtake.gg/attachments/hakonev0-68-webp.984507/) shows low foliage connecting shrubs and crowns, a dark inside bend and branch silhouettes across a coursed wall. | [Our wall at 6.6 km](http://127.0.0.1:8711/drive-frames.html?run=morning43#36) has a diamond pattern but clear gaps behind the crest, pale cut edges and exposed seams at the toe. | Address the exposed terrain and wall fit first. Use continuous understory at the foot and inspect cast shadows across the wall. Compare at noon and low sun with the same in-car camera. |
| The gallery bend has progressively lighter haze in the background. Red speed bands, cable posts and two readable signs supply scale. | The 0.2 km approach shows widely separated trees and a nearly single-colour middle distance. | Preserve mapped openings. Vary ground tone using local growth evidence, then compare the same view with distant haze. Only place signs or bands where the route supports them. |
| [Car portrait](https://www.overtake.gg/attachments/screenshot_cky_porsche_992_gt3_weiss_2025_manual_roadgen_zz_pipe_10km_final4_6-11-126-14-11-17-webp.987220/) uses a low angle, dark foliage and strong background motion blur. | The bonnet images expose individual edges and long empty areas in direct midday light. | Judge both with comparable weather, speed and exposure before crediting a particular shader or texture. |

Our demonstrable advantage is route coverage. The timed stage runs about 13.60 km, another 3.5 km past the length of that release. We can inspect both plazas, audit clearances, trace a misplaced object to its source and replay placement and collision checks. The other project's internal checks are unknown. No comparative claim about driving physics, accuracy, frame rate or overall track fidelity follows from two promotional images. The current grass close-up is promising. The open shoulders, repeated white heads and abrupt boundaries still need work.

## The approach experiment

The first trial deliberately ended at 200 m. Simply extending its rules to 650 m would plant 1,606 additional patches, all before 238 m. An off-road parking polygon on the left and a toll connector reserved both sides through about 689 m. The second pass replaces those two coarse holds in the study only. Under a new envelope check, additional planting inside those windows stays over 8 m back from the road edge and over 6 m clear of the mapped parking footprint. Guide 674–824 m stays protected. Mapped buildings, service roads and footpaths also receive 6 m margins. The separate apron, gate, cable, collision-free object and line-of-sight checks still apply.

Seven local FY2019 Virtual Shizuoka LP Ground tiles (08MF7046, 7047, 7056, 7057, 7058, 7067 and 7068) supply a full-density approach crop of 5,322,124 points across section boundaries. Of 95,436 candidate locations, 47,871 passed the elevation and growth tests, and 22,883 survived all checks. Packing selected 5,804 patches, 1,892 left and 3,912 right. Of these, 2,673 are over 20 m from the edge. A separate reconstruction found the nearest envelopes at least 15.91 m from parking, 6.15 m from the driveway and 6.02 m from the tested footpaths. The proposal retained 30,116 clear lake rays and screened 69,960 summit camera positions.

The optional 768 × 768 shade map estimates cover on one-metre cells using 25 cm return bins and broad mapped habitat. It affects only the local preview terrain lighting. Its 133,581 cells with signal are neither surveyed grass area nor a cast-shadow simulation. The map fades over the outer 12 m. Missing ground, uncertain classes and unsupported slope cells keep their original colour. The near verge, gate reserve and distant tree silhouettes remain open issues. The local tree proxies and grass lighting differ visibly from ACR.

## Reproduction and checks

Use the locked dependencies, [original pilots](GRASS.md) and the same private Build 43 manifest. All output locations must be fresh. Sources and credits are recorded in [DATA_SOURCES.md](../DATA_SOURCES.md).

```powershell
uv run --frozen python -m integrations.nagao_slopes extract
uv run --frozen python -m integrations.nagao_slopes control --manifest $manifest
uv run --frozen python -m integrations.nagao_slopes fit --manifest $manifest
uv run --frozen python -m integrations.nagao_slopes publish
```

The last step writes the isolated local comparison. To reproduce the separate **offline** package from the registered toll trial and first paired grass distribution, run `uv run --frozen python -m integrations.toll_grass paired-02` with a fresh label. The six files total 747,148,282 bytes. Both detailed booths, the island and wing paving and the shaped exit kerb are present. The retained 20,628 station triangles and texture were checked in the packed stage. Independent readback matched all 4,852 prior instances, all 9,888 proposed grasses within 0.40 mm and all 856 collision bodies. The off-line kerb collision retains its original shape. The later neighbouring buildings and raised lettering, taller plant trial, new 650 m field and WorldDEM comparison are separate. None of these commands changes the installed stage.
