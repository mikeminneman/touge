"""Geometry and registration gates without loading Unreal or game data."""

import hashlib
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def lab(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import nagao_studio

    return nagao_studio


def test_nagao_surface_preserves_matching_road_and_apron_edges(lab):
    v = np.array(
        [[0.0, 0.0, 900.0], [1.0, 0.0, 900.0], [0.0, 1.0, 901.0], [1.0, 1.0, 901.0]]
    )
    anchor = np.array([0.0, 0.0, 900.0])

    def partition(faces):
        f = np.array([faces])
        pin = 1, hashlib.sha256(v[f].astype("<f4").tobytes()).hexdigest()[:16]
        return lab._layer(v, f, anchor, "#808080", pin)

    a = partition([0, 1, 2])
    b = partition([2, 1, 3])
    assert a["pos"][1:] == b["pos"][:2] == [[100.0, 0.0, 0.0], [0.0, -100.0, 100.0]]
    with pytest.raises(ValueError, match="reversed studio"):
        partition([2, 1, 0])


@pytest.mark.parametrize("bad", ["height", "omitted", "reverse"])
def test_registration_rejects_surface_changes(lab, bad):
    v = np.array(
        [[0.0, 0.0, 900.0], [1.0, 0.0, 900.0], [0.0, 1.0, 901.0], [1.0, 1.0, 901.0]]
    )
    f = np.array([[0, 1, 2], [2, 1, 3]])
    pin = 2, hashlib.sha256(v[f].astype("<f4").tobytes()).hexdigest()[:16]
    if bad == "height":
        v[1, 2] += 0.003
    elif bad == "omitted":
        f = f[:1]
    else:
        f[0] = f[0, ::-1]
    with pytest.raises(ValueError, match="surface corners"):
        lab._layer(v, f, np.zeros(3), "#555555", pin)


def test_retargeted_project_is_independent_and_controls_match(lab):
    project = lab._template(lab.studio.PROJECT)
    bootstrap = lab._template("Scripts/bootstrap.py")
    capture = lab._template("Scripts/capture.py")
    assert lab.STOPS["driver"] == (0, 0, 0)
    assert "Minami" not in project + bootstrap + capture
    assert lab.PROJECT in bootstrap and lab.PROJECT in capture
    assert 'frame("startControl", stops["driver"])' in capture
    assert 'frame("control", stops["bank"])' in capture
    assert capture.index("set_visibility(False") < capture.index('frame("startControl"')
    assert "if d == 0 and not offset:" in bootstrap


def test_poses_require_same_registered_absolute_height_and_axes(lab):
    index = {"origin": [100, 200, 900], "frame": "test"}
    model = {
        "template": "touge_susuki",
        "transform": {
            "position": [1, 905, -1],
            "rotation": [0, 0, 0, 1],
            "scale": [1, 1, 1],
            "matrix": None,
        },
    }
    field = {
        **index,
        "archive": 43,
        "preview": lab.studio.PREVIEW,
        "timed_m": [0, 200],
        "count": 1,
        "instances": [model],
        "instances_sha256": lab.visual_native.digest([model]),
        "patches": [[1, 1, 905, 0, 0, 0, 1, 1, 1, 1]],
    }
    terrain = (
        np.array([[0.0, 0.0, 5.0], [4.0, 0.0, 5.0], [0.0, 4.0, 5.0]]),
        np.array([[0, 1, 2]]),
    )
    anchor = np.array([0, 0, 4])
    rows, delta = lab._poses(field, index, anchor, terrain)
    assert rows[0][:3] == [100, -100, 100] and delta == 0
    bad = deepcopy(field)
    bad["timed_m"] = [11200, 11400]
    with pytest.raises(ValueError, match="Stale Nagao"):
        lab._poses(bad, index, anchor, terrain)
    bad = deepcopy(field)
    bad["patches"][0][1] = -1
    with pytest.raises(ValueError, match="placements differ"):
        lab._poses(bad, index, anchor, terrain)
    terrain[0][:, 2] += 0.12
    with pytest.raises(ValueError, match="outside the displayed"):
        lab._poses(field, index, anchor, terrain)
