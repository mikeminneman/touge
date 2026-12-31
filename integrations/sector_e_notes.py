"""Hand review of the paired, pinned sweep. The station is the lens, not a depth pick."""

import json

from integrations.sector_e_review import OUT, SECTIONS, evidence, sheets

# Each pair is left then right, facing in the direction of increasing time.
NOTES = """
9050
open 1 Water shows through the trunks by the post. The shrub line closes ahead.|Keep the water window. Check low cover beyond the trees away from height conflicts.
open 1 A straw coloured rise stretches past the single white post.|Retain the broad civil clearance. Check surface colour at the outside edge.
9100
growing 0 Yellow tips break up a dense bank. The brighter light connects the dark skirts.|Keep the overlapping clumps and the shaded lower leaves.
thin 1 A flat brown strip separates the post from a low row of shrubs.|Check the width of the cut margin before narrowing the strip.
9150
growing 1 The brush has a continuous crown but the low mats form repeated ovals.|Keep the crown. Check for small breaks in the lower layer between rocks.
growing 0 Several round flowering shrubs rise above scattered stones.|Keep the gaps between groups to vary the skyline.
9200
thin 1 One egg-shaped bush stands apart from the trees with brown ground at its foot.|Look for low leaf cover on the shelf near the isolated bush.
open 1 Low cover falls away by the post and leaves a slot to the valley.|Retain the slot and flag the missing survey cells for review.
9250
thin 2 The cut has a rippled toe and a smooth, steep centre below the green lip.|Test short cover on ledges. Keep loose rock exposed and review the face texture.
open 0 An uneven line of low canes follows the drop toward a distant hill.|Keep the interruptions below the horizon.
9300
thin 1 A nearly spherical bush sits above a dark recess in the bank.|Check the recessed toe for low foliage and keep the steep face clear.
open 1 Dots of shrubs trail diagonally across the hill beyond the open outside edge.|Preserve the ridge view and check rock boundaries before adding depth.
9350
growing 1 Round shrub bases repeat below the upper bank, especially in the brighter view.|Keep the high layer. Soften the rhythm only where exposed soil has support.
growing 1 Yellow flecks break up the clumps in front of the isolated hill.|Check the lower slope behind the first row for thin spots.
9400
thin 2 Low fans leave spaces against the small shrubs before the first trees.|Test patches of low cover behind the shoulder as the trees begin.
thin 2 A short repeated hedge line sits against a clear ridge.|Check deeper gaps below the skyline and exclude conflicts in ground height.
9450
thin 2 The shaded cut shows stacked patches of green under dense tree cover.|Retain the forest. Check for anchored growth on shelves and texture on exposed rock.
open 0 Mixed low leaves frame the distant mountain.|Keep the low profile along the outside of the bend.
9500
thin 1 Tall trunks rise over a rough brown shelf and a narrow lower fringe.|Check room behind the fringe. Preserve exposed rock around the trunks.
open 0 The crown of a tree below the road breaks a long view of the ridge.|Keep the opening above the downhill canopy.
9550
bare 3 A large smooth cut dominates the view between the uneven toe and dark crown.|Prioritize face texture. Limit growth to supported ledges outside steep rock.
open 1 The verge widens into a flat brown shelf with a high rear hedge.|Keep the hard clearance and review the surface transition to the hedge.
9600
thin 2 Angular rock pockets interrupt an otherwise plain bank below high shrubs.|Check the ground behind the lip for linked groups without masking the rock.
open 0 A low parapet traces the drop toward distant hills.|Keep the parapet and the view above it clear.
9650
thin 3 Long pale contour bands run under an outcrop with a narrow strip of tufts below.|Test the deeper return clusters above the face. Hold areas with a height mismatch.
open 1 The wall leaves the mountain visible. The vegetation below it drops out of sight.|Check deeper openings below the wall without raising the silhouette.
9700
bare 2 Red paint leads past a tall shadowed face with a narrow green shelf.|Retain the paint and rock. Check for texture breakup between the shelf and the toe.
open 1 Posts and a tree below the road frame the mountain view across the red bands.|Keep the road view and check low cover on the farther slope.
9750
thin 2 A flat green cap ends abruptly above an angled face with isolated tiny tufts.|Soften the step with grounded companions on the slope breaks only.
open 0 A wide brown apron separates the paint from distant islands of shrubs.|Retain the civil clearance through the turn.
9800
bare 3 The large green incline is nearly blank below the hedge. A few steps show at the foot.|Target supported gaps near the lower edge and check the steep face separately for texture.
growing 1 A bulbous clump sits on the outside of the turn in front of a darker gap.|Keep the break to the distant cut. Check ground height before any infill.
9850
thin 2 A smooth ochre face has isolated oval patches along the bottom and a hedge above.|Seek short companions on confirmed soil. Hold the substantial rock band.
open 0 A dusty foreground strip runs beside a close line of shrubs.|Preserve the wide clear strip and its existing rear boundary.
9900
thin 2 Chunky grey rock gives way to a tan incline dotted with little tufts.|Test the change from rock to soil for supported gaps beyond the hard margin.
open 1 A flat brown shelf sits in front of the outer crowns.|Keep the civil margin. Review ground colour behind the white line.
9950
thin 3 A broad flat strip opens under trees and a sparse lower row of flowering shrubs.|Keep the clear frontage. Test linked groups in the deeper understory behind it.
growing 0 Shaggy shrubs follow the bend and leave a view of the opposite slope.|Keep the irregular upper edge and avoid a second screen.
10000
thin 2 A trunk and dark rocks break up an open earthy shelf below the upper slope.|Test low foliage around the shelf while leaving the rocks and post visible.
growing 0 A low varied foreground sits in front of a dense stand downhill.|Keep the staggered layers and hold cells without survey support.
10050
bare 3 A wide plain incline rises behind a thin, patchy layer of brown and green leaves.|Prioritize low groups across supported breaks at the foot and on gentle ledges.
growing 0 A high flowering mass gives way to a clear strip at the inside post.|Keep the strip open and retain the uneven flowering edge.
10100
growing 0 Shrubs of several heights step up through rusty patches to the top of the cut.|Keep the mixed layer and the visible change in ground tone.
open 1 Sparse crowns below the outside shoulder leave the far mountain visible.|Retain the view and hold the rock ledges.
10150
bare 3 A dark, nearly vertical slab ends sharply at a pocket of shrubs.|Review the material boundary and height mismatch. Keep the vertical face exposed.
growing 1 A line of bright crowns repeats above the white edge on the climb.|Preserve gaps in the upper line and check the slope behind it.
10200
growing 0 Bushes overlap at several heights below the first trees.|Keep the continuous mass with the narrow dark margin at the road.
open 1 A low russet edge falls away beneath the distant horizon.|Hold the steep rock. Check the deeper slope for supported low cover.
10250
growing 1 A small bare patch interrupts the leafy bank below a stand of trees.|Retain the slope break and check the few exposed pockets at its base.
thin 1 Two tree crowns extend above a sparse lower row beside the open sky.|Test low companions farther down the slope where survey coverage permits.
10300
growing 0 A deep wall of flowering leaves is backed by irregular tree crowns.|Keep the layered wall and dark toe.
growing 1 Repeated round shrubs are separated by thin wedges of darker soil.|Keep the changing height. Hold gaps in survey coverage.
10350
thin 2 A broken cluster of bright bushes stands in front of a steep, shaded cut.|Test low cover behind the first row. Retain the exposed rocky face.
open 0 A flat tapering strip separates the road from a stand of shrubs and trees.|Preserve the civil setback through the taper.
10400
thin 2 Bright grass heads sit on a ledge above a plain cut with scattered flat mats.|Extend low cover into supported deeper gaps and review the exposed slope material.
growing 1 An open strip narrows toward a cluster with a high square shoulder.|Keep the entrance clear and vary the upper silhouette in a later shape review.
10450
thin 2 Small ledges of foliage stand sharply against a grey lower face under dense trees.|Review the stepped mat edges. Leave steep rock open beneath the canopy.
open 0 Low shrubs between the posts allow a long view of the mountains.|Retain the cable clearance and the open horizon.
10500
growing 0 A trunk breaks through the shrubs beside a dark cut, with rusty ground by the line.|Keep the trunk visible between the different leaf heights.
open 1 A low uneven shrub belt sits below the far ridge on the bend.|Keep the ridgeline open and hold the unconfirmed cells.
10550
growing 1 Low mats run out toward the road below rounded clumps and a single taller tree.|Keep the shallow profile and check for overly regular mat edges in motion.
growing 0 Low rounded clumps give way to a taller line toward the crest.|Keep the changes in height and the gaps between groups.
10600
thin 2 Two trees punctuate a broad hill with a thin flowering band along its base.|Check for low groups well behind the front band without filling the hilltop.
open 1 Low scattered trees mark the edge of an increasingly open rise.|Keep the summit sightline and the approach to the open ground clear.
10650
thin 3 The leafy foreground ends at a wide unbroken brown strip beside the post.|Respect the setback. Investigate strong deeper returns beyond the cleared frontage.
open 2 A thin dark seam follows the post across otherwise flat open ground.|Review habitat and surface tone before extending the seam. Preserve civil margins.
10700
open 0 A broad grey turnout interrupts the scrub. A small island remains at its edge.|Preserve the turnout and access. Keep unresolved habitat outside it separate.
uncertain 2 The outer slope is largely smooth with a few low streaks and distant hills.|Check the mapped habitat first. The low cover screen gives no eligible view samples here.
10750
open 1 An empty foreground runs up to a low dark band and taller shrubs farther along.|Hold the transition out of the turnout. Check the distant supported pockets.
uncertain 2 A long, nearly level brown slope carries a few irregular low islands.|Review the habitat boundary and ground texture before introducing more foliage.
10800
open 1 The first clear water glimpse appears behind the broken lip and bright shrubs.|Protect the water opening and inspect only low pockets outside its rays.
growing 1 A broken line of leaf clusters rises from a tawny margin at the crest.|Keep the open civil margin and the varied upper line.
10850
open 0 Water shows between trees below the road. The near ground stays low.|Leave the gaps between trunks and the water sightlines intact.
bare 2 A very broad, smooth rise stretches from the edge line to the sky.|Hold the cleared area. Review surface variation and the far boundary of the setback.
10900
open 1 Three widely spaced trees stand against the water beyond the low foreground.|Keep the water views through the trunks and the sightline holds at the verge.
thin 1 A low rise shows rusty patches between clusters of flat green leaves.|Check height agreement and protected views before adding low companions.
10950
open 1 A broad low shoulder gives a clear view of the lake before a taller group begins.|Retain the opening and civil setback. Check the return clusters beyond the taller group.
thin 3 A plain sloping face extends from scattered leaves to a dense dark cap.|Test low groups where ground and survey agree beneath the cap.
11000
growing 0 Dense banks of several heights screen the lake again on the descent.|Keep the change from open water to dense cover.
thin 3 A broad green face shows widely spaced mats below a high row of shrubs.|Test shorter leaves around anchored gaps and keep the raised views clear.
11050
growing 1 A row of tall clumps leaves a narrow exposed step over low mats.|Keep the lip and hold places without survey evidence.
thin 3 Rounded crowns repeat along a thinly covered bank above a few large dark mats.|Fill supported lower breaks only where all protected rays pass.
11100
growing 0 Overlapping green crowns shade the low plants beside the white line.|Keep the continuous lower shadow and varied height.
thin 2 The high wall gives way to an open bank with a single tree on the crest.|Check shallow pockets below the crest. Preserve the view past the tree.
11150
growing 0 Dense leaves reach almost to the dark shoulder with a few lighter tips.|Keep the layered edge as it approaches the red bands.
open 1 Two taller trees emerge from a much lower field with distant ridges above.|Preserve the civil gap and the opening between trees.
11200
growing 1 A tall mixed hedge and a narrow lower strip follow the first red bands.|Retain the high bank and check the change to cut grass at the bend.
open 1 The outer edge stays low below a single tree beside a broad open shoulder.|Keep the protected view, post clearance and open margin by the paint.
11250
thin 3 The tall inside hedge gives way abruptly to a broad straw patch beside the post.|Keep all sight holds and optional thickets. Check low fringe continuity into the next sector.
growing 1 Separate bushes and posts follow the outer arc above the red markings.|Match the existing low edge across the sector boundary and leave the rocky toe clear.
"""


def review(notes=NOTES):
    lines = iter(notes.strip().splitlines())
    rows = []
    for m in SECTIONS:
        if next(lines, None) != str(m):
            raise ValueError("Missing or misordered station")
        for s in "LR":
            line = next(lines, "")
            kind, n, content = line.split(" ", 2)
            note, action = content.split("|")
            if (
                kind not in ("open", "growing", "bare", "thin", "uncertain")
                or n not in ("0", "1", "2", "3")
                or min(len(note), len(action)) < 15
            ):
                raise ValueError("Bad review")
            rows.append(
                {
                    "m": m,
                    "side": s,
                    "kind": kind,
                    "priority": int(n),
                    "note": note,
                    "action": action,
                }
            )
    if next(lines, None) is not None:
        raise ValueError("Unowned station")
    return rows


if __name__ == "__main__":
    rows = review()
    if [(x["m"], x["side"]) for x in rows] != [(y["m"], y["side"]) for y in evidence()]:
        raise ValueError("Different survey bins")
    sheets()
    (OUT / "review.json").write_text(json.dumps(rows, indent=1) + "\n", encoding="utf8")
