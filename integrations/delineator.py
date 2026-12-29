"""Optional finish for procedural driving aids. Does not move any post."""

import base64
import hashlib
import json
from pathlib import Path

import numpy as np

from touge.acr import _require

HELPER = Path(__file__).with_name("TougeMarker.cs")
TAG = "touge_marker_finish"


def atlas():
    """64 by 256 original RGBA, front and plain panels with sampling margins."""
    row, col = np.mgrid[:256, :64]
    u = (col % 32 + 0.5 - 16) / 8
    h = 1.2 - (row + 0.5 - 8) / 160
    tone = 1.0 - 0.22 * np.clip(u * u, 0, 1) - 0.26 * np.clip((0.31 - h) / 0.36, 0, 1)
    rgb = np.array([191, 186, 170]) * tone[:, :, None]
    # Deterministic grime. The marker is a procedural readability cue, not a
    # surveyed reflector. No assigned side colours, lettering or light source.
    grain = ((col * 13 + row * 37 + row * col * 5) % 17 - 8) * 0.46
    rgb += grain[:, :, None]
    rgb[(h > 1.168) & (h < 1.182)] *= 0.74
    lens = np.hypot(u * 0.045, h - 1.105)
    for radius, colour in ((0.041, [76, 77, 69]), (0.031, [218, 214, 190])):
        # About six millimetres per texel. Retain the rim on oblique views.
        mix = np.clip(0.5 + (radius - lens) / 0.006, 0, 1) * (col < 32)
        rgb += (colour - rgb) * mix[:, :, None]
    return np.dstack((rgb, np.full_like(row, 255))).round().astype("uint8")


def levels():
    pixels = atlas()
    while True:
        yield pixels
        h, w = pixels.shape[:2]
        if w <= 4:
            break
        pixels = (
            pixels.reshape(h // 2, 2, w // 2, 2, 4)
            .mean(axis=(1, 3))
            .round()
            .astype("uint8")
        )


def finish():
    """Bind the private material and geometry in the report, not the survey plan."""
    digest = hashlib.sha256(HELPER.read_bytes().replace(b"\r\n", b"\n"))
    for mip in levels():
        digest.update(mip.tobytes())
    return {
        "kind": "procedural",
        "sha256": digest.hexdigest(),
        "width_m": 0.09,
        "depth_m": 0.07,
        "height_m": 1.2,
        "embed_m": 0.30,
        "envelope_m": 0.15,
        "triangles_per_post": 10,
    }


def verify(visuals, enabled):
    """Keep the 15 cm planning envelope for every existing clearance check."""
    if not enabled:
        _require(TAG not in visuals, "Unexpected marker finish")
        return None
    expected = finish()
    _require(
        visuals.get(TAG) == expected
        and visuals.get("edge_posts", 0) > 0
        and visuals.get("touge_post_width_m") == expected["envelope_m"]
        and visuals.get("sections", [])[3:4] == ["posts"]
        and visuals.get("materials", [])[3:4] == ["MI_posts"],
        "Missing or stale marker finish",
    )
    return expected


def manifest(paths, visuals):
    enabled = paths.get("marker_finish", False)
    _require(
        type(enabled) is bool and (not enabled or paths.get("markers")),
        "Expected slim markers for marker finish",
    )
    active = verify(visuals, enabled)
    _require(
        paths.get("marker_finish_sha256") == (active["sha256"] if active else None),
        "Different procedural marker appearance",
    )
    return active


def adapt(source):
    # The caller creates a fresh private project and checks the upstream hash.
    _require(
        source.count("pl.ToUe(TougeMarkers[") == 2, "Missing slim marker placement"
    )
    mips = []
    for pixel in levels():
        h, w = pixel.shape[:2]
        encoded = base64.b64encode(pixel.tobytes()).decode("ascii")
        mips.append(f'Dds.EncodeBc1(Convert.FromBase64String("{encoded}"), {w}, {h})')
    spec = json.dumps(finish(), sort_keys=True, separators=(",", ":"))
    texture = 'Dds.Fmt.BC1, false, 4, 4, [Dds.EncodeBc1(Solid(cfg.Arr("textured", "posts_colour")), 4, 4)]'
    old = "AddBox(posts, basePt - new Vector3((float)w / 2, (float)w / 2, 30), basePt + new Vector3((float)w / 2, (float)w / 2, (float)h));"
    delta = (
        "pl.ToUe(g.right).X - pl.ToUe(g.left).X, pl.ToUe(g.right).Y - pl.ToUe(g.left).Y"
    )
    report = 'r["edge_posts"] = postCount;'
    edge = "edges.Add(new Vector2((float)b.X, (float)b.Y));"
    for anchor, replacement in (
        (old, f"TougeMarker(posts, basePt, {delta}, w, h);"),
        (texture, "Dds.Fmt.BC1, false, 64, 256, [" + ",".join(mips) + "]"),
        (
            ': Mat("materials", "posts");',
            ': throw new InvalidDataException("Marker finish needs existing post material");',
        ),
        (report, report + f'\n        r["{TAG}"] = JsonNode.Parse("""{spec}""");'),
        (
            "var edges = new List<Vector2>();",
            "var tougeExpectedPosts = new ProcMesh.Section();\n        var edges = new List<Vector2>();",
        ),
        (
            edge,
            edge
            + f" TougeMarker(tougeExpectedPosts, new Vector3((float)b.X,(float)b.Y,(float)b.Z), {delta}, 15, 120);",
        ),
        (
            "var posts = secs[3];",
            "var posts = secs[3];\n        TougeCheckMarkers(posts, tougeExpectedPosts);",
        ),
    ):
        _require(source.count(anchor) == 1, "Missing or ambiguous marker finish hook")
        source = source.replace(anchor, replacement)
    return source


def patch(project):
    """Run only on the working Visuals.cs containing the registered slim plan."""
    file = project.with_name("Visuals.cs")
    data = adapt(file.read_text(encoding="utf8"))
    with file.with_name(HELPER.name).open("xb") as out:
        out.write(HELPER.read_bytes())
    file.write_text(data, encoding="utf8")


def preview(stage, plan, z0):
    """Reconstruct the five quads in local east, north, up metres."""
    posts = plan["posts"]
    gates = [stage["gates"][p["gate"]] for p in posts]

    def local(values):
        return np.asarray(values, float)[:, [0, 2, 1]] * [1, -1, 1] - [0, 0, z0]

    roots = local([p["position"] for p in posts])
    right = local([g["right"] for g in gates]) - local([g["left"] for g in gates])
    right[:, 2] = 0
    width = np.linalg.norm(right, axis=1)
    _require(np.isfinite(roots).all() and np.all(width > 0.01), "Invalid marker gate")
    right /= width[:, None]
    front = np.cross(right, [0.0, 0.0, 1.0])
    x = right * 0.045
    y = front * 0.035
    top = roots + [0, 0, 1.2]
    bottom = roots - [0, 0, 0.30]
    quads = [[top - x + y, top + x + y, top + x - y, top - x - y]]
    for a, b in [(-x + y, x + y), (x + y, x - y), (x - y, -x - y), (-x - y, -x + y)]:
        quads.append([bottom + a, bottom + b, top + b, top + a])
    points = np.asarray(quads).transpose(2, 0, 1, 3).reshape(-1, 3)
    # ENU flips the builder's horizontal handedness. Make the normals outward.
    faces = np.arange(len(points)).reshape(-1, 4)[:, [[0, 1, 2], [0, 2, 3]]]
    uv = []
    for face in range(5):
        u = 0.125 if face == 1 else 0.625
        a, b = (0.25, 0.1875) if face == 0 else (0.96875, 0.03125)
        uv.extend([[u, a], [u + 0.25, a], [u + 0.25, b], [u, b]])
    return points, faces.reshape(-1, 3), np.tile(uv, (len(posts), 1))
