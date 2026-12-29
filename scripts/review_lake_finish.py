"""Rebuild or verify the two local water previews against the archived lake."""

import hashlib
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from integrations import visual_lake as lake
from touge.acr import _require

ORIGINAL = "d701cd6052462d75652d1caa471018a52c9ccf89d401a6f776706813b38a57dd"
PREVIEWS = {
    "slate": "9ab9fa3ae59a06c49b722363d30e41420493947e6d7de7d874d0d544a538b101",
    "deep": "a70b467e2fd14350288d2fec80178d9124f89c2e0d6c559e908c78b19d878b42",
}


def preview(root):
    """Decode the native mip zero. Never replace a changed preview or input."""
    original = (root / "history/b43/touge_lake.png").read_bytes()
    _require(
        hashlib.sha256(original).hexdigest() == ORIGINAL, "Unexpected lake preview"
    )
    output = root / "lake-finish"
    _require(output.resolve() == output.absolute(), "Linked review directory")
    encode = lake.valley_trial._encoder()
    pending = {}
    with TemporaryDirectory() as scratch:
        for profile in ("source", *PREVIEWS):
            file = Path(scratch) / (profile + ".dds")
            encode(file, lake.pixels(profile))
            _require(file.stat().st_size == lake.SIZE, "Water texture budget exceeded")
            if profile in ("source", lake.PROFILE):
                lake._file(
                    file,
                    lake.SOURCE_SHA256 if profile == "source" else lake.TEXTURE_SHA256,
                )
            with Image.open(file) as image:
                rgb = image.convert("RGB")
            mean = np.mean(np.asarray(rgb) @ [0.2126, 0.7152, 0.0722])
            print(f"{profile}   {lake.SIZE:,} B   mean luma {mean:.2f}")
            if profile == "source":
                with Image.open(BytesIO(original)) as old:
                    _require(
                        np.array_equal(rgb, old.convert("RGB")),
                        "Different water control",
                    )
                continue
            buf = BytesIO()
            rgb.save(buf, format="PNG")
            data = buf.getvalue()
            path = output / (profile + ".png")
            _require(
                hashlib.sha256(data).hexdigest() == PREVIEWS[profile]
                and path.resolve() == path.absolute()
                and (not path.exists() or path.read_bytes() == data),
                "Changed lake trial",
            )
            if not path.exists():
                pending[path] = data
    output.mkdir(exist_ok=True)
    for path, data in pending.items():
        with path.open("xb") as stream:
            stream.write(data)


if __name__ == "__main__":
    preview(Path("site/generated/projects/skyline"))
