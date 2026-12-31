"""Registered paired-camera observations for the north woodland and Fuji opening."""

import json
from pathlib import Path

from touge.project import sha

LAB = Path(".work/skyline/lab")
SWEEP = LAB / "sweep"
OUT = LAB / "sectors/b"
SWEEP_SHA = "cf5d2e05032eaec1066abbfe4f0bf539b64bfe64655b68600d02ea9146845f19"
START, END, STEP = 2200, 4500, 50
SIDES = ("L", "R")

# Human review of the paired browser frames. Each pair is ordered left then right
# at the same camera station. These statements describe the preview, not field facts.
NOTES = """\
2200|open|1|A dark cut reaches the white post with little shoulder between rock and asphalt.|Keep the rock exposed and inspect the toe in overhead light.
2200|growing|1|Separated trees rise from a low broken edge on the outside of the curve.|Keep daylight between the crowns and the turn.
2250|growing|1|Mixed cover already descends almost to the paint below the wooded crest.|Leave a narrow strip beside the pavement.
2250|open|1|The cable reveals a long grey ridge behind an open drop.|Keep the opening. Compare hill colour through the cables.
2300|open|1|A diamond-patterned wall follows the bend above a narrow green strip.|Retain clearance at the base and leave the wall faces exposed.
2300|growing|1|A single taller tree rises from bushes where the ridge comes back into view.|Keep the gap beyond the tree.
2350|uncertain|2|A triangular bank projects above the pale channel at the wall toe.|Check channel and ground heights before adding cover.
2350|thin|1|Low brown ground shows between scattered tufts along the cable.|Keep the hard shoulder and cable clear. Inspect fine ground colour.
2400|thin|2|The wall gives way to a patchy tan cut with a thin green lip.|Test close low cover only on supported soil beneath the shrubs.
2400|growing|1|Tall rounded shrubs occupy most of the far edge above the line.|Retain the silhouette and inspect repeating crowns in overhead light.
2450|bare|3|Dark patches repeat on a broad olive slope before the next wall.|Test small irregular patches with ground contact checks. Leave the steeper rock open.
2450|open|1|Open ground drops towards a mottled valley beyond the white posts.|Retain the valley opening and review depth on the farther slope.
2500|thin|2|The long block wall has thin cover below it and a visible shrub fringe above.|Keep the channel clear and screen supported gaps above the wall.
2500|growing|2|Two pale shrubs interrupt the lower planting behind the cable.|Check whether the farther woodland has visible lower gaps between crowns.
2550|growing|1|A bright central clump interrupts the darker slope by the wall end.|Avoid another tall clump in front of the bend.
2550|uncertain|3|A wedge of sky shows beneath a projecting dark ridge above the wooded hill.|Trace distant terrain coverage at the gap. Keep the cable opening clear.
2600|uncertain|2|The pale edge of the wall rises and falls against small earth triangles.|Check channel continuity and reserve the wall toe.
2600|open|1|The posts frame rows of low vegetation and a blue saddle.|Preserve the saddle and check regularity of distant rows.
2650|growing|1|Bright grass heads and staggered shrubs climb a tight turn.|Keep the post and inside turn free of taller cover.
2650|uncertain|3|The dark ridge projects into open sky beyond the outside bend.|Check the same distant gap seen from 2,550 m.
2700|growing|1|Dense rounded foliage closes the bank above a narrow brown strip.|Keep the strip open near the paint. Inspect shrub repetition.
2700|uncertain|3|A clear sky wedge separates part of the dark ridge from the valley behind the cable.|Review the distant terrain boundary before changing vegetation.
2750|growing|1|Pale rounded foliage repeats above a very narrow verge.|Keep the existing plant density and compare changes to leaf shape.
2750|uncertain|3|A thin detached-looking ridge tip rises above the bush line.|Preserve the open view for the distant terrain check.
2800|bare|3|A wide flat-looking strip begins abruptly below the last tall shrubs.|Check mapped ground use and civil holds before treating the bare strip.
2800|uncertain|3|A dark ridge arches over the horizon beyond a low outside bank.|Check the ridge against the adjoining sky and nearer wooded hill.
2850|bare|3|A broad brown bank replaces the dense shrub wall and has few visible tufts.|Check whether this opening has supporting returns or a vegetation exclusion.
2850|thin|2|The road reaches a low exposed verge with a detached-looking crest just ahead.|Inspect low-return evidence and keep the distant gap visible for review.
2900|bare|3|A smooth brown slope continues to the first isolated tree.|Review the terrain mask transition before introducing any tall plants.
2900|open|1|A lone skyline tree and a wide valley appear on opposite sides of the road.|Retain the open valley and the turn beyond the posts.
2950|growing|1|The close bank turns green again with taller crowns above low shrubs.|Check small gaps in the lower bank without extending across the line.
2950|open|2|A pale summit appears behind low shrubs at the outside turn.|Preserve the summit sightline. Compare haze against the ridge below.
3000|growing|1|The shadowed lower strip sits under a tall continuous shrub wall.|Keep planting off the narrow margin. Check contrast in overhead light.
3000|open|2|The summit becomes clearer between the nearest hill and the next bend.|Do not raise the foreground silhouette into the opening.
3050|growing|1|A close green bank fills the left apex, with the wooded opposite slope ahead.|Check the road view through the apex before any change.
3050|open|1|A low broken edge behind the posts leaves the ridgeline visible.|Keep the planting low and retain gaps between shrubs.
3100|thin|2|A dark olive pocket sits between the shoulder and an upper belt of shrubs.|Test support beneath the upper shrubs. Keep the bare rock visible.
3100|growing|1|Low yellow-green plants and white posts lead towards a tall tree line.|Preserve room around the posts and the view across the turn.
3150|thin|2|The steep inner bank has a dark band below the upper growth.|Inspect ground cover and slope before placing more shrubs.
3150|open|2|Taller isolated trees rise above the posts around a second view of the summit.|Retain the gap between trees and the protected mountain view.
3200|growing|1|An overhanging shrub marks the inner bend against a taller forest across the road.|Keep driver clearance below that shrub and check the distant trunks.
3200|growing|1|Tree silhouettes step down behind a fairly continuous shrub strip.|Keep the space between the smaller tree and the near crown.
3250|thin|2|A shadowed low bank leads into trees and the next wall.|Check low and middle evidence farther up the slope. Leave room around the post.
3250|growing|1|Dense shrubs and taller trees nearly close the outside view.|Keep the remaining light gap between trees.
3300|uncertain|2|The channel below the wall forms a sharp zigzag, with shrubs high above.|Check the toe geometry separately. Only consider screened growth above the wall.
3300|open|2|The summit rises between foreground trees beyond the straight.|Keep the central opening and compare mountain contrast.
3350|thin|2|Visible dark slope interrupts the vegetation before a high curved wall end.|Check slope support around the opening and keep the wall unobstructed.
3350|open|2|The exposed cable frames Fuji above a smooth blue near ridge.|Retain the summit opening. Check contrast between the near ridge and valley.
3400|growing|1|A bright run of grass below taller trees starts just after the wall.|Avoid crowding the existing clumps or the white post.
3400|open|2|White posts lead towards the summit between scattered tall tree silhouettes.|Protect the summit and avoid adding taller growth beyond the posts.
3450|open|1|A tall block wall contains the left slope across the straight.|Keep growth above the coping and the pale toe channel clear.
3450|thin|2|Existing crowns sit beside the summit with small openings under the cable.|Check low-only ground contact where supported. Preserve the distant view.
3500|open|1|A retaining wall follows the inside curve with very little grass at its base.|Do not plant on the channel or structural toe.
3500|thin|2|Separated patches climb the rising bank in front of the summit opening.|Retain the visible soil between supported clumps. Check low cover near the bend.
3550|open|1|The lower wall ends near a narrow, lightly vegetated shoulder.|Keep clearance along the wall and around its end.
3550|thin|2|Four distinct tree forms interrupt an otherwise open ridge beside the cable.|Check short growth below the trees without adding another tall silhouette.
3600|growing|1|A full layer of pale grass and darker shrubs covers the inside turn.|Retain the existing layered appearance.
3600|open|1|A clear cable segment separates taller trees against the pale valley.|Retain the view between the trunks.
3650|uncertain|2|The wall channel has abrupt points where the exposed shoulder widens.|Check the ground fit around the channel before changing the verge.
3650|growing|1|A bright low stand follows the posts below a single high branch.|Inspect the branch silhouette while keeping the turn visible.
3700|thin|3|Deep shade hides much of the lower woodland on the inside bend.|Check the farther slope for gaps between measured returns and existing plant envelopes.
3700|growing|1|Low shrubs run behind closely spaced posts with a saddle visible ahead.|Keep the lower shape of this edge.
3750|thin|3|Shade covers a thin, uneven fringe below a wooded crest and the next wall.|Prioritize supported upper-bank gaps without adding growth to the wall toe.
3750|open|2|Fuji rises above a low shrub band and white cable posts.|Retain every protected sightline across the ridge.
3800|open|1|A high diamond-patterned wall curves below mature trees.|Leave the structural face and channel clear.
3800|thin|2|A few tall narrow trees rise above a sparse outside edge.|Inspect low gaps behind the cable. Do not close the view between trees.
3850|uncertain|2|A steep triangular mound crosses the channel at the last wall panels.|Inspect the exposed earth point before attempting a vegetation correction.
3850|thin|2|Short sparse clumps reach the base of a small open bank near the last posts.|Limit any new cover to low supported ground away from the road.
3900|growing|1|The dark bank already has low clumps beneath a high wooded edge.|Check silhouette variation under overhead light before increasing density.
3900|open|1|Tall forms punctuate an open valley behind the cable.|Retain spacing and sky between the trees.
3950|thin|2|An exposed steep corner precedes a cluster of taller pale shrubs.|Check terrain steepness and keep the inside sightline clear.
3950|open|1|The cable follows an exposed shoulder with low shrubs and a distant valley.|Preserve the wide opening.
4000|thin|3|Small separate dark clumps sit below a second line of taller shrubs.|Test direct low-return gaps and leave the white edge and steep cuts clear.
4000|uncertain|3|A strip of sky appears inside the dark ridge beyond the cable.|Trace the ridge opening against the registered mountain geometry.
4050|bare|3|A broad smooth cut separates the verge clumps from the wooded crest.|Check survey heights and slope before introducing any low patches.
4050|uncertain|3|Sky shows beneath a dark overhanging crest beyond foreground bushes.|Check distant mesh coverage independently of foreground density.
4100|thin|3|The green upper edge sits above exposed smooth soil and scattered low patches.|Inspect repeated patches and the extent of the steep-slope hold.
4100|uncertain|3|A horizontal gap is visible beneath the distant summit behind a long cable run.|Keep the view open for the ridge continuity check.
4150|open|1|A long retaining face separates the gravel-coloured strip from the shrub bank.|Preserve access to the channel beneath the panels.
4150|uncertain|3|The gap under the right-hand ridge extends to the edge of the view.|Trace the missing landscape behind the cable.
4200|thin|2|Small dark tufts repeat where the wall gives way to a cut slope.|Check low vegetated sites beside the wall end and preserve the exposed cut.
4200|growing|1|A raised hedge and rounded bushes line the next turn.|Keep clearance by the nearest cable and white marker.
4250|thin|2|The shrub belt leaves a thin lower slope before the short retaining wall.|Check both low cover and more distant gaps uphill of the short wall.
4250|uncertain|3|Sky is visible between the near ridge and a dark upper cap.|Check continuity of the distant mountain surface.
4300|thin|2|A square wall end meets a steep, partly exposed hillside.|Check measured low patches outside the wall footprint.
4300|uncertain|3|The road points directly towards a bright gap below the distant crest.|Prioritize the ridge opening over any attempt to conceal it with shrubs.
4350|growing|1|A dense foreground clump gives way to more open soil on the bend.|Preserve the opening and check repetition farther uphill.
4350|uncertain|3|An open strip still separates the ridge crest from the main hillside.|Check the silhouette and retain the view past the cable.
4400|thin|2|The lower bank shows separated patches as the road turns left.|Review planted coverage at the bend without raising the inside silhouette.
4400|uncertain|3|The ridge gap now appears left of centre behind the cable line.|Check continuity across the whole distant scene.
4450|thin|2|Streaks of low cover alternate with bare ground on the last inside bank.|Check contact near the next section and keep the section boundary free of abrupt change.
4450|uncertain|3|The long dark ridge continues into the next section with a visible sky gap.|Track the same defect across the section boundary.
"""


def require(ok, message):
    if not ok:
        raise ValueError(message)


def addresses():
    return [(m, s) for m in range(START, END, STEP) for s in SIDES]


def observations(notes=NOTES):
    result = []
    for line, (m, side) in zip(notes.splitlines(), addresses(), strict=True):
        key, kind, rank, note, action = line.split("|")
        require(
            int(key) == m and kind in {"open", "growing", "thin", "bare", "uncertain"},
            "Wrong station or condition",
        )
        require(0 <= int(rank) <= 3 and note and action, "Incomplete camera note")
        result.append(
            {
                "m": m,
                "side": side,
                "kind": kind,
                "priority": int(rank),
                "note": note,
                "action": action,
            }
        )
    return result


def registered_frames():
    path = SWEEP / "report.json"
    require(sha(path) == SWEEP_SHA, "Review both cameras again after a sweep change")
    data = json.loads(path.read_bytes())
    frames = {(p["m"], p["side"]): p for p in data["frames"]}
    require(
        len(frames) == len(data["frames"]) and data["id"] == "bceeb93f22d4a11d",
        "Unregistered camera sweep",
    )
    return frames


def verify_pair(frame, m, side):
    require(
        (frame["m"], frame["side"], frame["file"]) == (m, side, f"{m}-{side}.jpg"),
        "Camera address mismatch",
    )
    require(
        (frame["yaw"], frame["pitch"], frame["fov"], frame["height"], frame["lateral"])
        == (-31 if side == "L" else 31, -7, 94, 1.4, -1.45),
        "Camera mismatch",
    )
    for folder, receipt in zip(("v9", "lab"), frame["views"], strict=True):
        require(
            (receipt["w"], receipt["h"]) == (982, 552)
            and sha(SWEEP / folder / frame["file"]) == receipt["sha256"],
            "Stale capture",
        )
    a, b = frame["views"]
    require(
        all(a[k] == b[k] for k in ("plants", "strata", "guide")),
        "Different underlying planting",
    )


def main():
    frames = registered_frames()
    rows = observations()
    for m, side in addresses():
        verify_pair(frames[m, side], m, side)
    OUT.mkdir(parents=True, exist_ok=True)
    report = OUT / "review.json"
    report.write_bytes((json.dumps(rows, ensure_ascii=False, indent=2) + "\n").encode())
    print(len(rows), "paired views checked", sha(report))


if __name__ == "__main__":
    main()
