"""Weathering works on isolated RGB inputs without a private stage or builder."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

spec = importlib.util.spec_from_file_location(
    "visual_masonry",
    Path(__file__).resolve().parents[1] / "integrations/visual_masonry.py",
)
masonry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(masonry)


def test_lean_reuses_master_and_does_not_mutate_inputs():
    source = Image.new("RGB", (512, 512), (82, 80, 74))
    cap = Image.new("RGB", (128, 128), (103, 105, 87))
    original = source.tobytes(), cap.tobytes()
    master, coping = masonry.finish(source, cap, lean=False)
    lean, lean_cap = masonry.finish(source, cap, lean=True)
    assert (source.tobytes(), cap.tobytes()) == original
    assert (master.size, coping.size) == (source.size, cap.size)
    assert lean == master.resize((256, 256), Image.Resampling.BOX)
    assert lean_cap == coping
    assert 115 < np.asarray(coping).mean() < 145
    wall = np.asarray(master, dtype=float)
    assert wall[-32:].mean() < wall[200:280].mean() - 8
    # A horizontal repeat must not introduce a new stripe at U = 0.
    assert np.abs(wall[:, 0] - wall[:, -1]).max() <= 1


def test_dampens_bright_grain_without_filling_recesses():
    source = Image.new("RGB", (512, 512), (82, 82, 82))
    source.putpixel((280, 212), (180, 180, 180))
    source.paste((12, 12, 12), (30, 35, 32, 90))
    source.paste((0, 0, 0), (70, 400, 82, 412))
    cap = Image.new("RGB", (128, 128))
    blocks, _ = masonry.finish(source, cap, lean=False)
    assert 90 < blocks.getpixel((280, 212))[0] < 140
    assert blocks.getpixel((30, 60))[0] <= 12
    assert blocks.getpixel((76, 406)) == (0, 0, 0)


@pytest.mark.parametrize(
    "blocks, cap",
    [
        (("RGB", (256, 256)), ("RGB", (128, 128))),
        (("RGB", (512, 512)), ("RGB", (128, 127))),
        (("RGBA", (512, 512)), ("RGB", (128, 128))),
        (("RGB", (512, 512)), ("L", (128, 128))),
    ],
)
def test_rejects_resampled_or_non_rgb_masters(blocks, cap):
    with pytest.raises(ValueError, match="square RGB"):
        masonry.finish(Image.new(*blocks), Image.new(*cap), lean=True)
