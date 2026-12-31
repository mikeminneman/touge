"""Synthetic terrain and material failures, no private survey dependency."""

import numpy as np
import pytest

from integrations import sky_shoulder as packet
from integrations import sky_shoulder_blend as blend
from integrations import sky_shoulder_survey as survey


def strip(n=12):
    i, j = np.indices((n, 2)).reshape(2, -1)
    t = np.arange(0, 2 * n - 2, 2)
    faces = np.vstack([np.c_[t, t + 1, t + 2], np.c_[t + 1, t + 3, t + 2]])
    obs = np.zeros(
        2 * n,
        [("ok", bool), ("ground", int), ("rms", float), ("u", float), ("v", float)],
    )
    obs["ok"], obs["ground"] = True, 12
    return {
        "xyz": np.c_[0.46 * i, 0.61 * j, np.full_like(i, 5)].astype("<f4"),
        "faces": faces,
        "links": np.c_[t, t + 2],
        "survey": obs,
        "dz": np.full(2 * n, -0.02),
        "rgb": np.full((2 * n, 3), 130),
        "reserve": np.zeros(len(faces), bool),
        "protected": np.zeros(len(faces), bool),
        "held": np.zeros(2 * n, bool),
        "rim": j == 0,
        "dirt": np.zeros(2 * n, bool),
        "edge": j == 1,
        "timed": 200 + i,
    }


def test_complete_seam_and_worn_inner_edge():
    d = strip()
    r = blend.solve(d)
    assert r["used"].all()
    assert (r["codes"][d["rim"]] == survey.RIM).all()
    assert np.ptp(r["codes"][d["edge"], 0]) > 0
    assert (r["codes"][d["edge"], 1] < 89).all()
    assert r["length"].sum() == pytest.approx(11 * 0.46)
    raw = packet.records(d["xyz"], r["codes"])
    assert len(raw) == 16 * len(d["xyz"])
    assert np.array_equal(np.frombuffer(raw, packet.LAYOUT)["xyz"], d["xyz"])


@pytest.mark.parametrize(
    "test",
    [
        "reserve",
        "protected",
        "held",
        "dirt",
        "ground",
        "rms",
        "missing",
        "dz",
        "photo",
        "start",
        "end",
    ],
)
def test_hold_excludes_whole_fan(test):
    d = strip()
    if test in ("protected", "reserve") or test in ("held", "dirt"):
        d[test][0] = True
    elif test == "ground":
        d["survey"]["ground"][0] = 2
    elif test == "rms":
        d["survey"]["rms"][0] = 0.1
    elif test == "missing":
        d["survey"]["ok"][0] = False
    elif test == "dz":
        d["dz"][0] = -0.16
    elif test == "photo":
        d["rgb"][0, 1] = 255
    else:
        d["timed"][0] = 57 if test == "start" else 13596
    r = blend.solve(d)
    assert not r["used"][d["faces"][0]].any()
    assert not (r["touched"] & r["blocked"]).any()
    assert ((r["fade"] > 0) & (r["fade"] < 1)).any()
    assert r["used"][-1]


def test_degenerate_control_preserved():
    d = strip()
    d["faces"][0] = [0, 0, 1]
    r = blend.solve(d)
    assert r["blocked"][0] and not r["used"][:2].any()


def test_no_transfer_to_a_nearby_disconnected_component():
    d = strip()
    d["faces"] = d["faces"][~((d["faces"].min(1) < 12) & (d["faces"].max(1) >= 12))]
    d["protected"] = np.zeros(len(d["faces"]), bool)
    d["reserve"] = d["protected"].copy()
    d["links"] = d["links"][:5]
    d["xyz"][12:, :2] = d["xyz"][:12, :2] + [0.00001, 0]
    r = blend.solve(d)
    assert r["used"][:12].all()
    assert not r["used"][12:].any()


def test_no_inference_from_a_lone_contact_or_a_short_join():
    d = strip()
    for k in (0, 1, 2):
        assert not blend.solve({**d, "links": d["links"][:k]})["used"].any()


def test_identical_colour_at_shared_vertices_in_any_face_order():
    d = strip()
    d["held"][0] = True
    old = blend.solve(d)["codes"]
    d["faces"] = d["faces"][::-1, ::-1]
    assert np.array_equal(blend.solve(d)["codes"], old)
    d["rim"][6] = False
    with pytest.raises(ValueError, match="Unexpected seam"):
        blend.solve(d)


def test_nearby_points_are_not_shared_and_duplicate_keys_fail():
    d = strip()
    xyz = d["xyz"].copy()
    xyz[0, 0] = 0.000001
    assert not survey.exact(xyz, d["xyz"])[0][0]
    xyz[0] = xyz[2]
    with pytest.raises(ValueError, match="owners"):
        packet.records(xyz, blend.solve(d)["codes"])


def test_asphalt_contact_but_no_overlap_even_at_half_a_millimetre():
    verge = np.array([[[0, 0], [1, 0], [1, 1]]], float)
    asphalt = np.array([[[0, 0], [1, 0], [0, -1]]], float)
    packet.check_edge(verge, asphalt)
    with pytest.raises(ValueError, match="asphalt"):
        packet.check_edge(verge, asphalt + [0, 0.0005])
