"""The local samples use actual placed strips and reject unrelated materials."""

import importlib.util
import json
from pathlib import Path

import pytest
from PIL import Image

spec = importlib.util.spec_from_file_location(
    "roadside_demo",
    Path(__file__).resolve().parents[1] / "integrations/roadside_demo.py",
)
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)


def test_project_only_placed_strips(tmp_path):
    folder = tmp_path / "render"
    folder.mkdir()
    generated = tmp_path / "demo"
    texture = "render/touge_side_blocks.dds"
    Image.new("RGB", (8, 8), (180, 0, 0)).save(tmp_path / texture)
    strip = {
        "texture": texture,
        "line": [[-3, 2, 0], [0, 2, 0], [3, 2, 0]],
        "height_m": 2,
        "repeat_m": 1,
    }
    transform = {"rotation": [0, 0, 0, 1], "position": [1, 0, 4]}
    objects = {
        "instances": [{"template": "wall_0", "transform": transform}],
        "templates": {"wall_0": {"acr_strip": strip}},
    }
    stage = {"road_line": [[-4, 0, 0], [4, 0, 0]], "objects": objects}
    row = {
        "category": "retaining_wall",
        "status": "placed",
        "id": "example",
        "length_m": 6,
        "prefix": "wall",
    }
    rows = [row, row | {"category": "guardrail", "status": "review_only"}]
    (tmp_path / "stage.json").write_text(json.dumps(stage))
    (tmp_path / "roadside-review.json").write_text(json.dumps(rows))
    assert demo.render_samples(tmp_path, generated) == {"wall.png": "example"}
    assert not (generated / "rail.png").exists()
    with Image.open(generated / "wall.png") as img:
        assert img.size == (960, 480)
        red, green, blue = img.getpixel((480, 240))
        assert red > 130 and green == blue == 0
    strip["texture"] = "render/unrelated.dds"
    with pytest.raises(ValueError, match="generated roadside texture"):
        list(demo._parts(tmp_path, objects, "wall"))
