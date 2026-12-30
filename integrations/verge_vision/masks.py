"""Local non-commercial model evaluation. Never bundle model weights in a stage."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / ".work/reviews/brush/vision"
MODELS = {
    "b0": (
        "d3e5499fa8701ff0453ca940a8dfeae39b2f1504",
        "3e5c18a4be395f16646438d54c42377ddc202edfa33d5eced0c9506de75c44c2",
    ),
    "b1": (
        "c55f9dc9b8d8074a001fbdefc33c0d720d648bee",
        "2cd97ac49e7420088cfd75fe028437af021342611ffffa3a33465720692900c6",
    ),
}
# Index 0 is unknown. Fields and land are ambiguous and stay unknown.
LABELS = [
    "Unknown",
    "Grass",
    "Other plants",
    "Trees",
    "Soil or rock",
    "Road",
    "Sky",
    "Water",
    "Built",
    "Relief",
]
COLORS = [
    "#6b7080",
    "#bce963",
    "#4cae83",
    "#136251",
    "#cf945f",
    "#9c9ba6",
    "#79bdf2",
    "#406cbc",
    "#ded6c9",
    "#748d8c",
]
GROUPS = [
    [],
    [9],
    [17, 66],
    [4, 72],
    [13, 34, 46],
    [6],
    [2],
    [21, 26, 128],
    [0, 1, 11, 32, 38],
    [16, 68],
]
TABLE = np.zeros(150, np.uint8)
for i, ids in enumerate(GROUPS):
    TABLE[ids] = i


def require(test, message):
    if not test:
        raise ValueError(message)


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(key):
    ref, sha = MODELS[key]
    dest = PRIVATE / (key + ".onnx")
    if not dest.is_file():
        PRIVATE.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=PRIVATE) as td:
            tmp = Path(td) / "model"
            url = f"https://huggingface.co/Xenova/segformer-{key}-finetuned-ade-512-512/resolve/{ref}/onnx/model.onnx"
            with urlopen(url, timeout=45) as source, tmp.open("wb") as out:
                shutil.copyfileobj(source, out)
            require(digest(tmp) == sha, "Model checksum failed")
            tmp.rename(dest)
    require(digest(dest) == sha, "Model identity changed")
    return dest


class Parser:
    def __init__(self, key):
        import onnxruntime as ort

        self.key = key
        model = PRIVATE / (key + ".onnx")
        require(
            model.is_file() and digest(model) == MODELS[key][1],
            "Run the explicit model setup step first",
        )
        opt = ort.SessionOptions()
        opt.intra_op_num_threads = 3
        opt.inter_op_num_threads = 1
        self.engine = ort.InferenceSession(
            str(model), sess_options=opt, providers=["CPUExecutionProvider"]
        )

    def infer(self, rgb, minimum=0.50):
        from scipy.special import softmax

        size = (rgb.shape[1], rgb.shape[0])
        x = (
            np.array(
                Image.fromarray(rgb).resize((512, 512), Image.Resampling.BILINEAR),
                np.float32,
            )
            / 255
        )
        x -= np.float32([0.485, 0.456, 0.406])
        x /= np.float32([0.229, 0.224, 0.225])
        logits = self.engine.run(
            None, {self.engine.get_inputs()[0].name: x.transpose(2, 0, 1)[None]}
        )[0][0]
        require(
            logits.shape[0] == 150 and np.isfinite(logits).all(),
            "Unexpected model response",
        )
        prob = softmax(logits, axis=0)
        choices = TABLE[np.argmax(logits, axis=0)]
        choices[prob.max(axis=0) < minimum] = 0
        return np.array(Image.fromarray(choices).resize(size, Image.Resampling.NEAREST))


if __name__ == "__main__":
    for key in MODELS:
        print(key, fetch(key).name, flush=True)
