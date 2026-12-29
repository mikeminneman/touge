"""Recover clipped TCI snow values from the same Sentinel-2 L2A red band."""

import hashlib
import io
import re
import xml.etree.ElementTree as ET
import zlib

import numpy as np
import requests
from PIL.TiffImagePlugin import ImageFileDirectory_v2
from scipy.ndimage import distance_transform_edt

from . import satellite
from .satellite import check


def _block(data, n):
    """DEFLATE and horizontal prediction operate on 16-bit samples, not bytes."""
    decoder = zlib.decompressobj()
    size = 2 * n * n
    pixels = decoder.decompress(data, size + 1)
    check(
        decoder.eof and not decoder.unused_data and len(pixels) == size,
        "Invalid B04 block",
    )
    delta = np.frombuffer(pixels, "<u2").reshape(n, n)
    return np.cumsum(delta, axis=1, dtype="<u2")


def _window(session, band):
    # The reviewed Collection 1 layout has 1024-square blocks. At most four
    # intersect this small window. Do not accept a URL from the manifest.
    href = satellite.url(band["id"], "TCI").removesuffix("TCI.tif") + "B04.tif"
    buf = io.BytesIO(satellite._part(session, href, 0, 16384))
    header = buf.read(8)
    check(header[:4] == b"II*\0", "Expected little-endian B04 TIFF")
    t = ImageFileDirectory_v2(header)
    buf.seek(t.next)
    t.load(buf)
    keys = np.asarray(t[34735][4:]).reshape(-1, 4).tolist()
    metadata = {
        x.get("role"): float(x.text)
        for x in ET.fromstring(t[42112])
        if x.get("role") in ("scale", "offset")
    }
    left, top = band["origin_en_m"]
    n = t[322]
    check(
        [3072, 0, 1, band["epsg"]] in keys
        and [1025, 0, 1, 1] in keys
        and t[33550][:2] == (10, 10)
        and t[33922] == (0, 0, 0, left, top, 0)
        and t[256] == t[257] == 10980
        and t[258] == (16,)
        and t[339] == (1,)
        and t[277] == t[284] == 1
        and t[259] == 8
        and t[317] == 2
        and t[42113] == "0"
        and metadata == {"scale": band["scale"], "offset": band["offset"]}
        and n == t[323] == 1024,
        "Unexpected B04 registration or COG layout",
    )
    w, s, e, h = band["bounds"]
    x0, y0 = (w - left) // 10, (top - h) // 10
    x1, y1 = (e - left) // 10, (top - s) // 10
    out = np.empty((y1 - y0, x1 - x0), "<u2")
    for j in range(y0 // n, (y1 - 1) // n + 1):
        for i in range(x0 // n, (x1 - 1) // n + 1):
            k = j * ((t[256] + n - 1) // n) + i
            tile = _block(satellite._part(session, href, t[324][k], t[325][k]), n)
            a, b = max(i * n, x0), min((i + 1) * n, x1)
            d, f = max(j * n, y0), min((j + 1) * n, y1)
            out[d - y0 : f - y0, a - x0 : b - x0] = tile[
                d - j * n : f - j * n, a - i * n : b - i * n
            ]
    return out


def _transfer(rgb, snow, rho, expected):
    # Match TCI's slope up to 10% red reflectance, then roll into a gentler
    # response for snow. The second shoulder keeps bright facets below white.
    u = np.maximum(rho - 0.10, 0)
    value = 101 + 135 * u - 30 * np.expm1(-865 * u / 30)
    value = np.minimum(value, 232) - 23 * np.expm1(-np.maximum(value - 232, 0) / 23)
    # Feather only inward. Leave the outermost pixel, dark rock, and every
    # other class untouched. A shared multiplier preserves the TCI hue.
    distance = distance_transform_edt(np.pad(snow, 1))[1:-1, 1:-1]
    edge = np.clip((distance - 1) / 3, 0, 1)
    bright = np.clip((rgb.min(axis=2).astype(float) - 64) / 48, 0, 1)
    weight = edge * bright * np.maximum(1 - value / expected, 0)
    return np.rint(rgb * (1 - weight[:, :, None])).astype("u1")


def recover(rgb, classes, scene, band, cache):
    """Return a new raw TCI and diagnostics. Call before reclassifying reviewed snow."""
    epsg = scene["epsg"]
    bounds = band["bounds"]
    origin = band["origin_en_m"]
    for source in (scene, band):
        satellite._validate(
            {"epsg": epsg, "bounds": source["bounds"], "scenes": [source]}
        )
    w, s, e, n = bounds
    left, top = origin
    x, y, right, high = scene["bounds"]
    check(
        all(band[k] == scene[k] for k in ("id", "time", "epsg"))
        and band["band"] == "B04"
        and band["pixel_m"] == 10
        and band["scale"] == 0.0001
        and band["offset"] == -0.1
        and re.fullmatch("[0-9a-f]{64}", band.get("sha256", ""))
        and all(type(v) is int and v % 20 == 0 for v in origin)
        and max(e - w, n - s) <= 10240
        and left <= w < e <= left + 109800
        and top - 109800 <= s < n <= top
        and x <= w < e <= right
        and y <= s < n <= high,
        "Invalid B04 source or footprint",
    )
    check(
        classes.shape == ((high - y) // 20, (right - x) // 20)
        and rgb.shape == ((high - y) // 10, (right - x) // 10, 3)
        and rgb.dtype == classes.dtype == np.uint8
        and satellite._digest(rgb, classes) == scene["sha256"],
        "Unregistered TCI or classification",
    )
    rows = slice((high - n) // 10, (high - s) // 10)
    cols = slice((w - x) // 10, (e - x) // 10)
    patch = rgb[rows, cols]
    cells = classes[(high - n) // 20 : (high - s) // 20, (w - x) // 20 : (e - x) // 20]
    snow = (cells == 11).repeat(2, axis=0).repeat(2, axis=1)
    check(
        0 < snow.sum() == 4 * np.count_nonzero(classes == 11), "Snow outside B04 crop"
    )

    stem = "_".join(map(str, [scene["id"], epsg, *bounds]))
    path = cache / (stem + "_B04.npz")
    cached = path.is_file()
    if cached:
        with np.load(path) as data:
            check(
                np.array_equal(data["origin_en_m"], origin)
                and np.array_equal(data["bounds"], bounds),
                "Stale B04 registration",
            )
            dn = data["dn"]
    else:
        with requests.Session() as session:
            dn = _window(session, band)
    check(
        dn.shape == snow.shape
        and dn.dtype == np.dtype("<u2")
        and 0 < dn.min() <= dn.max() <= 32767
        and hashlib.sha256(dn.tobytes()).hexdigest() == band["sha256"],
        "Invalid or changed B04 pixels",
    )
    # Collection 1 retains the radiometric offset. Check the clipped red
    # channel across the whole crop, including unsaturated landmarks.
    rho = dn * band["scale"] + band["offset"]
    expected = np.clip(1 + 1000 * rho, 1, 255)
    error = np.abs(expected - patch[:, :, 0])
    check(error.mean() <= 2 and error.max() <= 16, "B04 and TCI red disagree")
    if not cached:
        cache.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, dn=dn, origin_en_m=origin, bounds=bounds)

    result = rgb.copy()
    changed = _transfer(patch, snow, rho, expected)
    result[rows, cols] = changed
    return result, {
        "snow_pixels": int(snow.sum()),
        "white_pixels": int(np.count_nonzero(snow & (patch == 255).all(axis=2))),
        "changed_pixels": int(np.count_nonzero((changed != patch).any(axis=2))),
        "red_mae": float(error.mean()),
        "sha256": band["sha256"],
    }
