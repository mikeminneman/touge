"""Private V7 preview. Alter RGB565 endpoints in two original BC3 atlases only.

Run with uv run --frozen python -m integrations.growth_botany.
No renderer, input or ticket writes. See docs/BRUSH_ECOLOGY.md and the local
Minami 36:44–45 colour notes in .work/skyline/art/minami-mow/README.md.
"""

import hashlib
import json
import struct
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".work/skyline"
PREVIEW = WORK / "growth-botany"
V7 = WORK / "growth-view/v7/index.json"
PUBLIC = ROOT / "site/generated/projects/skyline/growth"
INDEX_HASH = "5f1f9a5e669ccdbd346398b19e78cec69641da850c0887aed08463ec081c8dbb"
SOURCES = {
    "textures.color": "d1cc00df8882b34752715cb443d87ca883e1e44dbf59c39bab9db946d88098d4",
    "hedges.maps.color": "8d4051fe925a270cd2399192afc138164244c8952f6778018873aa858cfbf86d",
}
FLOWERING = ("crest", "early", "field", "high", "silver")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def levels(data):
    """Yield block views of the exact local layout. No DX10 or partial mips."""
    if (
        len(data) != 1398256
        or data[:4] != b"DDS "
        or data[84:88] != b"DXT5"
        or struct.unpack_from("<I", data, 4) != (124,)
        or struct.unpack_from("<II", data, 12) != (1024, 1024)
        or struct.unpack_from("<I", data, 28) != (11,)
    ):
        raise ValueError("Expected a complete V7 1024-square BC3 atlas")
    pos = 128
    for i in range(11):
        width = 1024 >> i
        side = max(1, width // 4)
        size = side * side * 16
        yield width, np.frombuffer(data, "u1", size, pos).reshape(side, side, 16)
        pos += size


def smooth(lo, hi, x):
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def tint(slot, x, y, rgb):
    """x and y are pixel centres in 1024-square atlas space, origin top left."""
    r, g, b = rgb.T
    if slot == "textures.color":
        # Tile 2. One higher panicle at x 289–327 and one lower at 398–445.
        # Stop above the leaves. Fade before the duller green stalks.
        amount = smooth(105, 165, r) * (1 - smooth(648, 680, y))
        pearl = 1 - smooth(338, 388, x)
        # A pale silver glint and a tawny partner. Hold both tips near cream.
        light = smooth(196, 232, r)
        return amount[:, None] * np.column_stack(
            (
                3 - 5 * pearl,
                (4 * pearl - 10 * (1 - pearl)) * (1 - 0.7 * light),
                18 * pearl - 11 * (1 - pearl) + light * 6,
            )
        )
    if slot != "hedges.maps.color":
        raise ValueError("Unknown atlas slot")
    # The two upper tiles are bamboo. A broad, unequal transition follows
    # the authored sprays. Keep the existing ochre stems and deep shadows.
    v = y / 512
    bend = 0.052 * np.sin(x * 0.034) + 0.035 * np.cos(x * 0.021)
    base = smooth(0.34, 0.84, v + bend)
    green = smooth(0, 18, g - (r + b) / 2) * smooth(12, 48, g)
    # Aim for a muted, warm underlayer without a brighter horizontal stripe.
    # Green correction offsets the weighted red/blue shift in luma.
    dr = green * (-1 + 16 * base)
    db = green * (7 - 3 * base)
    dg = -(0.2126 * dr + 0.0722 * db) / 0.7152
    return np.column_stack((dr, dg, db))


def eligible(slot, width):
    side = max(width // 4, 1)
    y, x = (np.indices((side, side)) + 0.5) * (1024 / side)
    if slot == "textures.color":
        area = (y >= 512) & (y < 680) & (x >= 256) & (x < 480)
    elif slot == "hedges.maps.color":
        area = y < 512
    else:
        raise ValueError("Unknown atlas slot")
    return x, y, area & (width >= 32)


def grade(source, slot):
    """Keep selectors and every alpha byte, including all coarse levels."""
    if slot not in SOURCES or digest(source) != SOURCES[slot]:
        raise ValueError("Unrecognised V7 atlas or slot")
    result = bytearray(source)
    bits = np.array([11, 5, 0])
    mask = np.array([31, 63, 31])
    for n, blocks in levels(result):
        x, y, area = eligible(slot, n)
        if not np.any(area):
            continue
        words = blocks[:, :, 8:12].view("<u2")
        for k in (0, 1):
            raw = words[:, :, k][area].astype(np.int32)
            rgb = ((raw[:, None] >> bits) & mask) * (255 / mask)
            fade = min(n / 64, 1)
            change = tint(slot, x[area], y[area], rgb) * fade
            new = np.rint(np.clip(rgb + change, 0, 255) * (mask / 255)).astype(np.int32)
            words[:, :, k][area] = np.sum(new << bits, axis=1)
    return bytes(result)


def verify(source, result, slot):
    if source[:128] != result[:128]:
        raise ValueError("DDS header changed")
    changed = {}
    for (n, a), (_, b) in zip(levels(source), levels(result), strict=True):
        if not np.array_equal(a[:, :, :8], b[:, :, :8]):
            raise ValueError(f"BC3 alpha changed at {n}")
        if not np.array_equal(a[:, :, 12:], b[:, :, 12:]):
            raise ValueError(f"Colour selectors changed at {n}")
        different = np.any(a[:, :, 8:12] != b[:, :, 8:12], axis=2)
        if np.any(different & ~eligible(slot, n)[2]):
            raise ValueError(f"Outside botanical region at {n}")
        changed[n] = int(different.sum())
    return changed


def metrics(pair, slot):
    """Use fixed original pixels. Neither a mask export nor a scene-area metric."""
    a, b = (np.asarray(im) for im in pair)
    if not np.array_equal(a[:, :, 3], b[:, :, 3]):
        raise ValueError("Decoded base alpha differs")
    y, x = np.ogrid[:1024, :1024]
    body = a[:, :, 3] >= 128
    if slot == "textures.color":
        body &= (a[:, :, 0] > 165) & (y >= 512) & (y < 680) & (x >= 256) & (x < 480)
        areas = {"higher": x < 360, "lower": x >= 360}
    else:
        areas = {"crown": y < 192, "base": (y >= 320) & (y < 512)}
    result = {}
    for name, mask in areas.items():
        points = body & mask
        rows = {"pixels": int(points.sum())}
        for label, data in zip(("v7", "trial"), (a, b), strict=True):
            rgb = data[points, :3].astype(float)
            r, g, blue = rgb.T
            rows[label] = {
                "median_rgb": np.median(rgb, axis=0).tolist(),
                "median_green_excess": float(np.median(g - (r + blue) / 2)),
                "median_luma": round(
                    float(np.median(0.2126 * r + 0.7152 * g + 0.0722 * blue)), 3
                ),
            }
        result[name] = rows
    return result


def proof(pairs):
    """Display original procedural artwork on the same neutral background."""
    canvas = Image.new("RGB", (1080, 924), (25, 31, 33))
    draw = ImageDraw.Draw(canvas)
    draw.text(
        (20, 14),
        "ASHINOKO     /     Silvergrass and dwarf bamboo     /     Decoded colour, before scene lighting",
        fill="#d3dfd6",
        font_size=20,
    )
    for col, label in enumerate(
        ("V7   /   Original", "Study   /   Silver and straw, drier lower stems")
    ):
        left = 20 + 528 * col
        draw.text((left, 56), label, fill="#e4e6d2", font_size=18)
        for slot, box, y, zoom in (
            ("textures.color", (235, 512, 491, 662), 90, 2),
            ("hedges.maps.color", (0, 0, 512, 512), 398, 1),
        ):
            crop = pairs[slot][col].crop(box)
            matte = Image.new("RGB", crop.size, (54, 62, 64))
            matte.paste(crop, mask=crop.getchannel("A"))
            canvas.paste(
                matte.resize(
                    (crop.width * zoom, crop.height * zoom), Image.Resampling.NEAREST
                ),
                (left, y),
            )
    return canvas


def main():
    manifest = V7.read_bytes()
    if digest(manifest) != INDEX_HASH:
        raise ValueError("V7 source manifest differs")
    index = json.loads(manifest)
    report = {
        "v7_sha256": INDEX_HASH,
        "purpose": "Private colour-only options. No merged manifest.",
        "measurement": "Original opaque core (alpha >= 128), sRGB code values, unlit, base mip only.",
        "flowering": FLOWERING,
        "slots": {},
    }
    pairs = {}
    PREVIEW.mkdir(exist_ok=True, parents=True)
    for slot, expected in SOURCES.items():
        record = index
        for field in slot.split("."):
            record = record[field]
        if record["file"] != expected + ".dds" or record["compressed"]:
            raise ValueError("Unexpected V7 colour binding")
        data = (PUBLIC / record["file"]).read_bytes()
        proposal = grade(data, slot)
        changes = verify(data, proposal, slot)
        pairs[slot] = [Image.open(BytesIO(d)).convert("RGBA") for d in (data, proposal)]
        target = PREVIEW / (digest(proposal) + ".dds")
        if not target.exists():
            target.write_bytes(proposal)
        if target.read_bytes() != proposal:
            raise ValueError("Conflicting private study file")
        report["slots"][slot] = {
            "from": record["file"],
            "trial": target.name,
            "bytes": len(proposal),
            "changed_blocks_per_width": changes,
            "alpha_and_selectors_identical": True,
            "samples": metrics(pairs[slot], slot),
        }
    proof(pairs).save(PREVIEW / "comparison.png")
    (PREVIEW / "botany.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
