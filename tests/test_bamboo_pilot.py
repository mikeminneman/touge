"""Projection, registration and Stage IR parity for the private bamboo study."""

import json
import math
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial.transform import Rotation


@pytest.fixture
def pilot(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import bamboo_pilot

    return bamboo_pilot


@pytest.mark.parametrize("yaw", [0, math.pi / 2, math.pi, 4.72, 5.95])
def test_stage_ir_matches_enu_and_upstream_mesh_basis(pilot, yaw):
    root = [3.0, -5.0, 4.0, yaw, 0.7]
    t = pilot.instance(root, 900, [3, -5, 3.8, 1.2, 1.6])["transform"]
    assert t["matrix"] is None and t["scale"] == [0.7] * 3
    assert t["position"] == [3, 904, 5]
    # GameMeshInstances.UeMatrix takes the mesh axes in X,Z,Y order.
    # Opening a right-handed ENU source as east, south, up flips the yaw.
    basis = Rotation.from_quat(t["rotation"]).as_matrix()
    axes = basis[[0, 2, 1]][:, [0, 2, 1]]
    assert np.linalg.det(axes) == pytest.approx(1)
    np.testing.assert_allclose(
        axes, Rotation.from_euler("z", -yaw).as_matrix(), atol=2e-6
    )


def test_browser_slope_sink_only_applied_once(pilot):
    row = [3, -5, 4, 1.44, 0.86, 2, 2**22, "bamboo", 0.3, 0.4]
    assert pilot.pose(row) == pytest.approx(
        [3, -5, 4 - 0.31 * 0.5 * 0.5, math.pi / 2, 0.5]
    )
    for i, value in ((4, -1), (5, 1), (6, 1.4), (7, "grass"), (8, 2)):
        bad = row.copy()
        bad[i] = value
        with pytest.raises(ValueError, match="addition"):
            pilot.pose(bad)


def test_shifted_or_oversized_satellite_rejected(pilot):
    root = [0.8, 0, 0, 0, 0.4]
    parent = [0, 0, -0.1, 1.4, 0.9]
    pilot.instance(root, 900, parent)
    for i, value in ((0, 0.9), (2, -0.11), (2, 0.2), (3, math.nan), (4, -1)):
        shifted = root.copy()
        shifted[i] = value
        with pytest.raises(ValueError, match="cylinder"):
            pilot.instance(shifted, 900, parent)


def test_replace_only_selected_full_roots(pilot):
    site = [3, 5, 6, 1.4, 1.41, 2, 42, 11280, 200]
    sites = {(3, 5): site}
    name = pilot.native._identity(site, pilot.native.PALETTE[2][0], True)[0]
    assert pilot.replacements([[3, 5], [1, 2]], sites, set(), 1) == [name]
    with pytest.raises(ValueError, match="inherited"):
        pilot.replacements([[3, 5]], sites, {name}, 1)
    with pytest.raises(ValueError, match="already in Full"):
        pilot.replacements([[3, 5], [3, 5]], sites, set(), 1)
    for i, value in ((5, 1), (7, 11400.01), (7, 11199.9)):
        wrong = site.copy()
        wrong[i] = value
        with pytest.raises(ValueError, match="Full root"):
            pilot.replacements([[3, 5]], {(3, 5): wrong}, set(), 1)


def test_invalid_size_or_stage_does_not_issue_receipt(pilot, tmp_path):
    manifest = tmp_path / "paths.json"
    with pytest.raises(ValueError, match="size"):
        pilot.receipt(manifest, 4)
    (tmp_path / "stage.json").write_text("{}")
    manifest.write_text(
        json.dumps(
            {
                "upstream": pilot.UPSTREAM,
                "prepared": str(tmp_path),
                "plant_plan": "missing",
            }
        )
    )
    with pytest.raises(ValueError, match="Changed B43"):
        pilot.receipt(manifest, 8)


def test_private_minami_selection_and_camera_coverage(pilot):
    folder = pilot.grove.BASE
    if not (folder / "bamboo-264.json").is_file():
        pytest.skip("Local review receipts absent")

    def read(n):
        return json.loads((folder / f"bamboo-{n}.json").read_bytes())

    full = read(264)
    assert len(full["remove_from_full"]) == 64
    assert len(full["instances"]) == 264
    assert full["instances_sha256"] == pilot.native.digest(full["instances"])
    assert (
        full["instances_sha256"]
        == "3797f77c7bd3c0eefced32b3a83f9761816bfe1fd7204f655ca5fa3e55d2c557"
    )
    assert all(11200 <= d <= 11400 for d in full["timed_m"][:113])
    for n in [3, 8]:
        selected = read(n)
        assert selected["remove_from_b43"] == []
        for key in ("instances", "remove_from_full"):
            assert selected[key] == [full[key][i] for i in pilot.PILOT[:n]]
    for cam in pilot.CAMERAS:
        forward = np.array(cam["forward"])
        right = np.cross(forward, [0, 0, 1])
        right /= np.linalg.norm(right)
        up = np.cross(right, forward)
        for obj in read(8)["instances"]:
            t = obj["transform"]
            x, h, y = t["position"]
            delta = (
                np.array([x, -y, h - full["origin"][2] + 0.86 * t["scale"][0]])
                - cam["eye"]
            )
            half_width = (delta @ forward) * math.tan(math.radians(81 / 2))
            assert (
                abs(delta @ right) < half_width
                and abs(delta @ up) < half_width * 9 / 16
            )


def test_private_builder_placement_parity(pilot):
    """Read-only upstream TRS and UeMatrix with the archived B43 placement."""
    folder = pilot.grove.BASE
    dll = Path(
        ".work/acr/ACRMapGenerator/builder/tools/acr-ref/bin/Release/net10.0/win-x64/acr-ref.dll"
    )
    if (
        not (folder / "bamboo-264.json").is_file()
        or not dll.is_file()
        or not shutil.which("pwsh")
    ):
        pytest.skip("Local pilot, PowerShell or pinned private builder absent")
    assert (
        pilot.sha(dll)
        == "32337870f1deadd2159022a61012c28f0ec29eceaea99f536f7641efbb678e00"
    )
    # B43 report placement (theta, cx, cz, tx, tz, dy, slack).
    # Exercise the original DLL in memory. No package or game provider.
    result = subprocess.run(
        [
            "pwsh",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            r"""
$ErrorActionPreference = 'Stop'
$dll = Get-Item '.work/acr/ACRMapGenerator/builder/tools/acr-ref/bin/Release/net10.0/win-x64/acr-ref.dll'
$assembly = [Reflection.Assembly]::LoadFrom($dll.FullName)
$g = $assembly.GetType('AcrRef.GameMeshInstances')
$pl = $assembly.GetType('AcrRef.StageBuild+Placement')
$p = [Activator]::CreateInstance($pl, [object[]]@(66.0,1739.49465517445,4228.43963219245,
    -645.485890775433,-111.610826821567,-479.452331542969,600.0,$null))
$trs = $assembly.GetType('AcrRef.ObjectColliders').GetMethod('Trs',[Reflection.BindingFlags]'Static,NonPublic')
$ue = $g.GetMethod('UeMatrix')
$fn = [Management.Automation.LanguagePrimitives]::ConvertTo(
    {param($v) $p.ToUe([double[]]@($v.X,$v.Y,$v.Z))},$ue.GetParameters()[1].ParameterType)
$doc = [System.Text.Json.Nodes.JsonNode]::Parse([Console]::In.ReadToEnd())
$matrices = foreach ($item in $doc['instances']) {
    $m = $trs.Invoke($null,(,$item['transform']))
    ,$ue.Invoke($null,[object[]]@($m,$fn))
}
ConvertTo-Json -InputObject $matrices -Depth 4 -Compress
""",
        ],
        input=(folder / "bamboo-264.json").read_bytes(),
        capture_output=True,
        check=True,
    )
    matrices = np.array(json.loads(result.stdout)).reshape(264, 4, 4)
    assert np.linalg.det(matrices).min() > 0
    old = json.loads((folder / "thicket2/instances.json").read_bytes())
    extra = json.loads((folder / "grove/grove.json").read_bytes())
    poses = old["positions"] + [
        pilot.pose(r) for r in extra["rows"] + extra["satellites"]
    ]
    points = np.array(
        [[0, 0, 0], [144, 0, 172], [-144, 0, 172], [0, 144, 172], [0, -144, 172]]
    )
    theta = math.radians(66)
    offset = np.array([1739.49465517445, 4228.43963219245, 0])
    translation = np.array([-645.485890775433, -111.610826821567, -479.452331542969])
    for m, (x, y, z, yaw, s) in zip(matrices, poses, strict=True):
        pivot = [x, -y, z + old["origin"][2]] - offset
        centre = Rotation.from_euler("z", -theta).apply(pivot) + translation
        expected = 100 * centre + s * Rotation.from_euler("z", -theta - yaw).apply(
            points
        )
        actual = points @ m[:3, :3] + m[3, :3]
        assert np.linalg.norm(actual - expected, axis=1).max() < 0.06
