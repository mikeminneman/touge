"""Geometry, view and guard regression tests using original procedural art."""

import copy
import json
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def lab(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import (
        growth_hedges,
        sky_bamboo,
        sky_bamboo_guard,
        sky_bamboo_proof,
        sky_bamboo_road,
        sky_bamboo_screen,
    )

    return (
        sky_bamboo,
        sky_bamboo_guard,
        sky_bamboo_proof,
        sky_bamboo_road,
        sky_bamboo_screen,
        {
            plant: [growth_hedges.model(plant, j) for j in range(3)]
            for plant in sky_bamboo.PLANTS
        },
    )


@pytest.mark.parametrize("plant", ("Bamboo", "Coppice"))
@pytest.mark.parametrize("variant", ("strict", "broad", "edge"))
def test_tier_contract(lab, plant, variant):
    art, _, _, _, _, base = lab
    original = base[plant]
    settings = {"strict": variant == "strict", "edge": variant == "edge"}
    trial = art.models(plant, original, **settings)
    assert trial == art.models(plant, original, **settings)
    for lod, model in enumerate(trial):
        p, u, t = art.arrays(model)
        ref = art.arrays(original[lod])[0]
        assert len(t) == (144, 56, 16)[lod]
        assert len(p) <= len(ref)
        assert set(map(tuple, p[p[:, 2] < 0])).issubset(
            set(map(tuple, ref[ref[:, 2] < 0]))
        )
        assert np.all((u > 0) & (u < 1))
        assert np.all((u[:, 1] > 0.5) == (plant == "Coppice"))
        assert set(t.ravel()) == set(range(len(p)))
        assert np.all(np.ptp(np.floor(2 * u[t]), axis=1) == 0)
        assert len(p[p[:, 2] < 0]) == (48, 28, 16 if variant == "strict" else 8)[lod]


@pytest.mark.parametrize(
    "change,message",
    [
        ("ground", "buried"),
        ("height", "envelope"),
        ("width", "section|envelope"),
        ("tile", "tile"),
        ("cross", "tile"),
        ("index", "topology"),
        ("inverted", "Inverted|Degenerate"),
    ],
)
def test_negative_model_checks(lab, change, message):
    art, *_, base = lab
    reference = base["Bamboo"]
    models = copy.deepcopy(art.models("Bamboo", reference, edge=True))
    row = models[0]
    if change == "ground":
        row["pos"][0][0] += 0.001
    if change == "height":
        row["pos"][6][2] = 210
    if change == "width":
        row["pos"][2][0] = 190
    if change == "tile":
        row["uv"][0][1] = 0.6
    if change == "cross":
        row["uv"][0][0] = (row["uv"][0][0] + 0.5) % 1
    if change == "index":
        row["indices"][-1] = 500
    if change == "inverted":
        row["pos"][4][2] = row["pos"][2][2]
    with pytest.raises(ValueError, match=message):
        art.validate("Bamboo", reference, models)


def test_study_options_and_bad_layout(lab):
    art, *_, base = lab
    with pytest.raises(ValueError):
        art.models("Bamboo", base["Bamboo"], edge=True, strict=True)
    with pytest.raises(ValueError):
        art.models("Hedge", base["Bamboo"])
    with pytest.raises(ValueError):
        art.models("Bamboo", base["Bamboo"][:2])


def test_pinned_kit(tmp_path, lab, monkeypatch):
    art = lab[0]
    if not (art.BASE / "hashes.json").exists():
        pytest.skip("Local V9 texture and geometry packet required")
    monkeypatch.setattr(art, "LAB", tmp_path)
    monkeypatch.setattr(art, "KIT", tmp_path / "kit")
    monkeypatch.setattr(art, "EDGE", tmp_path / "edge")
    hashes = [
        (
            "first",
            {"strict": True},
            "1fa6f336f30084f144591a648860b91c7c27e8e0a46daac5f08ebfdd2503da0e",
        ),
        ("", {}, "e835392056454f64941a36d18fd5477b24bc0fd79b9899c98e3e2e4884e4d81b"),
        (
            "edge",
            {"edge": True},
            "0ac0128685ec97e9e390785270443c944ae2fe6ae662b082dbfea24a8ddc77ba",
        ),
    ]
    for folder, settings, pin in hashes:
        assert art.prepare(**settings) == pin
        kit = tmp_path / folder / "kit"
        for f in ("color.dds", "normal.dds", "spec.dds"):
            assert (kit / f).read_bytes() == (art.BASE / f).read_bytes()
        assert len(json.loads((kit / "hashes.json").read_bytes())) == 9


def test_registration_and_bad_header(lab, monkeypatch, tmp_path):
    art, guard, *_ = lab
    assert guard.DTYPE.itemsize == 36
    monkeypatch.setattr(guard, "PACKETS", tmp_path)
    raw = b"synthetic"
    file = art.sha(raw) + ".bin"
    (tmp_path / file).write_bytes(raw)
    record = {"file": file, "compressed": False, "size": len(raw)}
    assert guard.packet(record) == raw
    with pytest.raises(ValueError):
        guard.packet({**record, "size": 0})
    with pytest.raises(ValueError):
        guard.packet({**record, "file": "../other.bin"})
    (tmp_path / file).write_bytes(b"stale")
    with pytest.raises(ValueError):
        guard.packet(record)


def test_registered_basis_is_east_south_up_to_local_enu(lab):
    _, guard, *_ = lab
    a = np.zeros(1, dtype=guard.DTYPE)
    a["q"][:, 3] = 32767
    a["scale"] = [[0.75, 1.25, 2]]
    np.testing.assert_allclose(guard.transforms(a)[0], np.diag([0.75, -1.25, 2]))


def test_clip_stops_at_distance_and_conserves_bank(lab):
    _, guard, *_ = lab
    t = np.arange(0, 50, 0.81)
    axis = np.column_stack(
        [t, t * 0 + 1, t, t, t * 0, 100 + 0.05 * t, t, t * 0 + 3, t, t * 0 - 3]
    )
    sections = list(guard.clip_sections(axis, 0))

    def protected(point):
        return any(np.max(h[:, :3] @ point + h[:, 3]) <= 1.0e-7 for h in sections)

    assert len(sections) == 8
    assert protected([40, -3, 102])
    assert protected([39.9, 2.8, 102.9])
    assert not protected([40.01, 0, 102])
    assert not protected([19, 5, 101])
    where, _ = guard.corridor(
        axis, np.array([[22.0, 3.39], [22.0, 6.0]]), np.array([0.4, 1.0])
    )
    assert where[0] >= 0 and where[1] < 0


def test_replay_disallows_mismatched_targets(lab, tmp_path):
    road = lab[3]
    a, b = tmp_path / "a.csv", tmp_path / "b.csv"
    header = "station,ahead_m,lateral,slot,range_m,status,optional_rows\n"
    a.write_text(header + "0,20,1,2,19.85,1,\n", encoding="utf8")
    b.write_text(header + "0,20,1,2,19.85,-2,\n", encoding="utf8")
    assert road.compare(a, b)["lost"] == 1
    b.write_text(header + "0,20,1,2,19.95,1,\n", encoding="utf8")
    with pytest.raises(ValueError, match="target"):
        road.compare(a, b)
    b.write_text(header, encoding="utf8")
    with pytest.raises(ValueError):
        road.compare(a, b)


def test_cameras_and_mask(lab):
    _, _, proof, _, screen, _ = lab
    t = np.arange(60.0)
    path = np.column_stack((t, t, t * 0, t * 0, t, t * 0))
    eye, axes, tx = proof.camera(
        path, "?m=20&yaw=0&pitch=0&height=1.4&side=-1.45&fov=90"
    )
    np.testing.assert_allclose(eye, [20, 1.45, 1.4])
    np.testing.assert_allclose(axes, np.array([[0, -1, 0], [0, 0, 1], [1, 0, 0]]))
    assert tx == pytest.approx(1.0)
    axis = np.zeros((60, 10))
    axis[:, 3] = t
    source, target = screen.pixel_beam(axis, 5, 72 * 256 + 128, 39.8)
    np.testing.assert_allclose(source, [5, 0, 1.33])
    assert np.linalg.norm(target - source) == pytest.approx(39.8)
    assert target[0] > 44 and target[1] < 0 and target[2] < 0


def test_cutout_threshold_and_foot_crop(lab):
    proof = lab[2]
    stamp = np.zeros((1024, 1024, 4), dtype=np.uint8)
    model = np.array([[0.0, 0.0, 1.0], [8.0, 0.0, 1.0], [0.0, 8.0, 1.0]])

    def test_mask(alpha, height):
        stamp[:, :, 3] = alpha
        surface = proof.Mask(8, 8)
        surface.draw(
            model, np.zeros((3, 2)), np.array([[0, 1, 2]]), np.full(3, height), stamp
        )
        return np.isfinite(surface.z).sum()

    assert test_mask(25, 1) == 0
    assert test_mask(26, 1) > 0
    assert test_mask(255, -0.02) == 0


def test_local_exception_ledgers(lab):
    art, _, _, _, screen, _ = lab
    ledger = art.LAB / "edge-screen"
    if not (ledger / "holds.json").exists():
        pytest.skip("Local V9 comparison is absent")
    data = art.checked(
        ledger / "holds.json",
        "fe99a6b5e446d822c110252e37380257251d91cbd6a3fea14d8ecf6621d013d1",
    )
    payload = json.loads(data)
    assert payload["v9_sha256"] == art.V9_SHA
    assert payload["kit_sha256"] == art.sha((art.EDGE / "kit/hashes.json").read_bytes())
    old = json.loads(art.checked(art.EDGE / "holds.json", screen.PARENT))

    def keys(record):
        return {(name, row) for name, rows in record["packets"].items() for row in rows}

    assert len(keys(payload)) == 829 and keys(old) < keys(payload)
    assert all(rows == sorted(set(rows)) for rows in payload["packets"].values())
    assert sorted(payload["packets"]) == list(payload["packets"])


def test_private_pixel_scopes(lab):
    art, _, _, _, _, _ = lab
    from integrations import sky_bamboo_pixels as pixels

    with pytest.raises(ValueError, match="Unknown"):
        pixels.instrument("no camera", "all")
    with pytest.raises(ValueError, match="Changed"):
        pixels.instrument("no camera")
    file = art.LAB / "edge-screen/mixed/reader/Census.cs"
    if file.exists():
        source = file.read_text(encoding="utf8")
        camera = pixels.instrument(source, "main")
        assert "testing&&alternate.Contains(inst.Root)" in camera
        assert 'Stems(Work+"/supplement.bin")' not in camera
        assert 'Stems(Work+"/supplement.bin")' in pixels.instrument(source, "habitat")
