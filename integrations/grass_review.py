"""Prepare only local grass transforms, mesh LODs and the authored BC mip chains."""

import argparse
import json
import struct
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from touge.project import sha

BASE = Path(".work/reviews/brush/grass")
DEST = Path("site/generated/projects/skyline/brush/grass")
NAGAO = Path(".work/skyline/nagao/field.json")
NAGAO_SHA = "2929eff7689a12c7c243b71c0b80566a26c149ef99b952624b819f19465b82a7"
PINS = {
    "field.json": "50c6730321e937914a4fa7f9f7c827f6c3a5e0b4f7232bcbe6bd15028978f354",
    "grass-0.json": "baf056d6471e203f8e5b9d7e7cad234f385097e549a11dc6904de7a9941e78c5",
    "grass-1.json": "907f667663310e0775af6406e25bfbc41b57c260b0d02248940f22aefe97a39e",
    "grass-2.json": "2bc31082a55463fc5e72330bf3bfb73d8dbd0884a068ff6a0872bebd1a7daf11",
    "color.dds": "801fb7313bcf9f71ef1146d9a548d374ead3b7897d7a5ea34ee5c839fee3eb95",
    "normal.dds": "d8b685422e1c0b0c88b2d152e620e92192d6ad7835400f517ad8a400d62c85db",
    "spec.dds": "d21ccd770bd69c64f29bb4f42af64f771c66f253e58bc0cce8fe91d4ec59060e",
}


def local(rows, origin):
    """Use local ENU translations. Keep rotation and scale in UE east, south, up."""
    a = np.array(rows, dtype=float)
    if (
        a.ndim != 2
        or a.shape[1] != 10
        or not a.size
        or not np.isfinite(a).all()
        or not np.allclose(np.linalg.norm(a[:, 3:7], axis=1), 1)
        or np.any(a[:, 7:] <= 0)
    ):
        raise ValueError("Invalid grass transform")
    a[:, 2] -= origin[2]
    return a.round(8).tolist()


def prepare(base=BASE, dest=DEST, *, nagao=False):
    if dest.exists():
        raise FileExistsError(dest)
    pins = {**PINS, "field.json": NAGAO_SHA} if nagao else PINS
    files = {
        name: base / ("" if name == "field.json" else "assets") / name for name in PINS
    }
    if nagao:
        files["field.json"] = NAGAO
    for name, path in files.items():
        if sha(path) != pins[name]:
            raise ValueError(f"Changed grass input {name}")
    field = json.loads(files["field.json"].read_bytes())
    field.pop("instances")
    field["patches"] = local(field["patches"], field["origin"])
    field["coordinates"] = (
        "Local ENU metres, quaternion xyzw and scales ESU. Mesh vertices ESU centimetres."
    )
    field["source"] = pins
    field["meshes"] = [
        json.loads(files[f"grass-{i}.json"].read_bytes()) for i in range(3)
    ]
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent, prefix="review-") as tmp:
        stage = Path(tmp) / "grass"
        stage.mkdir()
        # Keep a decoded fallback for devices without WebGL S3TC. Both paths use
        # the exact cooked mask at every level, including the 2 and 1 px tails.
        with (
            (stage / "bc.bin").open("wb") as bc,
            (stage / "rgba.bin").open("wb") as rgba,
        ):
            for name, size, fmt in (
                ("color", 1024, 3),
                ("normal", 512, 3),
                ("spec", 512, 1),
            ):
                blob = files[name + ".dds"].read_bytes()
                offset = 128 if name == "color" else 148
                if struct.unpack_from("<I", blob, 28)[0] != size.bit_length():
                    raise ValueError("Incomplete DDS")
                while size:
                    length = ((size + 3) // 4) ** 2 * (16 if fmt == 3 else 8)
                    blocks = blob[offset : offset + length]
                    bc.write(blocks)
                    rgba.write(
                        Image.frombytes(
                            "RGBA", (size, size), blocks, "bcn", fmt
                        ).tobytes()
                    )
                    offset += length
                    size //= 2
                if offset != len(blob):
                    raise ValueError("Unexpected DDS layout")
        field["maps"] = {name: sha(stage / name) for name in ("bc.bin", "rgba.bin")}
        target = stage / "field.json"
        target.write_bytes(
            json.dumps(field, separators=(",", ":"), ensure_ascii=False).encode()
        )
        digest = sha(target)
        stage.rename(dest)
    return digest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", choices=("minami", "nagao"), default="minami")
    nagao = parser.parse_args().pilot == "nagao"
    print(prepare(dest=DEST.with_name("nagao") if nagao else DEST, nagao=nagao))
