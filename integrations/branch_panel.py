"""Local study of the small Ashinoko direction panel on Kojiri's eastern branch."""

import numpy as np
from PIL import Image, ImageDraw

from integrations.civil_signs import _font

# FY2019 MMS Ground 08MF8048, source 116. EPSG:6676 E, N, original LAS Z (m).
CENTER = np.array([43589.952, -85216.120, 851.650])
NORMAL = np.array([0.880663, 0.468687, 0.069035])
NORMAL /= np.linalg.norm(NORMAL)
RIGHT = np.cross(-NORMAL, [0, 0, 1])
RIGHT /= np.linalg.norm(RIGHT)
UP = np.cross(NORMAL, RIGHT)
WIDTH, HEIGHT = 0.611, 0.908
GROUND = 850.132
SIZE = 1024


def _artwork():
    """Typeset a fresh board. Only the main legend and left arrow are legible."""
    font = _font()
    face = Image.new("RGB", (611, 908), "#183675")
    ink = "#efefde"
    for x, y, step, text, w, h in (
        (355, 118, 139, "芦ノ湖", 148, 113),
        (142, 112, 110, "スカイライン", 150, 92),
    ):
        for i, glyph in enumerate(text):
            a, b, c, d = font.getbbox(glyph)
            mask = Image.new("L", (c - a, d - b))
            ImageDraw.Draw(mask).text((-a, -b), glyph, font=font, fill=255)
            mask = mask.resize((w, h), Image.Resampling.LANCZOS)
            face.paste(ink, (x - w // 2, y + step * i - h // 2), mask)
    ImageDraw.Draw(face).polygon(
        [
            (31, 812),
            (188, 750),
            (188, 788),
            (423, 788),
            (423, 836),
            (188, 836),
            (188, 874),
        ],
        ink,
    )
    # Leave pads around the face and the two separate material swatches.
    atlas = Image.new("RGB", (SIZE, SIZE), "#183675")
    atlas.paste(face, (24, 56))
    pen = ImageDraw.Draw(atlas)
    pen.rectangle((680, 0, 1023, 520), fill="#878e8c")
    pen.rectangle((680, 521, 1023, 1023), fill="#636d70")
    return atlas


def _uv(x, y, w, h):
    return np.array([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], float) / SIZE


def parts(base_z=849.70):
    """Return an RGB atlas and closed quads in TL, TR, BR, BL outside view order.

    The caller may extend the post through a low display surface. Only the
    buried end moves. Use (0,3,2), (2,1,0) for outward right-handed triangles.
    """
    if not np.isfinite(base_z) or not GROUND - 1.5 <= base_z < GROUND:
        raise ValueError("Check the branch support against local ground")
    panel = _uv(24, 56, 611, 908)
    silver = _uv(760, 96, 190, 310)
    grey = _uv(760, 632, 190, 290)
    u, v = WIDTH * 0.5 * RIGHT, HEIGHT * 0.5 * UP
    front = CENTER + np.stack([-u + v, u + v, u - v, -u - v])
    # The scanner resolves the face and post. Thickness and section are proposals.
    depth = 0.018
    rear = front - depth * NORMAL
    polygons = [(front, panel), (rear[[1, 0, 3, 2]], silver)]
    for i in range(4):
        j = (i + 1) % 4
        polygons.append((np.stack([front[j], front[i], rear[i], rear[j]]), grey))

    # Eight sided, slightly leaning post. Its upper flat bears on the panel
    # back. The near-ground observations support the slope of the panel.
    r = 0.032
    axis = CENTER - 0.014 * RIGHT - (depth + r * np.cos(np.pi / 8)) * NORMAL
    angle = (np.arange(8) + 0.5) * np.pi / 4
    ring = axis + r * (np.outer(np.cos(angle), RIGHT) + np.outer(np.sin(angle), NORMAL))
    top = ring + 0.35 * UP
    foot = ring + ((base_z - axis[2]) / UP[2]) * UP
    for i in range(8):
        j = (i + 1) % 8
        polygons.append((np.stack([top[j], top[i], foot[i], foot[j]]), silver))
    for i in (1, 3, 5):
        indices = [0, i, i + 1, i + 2]
        polygons.append((top[indices], grey))
        polygons.append((foot[indices[::-1]], grey))
    return _artwork(), polygons
