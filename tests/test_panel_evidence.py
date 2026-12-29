"""The survey-only dashboard must retain the detector's support and named warnings."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

from touge import width

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from scripts import panel_evidence as viewer
finally:
    sys.path.pop(0)


@pytest.fixture
def source(tmp_path, monkeypatch):
    """Four artificial bands on an eastbound road. Exercise the real fitting gates."""
    guide = np.arange(0, 16.01, 0.5)
    fit = {
        "s": guide,
        "arc": guide,
        "xy": np.c_[guide, guide * 0],
        "z": guide * 0,
        "bank": guide * 0,
        "crown": guide * 0,
        "flags": guide % 1 == 0,
        "single_lane": np.empty((0, 2)),
    }
    name = "skyline"
    src = tmp_path / "bend"
    (src / "demo").mkdir(parents=True)
    folder = tmp_path / name
    folder.mkdir()
    for base in (src, folder):
        np.savez(base / "road.npz", **fit)
    np.savez(folder / "mesh.npz", origin=np.zeros(3))
    f = width.frame_id(fit)
    rows = [
        {"s": float(u), "z": 0, "flags": ["Weak photo"] if u % 1 == 0 else []}
        for u in guide
    ]
    book = src / "demo/width.json"
    book.write_text(
        json.dumps({"frame": f, "project": "bend", "rows": rows}), encoding="utf8"
    )

    s, x = np.meshgrid(np.arange(0, 321) * 0.05, np.arange(-29, 30) * 0.1)
    s, x = s.ravel(), x.ravel()
    bright = (abs(((s + 1.5) % 3) - 1.5) < 0.31) & (x > 0) & (s > 1.5) & (s < 13.5)
    photo = np.full((80, 63, 3), 70, "u1")
    for k in (15, 30, 45, 60):
        photo[k - 1 : k + 2, 32:, 0] = 102
        photo[k, 32:, 0] = 105
    data = {
        "s": s,
        "x": x,
        "z": np.zeros(len(x)),
        "p": np.c_[s, x, np.zeros(len(x))],
        "hold": np.arange(len(x)) % 5 == 1,
        "i": np.where(bright, 13800.0, 6000.0),
        "rgb": photo,
    }
    monkeypatch.setattr(viewer.vermilion, "_observations", lambda *_: data)
    run = {
        "project": "bend",
        "frame": f,
        "guide_m": [0, 16],
        "review_m": [2, 13],
        "lateral_m": [0.5, 2.4],
        "ortho": ["synthetic"],
        "count": 4,
    }
    cfg = {"stage": name, "frame": f, "run": [run]}
    proof = viewer.vermilion._survey(folder, cfg, np.zeros(2))
    pin = viewer.vermilion._digest(proof)
    register = tmp_path / "register.toml"
    register.write_text(
        f'stage="{name}"\nframe="{f}"\ncredit="Synthetic"\nevidence_sha256="{pin}"\n'
        'binary_sha256="'
        + "a" * 64
        + '"\n[[run]]\n'
        + "".join(k + "=" + json.dumps(v) + "\n" for k, v in run.items()),
        encoding="utf8",
    )
    return folder, register, book, data, proof


def test_replay_keeps_original_detector_records_and_source_axes(source, tmp_path):
    folder, register, _, _, proof = source
    doc = viewer.generate(folder, register)
    assert doc["samples"] == 23 and doc["flagged_samples"] == 12
    run = doc["runs"][0]
    assert run["flags"][:3] == [["Weak photo"], [], ["Weak photo"]]
    assert [
        {k: v for k, v in row.items() if k != "context"} for row in run["panels"]
    ] == proof["panels"]
    first = run["panels"][0]
    c = first["context"]
    assert first["guide_m"] == pytest.approx(3, abs=0.03)
    assert c["lp_base"] == 6000 and c["red_base"] == 0
    peak = c["photo"][c["peak"]]
    assert peak[0] == -3100 and peak[2] == 3100
    assert peak[1] == peak[3] == pytest.approx(1000 * first["offset_m"], abs=1)
    assert peak[4][12] == 0 and peak[4][48] == 70
    assert {p[3] for p in c["points"]} == {0, 1}
    assert all(x > 0 for x, _, i, _ in c["points"] if i > 6000)
    viewer.write(doc, tmp_path / "output")
    p = tmp_path / "output/index.json"
    assert json.loads(p.read_bytes()) == doc
    before = p.read_bytes()
    viewer.write(viewer.generate(folder, register), tmp_path / "output")
    assert p.read_bytes() == before and b'"rgb"' not in before


@pytest.mark.parametrize(
    "fault", ["missing warning", "frame", "arc", "height", "index"]
)
def test_stale_section_details_are_rejected(source, fault):
    folder, register, book, _, _ = source
    obj = json.loads(book.read_bytes())
    if fault == "missing warning":
        obj["rows"][4]["flags"] = []
    elif fault == "frame":
        obj["frame"] = "unrelated"
    elif fault == "arc":
        obj["rows"][7]["s"] += 0.5
    elif fault == "height":
        obj["rows"][7]["z"] += 0.03
    else:
        obj["rows"].pop()
    book.write_text(json.dumps(obj), encoding="utf8")
    with pytest.raises(ValueError, match="warning|road review"):
        viewer.generate(folder, register)


def test_refuse_changed_evidence_and_changed_context(source, monkeypatch):
    folder, register, _, data, _ = source
    # Still visibly red. Even a passing detection must match the reviewed evidence.
    data["rgb"][15, 32:, 0] += 1
    with pytest.raises(ValueError, match="Changed panel evidence"):
        viewer.generate(folder, register)
    data["rgb"][15, 32:, 0] -= 1
    counter = []

    def mutate(*_):
        if counter:
            data["rgb"][15, 32:, 0] += 1
        counter.append(True)
        return data

    monkeypatch.setattr(viewer.vermilion, "_observations", mutate)
    with pytest.raises(ValueError, match="Changed panel context"):
        viewer.generate(folder, register)


def test_no_replacement_from_invalid_output(tmp_path):
    viewer.write({"valid": True}, tmp_path)
    with pytest.raises(ValueError):
        viewer.write({"height": np.nan}, tmp_path)
    assert json.loads((tmp_path / "index.json").read_bytes()) == {"valid": True}
