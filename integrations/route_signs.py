"""Optional signs over the pinned Skyline reference. No native build or survey writes."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

from integrations import branch_panel, civil_signs, stage_preview
from touge.acr import _require
from touge.project import sha

SITE = Path("site/generated/projects/skyline")
ARCHIVE = SITE / "history/b43"
SURVEY = Path("data/processed/skyline")
EXPORT = Path("build/skyline/route-signs")
FRAME = "a4d5ebe7fbf8424ccc68"
Z = np.array([0.0, 0.0, 1.0])
SIZE = 2048


def rect(x, y, w, h):
    return np.array([[x, y], [x + w, y], [x + w, y + h], [x, y + h]], float) / SIZE


METAL = rect(1100, 940, 150, 45)
SHADE = rect(1400, 940, 150, 45)


def artwork():
    """Original lettering and icons. Reference photographs stay outside the model."""
    image = Image.new("RGB", (SIZE, SIZE), "#929991")
    font = civil_signs._font()
    pen = ImageDraw.Draw(image)
    pen.rectangle((1370, 917, 1690, 1010), "#5e6462")
    white = "#e5e5d8"
    ink = "#173a77"

    def label(text, x, y, w, h, color):
        a, b, c, d = font.getbbox(text)
        mask = Image.new("L", (c - a, d - b))
        ImageDraw.Draw(mask).text((-a, -b), text, fill=255, font=font)
        image.paste(
            color, (x, y, x + w, y + h), mask.resize((w, h), Image.Resampling.LANCZOS)
        )

    tiles = {}
    # The gable letters change slope at the ridge. Two separate bands leave the peak clear.
    for i, (words, offsets) in enumerate(
        [
            ("HAKONE", [410, 555, 700, 845, 1070, 1215]),
            ("SKYLINE", [605, 750, 940, 1085, 1230, 1360, 1470]),
        ]
    ):
        y = 8 + i * 155
        pen.rectangle((0, y - 6, 2047, y + 146), fill="#934437")
        pen.rectangle((0, y + 3, 2047, y + 136), outline="#c78970", width=3)
        for letter, x in zip(words, offsets, strict=True):
            w = 47 if letter == "I" else 99
            label(letter, x + 5, y + 24, w, 98, "#552a23")
            label(letter, x, y + 20, w, 98, white)
        tiles[words] = rect(6, y, 2036, 140)
    for i, letter in enumerate("芦ノ湖スカイライン"):
        x = 12 + 224 * i
        pen.rectangle((x - 4, 319, x + 208, 532), fill=white)
        label(letter, x + 15, 341, 174, 166, ink)
        tiles[letter] = rect(x, 324, 204, 204)
    # Hanging distances in the September 2025 reverse view.
    pen.rectangle((6, 546, 991, 1011), fill="#d5d8cd")
    for i, (words, number) in enumerate(
        [("河口湖", "60km"), ("東名御殿場", "23km"), ("湖尻(芦ノ湖)", "10km")]
    ):
        label(words, 42, 574 + 150 * i, 605, 112, "#203557")
        label(number, 693, 574 + 150 * i, 265, 112, "#203557")
    tiles["distance"] = rect(15, 554, 967, 449)
    # Two-post median sign. The fork turns towards the reverse driver's right.
    pen.rectangle((1050, 550, 1870, 906), fill="#483a32", outline="#b0aaa0", width=5)
    pen.line([(1117, 830), (1117, 688), (1196, 688)], fill=white, width=32)
    pen.polygon([(1179, 631), (1242, 688), (1179, 745)], fill=white)
    pen.rectangle((1270, 596, 1828, 851), fill=white)
    label("P", 1307, 625, 143, 195, "#45372d")
    # Male and female silhouettes beside the P on the approach board.
    for x in (1565, 1722):
        col = "#45372d"
        pen.ellipse((x - 21, 625, x + 21, 667), col)
        pen.rectangle((x - 23, 676, x + 23, 761), col)
        pen.line([(x - 40, 736), (x - 32, 682), (x + 32, 682), (x + 40, 736)], col, 13)
        for k in (-1, 1):
            pen.rectangle((x + k * 14 - 7, 750, x + k * 14 + 7, 818), col)
        if x == 1722:
            pen.polygon([(x, 672), (x - 42, 768), (x + 42, 768)], col)
    tiles["parking"] = rect(1052, 552, 816, 352)
    return image, tiles


def slab(quads, center, right, up, depth, uv, *, pitched=False):
    """Closed thin panel, with the reading side along right cross up."""
    normal = np.cross(right, up)
    _require(
        np.linalg.norm(normal) > 1e-7
        and depth > 0
        and (pitched or abs(up @ right) < 1e-6),
        "Bad sign basis",
    )
    normal /= np.linalg.norm(normal)
    face = center + np.array([-right + up, right + up, right - up, -right - up]) / 2
    back = face - depth * normal
    quads.extend([(face, uv), (back[[1, 0, 3, 2]], METAL)])
    for i in range(4):
        j = (i + 1) % 4
        quads.append((np.stack([face[j], face[i], back[i], back[j]]), SHADE))
    return normal


def parking_returns(folder=SURVEY):
    # Six airborne samples around the median tip. Use the linked road only for stationing.
    with np.load(folder / "junctions/cloud.npz") as cloud:
        xyz = cloud["p"]
        near = np.all(
            abs(xyz - [43096.805, -82480.125, 956.065]) < [0.65, 0.65, 0.55], axis=1
        )
        return xyz[near]


def parking_fit(hits, tangent):
    _require(hits.shape == (6, 3) and np.isfinite(hits).all(), "Changed parking sample")
    center = (hits.min(0) + hits.max(0)) / 2
    _, vectors = np.linalg.eigh(np.cov(hits[:, :2].T))
    right = np.r_[vectors[:, 1], 0.0]
    if np.cross(right, Z) @ tangent < 0:
        right = -right
    _require(
        np.linalg.norm(center - [43096.805, -82480.125, 956.065]) < 0.015
        and np.cross(right, Z) @ tangent > 0.985
        and 1.04 < np.ptp(hits @ right) < 1.12
        and 0.39 < np.ptp(hits[:, 2]) < 0.43
        and np.ptp(hits @ np.cross(right, Z)) < 0.15,
        "Unregistered parking face",
    )
    return center, right


def read_mesh(archive, scene, name):
    spec = next(m for m in scene["meshes"] if m["name"] == name)
    path = archive / spec["file"]
    _require(sha(path) == spec["sha256"], "Changed sign surroundings")
    xyz = np.fromfile(path, "<f4", 8 * spec["vertices"]).reshape(-1, 8)[:, :3]
    indices = np.fromfile(path, "<u4", offset=32 * len(xyz)).reshape(-1, 3)
    return xyz + scene["origin"], indices


def terrain_at(ground, feet):
    # Test each post on its actual archived display triangle.
    p, f = ground
    levels = []
    for foot in feet:
        hit = np.flatnonzero(np.linalg.norm(p[:, :2] - foot[:2], axis=1) < 8)
        tri = p[f[np.isin(f, hit).any(axis=1)]]
        e = tri[:, 1:, :2] - tri[:, :1, :2]
        valid = abs(np.linalg.det(e)) > 1e-10
        a = tri[valid]
        w = np.linalg.solve(
            e[valid].transpose(0, 2, 1), (foot[:2] - a[:, 0, :2])[:, :, None]
        )[:, :, 0]
        w = np.column_stack((1 - w.sum(1), w))
        z = (a[:, :, 2] * w).sum(1)[(w >= -1e-7).all(1)]
        _require(
            len(z) > 0 and np.ptp(z) < 0.02 and 0.03 < z.min() - foot[2] < 0.7,
            "Unsupported sign post",
        )
        levels.append(float(z.mean()))
    return levels


def frame(r, m):
    k = int(abs(r["s"] - m).argmin())
    t = r["xy"][k + 3] - r["xy"][k - 3]
    along = np.r_[t / np.linalg.norm(t), 0.0]
    return np.r_[r["xy"][k], r["z"][k]], along


def roof(p, origin, along, pitched):
    """Recover the actual roof corners, including the proxy's game clearance allowance."""
    verts = np.unique(p[np.linalg.norm(p - origin, axis=1) < 21], axis=0)
    # Opposite strips round the same ridge corner up to one float32 step apart.
    delta = np.linalg.norm(verts[:, None] - verts[None, :], axis=2)
    verts = verts[~np.tril(delta < 0.0001, -1).any(axis=1)]
    _require(len(verts) == (12 if pitched else 8), "Unrecognised canopy")
    projection = (verts - origin) @ along
    bands = []
    for side in (-1, 1):
        a = verts[side * projection > 0]
        right = np.cross(Z, along) * side
        a = a[np.argsort(a @ right)]
        b = a.reshape(-1, 2, 3)
        _require(
            np.allclose(abs(b[:, 0, 2] - b[:, 1, 2]), 0.42, atol=0.002)
            and np.allclose(b[:, 0, :2], b[:, 1, :2], rtol=0, atol=0.001),
            "Changed roof thickness",
        )
        top = b[np.arange(len(b)), np.argmax(b[:, :, 2], axis=1)]
        _require(
            np.allclose(
                np.linalg.norm(np.diff(top[:, :2], axis=0), axis=1),
                8.5 if pitched else 17,
                atol=0.01,
            )
            and np.allclose(
                np.diff(top[:, 2]), [2.4, -2.4] if pitched else [0.0], atol=0.002
            )
            and np.allclose(
                (top - origin) @ along, side * (7.5 if pitched else 3.5), atol=0.03
            ),
            "Changed roof edge",
        )
        bands.append(top)
    return bands


def gates(scene, r, tiles):
    hakone = []
    base, along = frame(r, 749)
    p, _ = read_mesh(ARCHIVE, scene, "touge_plaza_sand")
    for side, top in zip((-1, 1), roof(p, base, along, True), strict=True):
        for a, b, name in zip(top[:-1], top[1:], ("HAKONE", "SKYLINE"), strict=True):
            delta = b - a
            # Vertical mitre at the ridge. Share its two corners exactly.
            normal = np.cross(top[-1] - top[0], Z)
            normal /= np.linalg.norm(normal)
            slab(
                hakone,
                (a + b) / 2 - 0.21 * Z + 0.034 * normal,
                delta,
                Z * 0.61,
                0.042,
                tiles[name],
                pitched=True,
            )
            _require(normal @ along * side > 0.99, "Reversed gable")
    base, along = frame(r, 12939.5)
    p, _ = read_mesh(ARCHIVE, scene, "touge_plaza_mist")
    a, b = roof(p, base, along, False)[1]
    right = (b - a) / np.linalg.norm(b - a)
    normal = np.cross(right, Z)
    center = (a + b) / 2
    minami = []
    for i, char in enumerate("芦ノ湖スカイライン"):
        c = center + (i - 4) * 0.97 * right - 0.11 * normal
        slab(minami, c + 0.48 * Z, right * 0.775, 0.80 * Z, 0.056, tiles[char])
        for side in (-1, 1):
            slab(
                minami,
                c + side * 0.3 * right + 0.13 * Z - 0.055 * normal,
                right * 0.035,
                0.33 * Z,
                0.038,
                METAL,
            )
    # Beneath the lip, above the central booth on the Hakone Pass approach.
    sign = center - 0.35 * normal - 0.2 * right
    slab(minami, sign - 1.16 * Z, right * 1.54, 0.78 * Z, 0.05, tiles["distance"])
    for side in (-1, 1):
        slab(
            minami,
            sign + side * 0.61 * right - 0.6 * Z - 0.049 * normal,
            0.034 * right,
            0.56 * Z,
            0.03,
            METAL,
        )
    return {"hakone": hakone, "minami": minami}


def warning(image):
    """Vertical roadside warning with red return arrow and yellow danger burst."""
    x, y = 1096, 1060
    pen = ImageDraw.Draw(image)
    pen.rectangle((x, y, x + 311, y + 935), fill="#e6e3d4", outline="#aa2731", width=15)
    pen.arc((x + 61, y + 65, x + 251, y + 254), -127, 13, "#a7252b", 26)
    pen.polygon([(x + 44, y + 156), (x + 59, y + 43), (x + 135, y + 130)], "#a7252b")
    pen.polygon(
        [
            (
                x + 155 + (74 if k % 2 == 0 else 52) * np.cos(k * np.pi / 10),
                y + 320 + (138 if k % 2 == 0 else 105) * np.sin(k * np.pi / 10),
            )
            for k in range(20)
        ],
        "#ecbc2a",
    )
    font = civil_signs._font()
    for text, a, b, d in [
        ("危険", 156, 270, 101),
        ("この先", 212, 505, 100),
        ("急カーブ", 98, 505, 100),
    ]:
        for i, ch in enumerate(text):
            glyph = Image.new("L", (166, 166))
            ImageDraw.Draw(glyph).text((83, 83), ch, anchor="mm", font=font, fill=255)
            if ch == "ー":
                glyph = glyph.transpose(Image.Transpose.ROTATE_270)
            image.paste(
                "#211f22",
                (x + a - 51, y + b + i * d - 51, x + a + 51, y + b + i * d + 51),
                glyph.resize((102, 102), Image.Resampling.LANCZOS),
            )
    return rect(x, y, 312, 936)


def check_road(quads, pavement, *paint):
    """Measure the outside of the entire partition, including paint at the rim."""
    import shapely as sh

    footprint = sh.convex_hull(
        sh.MultiPoint(np.vstack([xyz[:, :2] for xyz, _ in quads]))
    )
    center = np.asarray(footprint.centroid.coords[0])
    distances = []
    for i, (p, f) in enumerate((pavement, *paint)):
        local = np.linalg.norm(p[:, :2] - center, axis=1) < 18
        a = p[f[local[f].any(axis=1)], :2]
        _require(i > 0 or len(a) > 0, "Missing nearby pavement")
        if len(a):
            distances.append(float(np.min(sh.distance(footprint, sh.polygons(a)))))
    d = min(distances)
    _require(d > 0.055, "Low sign reaches pavement")
    return d


def roadside(r, scene, tiles, image):
    ground = read_mesh(ARCHIVE, scene, "ground")
    _, along = frame(r, 638)
    center, right = parking_fit(parking_returns(), along)
    _, t = frame(r, 7065.5)
    # Both positions are estimates. The first face is measured much more tightly.
    placements = [
        ("parking", center, right, 1.16, 0.50, 0.32, 954.49, tiles["parking"]),
        (
            "mikuni",
            np.array([43696.20, -86666.47, 1020.82]),
            np.cross(Z, t),
            0.55,
            1.65,
            0.0,
            1018.64,
            warning(image),
        ),
    ]
    groups = {}
    audit = {}
    for name, c, v, w, h, spacing, bottom, uv in placements:
        quads = []
        normal = slab(quads, c, v * w, h * Z, 0.027, uv)
        feet = []
        for lateral in [-spacing, spacing] if spacing else [0]:
            foot = c + lateral * v - 0.026 * normal
            top = foot[2] + h * 0.34
            foot[2] = bottom
            slab(
                quads,
                foot + (top - bottom) / 2 * Z,
                0.055 * v,
                (top - bottom) * Z,
                0.055,
                METAL,
            )
            feet.extend([quads[-6][0][2], quads[-5][0][2]])
        audit[name] = {
            "face_enu_m": c.tolist(),
            "ground_z_m": terrain_at(ground, feet),
        }
        groups[name] = quads
    atlas, branch = branch_panel.parts()
    image.paste(atlas, (0, 1024))
    groups["branch"] = [(xyz, uv * 0.5 + [0, 0.5]) for xyz, uv in branch]
    audit["branch"] = {
        "face_enu_m": branch_panel.CENTER.tolist(),
        "ground_z_m": terrain_at(ground, [q[2] for q, _ in branch[6:14]]),
    }
    # Use packed float32 coordinates, as rendered, in both comparisons.
    origin = np.asarray(scene["origin"])
    displayed = {
        name: [((q - origin).astype("<f4") + origin, uv) for q, uv in model]
        for name, model in groups.items()
    }
    common = [read_mesh(ARCHIVE, scene, k) for k in ("touge_flank", "touge_vermilion")]
    civil = SITE / "civil"
    revised = json.loads((civil / "index.json").read_bytes())
    _require(
        revised["archive_sha256"] == civil_signs.ARCHIVE_PIN
        and revised["origin"] == scene["origin"]
        and revised["frame"] == FRAME
        and revised["axes"] == "ENU",
        "Mismatched road study",
    )
    for folder, record, keys, field in [
        (ARCHIVE, scene, ("road", "paint"), "road_clearance_m"),
        (civil, revised, ("road", "paint", "civil_yellow"), "civil_clearance_m"),
    ]:
        pavement = [read_mesh(folder, record, k) for k in keys]
        for name, q in displayed.items():
            audit[name][field] = check_road(q, *pavement, *common)
    for entry in audit.values():
        _require(
            abs(entry["road_clearance_m"] - entry["civil_clearance_m"]) < 0.001,
            "Changed pavement boundary beside sign",
        )
    apron = read_mesh(ARCHIVE, scene, "touge_apron")
    for name in ("parking", "branch"):
        audit[name]["apron_clearance_m"] = check_road(displayed[name], apron)
    return groups, audit


def pack(groups, origin):
    quads = [q for group in groups.values() for q in group]
    xyz = np.vstack([q for q, _ in quads]) - origin
    uv = np.vstack([uv for _, uv in quads])
    _require(
        np.all((uv >= 0) & (uv <= 1)) and np.isfinite(xyz).all(),
        "Bad sign UV or location",
    )
    faces = (
        np.arange(len(quads))[:, None, None] * 4 + np.array([[0, 3, 2], [2, 1, 0]])
    ).reshape(-1, 3)
    return stage_preview.packed(xyz, faces, uv)


def generate():
    from scripts.civil_study import export_scene

    _require(
        sha(ARCHIVE / "index.json") == civil_signs.ARCHIVE_PIN, "Expected Build 43"
    )
    scene = json.loads((ARCHIVE / "index.json").read_bytes())
    _require(
        scene["frame"] == FRAME
        and scene["axes"] == "ENU"
        and sha(SURVEY / "road.npz") == scene["hashes"]["road.npz"],
        "Wrong sign frame",
    )
    image, tiles = artwork()
    with np.load(SURVEY / "road.npz") as file:
        r = {k: file[k] for k in ["s", "z", "xy"]}
    groups = gates(scene, r, tiles)
    roadside_panels, audit = roadside(r, scene, tiles, image)
    groups.update(roadside_panels)
    v, f = pack(groups, scene["origin"])
    output = SITE / "route-signs"
    output.mkdir(exist_ok=True)
    EXPORT.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=SITE) as tmp:
        folder = Path(tmp)
        png = folder / "route_signs.png"
        image.save(png)
        data = folder / "route_signs.bin"
        data.write_bytes(v.tobytes() + f.tobytes())
        mesh = {
            "name": "route_signs",
            "kind": "fixture",
            "file": data.name,
            "sha256": sha(data),
            "vertices": len(v),
            "indices": f.size,
            "texture": png.name,
            "texture_sha256": sha(png),
        }
        review = {
            "project": "skyline",
            "version": 1,
            "archive": 43,
            "archive_sha256": civil_signs.ARCHIVE_PIN,
            "frame": FRAME,
            "origin": scene["origin"],
            "axes": "ENU",
            "collision_changed": False,
            "meshes": [mesh],
            "sources": scene["sources"],
            "observations": audit,
            "limits": "Preview estimates. The Mikuni cluster and all mountings require field review. See docs/ROUTE_SIGNS.md.",
            "groups": {name: 2 * len(q) for name, q in groups.items()},
        }
        with TemporaryDirectory(dir=EXPORT) as tmp_out:
            glb = Path(tmp_out) / "skyline-signs.glb"
            # Retain just the new geometry. Both GLBs share their origin and orientation.
            count = export_scene(folder, {"meshes": []}, review, glb)
            _require(count == f.size // 3, "Incomplete sign export")
            review.update(
                glb_sha256=sha(glb), glb_axes="local east, up, south in metres"
            )
            receipt = glb.with_suffix(".json")
            receipt.write_text(
                json.dumps(review, ensure_ascii=False, indent=2, allow_nan=False)
                + "\n",
                encoding="utf8",
            )
            (folder / "index.json").write_bytes(receipt.read_bytes())
            glb.replace(EXPORT / glb.name)
            receipt.replace(EXPORT / receipt.name)
        for path in [data, png, folder / "index.json"]:
            path.replace(output / path.name)
    return audit


if __name__ == "__main__":
    print(json.dumps(generate(), indent=2))
