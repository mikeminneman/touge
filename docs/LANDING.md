# Recovering a compact display surface before a side-road cut

The compact display mesh sometimes bridges a dip in the original ground. At Kojiri the shortcut raised a small part of the side road by more than 30 cm. The optional recovery step restores a few vertices and reconnects the neighboring display triangles. It leaves collision, the driving mesh, approved paving, rejected faces, materials and scenery unchanged. It writes no files.

## Use

Start with the registered display terrain after the first branch pass and before any new cutting, paving or gutter assignment. Pass **every protected face ID**, including prior approvals and rejections. For the Skyline branch the approved IDs come from `apron.read_surface`. The remaining locks come from the unresolved, detached and rim groups of the matching branch report.

```python
from integrations import apron, branch_apron, restore_landing

v, f, paved = apron.read_surface(stage_dir)
locked = list(paved)
for role in branch_apron.ROLES[4:]:
    locked.extend(branch_report["groups"][role]["faces"])
v, f, receipt = restore_landing.repair(
    stage_dir, v, f, locked, sites=("spur", "continuation")
)
```

Call only for a reviewed route. Either site can be selected alone. Both use the same input and run in register order. Use the returned arrays for subsequent cuts. Store the receipt beside the caller’s other review evidence. Existing row numbers remain valid and extra rows are appended. Do not repeat the operation on its own output.

If applying both paving trials, cut the spur first, freeze its decisions, then cut the continuation. Pin and review the selected face positions **after** those cuts. The two footprints meet at one corner, so triangulating either independently can change the final selection. Rerun obstacle, full-resolution road, contact, shared-edge, connectivity, gutter and planting checks on the resulting geometry. A geometry receipt alone does not authorize new materials or a driving lane.

## Review register

`routes/<stage>.landing.toml` stores absolute easting, northing and source elevation in metres. Skyline uses EPSG:6676 and absolute LAS heights. The adapter converts to east, up, south offsets with absolute up. Each site's zero-based indices refer to its anchors in list order, followed by its insertions. They are independent of global mesh indices.

* `anchors` and `old_faces` identify the display geometry before recovery. `insert` must resolve exactly to referenced vertices of the original collision ground channel.
* `restore` identifies existing display vertices whose horizontal coordinates stay fixed. Their new heights come from the original ground triangle at that exact position. This is interpolation on the source mesh where a prior subdivision lies between original vertices. A collision sample can itself carry survey or reconstruction error.
* `new_faces` describes the reviewed local triangulation. Every incident face at a changed vertex is checked, even outside the proposed paving. The checks cover protected IDs, triangle winding, projected gaps or overlaps, unchanged directed boundary edges, area, local peaks and depressions, slope and the angle between adjacent faces.
* Before and after hashes cover ordered float32 triangle positions in the changed area and its immediate neighbors. Row reindexing is allowed. A stale frame, different collision file, missing source point, displaced neighbor or mismatched result aborts the operation. Revisit the survey and register for a new route or a changed mesh. Do not carry the Kojiri numbers across a tile.

## Kojiri evidence and limits

The reference frame is the guide tangent at 4,973 m. Local `u` runs forward and `v` left, in metres. A private B23 comparison used the same pre-gutter apron geometry as B20. Both repairs together add five display vertices and ten triangles. All 50,470 prior protected faces retained their exact positions.

| Reviewed region | Display faces | Maximum slope | Largest angle between adjacent faces |
| --- | ---: | ---: | ---: |
| Spur and bank | 37 → 43 | 24.72° → 26.44° | 21.95° → 20.39° |
| Farther landing | 5 → 9 | 12.16° → 19.57° | 22.73° → 20.99° |

The spur restores six existing heights by 6.8–16.7 cm and inserts three original vertices. Two of those vertices recover the measured bank beside the paving. No new local extrema appeared. The separate trial paving footprint had 87 faces more than 10 cm from collision before recovery. The revised footprint had 1,925 faces and a maximum difference of 9.49 cm, including interior edge crossings. The outer bank still reaches 16.1 cm discrepancy near `u = −10.02, v = 19.01`. Keep it outside the paving claim.

The farther repair inserts two original vertices. Over its five original faces the worst display-to-collision difference falls from 37.2 to 1.2 cm. An independent paving trial to `v = 44` reached 9.03 cm maximum difference across the larger footprint. Beyond that limit the collision itself departs from airborne ground by roughly 62 cm near `v = 47`. A display-only change cannot resolve that discrepancy.

In a sequential cut after the spur, 728 proposed faces linked to prior paving. Nine small triangles at the bank near `u = −9.8, v = 31.2` slope 9.6–12.7°. Withholding them leaves a contiguous 136.33 m² proposal with a maximum slope of 2.85°. Preserve the two earlier rejected triangles near `u = −8.1, v = 24.75`. Their 0.016 m² material gap has continuous underlying geometry.

Aerial imagery and airborne intensity support a white centre marking out to about `v = 50`. Mobile support for the marking thins near `v = 32`. The surveys do not establish repeated parking bays, reliable continuous outer paint or a sign message. Mobile heights in the overlapping continuation samples were roughly 5 cm above airborne heights. No global offset was applied. These results describe model agreement and survey limits. They do not certify road width, an in-game drive or off-route wheel contact.

Run `uv run --frozen pytest -q tests/test_restore_landing.py tests/test_branch_apron.py` for the portable checks. Exact site replay requires the matching local stage.

Derived observations from Virtual Shizuoka FY2019 LP Ground, Ortho and MMS Ground 08MF8048 and 08MF8049, Shizuoka Prefecture via AIGID, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), processed by Touge. Guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
