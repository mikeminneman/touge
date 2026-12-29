"""Synthetic companion registration. No archive, game or terrain cache required."""

import sys
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path.cwd())]
try:
    from integrations import minami_plan as mp
finally:
    del sys.path[:2]

PIN = "2" * 64
OTHER = "3" * 64
STATIC = {
    "scheme": "minami-ground-screen-v1",
    "project": "skyline",
    "frame": "a4d5ebe7fbf8424ccc68",
    "origin_sha256": "984cf6e1d54383988237e3878b16fee3ccdbe708016a823d9df96c93df028e69",
    "path_sha256": "8747ae7797fd535728f1345162b05ec4afc2f9d33465f1055e0524c7270a984b",
    "eyes_sha256": "85cfa7e9e39030a2bb07b3af7f749acc71be442088d365248ef103ddbb561eaf",
    "guards_sha256": "2e5a5b00e5ae16a48d6b8db9ad3479440a3af5bb1ae6592164b1a08ad4b855a3",
    "target_sha256": "7937eab6bcef5f5b19b895b5e1c0571a4462d54a820f7e5405683cf9e83377fa",
    "segments": 12406,
    "replay": 16,
    "patches": 773,
    "faces": 139290,
    "min_separation_m": 0.06241629,
    "min_boundary_m": 0.07501267,
    "instances": 16,
    "path_points": 69960,
    "eyes": 93,
    "unique_faces": 4937,
    "geometry_sha256": "f9e75e6fc126e66ec59f6af1a5d01cc6f1b8100ac3bd6431f6f1ff69e36c597c",
    "record_sha256": "6c3aad065e6bc562fe6cd8d1da577c74ca16c32d2ecc007833929875d2f2884c",
}


def document():
    reg = mp._register()
    body = {
        "project": reg["project"],
        "frame": reg["frame"],
        "origin": reg["origin"],
        "scheme": mp.SCHEME,
        "sources": reg["credits"],
        "templates": mp.COUNTS.copy(),
        "instances": mp._profiles(reg),
        "lod0_triangles": mp.BUDGET,
        "register_sha256": mp.REGISTER,
        "parent_sha256": PIN,
        "parent_file_sha256": PIN,
        "preview_sha256": PIN,
        "proof": dict(STATIC, index_sha256=PIN, ground_sha256=PIN),
        "inputs": dict.fromkeys(mp.ROOT_INPUTS, PIN),
        "pins": dict.fromkeys(mp.PIN_KEYS, PIN),
        "surfaces": dict.fromkeys(mp.SURFACES, PIN),
        "checks": {
            "display_delta_m": 0.21,
            "collision_delta_m": 0.13,
            "foot_delta_m": 0.075,
            "slope": 0.4,
            "pavement_m": 30,
            "apron_fixture_m": 10,
            "prior_m": 50,
            "spacing_m": 6.6,
            "park_m": 8600,
            "replay_m": 37,
        },
    }
    return {"plan": body, "plan_sha256": mp.native.digest(body)}


def rejected(d):
    d["plan_sha256"] = mp.native.digest(d["plan"])
    with pytest.raises(ValueError, match="Minami"):
        mp.read_plan(d)


def test_registered():
    doc = document()
    saved = deepcopy(doc)
    assert mp.read_plan(doc) == saved["plan"] and saved == doc
    rows = saved["plan"]["instances"]
    assert all(r["id"].startswith("minami_") for r in rows)
    assert len(rows) == len({r["id"] for r in rows}) == 16


def test_shift_away_from_taper():
    d = document()
    d["plan"]["surfaces"].pop("tapered_surface_sha256")
    d["plan"]["checks"]["display_delta_m"] = 0.0
    d["plan_sha256"] = mp.native.digest(d["plan"])
    assert mp.read_plan(d) == d["plan"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("instances", []),
        ("frame", "unknown"),
        ("origin", [0.0, 0.0, 0.0]),
        ("scheme", "skyline"),
        ("register_sha256", OTHER),
        ("lod0_triangles", 46315),
        ("sources", []),
        ("templates", {}),
        ("parent_file_sha256", "x" * 64),
        ("parent_sha256", None),
        ("preview_sha256", OTHER),
        ("extra", 1),
        ("project", "hakone"),
        ("surfaces", {}),
        ("inputs", {}),
        ("pins", {}),
        ("checks", {}),
        ("proof", {}),
    ],
)
def test_rehashed_bad_registration(field, value):
    d = document()
    d["plan"][field] = value
    rejected(d)


@pytest.mark.parametrize("field", [*STATIC, "index_sha256", "ground_sha256", "extra"])
def test_changed_foreground_record(field):
    d = document()
    p = d["plan"]["proof"]
    p[field] = OTHER if isinstance(p.get(field), str) else p.get(field, 0) + 1
    rejected(d)


@pytest.mark.parametrize("field", ["stage", "camera", "ground", "invalid"])
def test_bad_input_pin(field):
    d = document()
    d["plan"]["pins"][field] = OTHER
    rejected(d)


@pytest.mark.parametrize(
    "field",
    ["id", "scale", "position", "guard", "height", "radius", "template", "order"],
)
def test_shifted_or_substituted_rows(field):
    d = document()
    a = d["plan"]["instances"]
    if field == "order":
        a.reverse()
    elif field in {"position", "guard"}:
        a[1][field][-1] += 0.0001
    elif field in {"id", "template"}:
        a[1][field] += "_changed"
    else:
        a[1][field] -= 0.0001
    rejected(d)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("display_delta_m", 0.25),
        ("display_delta_m", -0.1),
        ("foot_delta_m", 0.098),
        ("collision_delta_m", 0.15),
        ("slope", 0.47),
        ("park_m", 50),
        ("prior_m", 6.51),
        ("spacing_m", 6.51),
        ("pavement_m", 8),
        ("replay_m", 0),
        ("apron_fixture_m", 7.99),
        ("replay_m", True),
        ("wrong", 0),
    ],
)
def test_margin_failures(field, value):
    d = document()
    d["plan"]["checks"][field] = value
    rejected(d)


@pytest.mark.parametrize("case", ["bad-digest", "extension", "bad-plan", "empty"])
def test_bad_document(case):
    d = document()
    if case == "bad-digest":
        d["plan_sha256"] = OTHER
    elif case == "extension":
        d["extra"] = {}
    elif case == "bad-plan":
        d["plan"] = []
    else:
        d = None
    with pytest.raises(ValueError):
        mp.read_plan(d)


@pytest.mark.parametrize(
    "key,value",
    [
        ("support", 0.94),
        ("strips", 1),
        ("ground_distance", 2.1),
        ("scale", 0.3),
        ("crest_profile_m", []),
    ],
)
def test_unsupported_register(key, value):
    reg = mp._register()
    reg["cells"][0][key] = value
    with pytest.raises(ValueError):
        mp._profiles(reg)


@pytest.mark.parametrize(
    ("y", "radius", "outcome"), [(11.0, 2.0, 9.0), (9.0, 1.0, None), (0.0, 1.0, None)]
)
def test_full_triangle_gap(monkeypatch, y, radius, outcome):
    from integrations import verge_sites

    # Every vertex is far outside the envelope. Only the long projected edge
    # approaches the tree. Degenerate X/Y projections must still be checked.
    v = np.array([[-100.0, 0, 0], [100.0, 0, 0], [-100.0, 0, 3]])
    t = np.array([[0, 1, 2]])
    monkeypatch.setattr(verge_sites, "_mesh", lambda *a: (v, t))
    index = {
        "meshes": [
            {"kind": "road", "name": k} for k in ("road", "touge_gutter", "touge_apron")
        ]
    }
    args = (None, index, np.array([[0.0, y]]), np.array([radius]))
    if outcome is None:
        with pytest.raises(ValueError, match="Minami"):
            mp._mesh_gap(*args)
    else:
        assert mp._mesh_gap(*args) == outcome
