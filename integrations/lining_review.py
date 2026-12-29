"""Render the generated white pigment in the local review, using the stage placement."""

import numpy as np
from PIL import Image

from touge.acr import _require
from touge.preview import _rotation
from touge.project import sha

from . import white_finish


def planes(placement):
    """Local ENU metres to two-metre planar repeats, without disclosing world offsets."""
    r = _rotation(-placement["theta_deg"])
    at = np.array([placement["cx"], placement["cz"]])
    origin = np.array([placement["tx"], placement["tz"]])
    matrix = np.diag([1, -1]) @ r
    uv = np.vstack((matrix / 2, np.remainder((origin - at @ r) / 2, 1)))
    _require(np.isfinite(uv).all(), "Invalid paint placement")
    return uv.tolist()


def export(prepared, output, placement, pigment, meshes):
    source = prepared / white_finish.TILE
    paint = [m for m in meshes if m["name"] in ("paint", "touge_approach_paint")]
    _require(
        pigment["texture_sha256"] == white_finish.TEXTURE == sha(source)
        and 0 < pigment["triangles"] == sum(m["indices"] // 3 for m in paint)
        and all(
            m["kind"] == "paint" and m["color"] == white_finish.TINT for m in paint
        ),
        "Mismatched white lining review",
    )
    uv = planes(placement)
    target = output / "touge_white.png"
    with Image.open(source) as image:
        _require(image.size == (128, 128), "Unexpected white pigment dimensions")
        image.convert("RGB").save(target, compress_level=2)
    return {
        "schema": 1,
        "planes": uv,
        "layers": [m["name"] for m in paint],
        "texture": target.name,
        "texture_sha256": sha(target),
        "source_sha256": pigment["texture_sha256"],
    }
