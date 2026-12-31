"""Paired visual observations and independent near-edge counts. No generated captions."""

import json
from collections import Counter

import numpy as np

from integrations import sector_a_survey as survey
from touge.acr import _require
from touge.project import sha

SWEEP = survey.HOME.parents[1] / "sweep"
PROOF = "cf5d2e05032eaec1066abbfe4f0bf539b64bfe64655b68600d02ea9146845f19"
NOTES = """0L|bare|3|Broad brown shelf ends abruptly at the first trees below the overhead wires.|Keep the Nagao hollow, approach and timing hold visible. Only the existing checked verge patches qualify.
0R|open|1|Cable rail overlooks a gap between two taller trees at the start.|Leave the hollow and distant view open on this side too.
50L|thin|2|An exposed chute cuts through the flowering slope beside the power poles.|Hold the first five metres and pole corridor. Check the cut for supported surface tone.
50R|growing|1|Bushes reach the top wire in clusters with a shorter gap near the camera.|Keep the drop visible between the posts.
100L|growing|0|Plumes follow the steep shoulder down to a prominent pole.|Keep the existing pilot stems and the open pole base.
100R|growing|1|Widely spaced yellow-green shrubs frame the outside of the curve.|Preserve breaks between shrubs and check overlap with the pilot.
150L|growing|0|Three distinct heights step down from pines to a continuous bush line.|Existing growth carries the curve. Leave the mown lip low.
150R|growing|1|A nearly level hedge runs in front of the distant ridges.|Avoid another continuous row across the skyline.
200L|growing|1|One pine stands above low bushes where the cable rail begins.|Keep the first post and the space around the trunk legible.
200R|growing|0|A tall bank of leafy clumps sits immediately behind the cables.|Keep the narrow shoulder free and retain the view over the top.
250L|thin|1|Small isolated mats form a dotted line ahead of the barrier posts.|Blend existing ground colour where permitted. Protect the post bases.
250R|growing|0|Vegetation steps down from the end of the cable rail into the valley.|Retain the wider break below the distant roof.
300L|thin|2|Scattered trees on a smooth brown rise sit behind dense near clumps.|Hold the unclassified rear openings. Check the rise against survey and habitat together.
300R|growing|1|A low hedge screens the downhill slope up to the entrance split.|Leave the emerging paved branch visible.
350L|thin|2|An abrupt shelf of shrubs sits above short mixed cover before the first building.|Keep the branch and turnout clear. Check the slope beyond the reserve.
350R|open|1|Two paved strips run together with short cover on the dividing strip.|Do not close the split or conceal the kerb.
400L|bare|3|The near patch and most of the rise beside the pale building read as flat brown ground.|The turnout reserve dominates here. Check material against survey before treating it as grass.
400R|open|1|The narrow green separator follows the kerb almost to the toll apron.|Protect both paved edges and the view of the canopy.
450L|bare|2|The pale gabled building and red shed sit in a continuous brown strip.|Leave the footprint and service space open. Review base contact separately.
450R|open|0|The hatched approach opens wide with only the far hillside visible beyond it.|Retain the clear approach, island margins and paint.
500L|open|0|Glazing, a narrow footway and the white line fill the near side of the gate.|Keep a clear exit and the existing screened bank beyond the wall.
500R|open|1|Low clipped planting sits on the red islands. A triangular brown opening shows on the hill ahead.|Keep the island planting fixed and examine the distant slope from the exit.
550L|growing|1|The exit has several layers of bushes with a conspicuous chain of mats at the lip.|Keep the toe short. Check lighting on the existing mats.
550R|open|2|A raised paved strip continues towards a hill with a broad open centre.|Protect the kerb and exit. Check the hill independently of the foreground.
600L|thin|2|A short patch leads into a smooth treeless face between tall clumps.|Test only repeated returns clear of the toll approach and pilot plants.
600R|open|1|The taper and last short plants on its nose leave a view of the valley.|Preserve the taper and the sightline over the far hedge.
650L|growing|0|Low, layered cover under pines runs up to one prominent white marker.|Leave the marker and the existing forest edge exposed.
650R|growing|1|A line of rounded shrubs follows white markers beneath the ridge.|Keep the ridge visible above the low crowns.
700L|thin|1|The cut between bright clumps shows isolated dark blade cards.|Check card shading and the toe blend before adding another layer.
700R|growing|0|Separate pine crowns and low shrubs sit behind the cable rail.|Retain the two distinct heights at the bend.
750L|thin|2|The bright pass exposes angular patches below an overhanging bank.|Check surface tone on the trimmed face and preserve the bare lip.
750R|growing|0|A fairly continuous hedge behind the cables leads towards wooded slopes.|Leave the gaps between posts and the view across the bend.
800L|growing|0|Tree trunks rise above overlapping broad ground clumps on the inside.|Keep the forest floor and the narrow tan verge distinct.
800R|growing|1|Taller trees mix with low clumps below the cable rail.|Retain breaks in the canopy as the road climbs.
850L|thin|2|A dark cut starts behind scattered mats and ends in a much steeper face.|Check grade and survey fit before interpreting the bare face.
850R|thin|3|Fuji appears beyond the cables. A short open bank approaches on the right.|Test supported low cover at the far end only with all summit rays clear.
900L|bare|3|The upper shrubs stop at a long, almost vertical dark face with a narrow green toe.|Retain the cut. Only 46% of sampled near heights match within 16 cm.
900R|thin|3|Ground beneath two trees is conspicuously smooth just before the guardrail.|Check the open patch for low leaf cover under the summit envelope.
950L|bare|3|The full shoulder is stripped back to a mottled rock-like face and dry toe.|Hold the guide 1191–1253 m study zone. The texture does not establish geology.
950R|growing|1|The cable barrier looks down over a broken canopy and a distant band of trees.|Keep the downhill vista and avoid a second hedge line.
1000L|thin|2|The dark cut gives way to isolated green streaks on the lower slope.|Carry the survey hold to its end and test material only on supported mixed ground.
1000R|growing|0|Tall narrow trees punctuate the drop behind the posts.|Keep the crown gaps above the cable line.
1050L|bare|3|A projecting cut face leaves almost no space between its foot and the road.|Leave the steep face exposed and check the abrupt change of material.
1050R|thin|3|The outside rises to two upright trees with a smooth strip beneath them.|Test low, directly supported patches clear of the cables and Fuji views.
1100L|bare|2|A high dark face dominates the view above a few isolated ground flecks.|Protect the toe and marker. About 30% of near samples reach 55 degrees.
1100R|thin|3|The sloping patch below the tree line is mostly tan with small green islands.|Check ground contact and summit clearance for short cover above the toe.
1150L|thin|2|A narrow break in the dark cut supports a pocket of brighter brush.|Keep the exposed flanks and the existing planted recess distinct.
1150R|open|1|A low gap in the shrubs frames the summit particularly clearly.|Preserve this view through the cables.
1200L|bare|2|The cut returns close to the white edge with one small mat below it.|Hold the steep trim, marker and restricted drainage space.
1200R|open|1|Two narrow trees interrupt the low foreground below the mountain.|Keep the open interval between crowns.
1250L|growing|1|Dense low cover runs down from the forest to a very regular dotted edge.|Review the repeat pattern as a shading issue. Keep the marker clear.
1250R|growing|0|The near upright crowns overlap the distant hills above the wires.|Retain depth and the remaining window over the valley.
1300L|growing|1|A vegetated bank transitions into the first diamond-pattern retaining wall.|End the planting before the wall toe and check the termination.
1300R|growing|0|Bright shrubs and taller trees stand behind the emerging cable fence.|Preserve the fence break and the visible slope behind it.
1350L|uncertain|3|Repeated soil spikes break through the grey strip at the diamond wall base.|Check the wall toe against the terrain in section. Keep it visible for a geometry fix.
1350R|growing|1|Two tall trees stand in short shrubs opposite the wall with a cut bank beyond.|Retain the open space over the barrier and inspect the far bank separately.
1400L|uncertain|3|The base strip rises and falls through triangular wedges of soil below the wall.|Check toe levels and ground intersections before any dressing.
1400R|growing|0|Short shrubs line the climb behind evenly spaced posts.|Keep the ascent and crest sightline open.
1450L|thin|2|Flat strips of green sit across the toe under repeated rounded bushes.|Check the ground blend between existing patches without burying the toe.
1450R|open|1|The distant hill is visible between a low hedge and the skyline.|Preserve the long view over the cable barrier.
1500L|thin|2|The near face is green but shows long flat slips and a dotted outer edge.|Check the mixed surface response under the existing foliage.
1500R|growing|1|Dense bushes meet the barrier with a bare-looking patch on the far hill.|Keep the near row low. Review the distant patch at its own station.
1550L|bare|3|A smooth tan cut runs below the overhanging hedge, with isolated toe tufts.|Test a restrained earth tint on the mixed face. Do not assume exposed rock.
1550R|growing|0|Tall leafy clumps continue behind the cables to the next bend.|Retain the existing screen and the break at the turnout.
1600L|open|2|The planted bank stops beside a broad smooth strip at the bend.|Keep the turnout free. Confirm its surface independently before any recolouring.
1600R|open|2|Low cover ends behind a level inside shoulder with white posts.|Respect the turnout and the near marker clearance.
1650L|open|1|The brown shelf narrows against the forest floor near the white marker.|Leave the turnout edge visible and retain the tree line.
1650R|thin|1|Separated bushes sit beyond a long tan band at the exit of the bend.|Keep the turnout clear and check the transition into existing ground cover.
1700L|growing|1|A short cable return sits against deep undergrowth and a high tree line.|Protect the post bases and the open interval before the bend.
1700R|thin|3|A patchy rise ahead contrasts with deep cover at the near cable rail. Fuji is visible.|Check low supported pockets at the rise and preserve all summit rays.
1750L|thin|1|Small shrubs break up a steep inner face above a closely trimmed edge.|Check the fit on steep ground before adding height.
1750R|thin|3|An open mound carries a few large bushes over a broken brown-green base.|Test the first few metres for low growth where both the survey and sightlines allow.
1800L|uncertain|3|The short wall cap visibly waves up and down. The adjacent white edge also kinks.|Review cap and edge geometry together. Keep the wall and toe uncovered.
1800R|open|1|The near lane widens towards the cable rail with a patterned slope across the valley.|Keep the paved widening clear. Assess the distant trees separately.
1850L|thin|2|Past the wall end, flat mats and a smooth face lead into an opening.|Hold the wall return and turnout. Check only existing mixed ground for shading.
1850R|growing|1|Shrubs fill the space beyond the last wires before an open shoulder.|Leave the transition into the turnout unobstructed.
1900L|bare|3|A wide empty brown shelf continues well past the last cable post.|The turnout reserve covers nearly the entire near band. Check its finish against survey.
1900R|bare|3|The inside shoulder opens into a long smooth expanse with shrubs only at its back.|Hold the access strip and verify its surface. Planting across it would close the opening.
1950L|open|2|The broad strip narrows sharply towards a dark cut and an uneven white edge.|Preserve the turnout end and review the kink in the stripe independently.
1950R|bare|3|The open flat shelf still dominates the foreground below a continuous outer tree line.|Retain the turnout hold through its full taper. Check for a surveyed surface change.
2000L|thin|2|The floor below overhanging bushes shows stretched dark bands and light gaps.|Check existing material variation along the cut and leave the edge line visible.
2000R|growing|1|The open strip ends at low bushes in front of the far ridge.|Keep the outside view and use only supported low growth at the transition.
2050L|growing|1|Bright shrubs fill the gap below the first forest trunks near the white line.|Retain the current height change and inspect the isolated near mats.
2050R|open|1|Trees beyond the cables leave a narrow window into the valley.|Preserve the opening near the last tall crown.
2100L|thin|1|Lighting reveals sparse, flat strips on the shaded bank below dense woodland.|Check the response of the existing ground field under the canopy.
2100R|growing|0|The cable line and dense foliage turn uphill below a distant mountain gap.|Retain the layers behind the rail without raising the skyline.
2150L|bare|2|An abrupt dark cut rises behind a marker that appears high against the slope.|Check marker contact and the cut boundary through the next section. Keep the face clear.
2150R|open|1|Short patches and a few isolated trees mark the crest into the next sector.|Preserve the crest and check continuity beyond 2200 m."""


def rows(notes=NOTES):
    review = []
    for line in notes.splitlines():
        key, kind, priority, note, action = line.split("|")
        _require(
            kind in ("open", "growing", "thin", "bare", "uncertain")
            and priority in ("0", "1", "2", "3")
            and note
            and action,
            "Invalid observation",
        )
        review.append(
            {
                "m": int(key[:-1]),
                "side": key[-1],
                "kind": kind,
                "priority": int(priority),
                "note": note,
                "action": action,
            }
        )
    _require(
        tuple((row["m"], row["side"]) for row in review) == survey.BINS,
        "Incomplete or duplicate camera review",
    )
    return review


def verify_pose(frame, control):
    m = frame["m"]
    side = frame["side"]
    _require(
        (m, side) in survey.BINS
        and frame["file"] == f"{m}-{side}.jpg"
        and frame["yaw"] == (-31 if side == "L" else 31)
        and frame["pitch"] == -7
        and frame["lateral"] == -1.45
        and frame["height"] == 1.4
        and frame["fov"] == 94,
        "Wrong shoulder camera",
    )
    a, b = frame["views"]
    _require(
        a["guide"] == b["guide"]
        and a["plants"] == b["plants"]
        and a["strata"] == b["strata"]
        and a["w"] == b["w"] == 982
        and a["h"] == b["h"] == 552,
        "Unmatched camera pair",
    )
    for folder, pose in zip(("v9", "lab"), (a, b), strict=True):
        _require(
            sha(control / folder / frame["file"]) == pose["sha256"],
            "Changed shoulder image",
        )


def metrics(d, m, side):
    select = survey.owner(d["timed"], d["left"], m, side)
    near = select & (d["pavement_m"] > 0.25) & (d["pavement_m"] < 8)
    slope = np.linalg.norm(d["terrain"][near, 1:3], axis=1)
    hard = d["hard_m"][near] < 0.35
    _require(near.any(), "Missing near samples")
    return {
        "m": m,
        "side": side,
        "sites": int(select.sum()),
        "near": int(near.sum()),
        "height_match_16cm": int((abs(d["residual"][near]) < 0.16).sum()),
        "steep_55deg": int((slope >= np.tan(np.deg2rad(55))).sum()),
        "near_hard_35cm": dict(Counter(d["hard_reason"][near][hard])),
        "near_soft_65cm": int((d["soft_m"][near] < 0.65).sum()),
        "without_low_envelope": int(
            (
                (d["low"][near] > 0)
                & (d["canopy"][near] > 0)
                & (d["tree"][near] > 0.60)
            ).sum()
        ),
    }


def write(folder=survey.HOME):
    f = SWEEP / "report.json"
    _require(sha(f) == PROOF, "Changed capture report")
    doc = json.loads(f.read_bytes())
    data = survey.read()
    _require(doc["id"] == data["control"].item(), "Changed sweep")
    frames = [p for p in doc["frames"] if 0 <= p["m"] < survey.END]
    _require(
        sorted((p["m"], p["side"]) for p in frames) == list(survey.BINS),
        "Missing frame or duplicate",
    )
    for p in frames:
        verify_pose(p, SWEEP)
    evidence = [metrics(data, m, side) for m, side in survey.BINS]
    review = rows()
    for name, value in (
        ("review", review),
        ("observations", {"sweep": PROOF, "survey": survey.PIN, "checks": evidence}),
    ):
        path = folder / (name + ".json")
        with path.open("x", encoding="utf8", newline="\n") as stream:
            json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
            stream.write("\n")
        print(path, sha(path))
    print(Counter(v["kind"] for v in review), len(review))


if __name__ == "__main__":
    write()
