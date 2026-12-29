"""Original procedural finishes for the two Skyline toll houses. No photo pixels."""

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from integrations import civil_signs, route_signs


def atlas():
    sheet, tiles = route_signs.artwork()
    rng = np.random.default_rng(197208)
    face = civil_signs._font()
    y, x = (np.indices((256, 256)) - 6) / 244

    def tile(name, color, pattern=0, noise=2, streak=4):
        i = len(tiles) - initial
        u, v = 256 * (i % 8), 1024 + 256 * (i // 8)
        shade = pattern + rng.normal(size=x.shape) * noise
        drip = np.interp(x, np.linspace(0, 1, 75), rng.uniform(0, 1, 75))
        shade -= streak * drip**4 * np.clip(1 - y * 1.45, 0, 1)
        pixels = np.clip(color + shade[:, :, None], 0, 255).astype("u1")
        sheet.paste(Image.fromarray(pixels), (u, v))
        tiles[name] = route_signs.rect(u + 6, v + 6, 244, 244)
        return u, v

    def lettering(font, text, box, color):
        a, b, c, d = font.getbbox(text)
        glyph = Image.new("L", (c - a, d - b))
        ImageDraw.Draw(glyph).text((-a, -b), text, font=font, fill=255)
        u, v, w, h = box
        sheet.paste(
            color, (u, v, u + w, v + h), glyph.resize((w, h), Image.Resampling.LANCZOS)
        )

    initial = len(tiles)
    for name, color in {
        "iron": [57, 53, 52],
        "dark": [33, 37, 41],
        "lip": [85, 56, 57],
        "cream": [224, 221, 200],
        "seal": [117, 114, 102],
        "brass": [215, 151, 44],
        "red": [173, 52, 42],
        "white": [232, 231, 214],
        "lamp": [252, 235, 177],
        "green": [27, 121, 102],
        "ruby": [156, 42, 41],
        "maroon": [85, 43, 39],
    }.items():
        tile(name, color, 7 * np.cos(4 * x) * np.exp(-y * 2), 1.8, 12)
    tile(
        "steel",
        [157, 159, 151],
        13 * np.sin(x * 5) + 6 * np.cos(17 * x) - 14 * y,
        3,
        16,
    )
    tile("stone", [189, 171, 148], 7 * np.sin(x * 8 + y) - 32 * y**4, 6, 35)
    tile("cast", [186, 182, 167], -44 * y**5, 8, 32)
    tile("coral", [196, 113, 95], 10 * np.sin(5 * x) - 42 * y**3, 4, 23)
    tile("terra", [143, 64, 46], -22 * y**2, 3, 25)
    tile("tin", [161, 84, 60], 5 * np.cos(x * 13) - 8 * y, 3, 13)
    tile(
        "soffit",
        [209, 204, 182],
        -50 * ((x * 16 % 1) < 0.1).astype(float) + 6 * np.cos(x * 100) - 22 * y**5,
        3,
        19,
    )
    joint = ((y * 11 % 1) < 0.092) | (((x * 5 + (y * 11 // 1 % 2) * 0.5) % 1) < 0.042)
    tile(
        "tile",
        [201, 198, 183],
        -39 * joint.astype(float) - 25 * y**5 + 4 * np.cos(23 * x + 6 * y),
        4,
        15,
    )
    pane = 60 * np.exp(-(((y - 0.32 + 0.13 * x) / 0.2) ** 2)) + 14 * np.cos(8 * y)
    for k in range(2):
        shine = (
            pane
            + 11 * np.sin(x * 6 + k * 3)
            + 26 * ((x + 0.43 * y + k * 0.37) % 1 < 0.17)
        )
        tree = (
            0.49
            + 0.05 * np.cos(7 * x)
            + 0.04 * np.sin(31 * x + k)
            + rng.normal(0, 0.021, x.shape)
        )
        shine -= np.where((y > tree) & (y < 0.73), 24, 0)
        tile(f"glass{k}", [44, 63, 67], shine, 1, 8)
    tile(
        "hazard",
        [226, 171, 58],
        -1.0 * ((x + y * 0.68) % 1 < 0.49).astype(float) * 160 - 14 * y,
        6,
        15,
    )
    tile("slat", [149, 153, 145], -46 * np.sin(14 * np.pi * y) - 13 * y, 2, 12)
    tile("blue", [25, 64, 131], 15 * np.cos(4 * x))
    tile("soil", [81, 67, 53], -23 * y, 13)
    for j, color in enumerate(([73, 82, 42], [88, 94, 53], [94, 101, 54])):
        shade = 12 * np.cos(x * 8) - 31 * y
        # Small overlapping sprays break up a smooth silhouette at driving distance.
        for freq, amount in ((13, 15), (32, 22), (69, 17)):
            noise = Image.fromarray(rng.normal(size=(freq, freq)).astype("f4"))
            shade += amount * np.asarray(
                noise.resize((256, 256), Image.Resampling.BILINEAR)
            )
        tile(f"leaf{j}", color, shade, 12, 0)
    u, v = tile("notice", [38, 97, 149], 8 * np.sin(5 * x))
    lettering(face, "通行料金", (u + 20, v + 53, 216, 47), "#e8f4ef")
    lettering(face, "料金所窓口", (u + 19, v + 155, 218, 37), "#e8f4ef")
    ImageDraw.Draw(sheet).line((u + 15, v + 124, u + 241, v + 124), "#e8f4ef", 5)
    for north in [True, False]:
        u, v = tile(
            "rateN" if north else "rateS", [29, 66, 132] if north else [223, 222, 210]
        )
        ink = "#faf6db" if north else "#203759"
        title = "箱根スカイライン" if north else "芦ノ湖スカイライン"
        lettering(face, title, (u + 18, v + 19, 212, 24), ink)
        items = (
            [
                ("普通車・軽自動車", "500"),
                ("マイクロバス", "1250"),
                ("大型車", "2000"),
                ("二輪車", "350"),
            ]
            if north
            else [
                ("軽・小型・普通車", "1000"),
                ("マイクロバス", "3000"),
                ("大型車", "5000"),
                ("二輪車", "500"),
            ]
        )
        pen = ImageDraw.Draw(sheet)
        lettering(face, "通行料金（円）", (u + 83, v + 49, 144, 16), ink)
        for j, (text, number) in enumerate(items):
            top = v + 76 + j * 41
            pen.line((u + 16, top, u + 240, top), ink, 2)
            lettering(face, text, (u + 18, top + 10, 130, 22), ink)
            w = 18 * len(number)
            lettering(face, number, (u + 237 - w, top + 7, w, 27), ink)
    # Change direction at the knee. Draw the spaced serif capitals on separate
    # panels so that no letter straddles two differently sloped fascia boards.
    try:
        serif = ImageFont.truetype("georgiab.ttf", 140)
    except OSError:
        serif = face
    for row, words in enumerate([("HAKO", "NE"), ("SK", "YLINE")]):
        for col, word in enumerate(words):
            u = 1024 * col
            v = 155 * row
            pen.rectangle((u, v, u + 1023, v + 154), "#974738")
            pen.rectangle((u, v + 11, u + 1023, v + 14), "#d49a7a")
            pen.rectangle((u, v + 140, u + 1023, v + 143), "#d49a7a")
            start, end = {
                "HAKO": (315, 905),
                "NE": (140, 440),
                "SK": (595, 889),
                "YLINE": (88, 767),
            }[word]
            width = 128 if len(word) == 2 else 89
            for a, cx in zip(word, np.linspace(start, end, len(word)), strict=True):
                w = width // 2 if a == "I" else width
                px = int(u + cx - w / 2)
                lettering(serif, a, (px + 4, v + 33, w, 98), "#4c2b2a")
                lettering(serif, a, (px, v + 28, w, 98), "#efe9d7")
            tiles[word] = route_signs.rect(u + 6, v + 6, 1012, 143)
    return sheet, tiles
