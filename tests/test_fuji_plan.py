"""The 24-tree proof must be an extension of the same 20-tree control."""

import sys
import tomllib
from copy import deepcopy
from pathlib import Path

import pytest

from touge.project import sha

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
try:
    import fuji_plan as fp
finally:
    sys.path.pop(0)


@pytest.fixture
def inputs():
    index = {
        "axes": "ENU",
        "project": "skyline",
        "frame": "a4d5ebe7fbf8424ccc68",
        "origin": [43000, -82000, 900],
    }
    plan = {
        **index,
        "profile": "lean",
        "targets": [fp.GSI],
        "sites": [[0, 0]],
        "stand": {"stems": [{"position": [i, i, 0]} for i in range(9)]},
    }
    digest = "c" * 64
    report = "a" * 64
    parent = {"plan": plan, "plan_sha256": digest}
    routes = ROOT / "routes"

    def full(file):
        path = routes / file
        cfg = tomllib.loads(path.read_text(encoding="utf8"))
        body = deepcopy(plan)
        for x, y in cfg["cells_en"]:
            body["stand"]["stems"].append(
                {
                    "position": [x - 43000, y + 82000, 1],
                    "support_fraction": 1,
                    "local_maximum": True,
                }
            )
        body["stand"]["fringe"] = {
            "parent_sha256": digest,
            "config_sha256": sha(path),
            "sheets": cfg["sheets"],
            "report_sha256": report,
            "added": len(cfg["cells_en"]),
            "protected_deg": 5,
        }
        return {"plan": body}

    return (
        parent,
        full("skyline.fringe.toml"),
        full("skyline.fringe15.toml"),
        index,
        routes,
        report,
    )


def test_accept_registered_four_only(inputs):
    pins = fp._verify_registers(*inputs)
    assert len(set(pins)) == 2


@pytest.mark.parametrize(
    "fault",
    [
        "changed_parent",
        "config_sha256",
        "parent_sha256",
        "report_sha256",
        "sheets",
        "protected_deg",
        "added",
        "sites",
        "shift",
        "height",
        "maxima",
        "density",
        "count",
        "summit",
    ],
)
def test_unrelated_or_shifted_extension_rejected(inputs, fault):
    p = inputs[2]["plan"]
    rows = p["stand"]["stems"]
    if fault == "changed_parent":
        inputs[0]["plan"]["stand"]["stems"][0]["position"][1] += 1
    elif fault == "sites":
        p["sites"] = []
    elif fault == "shift":
        rows[-1]["position"][1] += 0.05
    elif fault == "height":
        rows[17]["position"][2] += 0.01
    elif fault == "maxima":
        rows[20]["local_maximum"] = False
    elif fault == "density":
        rows[-1]["support_fraction"] = 0.94
    elif fault == "count":
        rows.pop()
    elif fault == "summit":
        inputs[0]["plan"]["targets"] = [[20674, -70887, 3754]]
    else:
        p["stand"]["fringe"][fault] = None
    with pytest.raises(ValueError):
        fp._verify_registers(*inputs)


def test_archive_can_only_add_its_id_to_unplanted_preview():
    raw = {"cover": [], "build": {}, "frame": 17}
    stamped = dict(raw, archive=29)
    fp._archive(stamped, raw, "b29")
    with pytest.raises(ValueError):
        fp._archive(stamped, dict(raw, archive=28), "b29")
    for changed in (dict(stamped, frame=18), dict(stamped, archive=30)):
        with pytest.raises(ValueError):
            fp._archive(changed, raw, "b29")
    with pytest.raises(ValueError):
        fp._archive(dict(stamped, cover=[0]), dict(raw, cover=[0]), "b29")


def test_compare_all_eyes_and_reject_one_changed_ray(tmp_path):
    a, b = tmp_path / "control", tmp_path / "trial"
    for parent in (a, b):
        parent.mkdir()
        for eye in fp.VIEWS:
            (parent / f"b23-{eye}.csv").write_bytes(b"angle,hit\n55,0\n")
    assert len(fp._verify_rows(a, b, "b23")) == 3
    (b / "b23-low-right.csv").write_bytes(b"angle,hit\n55,1\n")
    with pytest.raises(ValueError, match="low-right"):
        fp._verify_rows(a, b, "b23")
