"""Isolated tests run explicitly using the pinned vision environment."""

import numpy as np
import pytest

from integrations.verge_vision import camera, clip, experiment, feedback, render, studio
from integrations.verge_vision.__main__ import allowed


def test_review_hold():
    plan = {"flags": {"side": ["Low evidence"]}, "synthetic": False}
    assert not allowed(plan)
    with pytest.raises(ValueError):
        allowed(plan, True)
    plan["synthetic"] = True
    assert not allowed(plan)
    assert allowed(plan, True)
    plan["flags"]["side"] = []
    assert allowed(plan)
    for ids in [[], [1, 1]]:
        with pytest.raises(ValueError):
            render.selection(ids, 0.6)


def rig():
    pose = {"position_cm": [203, -400, 170], "pitch": -2, "yaw": 40, "fov": 81}
    k, r, eye = camera.camera(pose)
    rng = np.random.default_rng(70)
    local = rng.uniform([-0.49, -0.29, 1], [0.49, 0.29, 1], size=(24, 3)) * rng.uniform(
        5, 28, size=(24, 1)
    )
    xyz = local @ r + eye
    uv = camera.project(xyz, k, r, eye)
    return pose, [
        {"enu_m": w.tolist(), "pixel": p.tolist(), "hold": i >= 15}
        for i, (w, p) in enumerate(zip(xyz, uv))
    ]


def test_calibration_independent():
    pose, marks = rig()
    warp, checks = camera.solve(pose, marks, 1920, 1080, 81)
    assert checks["held"] == 9 and checks["warp_px"] == 0
    np.testing.assert_allclose(warp, np.eye(3), atol=0.0001)


@pytest.mark.parametrize(
    "fault",
    ["drift", "bad_lens", "off_axis", "repeat", "underconstrained", "same_line", "nan"],
)
def test_refuse_false_match(fault):
    pose, marks = rig()
    fov = 81
    if fault == "drift":
        marks[-1]["pixel"][1] += 30
    elif fault == "bad_lens":
        fov = 40
    elif fault == "off_axis":
        pose["position_cm"][0] += 150
    elif fault == "repeat":
        marks[-1]["enu_m"] = marks[0]["enu_m"]
    elif fault == "underconstrained":
        marks = marks[:16]
    elif fault == "same_line":
        for m in marks:
            m["pixel"][1] = 500
    else:
        marks[2]["pixel"][0] = float("nan")
    with pytest.raises(ValueError):
        camera.solve(pose, marks, 1920, 1080, fov)


@pytest.mark.parametrize(
    "anchors",
    [
        [[1, 20], [1, 22]],
        [[1, 10], [2, 9]],
        [[1, 9], [2, 9]],
        [[1, 20], [3, 22]],
        [[0, 1], [1, float("nan")]],
    ],
)
def test_station_order_and_bounds(anchors):
    with pytest.raises(ValueError):
        camera.time_at(anchors, 10, 1)


def test_reverse_direction_and_interpolation():
    assert camera.time_at([[0, 90], [2, 50]], 80, -1) == 0.5
    assert camera.time_at([[0, 50], [2, 90]], 60, 1) == 0.5


def test_file_rights_and_digest(tmp_path):
    root = tmp_path.resolve()
    movie = root / "clip.mov"
    movie.write_bytes(b"control")
    m = {
        "title": "Test",
        "file": movie.name,
        "creator": "Test",
        "source": "test",
        "license": "Internal",
        "scope": "review",
        "frame": studio.FRAME,
        "analysis": True,
        "local_review": True,
        "sha256": studio.digest(movie),
    }
    path = root / "doc.json"
    studio.write(path, m)
    assert clip.source(path, root)[0] == movie
    for k, v in (
        ("analysis", 1),
        ("local_review", False),
        ("creator", " "),
        ("frame", "other"),
        ("sha256", "0" * 64),
        ("file", "../clip.mov"),
        ("file", "https://example.org/test.mov"),
    ):
        studio.write(path, {**m, k: v})
        with pytest.raises(ValueError):
            clip.source(path, root)


def test_pts_gap(tmp_path):
    import av

    path = tmp_path / "test.mkv"
    with av.open(str(path), "w", format="matroska") as dest:
        stream = dest.add_stream("ffv1", rate=2)
        stream.width, stream.height, stream.pix_fmt = 64, 32, "bgr0"
        for i in range(3):
            frame = av.VideoFrame.from_ndarray(
                np.full((32, 64, 3), i, dtype=np.uint8), format="rgb24"
            )
            for packet in stream.encode(frame):
                dest.mux(packet)
        for packet in stream.encode():
            dest.mux(packet)
    assert [t for _, t, _ in clip.decode(path, [0.51, 0])] == [0, 0.5]
    for request in [[0.25], [-1], [2]]:
        with pytest.raises(ValueError):
            list(clip.decode(path, request))


def test_semantic_labels_and_unknown():
    a = np.array([0, 1, 2, 3, 4, 6, 7])
    b = np.array([1, 3, 4, 3, 5, 0, 2])
    v, p = clip.broad(a, b)
    assert v.tolist() == [False, True, False, True, True, False, False]
    assert p.sum() == 2
    assert studio.scores(v, p, v) == {
        "valid": 3,
        "both": 2,
        "onlyFirst": 1,
        "onlySecond": 0,
        "iou": 0.66667,
    }
    assert studio.scores(~v, ~v, v)["iou"] is None
    with pytest.raises(ValueError):
        studio.scores(p, a, v)


def test_hidden_pass():
    a = np.zeros((2, 2, 3), dtype=np.uint8)
    b = a.copy()
    b[:, :, 1] = [[0, 12], [13, 255]]
    assert studio.footprint(a, b).tolist() == [[False, False], [True, True]]
    with pytest.raises(ValueError):
        studio.footprint(a, b[:, 0:1])


def test_deterministic_subsets_and_estimate():
    ids = list(range(100))
    assert set(render.selection(ids, 0.25)) < set(render.selection(ids, 0.6))
    assert render.selection(ids, 0.25) == render.selection(ids[::-1], 0.25)
    assert feedback.fit([[100, 25], [40, 10]]) == 0.25
    assert feedback.fit([[1, 5], [2, 10]]) == 1.0
    for bad in [[[0, 0], [0, 0]], [[20, 1]], [[1, 1], [1, np.nan]]]:
        with pytest.raises(ValueError):
            feedback.fit(bad)
    for f in (0, -1, 2, float("nan")):
        with pytest.raises(ValueError):
            render.selection(ids, f)


def test_local_errors_and_low_signal_hold():
    t = np.ones(1000, bool)
    f = ~t
    v = np.arange(1000) < 200
    assert clip.evidence(v, t, f, t, t)["flags"]
    assert clip.evidence(t, t, f, t, f)["flags"]
    assert clip.evidence(t, t, f, t)["flags"]
    assert not clip.evidence(t, t, f, t, t)["flags"]
    with pytest.raises(ValueError):
        experiment.signal(v, t, f, t)
    assert experiment.signal(t, t, f, t) == [1000, 1000]


def test_held_camera_required():
    data = {
        "schema": 1,
        "frame": studio.FRAME,
        "kind": "clip",
        "cases": [{"camera": k, "site": "Minami"} for k in feedback.FIT],
    }
    with pytest.raises(ValueError):
        experiment.cases_for_fit(data)
    data["cases"].append({"camera": "lane", "site": "Minami"})
    assert len(experiment.cases_for_fit(data)) == 4
    data["cases"].append(data["cases"][0])
    with pytest.raises(ValueError):
        experiment.cases_for_fit(data)


def test_band_sequence_does_not_prove_pose():
    from integrations.verge_vision.panel_check import compare

    pose = {"yaw": 0, "pitch": 0, "position_cm": [0, 0, 0], "fov": 90}
    xyz = np.array([[x, 0, -1.25] for x in [5, 7, 10, 12, 14]], float)
    marks = camera.project(xyz, *camera.camera(pose))[:4]
    assert compare(pose, xyz, marks) == 0.0
    assert compare(pose, xyz, marks + [65, 0]) == 65.0
    assert compare(pose, -xyz, marks) is None
    with pytest.raises(ValueError):
        compare(pose, xyz, marks[::-1])
    with pytest.raises(ValueError):
        compare(pose, xyz, marks[:3])


def test_unclassified_patch_is_not_bare_ground():
    from integrations.verge_vision.stills import statistics

    r = np.ones(6, bool)
    a = np.array([0, 1, 2, 3, 5, 6], np.uint8)
    b = np.array([4, 3, 0, 5, 4, 6], np.uint8)
    score = statistics(r, a, b)
    assert (score["plants"], score["other"], score["uncertain"]) == (1, 2, 3)
    with pytest.raises(ValueError):
        statistics(~r, a, b)


def test_still_patches_do_not_include_camera_credit():
    from integrations.verge_vision.stills import HASHES, PATCHES, patch_mask

    assert set(PATCHES) == set(HASHES) and len(HASHES) == 5
    for _, patches in PATCHES.values():
        for _, points in patches:
            roi = patch_mask(points)
            assert roi.any() and not roi[967:, 1664:].any()
    with pytest.raises(ValueError):
        patch_mask([[0, 4], [5, 6], [641, 1]])
