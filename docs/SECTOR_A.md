# Skyline Section A

Private preview on Detailed 4.201 and V9 `bceeb93f22d4a11d`. The lead owns integration, the board and publication. No geometry, collision, route override, existing plant, game or package changed.

## What the cameras and survey show

I compared 176 matched local captures. These cover left and right in 44 consecutive 50 m bins, starting at timed zero and ending just before 2,200 m. Each camera uses 94° field of view, −1.45 m lateral, 1.4 m eye, −7° pitch and −31° or +31° yaw. The comparison uses the same main population with lighting and distance options. Optional thickets are off in these images and remain in the spacing check.

The 88 individual notes in `review.json` classify 31 growing, 23 thin, 18 open, 13 bare and three uncertain. A bin labels one camera and its forward view. A visible feature can fall beyond its bin. `observations.json` gives complementary site counts by root station, on the corresponding side and 0.25–8 m from pavement. These are sample counts with varying lattice density. Do not interpret them as area percentages.

| Timed metres | Evidence and disposition |
| --- | --- |
| 0–55 | Hold both sides, including the hollow and all lines of sight into it. Retain the existing review warning. |
| 55–350 | Strong coverage on the pilot and near the posts. The bare rear opening includes unknown habitat. No additional roots here. |
| 350–700 | Service strips, turnouts, access and buildings remain protected. The older metre grid left substantial gaps on both outer banks. Direct checks support 709 additions here, including 156 on the left at 550–600 m. |
| 850–1250 | Mottled left cuts have weak agreement or steep grades. Keep the independent left guide hold at 1191–1253 m. The right openings are mostly on protected summit lines. Five short patches clear the tests. |
| 1350–1450 and 1800–1850 | Soil meets or penetrates the diamond wall base. The short wall near 1800 m has a wavy cap and the stripe appears uneven. Record these separately and keep the geometry visible. |
| 1600–1800 | One low patch on the left beyond the reserved strip and six in supported right openings. Preserve the view of Fuji. |
| 1850–2200 | Broad shoulders coincide with turnout holds at 1900–1950 m. Preserve the edges, service space and steep cut into Section B. |

The private `hakone.png` compares the same straightened corridor with and without the additions. Its dots show roots. Consult the registered viewer for visibility through foliage.

## Method

Use B43 frame `a4d5ebe7fbf8424ccc68` and the coordinate convention in [Growth limits](GROWTH_LIMITS.md). All horizontal measurements use local east, north in metres. Survey Z is LAS height. The geometry fit subtracts 907.9273217012517 m internally, then emits Stage IR east, absolute up, south.

1. Read the 146,497 registered sites including 100 m overlap on both ends. Match the unambiguous displayed slot 1 or 12 to ground type 1 or 2 within 1 mm. Keep the ordinary R1 hard and soft rules, both pilot populations, original views, cuts, access, hollow and edge holds. Never use the selective lawn exception. Require an existing opening outside prior non-tree bounds with scrub, bamboo, woodland or mixed habitat.
2. Of 3,388 possible centres, 2,895 had owner zero in the earlier observation grid. This means no cell record there. It does not prove absence of a survey. Re-read eight registered FY2019 LP sheets with a halo and the corresponding orthophotos. Preserve prior conflicting observations. Check each proposed site on its own observations. Do not extrapolate a district-wide correction from these gaps.
3. Fit at least nine local class 2 points within 0.85 m, three quadrants, nearest below 0.42 m, normal within 16°, RMS below 95 mm and elevation within 160 mm of the displayed ground. Require separate, irregular elevated returns in three quadrants plus a five-sample aerial colour screen. Exclude isolated, neutral or clipped surfaces. Colour and class 1 returns cannot independently identify vegetation.
4. Require two low and three middle returns locally for short growth. Taller clumps require six middle returns, a grade below 45° and the stronger adjacent stand and local height checks in `growth_limits_tall_sites.strong`. Cap the entire tall envelope to the smaller of the two measured estimates. Use the existing Bamboo kit in mapped bamboo and Coppice elsewhere. Those models and exact locations are artistic choices.
5. Use world-space variation, slot and contact checks, then test every fitted alternative against visibility. Thin the survivors by physical radius. A short alternative and a tall alternative cannot occupy the same root. No new roots approach the Section B boundary. The last addition is at 1753.92 m.
6. Verify the 16-column Stage IR and the V9 36-byte record independently. Test the 26 or 48 distinct basal endpoints and quarter points along every basal edge across all three levels of detail, with the exact current display triangles. Recompute padded bounds, contacts and root spacing after packing.

## Handoff

The private folder is `.work/skyline/lab/sectors/a`. The original masks, atlas and vegetation remain independent. The opt-in layer contains 335 bamboo clumps, 176 coppice clumps and 210 short skirts, 721 total. Two generations match exactly. Static all-visible costs are 83,244, 34,076 and 10,276 triangles by level, with 25,956 uncompressed instance bytes and no new texture. The animation envelope would need a separate check for wind.

| File | SHA-256 |
| --- | --- |
| `review.json` | `d24c39d30d128ab3cbc7e0dd0808b939104db66475eb1a39daeaab24c74b4d4b` |
| `observations.json` | `7a26f5b9015ccbefabecf09cba250bf45df2ffbb3e71902c2eef6dcce501214e` |
| `plants.jsonl` | `f2f5e94b128145ad648e7bfab20cde95c464f97b710c183c269836be2da7f6f5` |
| `receipt.json` | `8c6437fd6d969cec8da42982ce4559dadfbeb7d6cc72b97cddf4ced2be72ed2c` |

There were 2,273 fitted alternatives, including overlapping proposals for the same centres. The original summit check held 368. The independent ray test held 361 within that set. After thinning, none of the final placements intercept the 69,960 summit, 30,649 lake or 5,640 station approach and chase rays. A conservative plan hull sweeps both road edges over 46 consecutive guide stations to protect at least 40 timed metres in either direction around the proposals. These tests cover the specified views only.

The replay checks 74,970 contacts per representation. Maximum root displacement on packing is 0.054 mm. Minimum spacing is 0.458 m to prior roots, 0.777 m between new roots and 440.259 m to the nearest optional thicket. Minimum horizontal clearance after reach is 0.138 m hard, 0.153 m soft, 1.740 m pavement and 1.794 m swept road. Additional event, gantry and lot margins exceed 2 m. This is an offline check. An in-game drive remains separate.

## Replay

Use the local registered files and frozen lockfile. From a clean private output folder, run the following. The commands refuse to overwrite reviewed files. For a second generation against existing survey archives, run only the last generator with an unused name such as `repeat2`.

```powershell
uv run --frozen python -m integrations.sector_a_survey
uv run --frozen python -m integrations.sector_a_review
uv run --frozen python -m integrations.sector_a_evidence
uv run --frozen python -m integrations.sector_a
uv run --frozen pytest -q tests/test_sector_a.py
```

Original survey, private frames and generated files stay outside Git. Credits follow [DATA_SOURCES.md](../DATA_SOURCES.md). Processed by Touge from Shizuoka Prefecture VIRTUAL SHIZUOKA FY2019 LP and Ortho via AIGID, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). 出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）を加工して作成。 Guide and mapped data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. Habitat from the registered Japanese Ministry of the Environment vegetation survey.
