"""Synthetic static pavement and layered vegetation. No private assets."""

import csv
import struct

import numpy as np
import pytest

from integrations import growth_audit_probe as probe
from integrations import growth_audit_road as road


def test_lane_fraction_interpolates_both_edges_including_offset_center():
    axis = np.zeros((3, 10))
    axis[:, 2] = [5, 10, 15]
    axis[:, 3:6] = [[0, 0, 30], [5, 0, 30], [10, 0, 30]]
    axis[:, 6:8] = [[0, 4], [5, 2], [10, 4]]
    axis[:, 8:10] = [[0, -6], [5, -4], [10, -6]]
    points = np.array([[2.5, 3, 30], [2.5, 1, 30], [7.5, -1, 30], [10, -6, 30]])
    width, timed = road.fractions(axis, points)
    assert width.tolist() == pytest.approx([0, 0.25, 0.5, 1])
    assert timed.tolist() == pytest.approx([7.5, 7.5, 12.5, 15])
    axis[:, 6:8] = axis[:, 8:10]
    with pytest.raises(ValueError, match="road span"):
        road.fractions(axis, points)


def test_changed_camera_is_rejected(monkeypatch):
    assert "contacts.Add" in road.camera()
    monkeypatch.setattr(
        road.view, "CAMERA", road.view.CAMERA.replace("all.Add(r);", "")
    )
    with pytest.raises(ValueError, match="Camera registration"):
        road.camera()


@pytest.mark.skipif(not probe.SDK.is_file(), reason="local pinned .NET tool absent")
def test_actual_pavement_preempts_visible_blades_and_all_prior_layers_are_kept(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(probe, "ROOT", tmp_path)
    monkeypatch.setattr(road.src, "ROOT", tmp_path)
    src = tmp_path / "surface"
    case = tmp_path / "trial"
    src.mkdir()
    case.mkdir()
    monkeypatch.setattr(road.src, "SOURCE", src)
    plane = [[0, -4, 100], [51, -4, 100], [51, 4, 100], [0, 4, 100]]
    # An earlier road fold hides the left lane. Right lane and centre are clear.
    fold = [[20, 0.7, 99], [20, 4, 99], [20, 4, 104], [20, 0.7, 104]]
    vertices = np.array(plane + fold, "<f4")
    faces = np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]], "<i4")
    (src / "mesh.bin").write_bytes(
        struct.pack("<4i", 1, 2, 8, 4) + vertices.tobytes() + faces.tobytes()
    )
    np.array([[n, 1, n, n, 0, 100, n, 3, n, -3] for n in (0, 45)], "<f4").tofile(
        src / "axis.bin"
    )
    # Three masked sheets intersect the centre ray. Two of them precede
    # the target and one is beyond every evaluated target.
    cards = np.array(
        [[0, -1, 0, 0, 0], [0, 1, 0, 1, 0], [0, 1, 2, 1, 1], [0, -1, 2, 0, 1]], "<f4"
    )
    mesh = struct.pack("<2i", 4, 2) + cards.tobytes() + faces[:2].tobytes()
    for out, key, number in ((src, "", 8), (case, "hedge-", 2), (case, "mat-", 3)):
        (out / (key[:-1] + ".bin" if key else "cards.bin")).write_bytes(
            mesh * 3 * number
        )
        (out / (key + "alpha.bin")).write_bytes(bytes([255]) * 1024**2)
        np.full(number, 2.25, "<f4").tofile(out / (key + "radii.bin"))
    (src / "original.bin").write_bytes(b"")
    (case / "cards.bin").write_bytes(b"")
    np.array(
        [[10, x, 0, 100, 1, 0, 0, 0, 1, 0, 0, 0, 1] for x in (10, 11, 43)], "<f4"
    ).tofile(case / "supplement.bin")
    road.lines(case)
    with (case / "lines.csv").open(encoding="utf8") as fd:
        tests = {
            (int(row["ahead_m"]), int(row["lateral"])): row
            for row in csv.DictReader(fd)
        }
    assert len(tests) == 100
    assert tests[5, 0]["status"] == "1"
    assert tests[25, 0]["status"] == "2"
    assert tests[25, 0]["optional_rows"] == "0|1"
    assert tests[25, -1]["status"] == "-12"
    assert tests[25, -1]["optional_rows"] == ""
    assert tests[25, 2]["status"] == "1"
    assert "2" not in tests[40, 0]["optional_rows"]
