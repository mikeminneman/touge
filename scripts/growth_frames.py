"""Private review of 18 matched cameras and optional bend captures.

Run from the repository root with --label <new-name>. For a later capture
also supply --revision v5 --index-sha <sha256 of that capture's index.json>.
To include an independent optional habitat pass add --habitat-sha with the
ordered 18-capture digest. See docs/GROWTH_FRAMES.md for replay details.
The output HTML embeds byte-for-byte captures and can open offline. Keep it
private. Coordinates refer to the fixed 982 x 554 review viewport.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import re
from pathlib import Path
from urllib.parse import parse_qsl

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

WORK = Path(".work/skyline")
CAPTURES = WORK / "growth-view"
OUT = WORK / "growth-frames"
V4_INDEX = "271131f7dce2dae45c51aa2d7da237e0c5fd2d25440ff140667fc539e9f6fcc8"
V4_HASHES = {
    "before": "62a1ab83374d1d3027dbcde243b03cfe389eecf7d83f892e4fbd628c0112ce1e",
    "after": "a40bec248bacde52e9d16ebe259e5dab0586e138b8c43da21e7d2a284a854ff0",
}
V5_AFTER = "0521ed18e1fa3a7b3b9329736c73ee7ba3a92c9b702e2184771ab99702dc300d"
# Only display these notes on the reviewed image set with the same controls.
V5_NOTES = {
    0: "At the back of the verge, taller clumps stop at a distinct edge below the tree. The broad turnout remains clear.",
    1: "The low mat is more continuous around the pole. Small detached pieces remain close to the paving.",
    2: "The left edge still reads as a band. Compare the ends of the dark mat alongside the branch apron.",
    5: "Behind the guardrail, the outside of the bend now reads as a brighter green band. Keep the near slope and wall clear.",
    13: "A more continuous foreground still leaves low, bowl-shaped shrubs and abrupt pale trunk contacts. Avoid filling the lake opening.",
    15: "The dark mat is much more continuous. Its repeated rounded edge is conspicuous against the bare strip above the white line.",
    16: "Small tufts remain distinct across the right verge. The dark mat is much more continuous on the left. Confirm where the maintained shoulder ends before filling gaps.",
    17: "The closest mat fills much of the space between taller clumps. It also darkens the soil. The line of little pads above the shoulder is easier to see in the second focus area.",
}
V6_STRICT = {
    "before": "ec2a43f244d3df02e9e142ed729b6572c44715517f875e1c01b07985f343f4e3",
    "after": "3b0f77dc86c38ccb5bb62a3811cf19f3d59e1ad483edf2497f5f78b5be650ccb",
}
V6_HABITAT = "e105c41c5fb03f73d7a91949997fb7d2a27f6768fc3eb8f8904465ed5f209a67"
V7_INDEX = "5f1f9a5e669ccdbd346398b19e78cec69641da850c0887aed08463ec081c8dbb"
V7_LAYERS = {
    "captures": "6c3473e02d45dbde007223c19638ee0444a26a159cbfc11f1b9431faa24ad528",
    "hardstanding": "800efb6fbd5a6e1d330a5f567c9b713043163da3339e79a7366aed16ee22ed00",
    "surface": "816d8528d09363ee56717357311ccc7ab3c2060c81860e9a361fe7ef8d143d87",
    "woods": "9b0fd3972577cd19ee0ff38c547345e932381856d0ff17b9b071e92477763c77",
}
V7_SIGHTS = "265c5548dfe0861357a578c8a11fbcd89152af35714386979073b901fa1403a5"
V7_SETS = {
    "before": "c7da3ee312615c79b4fac6d1575a88c6987248d57d7607cb28249992047ce6e0",
    "after": "a48f6376100e8649e0803fe608b038b2d1d9a361b7cfef0c6f1330d255447a87",
    "habitat": "754fe49458ba6e9c957388cfac57624c35ef7c3bf0feb846baee9b90deb857a7",
}
V7_NOTES = {
    3: "The parking mask is enabled, but it does not change any pixels from this angle. The narrow apron beside the canopy stays visible and the outer bank remains grass.",
    6: "The crown at right has a more irregular outline in both V7 views. Compare the shadows on the control images before judging the new brush.",
    7: "The upper bank reads as a continuous slope. At the drain, detached olive pads sit on a repeated triangular profile.",
    8: "Revised crowns shift shadows across the painted edges. The exposed rock face remains clear.",
    10: "Dark mats follow the narrow drainage edge at the left. Inspect the pale trunk separately from the hillside behind it.",
    12: "A broad straw patch remains open. The optional habitat closes this gap but also shortens some driver sightlines. Check the separate forward test.",
    13: "The pale tree feet and new crown silhouettes appear against the woodland shading. Compare the lower shrubs against the darker foreground.",
    14: "Inspect the newly paved parking area by the left buildings and the vegetation above them. The nearby booth and its traffic island are separate from this mask.",
    15: "The right tree has a less rectangular silhouette. Repeated dark scallops still mark the low mat above the white line.",
    16: "On the left, the pale trunk meets a much darker bank. On the right, small low mats still follow the bare shoulder.",
    17: "Compare the lower row of shrubs and mat edge against the near straw patch 28 m farther along the route.",
}
# The new crowns move a shadow across the old left edge at 6,410 m. The
# sunlit centre stripe is fixed in all control and candidate captures. Keep
# the same pixel mismatch threshold, soil regions and original V4–6 anchors.
V7_CENTRE = (785, 286, 914, 380)
V8_INDEX = "ea6dbc46ba4e27fdc572df4ca3eb481c729f6bfa97612e027fbbd4d554099db6"
V8_OPTIONAL = "88d237fdfe796b7fd4761e994fb46b4caff051bdb835e0b2287e8105a8507822"
V8_LAYERS = {
    **V7_LAYERS,
    "ridge": "126d1ded56f89251639deb9a5ed9beaa8f5512d051e769bdb0113c49e42d88be",
    "captures": "b2495d786fbac2a7d305c5ce58e222fed1611ab025f24834f918d0486265d3fb",
}
V8_SETS = {
    "before": "505e0c5e56be6394cf2403bcddfbdc584b54685fc74c688637b35a85e73e9195",
    "after": "03e032b00f60992f29ade11466e6e80d2905203c303abfbb9c01eefb9f782dac",
    "habitat": "99d5a2f653ce391929adcd6d904d13de07c5255c358bff402f3908909631578b",
}
V8_SIGHTS = "7c6fef446917740b5c7b7d76a838d4ff886daed5daff8777ebc56b71d25025d9"
V8_FLAT_RECEIPT = "4a5b99a662cad187d59778db9d66ebbfb23bbf9e08beb8b036bf80677106571e"
BONUS = (
    (
        7999.63,
        "Inside bend",
        (515, 305, 706, 437),
        [(157, 217), (360, 239), (367, 306), (202, 352), (129, 300)],
    ),
    (
        11742,
        "Left turn",
        (458, 278, 598, 337),
        [(47, 210), (282, 242), (277, 325), (141, 374), (36, 363)],
    ),
)
BONUS_PINS = {
    "v7": {
        "after": "59d30123c64f7ec202c8d81af5f579efcb17b8948caf2a86963e846feafc440c",
        "habitat": "93c1769a9300c7f4aff9cdbd9f67f88083ce730e7501803f5f4d4897e766934d",
    },
    "v8-flat": {
        "after": "59d30123c64f7ec202c8d81af5f579efcb17b8948caf2a86963e846feafc440c",
        "habitat": "64d2d3040f655a4bfc74092304cbfcb5db7b7eb10c85fe3f5e9cbfedfab8d8d8",
    },
    "v8": {
        "before": "b07c7c69d95c0f80fcb04989ad6270b0af88f1c0e3601f95c1dbbd6cae27d24a",
        "after": "cd7e8d4b298d35cf4faef79c818db2b3cc4024afc949db84525ea526883f4098",
        "habitat": "5a21c29e9a01baf850dbc8ba42ac17af1326134be92ea0cfadb1fbc47c1a3716",
    },
}
V6_NOTES = {
    0: "Growth extends the left edge beside the trees. The broad turnout remains open. Check the straight transition before changing the grass.",
    1: "A few detached pieces remain at the edge of a continuous dark strip around the foot of the pole.",
    2: "The near mat runs along the shoulder in a dark ribbon. Check the thin strip next to the traffic island separately from the main bank.",
    3: "The left bank remains open up to the cut. Preserve the apron and check any new growth against the booth supports.",
    4: "The shadowed rock and backing trees give the slope depth. Keep the pale rock edge separate from soil at the top of the cut.",
    5: "The stock wall and drain dominate this frame. Compare the brighter vegetation beyond the far guardrail.",
    6: "The right crown has a conspicuous rectangular top. Check that tree proxy before changing the density of the stand. Keep the summit visible.",
    7: "Individual dark mats sit along a sawtooth ground edge at the drain. The upper bank has much more irregular silhouettes.",
    8: "The rock face and open paving edge dominate the shot. Leave the face exposed and review the crest separately.",
    9: "The isolated tree against the skyline remains clear of the summit. Check the opening in motion before adding taller cover.",
    10: "A line of small blocks follows the drain on the left. Above the bend a light trunk appears to terminate abruptly on the bank.",
    11: "Cover remains a ribbon above the paved turnout. Verify the outer extent of the maintained ground before extending it.",
    12: "Near straw remains open despite dense vegetation in the preceding 11,222 m camera. Check shoreline and mountain sightlines before extending the hedge.",
    13: "The right foreground has fuller ground cover. The pale tree bases and repeated bowl-like shrubs still stand out against the lake opening.",
    14: "An even line of trees along the ridge contrasts with an open lower bank. Check the building clearance and preserve the apron.",
    15: "The mat has become more continuous but the repeating scalloped front stands out above the white line. Inspect the blunt crown at right independently.",
    16: "The right slope has more low ground cover. Small olive pads still follow the bare shoulder. The left trunk has a sharply defined foot.",
    17: "A new layer of shrubs interrupts the line of dark mats. The ground is considerably darker. Check how that edge continues into the 11,250 m camera.",
}
HABITAT_NOTES = {
    5: "Look beyond the guardrail on the outside of the bend. The strongest change is away from the near wall.",
    6: "Small changes occur near the distant crest. The inherited blunt crown is still visible at the right.",
    10: "Look to the right of the bend. The new hedge is outside the selected left-side inspection areas.",
    12: "Thickets close the abrupt transition from 11,222 m but obscure much of the open view at left. Several lower shrubs have very similar outlines. Review shorter alternatives and check the sightlines in 3D.",
    15: "One tall shrub interrupts the lower left view of the lake. Check its clearance against the protected water views.",
    16: "The bright upper hedge adds depth behind the right slope. The nearest dark pads remain visible below it.",
    17: "Little changes here. Compare the large difference just 28 m farther along the road in the 11,250 m frame.",
}
FRAME = "a4d5ebe7fbf8424ccc68"
MESH = "6eca761091cedaaf1a2e997f371670c8fd3dfdbd7441fbdd7d38edbba4df85e2"
WIDTH, HEIGHT = 982, 554

# Timed metres from the viewer HUD, yaw and pitch in degrees, stable control
# rectangle, review tag and observations. No guide-chainage conversion.
SHOTS = (
    (
        "Start lights",
        0,
        0,
        -4,
        (267, 321, 391, 418),
        "Open",
        "A broad smooth turnout remains at the left. Vegetation follows the foot of the trees, leaving a hard transition into the level foreground. Check the start clearance before changing it.",
    ),
    (
        "Nagao rise",
        105,
        -22,
        -6,
        (403, 298, 527, 398),
        "Islands",
        "The bank is convincingly deep. Beside the pole, repeated olive pads have hard fronts and small tan channels between them. Compare the lightness of a pad to the taller growth just behind it.",
    ),
    (
        "Upper bank",
        330,
        24,
        -6,
        (106, 276, 250, 394),
        "Ribbon",
        "Bands of low olive cover run along both sides. The left line looks cut out where the blades meet the pale shoulder. Preserve the traffic island and the branch apron.",
    ),
    (
        "Toll approach",
        483,
        0,
        -4,
        (475, 270, 515, 412),
        "Hold",
        "The booth surrounds and its open apron are intentional exclusions. Check how the far bank meets the roof silhouette. Leave hardware and pavement visible.",
    ),
    (
        "Rock cut",
        950,
        10,
        -5,
        (199, 290, 292, 392),
        "Contact",
        "The upper trees gain backing and the right side has depth. Pale trunks on the cut remain legible. Preserve the exposed rock below them.",
    ),
    (
        "Forest wall",
        2580,
        -25,
        -5,
        (417, 324, 565, 445),
        "Hold",
        "The near edge belongs to a wall and drain. Compare the added mid-distance stipple over the outside of the bend. Keep the wall and drain clear.",
    ),
    (
        "Fuji opening",
        3430,
        33,
        2,
        (198, 321, 293, 414),
        "Crown",
        "The nearest crown on the right has straight sides and a blunt top in both frames. Review this inherited proxy separately from added plants. Retain the mountain sightline.",
    ),
    (
        "Shaded bank",
        5700,
        -16,
        -6,
        (291, 344, 464, 491),
        "Ribbon",
        "Low cards fill the upper bank. Dark individual tufts break into a line at the foot, and a repeating triangular edge remains underneath. Check the inherited bank geometry independently.",
    ),
    (
        "Second cut",
        6410,
        -22,
        -6,
        (345, 337, 532, 491),
        "Hold",
        "Exposed rock is visible over most of the left side. A partial row of plants reaches the far right crest. Preserve the rock face and its road contact.",
    ),
    (
        "Mikuni",
        6840,
        20,
        -4,
        (284, 303, 461, 456),
        "Hold",
        "The new right-side crowns interrupt a previously abrupt crest. Keep the rail, horizon and mountain visible. Thin geometry and shadow bands make the shoulder a poor colour sample.",
    ),
    (
        "S bends",
        8340,
        0,
        -3,
        (345, 335, 482, 415),
        "Ribbon",
        "The hillside gains convincing layering, but the nearest pieces at the drain look like separated stiff blocks. The central gray trunk appears to end abruptly in the hillside. Check its foot in motion.",
    ),
    (
        "Pull-off",
        10710,
        -60,
        -4,
        (614, 373, 879, 482),
        "Ribbon",
        "A narrow row follows the top edge of the bank, strongest at left. The smooth lower strip may be maintained ground. The large paved turnout stays out of the sample.",
    ),
    (
        "Minami",
        11250,
        -39,
        -10,
        (689, 251, 797, 416),
        "Open",
        "An extensive straw-coloured area in the near left foreground remains unchanged while cover begins abruptly across the bend. Compare the preceding 11,222 m camera and inspect exclusions before extending cover.",
    ),
    (
        "Lake opening",
        11940,
        -66,
        0,
        (160, 73, 450, 154),
        "Contact",
        "Low green saucers and isolated dark pads stand out against the bare control. Several pale trunks have abrupt contact with the slope. Their positions predate this pass. Keep the lake gap.",
    ),
    (
        "Toll station",
        12670,
        0,
        -3,
        (480, 277, 544, 425),
        "Hold",
        "The open apron and strip at the left buildings are clearance-sensitive. The skyline tree rhythm behind the station is easier to judge than foreground soil here.",
    ),
    (
        "Final ridge",
        13540,
        -50,
        -2,
        (452, 391, 667, 472),
        "Islands",
        "The ground cover ends in uneven, dark patches near the white line. The isolated right tree is an inherited crown. Preserve the lake and the near paving edge.",
    ),
    (
        "Finish",
        13597,
        0,
        -3,
        (513, 324, 684, 484),
        "Islands",
        "The right edge shows a diagonal chain of small isolated tufts and a bare uphill tongue. At left, the pale trunk remains distinct against new understorey. Inspect each side separately.",
    ),
    (
        "Minami verge",
        11222,
        -39,
        -10,
        (618, 324, 787, 461),
        "Islands",
        "Tall clumps hide the old mound but the nearest low pieces form a beaded line. Tan soil separates the dark pads. Compare the texture, spacing and abrupt edge with the next 11,250 m view.",
    ),
)

# Independently selected on the signed control/candidate pairs. Narrow lips
# and trunk-foot boxes are retained as context only. Polygon order is x,y.
REGIONS = {
    0: [
        ("Start turnout", "ground", [(8, 307), (284, 303), (173, 380), (8, 445)]),
        ("Back of verge", "ground", [(9, 227), (158, 221), (176, 276), (8, 295)]),
    ],
    1: [
        (
            "Below the pole",
            "ground",
            [(8, 445), (129, 406), (245, 393), (194, 434), (54, 491), (8, 498)],
        ),
        (
            "Upper bank",
            "ground",
            [(13, 209), (186, 192), (236, 236), (235, 339), (10, 311)],
        ),
        (
            "Shoulder clumps",
            "lip",
            [
                (318, 359),
                (396, 330),
                (437, 280),
                (454, 284),
                (445, 318),
                (380, 371),
                (315, 394),
            ],
        ),
    ],
    2: [
        ("Left bank", "ground", [(8, 249), (162, 251), (101, 291), (8, 334)]),
        (
            "Narrow shoulder",
            "lip",
            [(6, 358), (77, 304), (123, 290), (47, 363), (6, 396)],
        ),
    ],
    3: [("Open apron", "hold", [(35, 324), (270, 317), (290, 424), (27, 454)])],
    4: [
        (
            "Tree feet",
            "contact",
            [(185, 47), (294, 76), (339, 156), (279, 170), (187, 120)],
        )
    ],
    5: [("Far verge", "ground", [(598, 213), (748, 209), (792, 232), (623, 229)])],
    6: [
        (
            "Crown silhouette",
            "contact",
            [(747, 102), (974, 99), (974, 374), (720, 357)],
        ),
        ("Near lip", "lip", [(716, 407), (951, 439), (959, 463), (699, 419)]),
    ],
    7: [
        (
            "Upper slope",
            "ground",
            [(14, 82), (209, 80), (402, 187), (314, 251), (152, 279), (15, 320)],
        ),
        (
            "Bank foot",
            "lip",
            [
                (91, 475),
                (158, 453),
                (251, 407),
                (322, 367),
                (357, 376),
                (198, 453),
                (120, 504),
            ],
        ),
    ],
    8: [
        (
            "Exposed cut",
            "hold",
            [(11, 135), (281, 113), (520, 220), (334, 380), (36, 421)],
        )
    ],
    9: [
        (
            "Protected crest",
            "hold",
            [(426, 239), (648, 196), (851, 213), (933, 274), (652, 258)],
        )
    ],
    10: [
        (
            "Slope below trunk",
            "ground",
            [(119, 107), (292, 88), (415, 149), (439, 234), (207, 264), (82, 216)],
        ),
        ("Trunk foot", "contact", [(436, 89), (506, 100), (506, 198), (439, 187)]),
        (
            "Drain lip",
            "lip",
            [
                (37, 473),
                (177, 421),
                (335, 353),
                (372, 346),
                (285, 390),
                (92, 493),
                (36, 500),
            ],
        ),
    ],
    11: [
        (
            "Beyond turnout",
            "ground",
            [(24, 212), (360, 212), (832, 225), (825, 256), (548, 255), (25, 272)],
        )
    ],
    12: [
        (
            "Near straw",
            "ground",
            [(24, 286), (389, 254), (571, 282), (562, 321), (89, 463), (22, 456)],
        ),
        (
            "Upper transition",
            "ground",
            [(78, 189), (337, 190), (502, 201), (562, 218), (425, 232), (74, 221)],
        ),
    ],
    13: [
        (
            "Left foreground",
            "ground",
            [(76, 390), (343, 380), (479, 421), (453, 484), (109, 491)],
        ),
        (
            "Right foreground",
            "ground",
            [(548, 376), (945, 350), (955, 428), (709, 477), (539, 476)],
        ),
        ("Trunk feet", "contact", [(533, 288), (806, 272), (814, 349), (533, 351)]),
    ],
    14: [("Station apron", "hold", [(12, 279), (191, 273), (188, 326), (22, 360)])],
    15: [
        (
            "Near verge",
            "ground",
            [
                (18, 419),
                (236, 381),
                (451, 375),
                (493, 397),
                (288, 438),
                (54, 491),
                (17, 489),
            ],
        ),
        (
            "Right tree foot",
            "contact",
            [(774, 286), (914, 283), (915, 346), (765, 367)],
        ),
    ],
    16: [
        (
            "Right slope",
            "ground",
            [(771, 282), (954, 247), (970, 338), (914, 328), (809, 304)],
        ),
        (
            "Right shoulder",
            "lip",
            [(757, 300), (854, 308), (970, 362), (969, 376), (870, 349), (786, 320)],
        ),
        (
            "Left verge",
            "ground",
            [(18, 326), (212, 314), (321, 327), (236, 376), (44, 451), (20, 451)],
        ),
        ("Left trunk", "contact", [(237, 201), (303, 201), (310, 319), (244, 317)]),
    ],
    17: [
        (
            "Nearest soil",
            "ground",
            [(24, 401), (240, 385), (386, 366), (382, 410), (197, 465), (40, 487)],
        ),
        (
            "Edge transition",
            "ground",
            [(407, 323), (606, 277), (651, 284), (506, 351), (408, 385)],
        ),
        (
            "Outer lip",
            "lip",
            [
                (291, 452),
                (552, 354),
                (634, 317),
                (676, 304),
                (589, 350),
                (416, 419),
                (291, 475),
            ],
        ),
    ],
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def decode(data):
    with Image.open(io.BytesIO(data)) as im:
        require(
            im.format == "JPEG" and im.mode == "RGB" and im.size == (WIDTH, HEIGHT),
            "Expected original 982 × 554 RGB captures",
        )
        return np.array(im, dtype=np.float32)


def registration(reference, other, anchor):
    """Check independent pose text and high contrast fixed geometry."""
    a, b = (np.mean(p, axis=2) for p in (reference, other))

    def disagreement(area, cut):
        old = a[area] > cut
        new = b[area] > cut
        require(np.count_nonzero(old) >= 50, "Missing visible registration marker")
        return float(np.count_nonzero(old != new) / np.count_nonzero(old | new))

    hud = disagreement(np.s_[515:534, 24:200], 152)
    x, y, r, t = anchor
    edge = disagreement(np.s_[y:t, x:r], 145)
    require(
        hud < 0.06 and edge < 0.14,
        f"Camera or crop mismatch (label {hud:.3f}, anchor {edge:.3f})",
    )
    return [round(hud, 4), round(edge, 4)]


def polygon(points, shape):
    """Even-odd pixel-centre inclusion. Return a tightly bounded Boolean array."""
    xy = np.asarray(points, float)
    require(
        xy.ndim == 2
        and len(xy) >= 3
        and xy.shape[1] == 2
        and np.isfinite(xy).all()
        and np.min(xy) >= 0
        and np.max(xy[:, 0]) <= shape[1]
        and np.max(xy[:, 1]) <= shape[0],
        "Invalid region vertices",
    )
    x, y = np.floor(xy.min(0)).astype(int)
    w, h = np.ceil(xy.max(0)).astype(int)
    j, i = np.ogrid[y + 0.5 : h, x + 0.5 : w]
    valid = np.zeros((h - y, w - x), bool)
    for (x0, y0), (x1, y1) in zip(xy, np.roll(xy, -1, axis=0), strict=True):
        if y1 != y0:
            valid ^= ((j > y0) != (j > y1)) & (
                i < x0 + (j - y0) * (x1 - x0) / (y1 - y0)
            )
    require(valid.sum() >= 100, "Region too small")
    return np.s_[y:h, x:w], valid


def _component(mask, limit=16):
    labels, n = ndi.label(mask, np.ones((3, 3), bool))
    areas = np.bincount(labels.ravel(), minlength=n + 1)[1:]
    return int(np.count_nonzero(areas >= limit)), int(max(areas, default=0))


def metrics(old, new, points):
    """Screen differences in one soil polygon. Preserve the unthresholded
    colour shifts and report threshold sensitivity instead of a grade."""
    crop, mask = polygon(points, old.shape)
    a, b = [
        ndi.gaussian_filter(p[crop].astype(np.float32), (0.85, 0.85, 0))
        for p in (old, new)
    ]
    delta = b - a
    diff = np.abs(delta).max(2)
    affected = (diff >= 12) & mask
    n = int(mask.sum())
    count, largest = _component(affected)
    ratio = [round(float(np.mean(diff[mask] >= t)) * 100, 2) for t in (8, 12, 16)]
    # Distance from an unchanged pixel to a changed pixel OR polygon edge.
    radius = ndi.distance_transform_edt(np.pad(mask & ~affected, 1))[1:-1, 1:-1]
    y, x = np.unravel_index(radius.argmax(), radius.shape)
    circle = [
        int(x + crop[1].start),
        int(y + crop[0].start),
        round(float(radius[y, x]), 2),
    ]

    # Local colour discontinuity over adjacent soil pixels, both directions.
    def contrast(im):
        edges = []
        for axis in (0, 1):
            good = np.diff(mask.astype(int), axis=axis) == 0
            good &= np.take(mask, np.arange(mask.shape[axis] - 1), axis=axis)
            edges.append(abs(np.diff(im, axis=axis)).max(2)[good])
        return round(float(np.percentile(np.concatenate(edges), 90)), 2)

    return {
        "pixels": n,
        "changed_pct": ratio,
        "components16": count,
        "dominant_pct": round(float(largest * 100 / affected.sum()), 1)
        if affected.any()
        else None,
        "circle": circle,
        "lightness_shift": round(
            float(np.mean(delta[mask] @ [0.2126, 0.7152, 0.0722])), 2
        ),
        "green_shift": round(float(np.mean(delta[mask] @ [-0.5, 1, -0.5])), 2),
        "edge_p90": [contrast(a), contrast(b)],
    }


def set_hash(files):
    return digest(b"".join(hashlib.sha256(x).digest() for x in files))


def capture(folder, pin, habitat_sha=None):
    raw = (folder / "index.json").read_bytes()
    require(digest(raw) == pin, "Unexpected capture index")
    meta = json.loads(raw)
    require(
        meta["frame"] == FRAME
        and meta["mesh"] == MESH
        and meta["release"] == "4.201"
        and re.fullmatch("[0-9a-f]{16}", meta["id"])
        and re.fullmatch("[0-9a-f]{64}", meta["ticket"]),
        "Unexpected stage registration",
    )
    labels = {}
    pack = {}
    study = meta.get("habitat")
    require(
        habitat_sha is None
        or (
            pin != V4_INDEX
            and isinstance(study, dict)
            and study.get("type") == "summit-review"
            and study.get("default") is False
        ),
        "Missing habitat registration",
    )
    for side in ("before", "after", "habitat") if habitat_sha else ("before", "after"):
        files = [(folder / f"{side}{i}.jpg").read_bytes() for i in range(len(SHOTS))]
        pinset = set_hash(files)
        if pin == V4_INDEX:
            require(pinset == V4_HASHES[side], "V4 capture changed")
        if side == "habitat":
            require(pinset == habitat_sha, "Habitat capture changed")
        labels[side] = pinset
        pack[side] = files
    return {
        "index_sha256": pin,
        "ticket": meta["ticket"],
        "id": meta["id"],
        "sets": labels,
    }, pack


def scene_changes(a, b):
    """Count filtered differences below the mode badges and above the pose text."""
    delta = b.astype(np.float32) - a
    diff = np.abs(ndi.gaussian_filter(delta, (0.85, 0.85, 0))).max(2)[60:500]
    return {
        "changed": int(np.count_nonzero(diff >= 12)),
        "pixels": int(diff.size),
        "peak": round(float(diff.max()), 2),
    }


def _v7_views(records, sides, *, corners=False, flat=False):
    """Confirm the renderer's independent pose receipt, including the optional mode."""
    poses = (
        {metres: (metres, 0, -4) for metres, *_ in BONUS}
        if corners
        else {i: shot[1:4] for i, shot in enumerate(SHOTS)}
    )
    rows = {}
    for record in records:
        i = record["i"]
        if i in poses:
            require(i not in rows, "Repeated view receipt")
            rows[i] = record
    require(set(rows) == set(poses), "Missing view receipt")
    for i, (metres, yaw, pitch) in poses.items():
        for side in sides:
            record = rows[i][side]
            items = parse_qsl(record["url"].removeprefix("?"), strict_parsing=True)
            args = dict(items)
            require(
                len(args) == len(items)
                and abs(float(args["m"]) - metres) < 0.5
                and abs(float(record["m"]) - float(args["m"])) < 0.001
                and float(args["yaw"]) == yaw
                and float(args["pitch"]) == pitch
                and float(args["height"]) == 1.4
                and float(args["side"]) == -1.45
                and float(args["fov"]) == 81
                and args["width"] == "1440"
                and args["mode"] == ("before" if side == "before" else "after")
                and args.get("habitat") == ("thickets" if side == "habitat" else None)
                and all(
                    args.get(k) == "1"
                    for k in ("trees", "air", "fields", "woods", "paving")
                )
                and args.get("shade") != "0"
                and args.get("ridge", "1") == ("0" if flat else "1")
                and "decisions" not in args,
                f"Unexpected V7 view {i} / {side}",
            )


def _v7_sightlines(records, *, extended=False):
    """Independent forward point test. Never infer clearance from the 18 crops."""
    table = []
    required = [7999.63, 11250, 11742] if extended else [7999.63, 11250]
    for row in records:
        if row["m"] not in required:
            continue
        targets = sorted(
            (
                p
                for p in row["targets"]
                if not p["status"] and p["lateral"] == -1.45 and p["height"] == 0.4
            ),
            key=lambda p: p["d"],
        )
        require(
            [p["d"] for p in targets] == list(range(10, 56)),
            "Incomplete forward target sweep",
        )
        first = {
            key: next((p["d"] for p in targets if p[key] == 0), None)
            for key in ("control", "strict", "study")
        }
        table.append({"m": row["m"], "first_hidden_m": first})
        if extended:
            for label in ("control", "strict", "study"):
                require(
                    all(p[label] in (0, 1) for p in targets),
                    "Indeterminate sight sample",
                )
            table[-1]["newly_hidden"] = [
                p["d"] for p in targets if p["strict"] and not p["study"]
            ]
            table[-1]["strict"] = [p["d"] for p in targets if p["strict"]]
    require(sorted(v["m"] for v in table) == required, "Missing forward poses")
    return table


def _receipt(folder, name, pin):
    raw = (CAPTURES / folder / f"{name}.json").read_bytes()
    require(digest(raw) == pin, f"Unregistered {folder} {name}")
    return json.loads(raw)


def v7_receipt(source):
    """The V7 masks and camera sweep are separate from the planting index."""
    require(
        source["index_sha256"] == V7_INDEX
        and set(source["sets"]) >= {"before", "after"}
        and all(V7_SETS.get(k) == v for k, v in source["sets"].items()),
        "Changed V7 packet or JPEG series",
    )

    layers = {name: _receipt("v7", name, pin) for name, pin in V7_LAYERS.items()}
    for name in ("surface", "woods", "hardstanding"):
        require(
            layers[name]["frame"] == FRAME and layers[name]["mesh"] == MESH,
            "Changed preview surface",
        )
    require(
        layers["surface"]["ticket"] == source["ticket"]
        and len(layers["hardstanding"]["areas"]) == 2,
        "Missing field or plaza binding",
    )
    _v7_views(layers["captures"], source["sets"])
    _receipt("sight-v7", "index", V7_INDEX)
    table = _v7_sightlines(_receipt("sight-v7", "sights", V7_SIGHTS))
    return {"layers": V7_LAYERS, "forward_sha256": V7_SIGHTS, "forward_checks": table}


V9_INDEX = "fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03"
V9_OPTIONAL = "ab31f7d0393eb59d4012744a12cfbd486a40f816c36699f7f81b7d72573ee68a"
V9_LAYERS = {
    **V8_LAYERS,
    "captures": "f20d4fab91b3c479963993c8b2f2022b3813090b76b06aaa7a5b178373b2997d",
    "hardstanding": "ad0c837655aa2505b7426f91dfc9aa2b2f54325140fc9cea3ebd15315f802521",
}
V9_SETS = {
    "before": "c7da3ee312615c79b4fac6d1575a88c6987248d57d7607cb28249992047ce6e0",
    "after": "6294e3506fdb11ff43b3b812979163ba0fc695841397d724fd1f059229a1f048",
    "habitat": "c2805f2d3385ceb8d0c57b18f5a50c12acc2b68ebb5d4e0bbf7ac5ab7bc884a4",
}
V9_SIGHTS = "5f4b736f99c69cf69e08a117e2fd4bffab4d14b062fb0758ea4f057578a1c3e8"
V9_HI = "ad35154f87cbe536390b2e340a6d15a3bdafdb5c319aa7e27c8a76bc95881e88"
V9_FLAT_RECEIPT = "7b43ec74062b5d11d8c5009dd8941ee60b31a9ee6136a1925d249ae015bc4a31"
V9_CORNERS = {
    "v7": BONUS_PINS["v7"],
    "v9-flat": {
        **BONUS_PINS["v8-flat"],
        "habitat": "b750b538434a61e036299072d8831e1c68a3ed697e6673cc068a89504c305d50",
    },
    "v9": {
        **BONUS_PINS["v8"],
        "habitat": "69b6072180b917926818d47f240de123c1fb3920ec048d9ae899f4602d3c28b5",
    },
}


def _match_forward(previous, current, revision="v8"):
    lookup = {v["m"]: v for v in previous}
    checks = {}
    for view in current:
        old = lookup[view["m"]]
        require(old["strict"] == view["strict"], "Changed strict sight samples")
        checks[view["m"]] = {
            "v7": old["newly_hidden"],
            revision: view["newly_hidden"],
            "eligible": len(view["strict"]),
        }
    return checks


def corner_receipt(revision, source):
    index, sets, optional, pins, flat, corners, sights = {
        "v8": (
            V8_INDEX,
            V8_SETS,
            V8_OPTIONAL,
            V8_LAYERS,
            V8_FLAT_RECEIPT,
            BONUS_PINS,
            V8_SIGHTS,
        ),
        "v9": (
            V9_INDEX,
            V9_SETS,
            V9_OPTIONAL,
            V9_LAYERS,
            V9_FLAT_RECEIPT,
            V9_CORNERS,
            V9_SIGHTS,
        ),
    }[revision]
    require(
        source["index_sha256"] == index and source["sets"] == sets,
        "Expected the full registered sweep",
    )
    old = _receipt("v7", "index", V7_INDEX)
    new = _receipt(revision, "index", index)
    require(
        old["ticket"] == new["ticket"] == source["ticket"]
        and old["sources"] == new["sources"]
        and new["habitat"]["sources"]
        == [{"name": "optional.jsonl", "sha256": optional}],
        "Changed planting comparison",
    )
    layers = {k: _receipt(revision, k, pin) for k, pin in pins.items()}
    require(
        all(
            layers[n]["mesh"] == MESH and layers[n]["frame"] == FRAME
            for n in ("woods", "surface", "hardstanding", "ridge")
        )
        and layers["surface"]["ticket"] == source["ticket"],
        "Changed layer registration",
    )
    _v7_views(layers["captures"], source["sets"])
    flat_folder = revision + "-flat"
    _receipt(flat_folder, "index", index)
    recordings = {
        "v7": _receipt("v7", "captures", V7_LAYERS["captures"]),
        revision: layers["captures"],
        flat_folder: _receipt(flat_folder, "captures", flat),
    }
    for label, rows in recordings.items():
        _v7_views(rows, corners[label], corners=True, flat=label == flat_folder)
    _receipt("sight-v7", "index", V7_INDEX)
    _receipt("sight-" + revision, "index", index)
    previous = _v7_sightlines(_receipt("sight-v7", "sights", V7_SIGHTS), extended=True)
    current = _v7_sightlines(
        _receipt("sight-" + revision, "sights", sights), extended=True
    )
    result = {
        "layers": pins,
        "control_v7": V7_INDEX,
        "optional": optional,
        "v7_captures": V7_LAYERS["captures"],
        "ridge_off_captures": flat,
        "corners": corners,
        "forward_sha256": [V7_SIGHTS, sights],
        "forward_checks": _match_forward(previous, current, revision),
    }
    if revision == "v9":
        _receipt("sight-v9-hi", "index", index)
        extra = _v7_sightlines(_receipt("sight-v9-hi", "sights", V9_HI), extended=True)
        result["high_resolution_sha256"] = V9_HI
        for data in extra:
            checks = result["forward_checks"][data["m"]]
            checks["high_visible"] = len(data["strict"])
            checks["high_hidden"] = data["newly_hidden"]
    return result


def _corner_images(revision="v8"):
    result = {}
    targets = V9_CORNERS if revision == "v9" else BONUS_PINS
    for run, pins in targets.items():
        packets = {}
        for side, pin in pins.items():
            rows = [(CAPTURES / run / f"{side}{m}.jpg").read_bytes() for m, *_ in BONUS]
            require(set_hash(rows) == pin, f"Changed {run} corner {side} JPEGs")
            packets[side] = rows
        result[run] = packets
    require(
        result["v7"]["after"] == result[revision + "-flat"]["after"],
        "Mismatched no-ridge controls",
    )
    return result


def _append_corners(sets, report, checks, revision):
    corners = _corner_images(revision)
    for run, group in corners.items():
        if run == revision:
            for side, files in group.items():
                sets[run][side].extend(files)
        else:
            sets[run] = group
    for index, (m, title, anchor, polygon_xy) in enumerate(BONUS):
        reference = decode(corners["v7"]["after"][index])
        anchors = {
            run: {
                side: registration(reference, decode(files[index]), anchor)
                for side, files in group.items()
            }
            for run, group in corners.items()
        }
        report.append(
            {
                "i": len(report),
                "name": title,
                "m": m,
                "yaw": 0,
                "pitch": -4,
                "corner": index,
                "tag": "Inside sightline",
                "note": "Check the left verge through the turn.",
                "regions": [
                    {
                        "name": "Inside of turn",
                        "kind": "visibility",
                        "points": polygon_xy,
                    }
                ],
                "anchors": anchors,
                "forward": checks[m],
                "habitat_scene": scene_changes(
                    *[
                        decode(corners[revision][side][index])
                        for side in ("after", "habitat")
                    ]
                ),
                "results": {
                    key: [None]
                    for key in (
                        "thickets",
                        "previous",
                        "current",
                        "matching",
                        "ridge",
                        revision,
                        "habitat",
                    )
                },
            }
        )


def compare(revision="v4", index_sha=None, habitat_sha=None):
    require(re.fullmatch("v[0-9]{1,3}", revision), "Bad review version")
    require(
        habitat_sha is None
        or (revision != "v4" and re.fullmatch("[0-9a-f]{64}", habitat_sha)),
        "Bad habitat pin",
    )
    details, images = capture(CAPTURES / "v4", V4_INDEX)
    versions = {"v4": details}
    sets = {"v4": images}
    if revision != "v4":
        require(index_sha and index_sha != V4_INDEX, "Pin the new capture index")
        versions[revision], sets[revision] = capture(
            CAPTURES / revision, index_sha, habitat_sha
        )
    else:
        require(index_sha in (None, V4_INDEX), "Wrong v4 pin")
    notes, habitat_notes = {}, {}
    labels = versions[revision]["sets"]
    if (
        revision == "v5"
        and labels["after"] == V5_AFTER
        and labels.get("before") == V4_HASHES["before"]
    ):
        notes = V5_NOTES
    if revision == "v6" and all(labels.get(k) == v for k, v in V6_STRICT.items()):
        notes = V6_NOTES
        if habitat_sha == V6_HABITAT:
            habitat_notes = HABITAT_NOTES
    if revision == "v7":
        versions["v7"]["preview"] = v7_receipt(versions["v7"])
        notes = V7_NOTES
        habitat_notes = {
            12: "The denser thickets hide part of the left view. The separate forward probe first loses its low target at 39 m with the optional growth and retains it through 55 m without it."
        }
    if revision in ("v8", "v9"):
        versions[revision]["preview"] = corner_receipt(revision, versions[revision])
        notes = {
            **V7_NOTES,
            12: "The strict proposal keeps the near foreground open. Compare the revised optional thickets and inspect the distant ridge separately.",
        }
        habitat_notes = {
            12: "The revised thickets remain optional. The low target stays visible through 55 m in the independent forward check here. Two other bends still show shorter sightlines."
        }
    if revision == "v9":
        notes[7] = (
            "Start at the left bank and follow the low cover down to the wire fence. At the drain, several separate olive pads still read as flat islands."
        )
        notes[10] = (
            "The hillside has strong layers of low cover. Toggle Outline and compare the centres of the clumps, the trunk against the bank and the open drain below."
        )
        notes[14] = (
            "Check the fine line at the left parking area and the transition to bare soil beside the buildings."
        )
        habitat_notes[12] = (
            "Lower growth returns to Minami while the near shoulder stays open. The forward low target stays visible through 55 m in both resolutions. Inspect the summit separately."
        )
    report = []
    for i, (title, metres, yaw, pitch, anchor, tag, note) in enumerate(SHOTS):
        pairs = {
            key: [decode(pack[side][i]) for side in ("before", "after")]
            for key, pack in sets.items()
        }
        reference = pairs["v4"][0]
        output = {
            "i": i,
            "name": title,
            "m": metres,
            "yaw": yaw,
            "pitch": pitch,
            "tag": tag,
            "note": note,
            "next_note": notes.get(i),
            "habitat_note": habitat_notes.get(i),
            "regions": [
                {"name": k, "kind": kind, "points": p} for k, kind, p in REGIONS[i]
            ],
            "anchors": {},
            "results": {},
        }
        for label, pair in pairs.items():
            check_area = V7_CENTRE if label in ("v7", "v8", "v9") and i == 8 else anchor
            output["anchors"][label] = [
                registration(reference, j, check_area) for j in pair
            ]
            if label in ("v7", "v8", "v9"):
                output["v7_marker"] = check_area
        if revision != "v4":
            pairs["between"] = [pairs["v4"][1], pairs[revision][1]]
            pairs["control"] = [reference, pairs[revision][0]]
            output["same_control"] = digest(sets["v4"]["before"][i]) == digest(
                sets[revision]["before"][i]
            )
            if not output["same_control"]:
                output["control_scene"] = scene_changes(*pairs["control"])
        if habitat_sha:
            trial = decode(sets[revision]["habitat"][i])
            output["anchors"]["habitat"] = registration(
                reference, trial, output.get("v7_marker", anchor)
            )
            pairs["habitat"] = [pairs[revision][1], trial]
            output["habitat_scene"] = scene_changes(*pairs["habitat"])
        for label, (a, b) in pairs.items():
            output["results"][label] = [
                metrics(a, b, p) if kind == "ground" else None
                for _, kind, p in REGIONS[i]
            ]
        report.append(output)
    if revision in ("v8", "v9"):
        _append_corners(
            sets, report, versions[revision]["preview"]["forward_checks"], revision
        )
    return {
        "frame": FRAME,
        "release": "4.201",
        "revision": revision,
        "sources": versions,
        "views": report,
    }, sets


V7_BANNER = """<div class="row" style="margin-top:12px">
<small>Field colour · East-shore woods · Plaza paving</small>
<div class="row push"><button onclick="jump(3)">Hakone</button><button onclick="jump(14)">Minami plaza</button>
<button onclick="jump(12,true)">Minami sightline</button></div></div>
<p style="margin:6px 0 0;font-size:14px;color:#ffd18e">
Optional thickets shorten some driver sightlines. Screening for views of Mount Fuji’s summit remains provisional.
<button style="color:inherit;padding:2px 8px" onclick="const proof=document.getElementById('forward');proof.open=true;proof.scrollIntoView()">View forward checks</button></p>
"""
V7_FORWARD = """<details id="forward"><summary>Why the thickets are optional</summary>
<p>A separate WebGL check looked straight ahead along the left lane. It sampled one point 40 cm above the road at each metre from 10 through 55 m. The table shows the first hidden point in two views. These samples cannot establish driving safety or stopping distance.</p>
<div style="overflow:auto"><table style="font-size:14px;text-align:left;border-spacing:18px 5px">
<thead><tr><th>Timed position</th><th>4.201</th><th>V7</th><th>With thickets</th></tr></thead>
<tbody>__FORWARD_ROWS__</tbody></table></div>
<p>The Minami gallery view at 11,250 m faces left. Its pixel changes describe appearance. The forward test uses a different camera. Check the summit and lake independently before accepting any extra growth.</p>
<p>The later captures include revised tree proxies, field colour, woodland shading and plaza masks. The V4 to V7 comparison includes those visual changes. Compare the two controls and use V7 to + habitat to isolate the optional thickets.</p>
</details>
"""
V7_JUMP = """function jump(n,optional=false){
  key=optional&&pairs.habitat?"habitat":rev;
  $("which").value=key;zoom=false;centred=true;select(n);
}
"""
V8_BANNER = """<div class="row" style="margin-top:12px">
<small>Field colour · Woodland and ridge · Plaza paving</small>
<div class="row push"><button onclick="jump(3)">Hakone</button><button onclick="jump(14)">Minami plaza</button>
<button onclick="jump(12,'habitat')">Minami</button><button onclick="jump(18,'thickets')">8.000 km</button>
<button onclick="jump(19,'thickets')">11.742 km</button></div></div>
<p style="margin:6px 0 0;font-size:14px;color:#ffd18e">
Optional thickets still shorten some driver sightlines. Screening for views of Mount Fuji’s summit remains provisional.
<button style="color:inherit;padding:2px 8px" onclick="const proof=document.getElementById('forward');proof.open=true;proof.scrollIntoView()">View forward checks</button></p>
"""
V8_FORWARD = """<details id="forward"><summary>Which views remain shorter?</summary>
<p>In a separate forward WebGL check, a target point 40 cm above the left lane was sampled at each metre from 10 to 55 m. The table lists distances hidden by each optional planting that remained visible without it. The two versions start with the same visible samples.</p>
<div style="overflow:auto"><table style="font-size:14px;text-align:left;border-spacing:14px 5px">
<thead><tr><th>Timed position</th><th>Visible without thickets</th><th>Hidden by V7 thickets</th><th>Hidden by V8 thickets</th></tr></thead>
<tbody>__FORWARD_ROWS__</tbody></table></div>
<p>Visibility can return after a hidden sample. At 11,742 m even the control misses the 25 m point. This test does not measure stopping distance or establish driving safety. At 11,250 m the gallery camera faces left and the visibility test faces forward.</p>
<p>The two dedicated corner views use a separate V8 capture with ridge shading disabled. The controls without thickets are byte-identical to V7. Select “Ridge off → Ridge on” to isolate the background effect with the same V8 thickets. The full V4 to V8 comparison includes other changes to tree shape, lighting, field colour and paving.</p>
</details>
"""
V9_BANNER = """<div class="row" style="margin-top:12px;gap:7px">
<span class="brand">COMPARE</span>
<button onclick="jump(7)">5.7 km · Bank</button><button onclick="jump(10)">8.34 km · Bends</button>
<button onclick="jump(12,'habitat')">Minami brush</button><button onclick="jump(14)">Plaza</button>
<span class="brand push">SIGHTLINES</span>
<button onclick="jump(18,'thickets')">8 km</button><button onclick="jump(19,'thickets')">11.742 km</button>
</div>
<p style="margin:8px 0 0;font-size:14px;color:#ffd18e">
Optional thickets still shorten the view at 11.742 km. The Mount Fuji summit check remains provisional.
<button style="color:inherit;padding:2px 8px" onclick="const proof=document.getElementById('forward');proof.open=true;proof.scrollIntoView()">See measurements</button></p>
"""
V9_FORWARD = """<details id="forward"><summary>What remains hidden at the two bends?</summary>
<p>A separate forward check samples one point 40 cm above the left lane every metre from 10 to 55 m ahead. Each cell below lists distances visible without thickets but hidden with them. At 11,742 m the 25 m point is already hidden in the control, so it does not count as a change.</p>
<div style="overflow:auto"><table style="font-size:14px;text-align:left;border-spacing:14px 5px">
<thead><tr><th>Timed position</th><th>Visible without thickets<br>982 × 552</th><th>V7 at 982 × 552</th><th>V9 at 982 × 552</th><th>V9 at 2150 × 1209</th></tr></thead>
<tbody>__FORWARD_ROWS__</tbody></table></div>
<p>At 7,999.63 m, 31 of 46 control points are visible at the higher resolution. The other two controls have the same counts at both resolutions. These samples describe the browser preview. They cannot establish stopping distance or guarantee visibility in the game.</p>
<p>On the dedicated corner cameras the controls without thickets are byte-identical with ridge shading off. The thicket revision comparison uses that matched background. Select “Ridge off → Ridge on” to isolate the new ridge shading. The 18 main views also include tree proxies, field colours, woodland shading and plaza paving. The Minami gallery view at 11,250 m looks left, while the table uses a forward check.</p>
</details>
"""
CORNER_JUMP = """const mainPairs={...pairs};
const cornerPairs={
  thickets:["v7","habitat","v8-flat","habitat","V7 thickets","V8 thickets"],
  previous:["v7","after","v7","habitat","V7","V7 thickets"],
  current:["v8-flat","after","v8-flat","habitat","V8 flat","V8 thickets"],
  matching:["v7","after","v8-flat","after","V7 base","V8 flat base"],
  ridge:["v8-flat","habitat","v8","habitat","Ridge off","Ridge on"],
  v8:pairs.v8,habitat:pairs.habitat
};
Object.assign(pairs,cornerPairs);
function jump(n,pair=rev){key=pair;zoom=false;centred=true;select(n);}
function choosePair(row){
  const available=row.corner===undefined?mainPairs:cornerPairs;
  const select=$("which");
  if(available===cornerPairs&&select.dataset.group==="main"&&key===select.value)key="thickets";
  if(!Object.hasOwn(available,key))key=available===cornerPairs?"thickets":rev;
  select.dataset.group=available===cornerPairs?"corners":"main";
  select.replaceChildren();
  for(const [id,p] of Object.entries(available))opt(select,p[4]+" → "+p[5],id);
  select.value=key;
}
function bendNotes(row){
  const text={
    thickets:"The revised thickets expose more of the inside edge. Both captures use the same background with ridge shading off.",
    previous:"Slide from the original V7 planting to its optional thickets. Look for the white edge marking beyond the inside bank.",
    current:"The revised optional thickets still shorten this sightline. Compare where the road disappears behind the bank.",
    matching:"The two frames without thickets are byte-identical. Ridge shading is off.",
    ridge:"Both pictures include the revised thickets. The additional ridge shading is enabled on the right.",
    v8:"Compare the standard V8 proposal with its 4.201 control. Optional thickets are disabled.",
    habitat:"The V8 thickets are enabled only on the right. Both pictures include ridge shading."
  };
  $("observation").textContent="Corner check";
  $("status").hidden=true;$("note").textContent=text[key];
}
"""
V8_CARD = """function bendCard(row,box){
  const checks=row.forward;
  const line=document.createElement("small");
  line.textContent="Extra hidden points · 40 cm above the lane";
  box.append(line);
  for(const version of ["v7","v8"]){
    const values=checks[version],field=document.createElement("div"),value=document.createElement("b");
    field.className="metric";value.textContent=values.length+" of "+checks.eligible;
    field.append(version.toUpperCase()+" thickets",value);box.append(field);
    const distances=document.createElement("small");
    distances.textContent="Newly hidden at "+values[0]+"–"+values.at(-1)+" m";
    box.append(distances);
  }
  const detail=document.createElement("p");
  detail.textContent="Each version hides some points that were visible in the same bend without thickets.";
  box.append(detail);
}
"""
V9_CARD = """function bendCard(row,box){
  const checks=row.forward;
  const line=document.createElement("small");
  line.textContent="Extra hidden points · 40 cm above the lane";
  box.append(line);
  for(const [version,label,count] of [["v7","V7",checks.eligible],["v9","V9",checks.eligible],["high_hidden","V9 high resolution",checks.high_visible]]){
    const values=checks[version],field=document.createElement("div"),value=document.createElement("b");
    field.className="metric";value.textContent=values.length+" of "+count;
    field.append(label,value);box.append(field);
    const distances=document.createElement("small");
    distances.textContent=values.length?"Hidden at "+values[0]+"–"+values.at(-1)+" m":"No additional losses";
    box.append(distances);
  }
  const detail=document.createElement("p");
  detail.textContent=checks.v9.length?"Some of the bend is still obscured. The first extra hidden point differs by a metre between resolutions.":"V9 keeps all the points that were visible in its matched control. Terrain still limits the view.";
  box.append(detail);
}
"""
PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; connect-src 'none'">
<title>Verge review · Skyline</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#101715;color:#f1f4ed;font:15px/1.5 system-ui,sans-serif;--accent:#daf497;--soft:#b4c5bc;--muted:#24312e;--line:#34443e}
main{width:min(1450px,96vw);margin:auto;padding:18px 10px}header,nav,.controls,.row,.key{display:flex;align-items:center;gap:12px;flex-wrap:wrap}header{gap:10px;border-bottom:1px solid var(--line);padding-bottom:15px}header b{font-size:19px;letter-spacing:-.6px}
.brand{font-size:11px;letter-spacing:2px;font-weight:760;color:var(--accent)}small,.muted,.key,label,summary{color:var(--soft);font-size:13px}h1{font-size:clamp(25px,3vw,39px);letter-spacing:-1.2px;line-height:1.12;margin:0}h2{font-size:17px;margin:0 0 10px}h3{font-size:11px;letter-spacing:1.3px;color:var(--accent);margin:0 0 4px;text-transform:uppercase}
.push{margin-left:auto}button,select,textarea{appearance:auto;font:inherit;color:inherit;cursor:pointer;border:1px solid #43534d;border-radius:7px;background:#192320;padding:8px 12px}button:hover,select:hover,button[aria-pressed=true]{border-color:var(--accent);color:var(--accent)}button:focus-visible,select:focus-visible,input:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
nav{padding:19px 0 13px}button{font-size:13px;font-weight:640}nav button{font-size:18px;padding:4px 12px}.coords{color:var(--soft);font-variant-numeric:tabular-nums}.layout{display:grid;grid-template-columns:minmax(0,1fr) minmax(290px,320px);gap:19px;align-items:start}
#stage{width:100%;aspect-ratio:982/554;position:relative;overflow:hidden;touch-action:none;cursor:ew-resize;background:#030907;border-radius:10px;user-select:none}
#stage img,#stage .layer,#stage svg{display:block;position:absolute;inset:0;width:100%;height:100%;pointer-events:none}#stage img,#stage svg{transform:var(--magnify,none);transform-origin:0 0}
#left{clip-path:inset(0 calc(100% - var(--cut)) 0 0)}#rule{position:absolute;left:var(--cut);top:0;bottom:0;width:2px;background:#f5fff5;box-shadow:0 0 8px #111}
#rule::after{content:"◀  ▶";position:absolute;top:42%;left:1px;translate:-50%;font-size:10px;white-space:pre;background:#f5fff5;color:#183824;padding:9px 6px;border-radius:40px}
#cutout{stroke:#dfff83;stroke-width:1.7;fill:none;vector-effect:non-scaling-stroke;filter:drop-shadow(0 0 2px black)}
#disk{stroke:#ffd18e;stroke-width:1.75;stroke-dasharray:5 3;fill:none;vector-effect:non-scaling-stroke}
.range{display:grid;grid-template-columns:max-content 1fr max-content;gap:12px;align-items:center;margin:10px 0 8px}input{accent-color:var(--accent);cursor:ew-resize;width:100%}
.controls{gap:7px}.controls button{padding:6px 10px}#which{max-width:100%;margin-left:auto;padding:6px 10px;font-size:14px}.key{margin-top:10px;font-size:12px}p{margin:6px 0 12px}.card{padding:17px;border:1px solid var(--line);border-radius:11px;background:#18221f}
#area,#rating{width:100%;margin:4px 0 10px}#status{padding:1px 8px;color:var(--accent);background:#2e4132;font-weight:650;border-radius:6px;font-size:12px}#numbers{font-size:14px;margin:4px 0 13px}.metric{display:flex;justify-content:space-between;gap:6px;border-bottom:1px solid var(--line);padding:4px 0}.metric b{font-variant-numeric:tabular-nums}#headline{color:var(--accent);font:650 28px/1.3 system-ui;letter-spacing:-1px}
textarea{display:block;width:100%;height:80px;resize:vertical;cursor:text;font-size:14px;margin:3px 0 9px;background:#101715}#film{display:flex;gap:8px;overflow-x:auto;scrollbar-width:thin;padding:10px 0}#film button{font-size:12px;padding:4px;border-radius:8px;min-width:109px;position:relative}
#film img{display:block;width:100px;border-radius:4px;margin:0 auto 4px}#film [aria-current=true]{background:#324136;box-shadow:inset 0 0 0 2px var(--accent);color:var(--accent)}
.note{border-left:3px solid var(--accent);padding:1px 12px;margin:15px 0}#note{font-size:15px;margin:4px 0}
details{padding:13px 0;border-top:1px solid var(--line);font-size:14px;color:#d2dbd7}summary{cursor:pointer;font-weight:640;margin-bottom:6px}details p{max-width:85ch}
.layout>*{min-width:0}#proof{overflow-wrap:anywhere}
[hidden]{display:none!important}@media(max-width:1000px){.layout{grid-template-columns:minmax(0,1fr)}.push{margin-left:0}main{width:100%;padding:10px}.card{padding:13px}#which{margin-left:0}nav{gap:8px}#station{max-width:60vw}#note{font-size:14px}}
</style></head><body>
<main><header><svg width="34" height="30" viewBox="0 0 38 30" aria-hidden="true"><path d="M1 24 14 5l7 11 5-7 10 15M10 24l5-7 5 7" fill="none" stroke="#daf497" stroke-width="3"/></svg>
<div class="brand">TOUGE</div><b>Verge review</b><small id="title">Skyline · local captures</small>
<div class="push row"><small id="progress"></small><button id="save">Export notes</button></div></header>
__V7_BANNER__<nav><div><h1 id="name"></h1><div class="coords" id="coords"></div></div>
<div class="push row"><button id="prev" aria-label="Previous view">←</button><select id="station" aria-label="Camera"></select><button id="next" aria-label="Next view">→</button></div></nav>
<div class="layout"><section>
<div id="stage" style="--cut:35%" aria-label="Drag the divider to compare">
<img id="b" alt="Right capture"><div id="left" class="layer"><img id="a" alt="Left capture"></div>
<svg viewBox="0 0 982 554" id="lines" aria-hidden="true"><polygon id="cutout"/><circle id="disk"/></svg>
<div id="rule"></div></div>
<div class="range"><button id="onlyA"></button><input type="range" id="wipe" min="0" value="35" max="100" aria-label="Comparison divider"><button id="onlyB"></button></div>
<div class="controls"><button id="both">Split</button><button id="toggle" aria-pressed="true">Outline</button><button id="zoom" aria-pressed="false">Zoom region</button><select id="which" aria-label="Comparison"></select></div>
<div class="key"><span style="color:#daf497">▱ Selected region</span><span style="color:#ffd18e">◌ Unchanged interior</span><span class="push">← → cameras · Z zoom · O outline</span></div>
<div class="note"><div class="row"><h3 id="observation">V4 visual observation</h3><span id="status"></span></div><p id="note"></p></div>
<div id="film" aria-label="All cameras"></div>
</section><aside class="card">
<h3>Camera evidence</h3><label for="area">Focus area</label><select id="area"></select>
<div id="numbers"></div>
<h3>Your review</h3><label for="rating">How does the selected area read?</label>
<select id="rating"><option>Unrated</option><option>Natural variation</option><option>Too uniform</option><option>Isolated clumps</option><option>Hard boundary</option><option>Contact issue</option><option>Intentional clearance</option><option>Cannot judge</option></select>
<label for="memo">What should a second pass check?</label>
<textarea id="memo" maxlength="2000" placeholder="Keep the drain clear. Check where the grass meets the bank."></textarea><small id="saved"></small>
</aside></div>
__V7_FORWARD__<details><summary>Reading this comparison</summary>
<p>These original JPEGs show a browser preview with proxy trees. The 18 cameras use the timed distances shown in the viewer. Notes identify the reviewed version. Images from later passes can use different lighting, shadows or proxies. Check the control-to-control comparison before attributing a difference to the plants.</p>
<p>Green polygons were drawn by hand. Only soil areas have measurements. Guardrails, exposed rock, paving, crowns, contacts and uncertain drain edges remain visual checks. A blank or unchanged area can be deliberate.</p>
<p id="habitatInfo" hidden>The habitat view compares the candidate with an optional thicket study. It can block sightlines and remains unapproved. The scene count covers rows 60 through 499, excluding the on-screen labels. It includes distant changes and shadows anywhere in that band.</p>
<p>Changed pixels differ by at least 12 of 255 levels in any RGB channel after a light 0.85 px Gaussian filter. The range uses 16 and 8. JPEG noise and shadows can affect the result. Islands are eight-connected changed areas at least 16 pixels large. The largest island share uses all changed pixels. The amber circle fits inside a region free of detected change. Polygon edges limit its radius.</p>
<p>Colour shifts use all selected pixels. Luma weights RGB by 0.213, 0.715 and 0.072. Green shift compares green to the mean of red and blue. The edge value is the 90th percentile of neighbouring channel differences, in RGB code values. These are camera diagnostics without a target score, scale in metres, or proof of plant coverage.</p>
<p>Ratings are stored locally where supported. Export notes before closing this file. The download includes camera and area identifiers, no images. Keep this review private.</p>
<p id="proof"></p></details>
</main><script type="application/json" id="records">__PAYLOAD__</script><script>
"use strict";
const $=id=>document.getElementById(id);
const {report:r,images}=JSON.parse($("records").textContent);
const entries=r.views,rev=r.revision;
const pairs={v4:["v4","before","v4","after","4.201","V4"]};
if(rev!=="v4"){
  pairs[rev]=[rev,"before",rev,"after","4.201",rev.toUpperCase()];
  pairs.between=["v4","after",rev,"after","V4",rev.toUpperCase()];
  pairs.control=["v4","before",rev,"before","V4 base",rev.toUpperCase()+" base"];
}
if(images[rev].habitat){
  pairs.habitat=[rev,"after",rev,"habitat",rev.toUpperCase(),"+ habitat"];
  $("habitatInfo").hidden=false;
}
const storage="touge-frame-review-"+__STORAGE_SCOPE__r.sources[rev].sets.after+(r.sources[rev].sets.habitat||"");
let notes={},zoom=false,outline=true,i=17,j=0,key=rev,centred=true,mid=50;
try{notes=JSON.parse(localStorage.getItem(storage)||"{}")||{};}catch{}
function opt(el,text,value){el.add(new Option(text,value));}
function shown(s){return s.toFixed(1)+"%";}
function txt(x){return (x>0?"+":"")+x.toFixed(1);}
function url(v,s,k){__CORNER_INDEX__return "data:image/jpeg;base64,"+images[v][s][k];}
function noteID(){return [key,i,j].join("-");}
function place(){return entries[i].regions[j];}
function select(k,area=0){
  i=(Number(k)+entries.length)%entries.length;j=Math.min(Number(area),entries[i].regions.length-1);
  const row=entries[i];__CORNER_SELECT__$("station").value=i;
  $("name").textContent=row.name;
  $("coords").textContent=(row.m/1000).toFixed(3)+" km · yaw "+txt(row.yaw)+"° · pitch "+txt(row.pitch)+"°";
  $("area").replaceChildren();
  row.regions.forEach((a,n)=>opt($("area"),a.name,n));
  $("area").value=j;
  const follow=row.next_note&&(key===rev||key==="between");
  const control=key==="control";
  const study=key==="habitat";
  $("observation").textContent=study?"Optional habitat · check sightlines":control?"Control check":(follow?rev.toUpperCase():"V4")+" visual observation";
  let observation=follow?row.next_note:row.note;
  if(control)observation=row.same_control?"The two control JPEGs are byte-identical for this camera.":"The control files differ. The largest filtered shift in rows 60–499 is "+row.control_scene.peak.toFixed(2)+" levels. Check shadows and inherited vegetation.";
  if(study){
    const area=row.habitat_scene;
    observation=(row.habitat_note||"Check thicket silhouettes and sightlines separately from the selected patch.")+" Across rows 60–499, "+area.changed.toLocaleString()+" of "+area.pixels.toLocaleString()+" pixels change.";
  }
  $("note").textContent=observation;
  $("status").hidden=study||control||Boolean(follow);
  $("status").textContent=row.tag;
  __CORNER_NOTE__const [v1,s1,v2,s2,one,two]=pairs[key];
  $("a").src=url(v1,s1,i);$("b").src=url(v2,s2,i);
  $("onlyA").textContent=one;$("onlyB").textContent=two;
  Array.from($("film").children).forEach((el,n)=>el.setAttribute("aria-current",String(n===i)));
  const frame=$("film").children[i];
  $("film").scrollLeft=frame.offsetLeft-$("film").offsetLeft-15;
  const data=notes[noteID()]||{};
  $("rating").value=data.rating||"Unrated";$("memo").value=data.memo||"";
  $("saved").textContent="Local notes · export to keep a copy";
  $("progress").textContent=(i+1)+" / "+entries.length;
  try{history.replaceState(null,"","#"+i+"-"+j+(key===rev?"":"-"+key));}catch{}
  details();
}
function details(){
  const reg=place(),values=entries[i].results[key][j];
  $("lines").style.display=outline?"block":"none";
  $("cutout").setAttribute("points",reg.points.map(p=>p.join(",")).join(" "));
  $("disk").style.display=values&&values.circle[2]>=2?"block":"none";
  if(values)for(const [n,a] of ["cx","cy","r"].entries())$("disk").setAttribute(a,values.circle[n]);
  const x=reg.points.map(p=>p[0]),y=reg.points.map(p=>p[1]);
  const scale=zoom?Math.min(5,820/(Math.max(...x)-Math.min(...x)),450/(Math.max(...y)-Math.min(...y))):1;
  function shift(v,size){return Math.max(100*(1-scale),Math.min(0,50-50*scale*(Math.min(...v)+Math.max(...v))/size));}
  $("stage").style.setProperty("--magnify","translate("+shift(x,982)+"%,"+shift(y,554)+"%) scale("+scale+")");
  $("cutout").style.strokeWidth=1.7/scale;$("disk").style.strokeWidth=1.75/scale;
  $("disk").style.strokeDasharray=(5/scale)+" "+(3/scale);
  mid=Math.max(5,Math.min(95,shift(x,982)+50*scale*(Math.min(...x)+Math.max(...x))/982));
  if(centred)setWipe(mid,true);
  $("zoom").setAttribute("aria-pressed",zoom);$("toggle").setAttribute("aria-pressed",outline);
  const box=$("numbers");box.replaceChildren();
  __CORNER_CARD__if(!values){
    const reasons={hold:"Intentional clearance or protected surface",contact:"Check the silhouette and ground contact",lip:"Check the edge visually. It may be a drain or a maintained shoulder."};
    box.textContent=reasons[reg.kind]+(reg.kind==="lip"?"":" · visual inspection only");
    return;
  }
  const h=document.createElement("div");h.id="headline";h.textContent=shown(values.changed_pct[1]);box.append(h);
  const sub=document.createElement("small");sub.textContent="visible change · "+values.pixels.toLocaleString()+" pixels sampled";box.append(sub);
  function field(label,value){
    const el=document.createElement("div");el.className="metric";
    const b=document.createElement("b");b.textContent=value;el.append(label,b);box.append(el);
  }
  field("Threshold range",shown(values.changed_pct[2])+" – "+shown(values.changed_pct[0]));
  field("Islands ≥ 16 px",values.components16);
  field("Largest island",values.dominant_pct===null?"—":shown(values.dominant_pct));
  field("Unchanged radius",values.circle[2].toFixed(1)+" px");
  field("Luma / green shift",txt(values.lightness_shift)+" / "+txt(values.green_shift));
  field("Edge contrast",values.edge_p90.map(x=>x.toFixed(1)).join(" → "));
}
__V7_JUMP__function setWipe(v,auto=false){centred=auto;v=Math.round(Math.max(0,Math.min(100,v)));$("wipe").value=v;$("stage").style.setProperty("--cut",v+"%");$("rule").hidden=v===0||v===100;}
function slide(e){const rect=$("stage").getBoundingClientRect();setWipe((e.clientX-rect.left)/rect.width*100);}
$("stage").onpointerdown=e=>{$("stage").setPointerCapture(e.pointerId);slide(e);};
$("stage").onpointermove=e=>{if($("stage").hasPointerCapture(e.pointerId))slide(e);};
$("wipe").oninput=e=>setWipe(+e.target.value);
$("onlyA").onclick=()=>setWipe(100);$("onlyB").onclick=()=>setWipe(0);$("both").onclick=()=>setWipe(mid,true);
$("zoom").onclick=()=>{zoom=!zoom;details();};$("toggle").onclick=()=>{outline=!outline;details();};
$("next").onclick=()=>select(i+1);$("prev").onclick=()=>select(i-1);
$("station").onchange=e=>select(e.target.value);
$("area").onchange=e=>select(i,e.target.value);
$("which").onchange=e=>{key=e.target.value;select(i,j);};
function remember(){
  notes[noteID()]={pair:key,frame:i,timed_m:entries[i].m,region:place().name,rating:$("rating").value,memo:$("memo").value};
  try{localStorage.setItem(storage,JSON.stringify(notes));$("saved").textContent="Saved on this device";}catch{$("saved").textContent="In memory only · export before closing";}
}
$("memo").oninput=remember;$("rating").onchange=remember;
$("save").onclick=()=>{
  const payload=JSON.stringify({frame:r.frame,__NOTES_REV__sources:r.sources,notes:Object.values(notes)},null,2);
  const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([payload],{type:"application/json"}));
  a.download="skyline-frames-"+rev+".json";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
};
document.addEventListener("keydown",e=>{
  if(e.ctrlKey||e.metaKey||e.altKey||/INPUT|SELECT|TEXTAREA/.test(e.target.nodeName))return;
  if(e.key==="ArrowLeft")select(i-1);
  if(e.key==="ArrowRight")select(i+1);
  if(e.key.toLowerCase()==="z")$("zoom").click();
  if(e.key.toLowerCase()==="o")$("toggle").click();
});
entries.forEach((row,n)=>{
  opt($("station"),row.name+" · "+row.m.toLocaleString()+" m",n);
  const b=document.createElement("button");b.title=row.name;
  const image=document.createElement("img");image.src=url(rev,"after",n);image.alt="";
  b.append(image,(row.m/1000).toFixed(3)+" km");b.onclick=()=>select(n);$("film").append(b);
});
for(const [id,p] of Object.entries(pairs))opt($("which"),p[4]+" → "+p[5],id);
const parts=location.hash.slice(1).split("-");
if(Object.hasOwn(pairs,parts[2]))key=parts[2];
$("which").value=key;$("which").hidden=rev==="v4";
$("title").textContent="Skyline · "+rev.toUpperCase()+" · Private preview";
$("proof").textContent="Frame "+r.frame+" · capture "+r.sources[rev].id;
const hash=parts.map(Number);
select(location.hash&&Number.isInteger(hash[0])&&hash[0]>=0&&hash[0]<entries.length?hash[0]:__OPEN_CAMERA__,
  Number.isInteger(hash[1])&&hash[1]>=0?hash[1]:0);
</script></body></html>"""


def render(report, sets):
    images = {
        version: {
            key: [base64.b64encode(blob).decode("ascii") for blob in files]
            for key, files in group.items()
        }
        for version, group in sets.items()
    }
    body = json.dumps(
        {"report": report, "images": images}, separators=(",", ":"), allow_nan=False
    )
    forward = banner = jump = ""
    revision = report.get("revision")
    corners = revision in ("v8", "v9")
    latest = revision == "v9"
    if corners:
        checks = report["sources"][revision]["preview"]["forward_checks"]
        rows = []
        for distance, trial in sorted(checks.items()):
            cells = [
                f"<td>{distance:,.2f} m</td>",
                f"<td>{trial['eligible']} of 46</td>",
            ]
            for version in ("v7", "v9", "high_hidden") if latest else ("v7", "v8"):
                metres = trial[version]
                runs = []
                for m in metres:
                    if runs and m == runs[-1][1] + 1:
                        runs[-1][1] = m
                    else:
                        runs.append([m, m])
                label = ", ".join(
                    str(lo) if lo == hi else f"{lo}–{hi}" for lo, hi in runs
                )
                cells.append(f"<td>{label} m</td>" if label else "<td>None</td>")
            rows.append("<tr>" + "".join(cells) + "</tr>")
        forward = (V9_FORWARD if latest else V8_FORWARD).replace(
            "__FORWARD_ROWS__", "".join(rows)
        )
        banner = V9_BANNER if latest else V8_BANNER
        jump = CORNER_JUMP.replace("v8", revision).replace("V8", revision.upper())
        if latest:
            jump = jump.replace(
                "The revised optional thickets still shorten this sightline.",
                "Check the optional planting against the inside of the bend.",
            )
            jump += V9_CARD
        else:
            jump += V8_CARD
    if report.get("revision") == "v7":
        proof = report["sources"]["v7"]["preview"]
        rows = []
        for sweep in proof["forward_checks"]:
            cells = [f"<td>{sweep['m']:,.2f} m</td>"]
            for key in ("control", "strict", "study"):
                distance = sweep["first_hidden_m"][key]
                cells.append(
                    "<td>Visible through 55 m</td>"
                    if distance is None
                    else f"<td>{distance:d} m</td>"
                )
            rows.append("<tr>" + "".join(cells) + "</tr>")
        forward = V7_FORWARD.replace("__FORWARD_ROWS__", "".join(rows))
        banner, jump = V7_BANNER, V7_JUMP
    page = (
        PAGE.replace("__V7_BANNER__", banner)
        .replace("__V7_FORWARD__", forward)
        .replace("__V7_JUMP__", jump)
        .replace(
            "__STORAGE_SCOPE__", 'rev+"-"+r.sources[rev].id+"-"+' if latest else ""
        )
        .replace("__NOTES_REV__", "revision:rev," if latest else "")
        .replace("__OPEN_CAMERA__", "7" if latest else "17")
    )
    for key, code in {
        "INDEX": f'if(v==="v7"||v==="{revision}-flat")k=entries[k].corner;',
        "SELECT": "choosePair(row);",
        "NOTE": "if(row.corner!==undefined)bendNotes(row);",
        "CARD": "if(reg.kind==='visibility'){bendCard(entries[i],box);return;}",
    }.items():
        page = page.replace(f"__CORNER_{key}__", code if corners else "")
    return page.replace("__PAYLOAD__", body.replace("<", "\\u003c"))


def run(label, revision="v4", index_sha=None, habitat_sha=None):
    require(re.fullmatch("[a-z0-9][a-z0-9-]{0,40}", label), "Use a fresh review label")
    dest = OUT / label
    require(
        not os.path.lexists(dest) and dest.resolve().is_relative_to(WORK.resolve()),
        "Unsafe or existing review directory",
    )
    report, sets = compare(revision, index_sha, habitat_sha)
    page = render(report, sets)
    dest.mkdir(parents=True)
    with (dest / "index.html").open("x", encoding="utf8", newline="\n") as f:
        f.write(page)
    with (dest / "review.json").open("x", encoding="utf8", newline="\n") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    return {
        "directory": dest.as_posix(),
        "pairs": len(report["views"]),
        "sha256": digest((dest / "index.html").read_bytes()),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--label", required=True)
    cli.add_argument("--revision", default="v4")
    cli.add_argument("--index-sha")
    cli.add_argument("--habitat-sha")
    print(json.dumps(run(**vars(cli.parse_args())), indent=2))
