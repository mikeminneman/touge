"""Both 50 m shoulders in Section C, read against two matched private sweeps.

These are authored observations of rendered views. They cannot establish
species, access rights or land use. The numeric field survey is independent.
"""

import json
from pathlib import Path

from touge.acr import _require
from touge.project import sha

START, STOP, STEP = 4500, 6800, 50
HOME = Path(".work/skyline/lab/sectors/c")
SWEEP = HOME.parents[1] / "sweep"
REPORT = "cf5d2e05032eaec1066abbfe4f0bf539b64bfe64655b68600d02ea9146845f19"
ATLAS = Path(".work/skyline/growth-audit/atlas.json")
ATLAS_HASH = "c63c0fa9099622905becf8fd7fa884bc9c89aef5ac8cddde42350268728a9034"

# Time | side | visible condition | review priority | field note | next action
NOTES = """
4500|L|thin|2|An open strip separates the bank trees from the low verge.|Check the back of the bank against summit holds before adding cover.
4500|R|growing|0|A continuous hedge follows the cables without filling the valley view.|Retain the cable clearance and the opening above the shrubs.
4550|L|growing|1|Tall clumps already crowd the foreground. Broad leaves make it brighter.|Look behind the visible crest for supported gaps. Leave the dense front alone.
4550|R|uncertain|2|A thin sky slit appears below the distant ridge above the right hedge.|Report the horizon edge separately. Keep the scrub height.
4600|L|growing|1|The lower face breaks into small green patches below a dense lip.|Leave steep soil to the bank material study.
4600|R|uncertain|3|The pointed far ridge has sky underneath it in both images.|Check distant terrain joins. Planting should preserve this view.
4650|L|thin|2|A wide brown upper slope ends abruptly above a line of leafy clumps.|Check for repeated middle returns beyond the hedge.
4650|R|open|1|A gap in the shrubs opens onto the paved approach.|Protect the turnout and its approach.
4700|L|open|0|Shrubs stop where the left apron opens below a rocky bank.|Keep the apron and rock clear.
4700|R|open|0|A paved strip runs beside exposed ground towards the overlook.|Preserve access and the clear verge.
4750|L|open|1|The low rail crosses a wide view beside the paved shoulder.|Keep the view through the rail and retain the survey gap.
4750|R|open|0|The wide hardstanding opens directly onto the panorama.|Hold the outer edge and the whole paved footprint.
4800|L|growing|1|Woody patches reach down the bank beside the narrow shoulder.|Leave the shoulder clear and check only behind existing growth.
4800|R|open|1|The paved shoulder ends at a sparse row of shrubs and trees.|Keep the turnout clear where the survey fades.
4850|L|growing|0|Patchy ground cover lies below a continuous belt of undergrowth.|Retain the exposed stone at the base.
4850|R|growing|0|Trees among lower shrubs break up the mountain view.|Keep existing gaps between the trees.
4900|L|growing|0|The close slope has dark foliage above an exposed, angular toe.|Inspect the soil finish at the toe without filling the ditch.
4900|R|growing|1|A row of individual tree crowns stands above several low layers.|Avoid adding another regular row.
4950|L|growing|0|A closed canopy runs almost to the cut face ahead.|Retain the shadowed understory.
4950|R|thin|2|The leafy near hedge gives way to a much emptier rising bank.|Test low growth at the transition before the cut.
5000|L|open|1|A dark exposed rock face reaches the inside of the bend.|Preserve the rock and keep the gutter free.
5000|R|bare|3|A broad sloping panel is almost empty between toe shrubs and crest trees.|Use low or middle returns on stable soil only. Retain the unresolved view gaps.
5050|L|thin|3|A long unbroken strip separates the lower brush from the tree line.|Test grouped undergrowth where the sightline screen permits it.
5050|R|growing|0|The hedge sits low on the skyline with taller trees behind.|Keep the open sky over the bend.
5100|L|bare|3|The upper bank is nearly uninterrupted brown above a few scattered patches.|Check summit conflicts. Keep all existing holds even on visibly bare ground.
5100|R|uncertain|2|The right shoulder is dense. The centre and left paint lines kink ahead.|Flag the bend for a separate civil check. Keep existing shrub depth.
5150|L|thin|2|A bare wedge rises directly above the nearest shrubs.|Extend the lower clusters only on verified support.
5150|R|growing|0|Dense foreground brush drops away towards the low horizon.|Preserve the sightline through the bend.
5200|L|open|1|White posts and short foliage frame a broad distant view.|Keep the opening and expose the roadside markers.
5200|R|open|0|A narrow clear shelf lies between the pavement and the tree belt.|Respect the mown strip and shoulder reserves.
5250|L|open|1|The guard wires cross a distant blue ridge behind scattered trees.|Keep views between trees. Check only low pockets beyond the rail.
5250|R|growing|0|Low shrubs meet continuous mixed canopy on the outside of the turn.|Keep the existing layered edge.
5300|L|growing|1|A dense wooded shoulder contains a few darker gaps under the crowns.|Check upper-bank support without thickening the front edge.
5300|R|growing|0|Low bright foliage alternates with taller trees at the post line.|Keep existing variation between the low and high growth.
5350|L|open|1|A near-vertical brown face supports a dense green rim.|Keep the face clear and check the sharp material boundary.
5350|R|growing|0|The low canopy leaves a clear view above the ridge.|Avoid adding height to the foreground.
5400|L|open|1|The dark steep face continues with vegetation concentrated along its top.|Leave the steep face to the surface study.
5400|R|open|1|A broad clear verge exposes a distant summit at the right edge.|Protect the open ground below the summit.
5450|L|growing|0|The face recedes into several layers of shrubs on the bend.|Keep the low edge clear of pavement.
5450|R|growing|0|Small shrubs form a broken line beneath a distant ridge.|Retain the uneven height of this edge.
5500|L|growing|1|Short plants sit between repeated angular strips of exposed soil.|Refer the repeating strips to the bank finish study.
5500|R|growing|0|An irregular hedge bends away past the white posts.|Leave the post corridor unobstructed.
5550|L|thin|3|A broad tan band breaks the upper canopy above the shaded edge.|Check middle-height returns and protected views before adding shrubs.
5550|R|growing|0|Trees mix with dense shrubs behind the wire rail.|Keep the wire rail visible.
5600|L|growing|0|A continuous dark wooded edge follows the climb.|Retain the existing canopy and drainage gap.
5600|R|growing|0|Rounded clumps gradually rise into taller trees beside the straight.|Retain the existing progression in height.
5650|L|open|1|A low cut separates the white marker from the green upper slope.|Keep the marker and exposed cut open.
5650|R|growing|0|Varied bushes sit just back from an isolated white post.|Keep a clear patch around the post.
5700|L|growing|1|The low wire fence is visible in front of a shaded bank.|Respect the cables and avoid filling the small openings between posts.
5700|R|growing|0|Low clumps form a near-continuous edge with canopy behind.|Preserve the natural gaps in the hedge.
5750|L|thin|1|A few plants break up the mid-slope above the bare gutter edge.|Check the back slope for sheltered pockets. Leave the gutter empty.
5750|R|growing|0|Overlapping shrubs frame the entry to the right bend.|Keep the driver view through the corner.
5800|L|thin|3|A flat green-brown opening interrupts the lower slope beneath the trees.|Inspect the outer bank for low and middle growth. Leave unsupported clear ground.
5800|R|growing|0|The right bushes fall away towards the distant hills.|Retain the drop in foliage height.
5850|L|growing|0|Several layers of growth cover the slope above the narrow shoulder.|Retain dense foliage above the exposed toe.
5850|R|growing|0|An isolated tall crown stands well above the surrounding shrubs.|Keep the varied skyline.
5900|L|thin|2|Broken shallow cover exposes pockets between shrubs and rock farther up.|Check the outer bank. Keep rock outcrops exposed.
5900|R|growing|0|Low growth and taller open crowns sit behind the wires.|Keep the wire reserve clear.
5950|L|thin|2|A smooth upper patch sits above a broken belt of shrubs by the wire fence.|Check supported pockets well above the fence.
5950|R|growing|0|Low and middle growth overlap in front of trees beyond the turn.|Preserve the current road opening.
6000|L|growing|1|The dark canopy reaches a steep bend with bare margins below.|Check the distant understory only.
6000|R|growing|0|Irregular clumps and a few tall trees follow the downhill shoulder.|Retain the gaps above the near clumps.
6050|L|open|1|A continuous rock wall and angular toe sit close to the paint.|Keep the rock clear and flag the angular texture transition.
6050|R|growing|0|Separated shrubs leave a clear view towards the distant ridge.|Keep the skyline uncluttered.
6100|L|growing|1|Ground patches sit on a steep soil face under dense crowns.|Limit growth to stable soil pockets.
6100|R|growing|0|Scattered brush frames the distant hillside below road level.|Retain views above the shrubs.
6150|L|growing|2|The close canopy looks full. The surveyed outer band has larger openings.|Check for visible gaps behind the front belt before placing shrubs.
6150|R|open|1|The cable line borders a descending, partly open view.|Preserve cable clearance and the distant view.
6200|L|open|1|A short vertical edge supports thick undergrowth above the paint.|Keep the cut and shoulder clear.
6200|R|open|1|Posts and trees cross a clear mountain view on the downhill side.|Keep the view between the crowns.
6250|L|open|1|A tall nearly vertical face runs into a more wooded bend.|Retain the clear face and inspect growth on its lip.
6250|R|open|0|A gap between trees and white posts opens onto distant ridges.|Preserve this window.
6300|L|open|1|A white marker stands against exposed rock with foliage at the top.|Leave the marker and rock visible.
6300|R|growing|0|Low brush sits behind a clear line of white posts.|Keep the post line unobstructed.
6350|L|thin|2|The near cut has a narrow vegetated crest and darker openings beyond.|Check the back edge and preserve the near face.
6350|R|open|1|A summit is clearly framed between the roadside trees.|Protect the full summit opening.
6400|L|uncertain|2|An exposed dark wall runs below sparse upper soil in a reserved cut.|Respect the cut hold and review the upper soil separately.
6400|R|growing|0|A few tall trees punctuate the low line behind the cables.|Keep the current spacing near the wires.
6450|L|open|1|A short steep face reaches the bend under dense leafy growth.|Keep the rock and inside line clear.
6450|R|open|1|A low open strip exposes a distant snow-capped peak.|Keep the skyline clear through the opening.
6500|L|open|1|A tall bare cut continues beneath dense shrubs on the crest.|Preserve the exposed face.
6500|R|growing|0|Low scrub behind the wires leads into a wooded hillside.|Retain the foreground clearance.
6550|L|uncertain|2|A dark constructed wall begins abruptly inside the bend, below a clear upper slope.|Keep the wall and its supports clear. Check the slope above separately.
6550|R|growing|0|The near hedge is dense and the hillside beyond is patchier.|Preserve the near hedge height.
6600|L|uncertain|3|A wide bare slope with isolated plants sits above a continuous dark cut.|Keep the registered cut reserve. Do not disguise the surface issue with shrubs.
6600|R|growing|0|Several crowns sit just outside the wire line through the bend.|Keep the wires and driving line open.
6650|L|uncertain|2|The wooded crest returns above a rough, largely empty cut.|Retain the cut hold and check only supported gaps beyond its end.
6650|R|growing|0|Wires and posts frame isolated trees against the distant ridge.|Keep the openings between crowns.
6700|L|open|1|An exposed rock face reaches almost to the road paint.|Leave the rock clear. Check distant growth beyond it.
6700|R|growing|0|The right edge stays low beside an open bend and wooded hills.|Keep the view through the bend.
6750|L|growing|2|The upper trees look full, with darker gaps behind the cut lip.|Check outer support and match the next section without disturbing the lip.
6750|R|open|0|A line of white posts opens onto a distant blue ridge.|Retain the outward view as the road enters the next section.
"""


def parse(text):
    rows = []
    for line in text.strip().splitlines():
        time, side, kind, priority, note, action = line.split("|")
        _require(
            kind in ("open", "growing", "thin", "bare", "uncertain")
            and 0 <= int(priority) <= 3
            and len(note) > 20
            and len(action) > 20,
            "Incomplete shoulder note",
        )
        rows.append(
            {
                "m": int(time),
                "side": side,
                "kind": kind,
                "priority": int(priority),
                "note": note,
                "action": action,
            }
        )
    expected = [(m, s) for m in range(START, STOP, STEP) for s in "LR"]
    _require(
        [(r["m"], r["side"]) for r in rows] == expected,
        "Missing or duplicated section view",
    )
    return rows


def bind_frames(folder=SWEEP):
    _require(sha(folder / "report.json") == REPORT, "The paired sweep changed")
    frames = json.loads((folder / "report.json").read_bytes())["frames"]
    count = 0
    for f in frames:
        if not START <= f["m"] < STOP:
            continue
        expected_yaw = -31 if f["side"] == "L" else 31
        _require(
            f["file"] == f"{f['m']}-{f['side']}.jpg"
            and (f["yaw"], f["pitch"], f["lateral"], f["height"], f["fov"])
            == (expected_yaw, -7, -1.45, 1.4, 94)
            and f["views"][0]["plants"] == f["views"][1]["plants"],
            "Changed camera or planting",
        )
        for option, view in zip(("v9", "lab"), f["views"], strict=True):
            _require(
                sha(folder / option / f["file"]) == view["sha256"], "Changed road image"
            )
            count += 1
    _require(count == 4 * ((STOP - START) // STEP), "Incomplete sweep")
    return count


def build(out=HOME):
    rows = parse(NOTES)
    photos = bind_frames()
    _require(sha(ATLAS) == ATLAS_HASH, "Different audit registration")
    atlas = json.loads(ATLAS.read_bytes())
    data = {(a * STEP, "LR"[s], b): v for a, s, b, *v in atlas["rows"]}
    keys = atlas["fields"][3:]
    evidence = []
    for row in rows:
        for band in range(5):
            counts = dict(zip(keys, data[row["m"], row["side"], band], strict=True))
            evidence.append(
                {"m": row["m"], "side": row["side"], "band": band, **counts}
            )
    out.mkdir(parents=True, exist_ok=True)
    (out / "review.json").write_text(
        json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
    )
    source = {
        "sweep": REPORT,
        "images": photos,
        "atlas": ATLAS_HASH,
        "offsets": atlas["offsets"],
        "samples": evidence,
    }
    (out / "review-evidence.json").write_text(
        json.dumps(source, separators=(",", ":")) + "\n", encoding="utf8"
    )
    print(
        "Shoulders",
        len(rows),
        "matched images",
        photos,
        "bands",
        len(evidence),
        "review SHA-256",
        sha(out / "review.json"),
    )


if __name__ == "__main__":
    build()
