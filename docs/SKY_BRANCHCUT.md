# Three bamboo crowns

[View the optional treatment looking left at 9,320 m](http://127.0.0.1:8711/growth.html?scene=tour&branchcut=1&m=9320&yaw=-31&pitch=-7&fov=94). The switch needs Varied stands. Removing that hedge family clears the switch. Ridge drive keeps all the original sprays by default.

Three unprotected bamboo clumps at 9,315.135, 9,323.663 and 9,352.153 m have conspicuously regular outlines in the driving view. The trial hides three secondary sprays per clump on the closest two levels of detail. It leaves the far silhouette and all root positions unchanged. The marks are temporary values in a draw buffer, keyed by packet and source row. The same choice applies to the shadow pass. The gate requires the specific control, hedge kit, all 829 retained original shrubs and the existing [Sprays](SKY_SPRAYS.md) selection.

Eleven geometry projections along the left bank found terrain behind the 1,749 exposed ground pixels. A separate 44-case draw audit inspected 3,128,976 attributes. The only differences were 64 eligible stratum marks. The actual two-direction camera review found changes in 9 of 21 views, the largest at 9,350 m left. The opposite view stayed unchanged there, as did both directions at 7,350 m. All 21 resets were byte identical. Submitted counts were stable.

The change looks modest. Adjacent protected clumps retain their round shape. There is no basis for extending this exception to a whole section. The static comparisons do not establish moving clearance or a change in game performance.

## Local replay

Use the same private survey, plant plans, [Sprays](SKY_SPRAYS.md) and Edge holds. The generator checks the output before writing. Copy just the small JSON into the local preview if the digest matches. Keep it out of source control.

```powershell
& .work/tools/uv.exe run --offline --frozen python -m integrations.sky_branchcut
Copy-Item -LiteralPath .work/skyline/lab/branchcut/lab-branchcut.json -Destination site/generated/projects/skyline/growth/lab-branchcut.json
$env:TOUGE_BRANCHCUT_REPLAY='1'
& .work/tools/uv.exe run --offline --frozen pytest tests/test_sky_branchcut.py -q
node --test site/sky-branchcut.test.mjs
Remove-Item Env:TOUGE_BRANCHCUT_REPLAY
```
