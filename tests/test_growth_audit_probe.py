"""Offline synthetic ray and occupancy regressions with the private pinned SDK."""

import struct

import numpy as np
import pytest

from integrations import growth_audit_probe as probe
from integrations import growth_audit_sight as sight
from integrations import growth_audit_summit as peak


@pytest.mark.skipif(not probe.SDK.is_file(), reason="local pinned .NET tool absent")
def test_finite_chords_and_stable_occlusion(monkeypatch, tmp_path):
    monkeypatch.setattr(probe, "ROOT", tmp_path)
    monkeypatch.setattr(probe, "SOURCE", tmp_path)
    monkeypatch.setattr(probe, "DLL", tmp_path / "probe/out/Census.dll")
    probe.compile_probe(sight.SIGHT + peak.SUMMIT)
    rays = np.array(
        [
            [[0, 0, 5], [10, 0, 5]],  # direct
            [[0, 1.25, 5], [10, 1.25, 5]],  # 25 cm margin tangent
            [[0, 1.251, 5], [10, 1.251, 5]],  # just clear
            [[0, 0, 5], [3, 0, 5]],  # beyond segment
            [[5, 0, 7], [5, 0, 2]],  # vertical through cylinder
            [[0, 0, 3], [10, 0, 3]],  # below volume
        ],
        dtype="<f8",
    )
    rays.tofile(tmp_path / "sight.bin")
    np.array([[5, 0, 4, 6, 1]], "<f8").tofile(tmp_path / "bounds.bin")
    probe.run(tmp_path, "sight")
    assert np.fromfile(tmp_path / "interceptions.bin", "<i4").tolist() == [
        1,
        1,
        0,
        0,
        1,
        0,
    ]

    # Ramp in front of the first camera, running from below to above the ray.
    # A shot close to its edge has a valid crossing but fails lateral support.
    vertices = np.array([[5, -4, 0], [20, -4, 15], [20, 4, 15], [5, 4, 0]], "<f8")
    faces = np.array([[0, 1, 2], [0, 2, 3]], "<i4")
    for file, slot in (("ground", 1), ("vista", 38)):
        raw = struct.pack("<4i", 1, slot, 4, 2) + vertices.tobytes() + faces.tobytes()
        (tmp_path / (file + ".bin")).write_bytes(raw)
    eyes = np.zeros((69960, 2, 3), dtype="<f8")
    eyes[:, :, 1] = 20
    eyes[:, 1, :] = [100, 20, 11]
    eyes[:, 0, 2] = 1
    eyes[:2, :, 1] = np.array([0, 3.5])[:, None]
    eyes.tofile(tmp_path / "sight.bin")
    probe._run([probe.DLL, tmp_path, tmp_path, "summit"])
    for file in ("ground", "vista"):
        result = np.fromfile(tmp_path / (file + "-cross.bin"), peak.DT)
        assert result["first"][0] == pytest.approx(6 / 0.9)
        assert result["start"][0] == pytest.approx(8 / 0.9)
        assert result["crosses"][0] == 5
        assert result["first"][1] > 0 and result["start"][1] < 0
        assert np.all(result["first"][2:] < 0)
