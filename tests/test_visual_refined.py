"""Exercise refined relief on synthetic registered grids without source downloads."""

import hashlib
from types import SimpleNamespace

import numpy as np
import pytest
from scipy.spatial import Delaunay

from touge import horizon, satellite
from touge import visual_relief as relief

ORIGIN = np.array([3400.0, 2600.0])
NW = ORIGIN + [-192, 192]


@pytest.fixture
def terrain():
    x, y = np.mgrid[-192:193:96, -192:193:96]
    core = np.c_[x.ravel(), y.ravel(), np.zeros(x.size)]
    v, f = horizon._skirts(core, Delaunay(core[:, :2]).simplices, np.zeros(2), 192)
    spec = {
        "crs": "EPSG:6676",
        "west_m": 1920,
        "north_m": 768,
        "focus_en_m": (NW + [-1440, 384]).tolist(),
        "tiles": {"dem": "pin"},
    }
    return v.astype("<f4"), f.astype("<u4"), ORIGIN, spec


def flat(xy):
    return np.zeros(len(xy)), {"dem": "pin"}


def test_unchanged_profiles_and_no_refinement_for_flat_ground(terrain):
    assert relief.PROFILES[:3] == ("off", "lean", "balanced")
    lean, faces, info = relief.extend(*terrain, "lean", flat)
    balanced, dense, _ = relief.extend(*terrain, "balanced", flat)
    assert (len(lean), len(faces), len(balanced), len(dense)) == (
        1016,
        1917,
        3653,
        7087,
    )
    refined, triangles, meta = relief.extend(*terrain, "refined", flat)
    np.testing.assert_array_equal(lean, refined)
    np.testing.assert_array_equal(faces, triangles)
    assert meta == {**info, "profile": "refined"}
    assert meta["band"] == 448 / 2048


def test_two_western_crests_keep_true_heights_and_shared_edges(terrain):
    def sample(xy):
        # The first two peaks share a 288 m cell but occupy distinct 144 m cells.
        # A 15 m residual and a deep depression must not trigger insertion.
        peaks = {(48, -336): 32, (240, -336): 44, (144, 96): 15, (48, 144): -95}
        west_north = (xy - NW) * [-1, 1]
        return np.array([peaks.get(tuple(p), 0.0) for p in west_north]), {"dem": "pin"}

    lean, faces, _ = relief.extend(*terrain, "lean", sample)
    v, f, meta = relief.extend(*terrain, "refined", sample)
    assert len(v) == len(lean) + 2 and len(f) == len(faces) + 4
    np.testing.assert_array_equal(v[v[:, 2] > 0], [[-432, -144, 44], [-240, -144, 32]])
    assert meta["peak_enh_m"] == [2968, 2456, 44]
    np.testing.assert_array_equal(v[v[:, 2] <= 0], lean)
    np.testing.assert_array_equal(f[: meta["core_faces"]], faces[: meta["core_faces"]])
    edges = f[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
    pairs, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    assert counts.max() == 2 and np.all(v[pairs[counts == 1], 2] == -500)
    v2, f2, _ = relief.extend(*terrain, "refined", sample)
    np.testing.assert_array_equal(v, v2)
    np.testing.assert_array_equal(f, f2)


@pytest.mark.parametrize("error", ["Missing adaptive heights", "Unreviewed far relief"])
def test_unavailable_or_unpinned_adaptive_samples_fail(terrain, error):
    def sample(xy):
        if np.any(np.all(xy == NW + [-48, -336], axis=1)):
            if error.startswith("Missing"):
                return np.full(len(xy), np.nan), {"dem": "pin"}
            return np.zeros(len(xy)), {"other": "not pinned"}
        return flat(xy)

    with pytest.raises(ValueError, match=error):
        relief.extend(*terrain, "refined", sample)


@pytest.mark.parametrize(
    ("profile", "stale_pass"),
    [("lean", 0), ("balanced", 0), ("refined", 0), ("refined", 1), ("refined", 2)],
)
def test_shared_tile_pin_must_match_on_every_read(terrain, profile, stale_pass):
    # West, north and adaptive probes can sample the same DEM tile. A later
    # valid read must never conceal a stale digest from an earlier pass.
    calls = iter(range(3))

    def sample(xy):
        pin = "stale" if next(calls) == stale_pass else "pin"
        return np.zeros(len(xy)), {"dem": pin}

    with pytest.raises(ValueError, match="Unreviewed far relief"):
        relief.extend(*terrain, profile, sample)


def test_peak_budget_keeps_strongest_and_breaks_ties_in_grid_order():
    span = 384
    reach = np.array([18432, 18432])
    border = np.array([[0, -span], [0, reach[1]]])
    extra = np.array([[reach[0], -span], reach])

    def sample(xy):
        z = np.full(len(xy), 20.0)
        z[-1] = 50
        return z, {"dem": "pin"}

    args = (border, np.zeros(2), extra, np.zeros(2), ORIGIN, NW - ORIGIN, span)
    points, z, pins = relief._refine_west(*args, reach, sample)
    added = points[len(extra) :]
    assert len(added) == len(np.unique(added // 288, axis=0)) == 3800
    assert np.any(np.all(added == [48, -336], axis=1))
    np.testing.assert_array_equal(points[z.argmax()], reach - 48)
    assert z.max() == 50 and pins == {"dem": "pin"}
    with pytest.raises(ValueError, match="refinement window"):
        relief._refine_west(*args, reach * 2, sample)


@pytest.fixture
def imagery(terrain, tmp_path, monkeypatch):
    """An all-white TCI, snow in only one patch, and a registered B04 ramp."""

    def offline(*args):
        pytest.fail("Unexpected Sentinel request")

    monkeypatch.setattr(satellite, "_part", offline)
    monkeypatch.setattr(satellite, "_fetch", offline)
    monkeypatch.setattr(horizon, "regional_heights", lambda cache, xy: flat(xy))
    rgb = np.full((200, 300, 3), 255, "u1")
    classes = np.full((100, 150), 5, "u1")
    classes[36:52, 78:94] = 11
    scene = {
        "id": "S2A_T54STE_20230517T013459_L2A",
        "epsg": 32654,
        "time": "2023-05-17T01:37:27.351000Z",
        "bounds": [1000, 2000, 4000, 4000],
        "sha256": satellite._digest(rgb, classes),
    }
    stem = scene["id"] + "_32654_"
    np.savez(tmp_path / (stem + "1000_2000_4000_4000.npz"), rgb=rgb, scl=classes)
    dn = np.tile(np.linspace(4200, 9600, 32, dtype="<u2"), (32, 1))
    band = {
        **scene,
        "band": "B04",
        "pixel_m": 10,
        "bounds": [2560, 2960, 2880, 3280],
        "origin_en_m": [1000, 4000],
        "offset": -0.1,
        "scale": 0.0001,
        "sha256": hashlib.sha256(dn.tobytes()).hexdigest(),
    }
    base = SimpleNamespace(
        transform=SimpleNamespace(transform=lambda x, y, errcheck: (x, y)),
        rgb=np.zeros((2, 2, 3), "u1"),
        metadata={"scenes": [scene], "epsg": 32654, "bounds": [5000, 5000, 5020, 5020]},
    )
    spec = terrain[-1]
    spec.update(windows=[scene], snow_review_utm54n=band["bounds"], snow_band=band)
    return base, spec, tmp_path / (stem + "2560_2960_2880_3280_B04.npz"), dn


def test_only_refined_preparation_reads_snow_and_changes_outer_colour(
    terrain, imagery, tmp_path
):
    base, spec, path, dn = imagery
    texture = np.full((128, 128, 3), 105, "u1")

    def prepare(profile):
        return relief.prepare(
            *terrain[:3],
            texture,
            base,
            profile,
            spec,
            tmp_path,
            tmp_path,
            graded=True,
            core_tiles=spec["tiles"],
        )

    # Original calls still work without B04 metadata or a cached red band.
    band = spec.pop("snow_band")
    original = relief.Mosaic(base, spec, tmp_path)
    lean = prepare("lean")
    spec["snow_band"] = band
    balanced = prepare("balanced")
    assert not path.exists()
    np.testing.assert_array_equal(lean[3], balanced[3])
    assert (
        original.sources
        == lean[4]["satellite_windows"]
        == balanced[4]["satellite_windows"]
    )
    assert "snow_recovery" not in original.sources[0]["quality"]
    np.savez(path, dn=dn, origin_en_m=band["origin_en_m"], bounds=band["bounds"])
    refined = prepare("refined")
    for i in range(3):
        np.testing.assert_array_equal(refined[i], lean[i])
    record = refined[4]["satellite_windows"][0]
    recovery = record["quality"]["snow_recovery"]
    assert record["snow_cells"] == 16**2
    assert recovery["source"] == band
    assert recovery["comparison"]["white_pixels"] == 32**2
    assert np.any(refined[3] != lean[3])
    np.testing.assert_array_equal(refined[3][28:, 28:], lean[3][28:, 28:])
    corrected = relief.Mosaic(base, spec, tmp_path, recover_snow=True)
    outside = np.array([[2505, 3105], [2775, 2955]])
    np.testing.assert_array_equal(corrected(outside), original(outside))
    r = corrected(np.array([[2605, 3145], [2815, 3145]]))[:, 0]
    assert r[0] < r[1] < 212


@pytest.mark.parametrize("problem", ["absent", "shifted", "other", "duplicate"])
def test_unregistered_snow_source_stops_before_read(
    imagery, tmp_path, monkeypatch, problem
):
    base, spec, _, _ = imagery
    if problem == "absent":
        spec.pop("snow_band")
    elif problem == "shifted":
        spec["snow_band"]["bounds"] = [2580, 2960, 2900, 3280]
    elif problem == "other":
        spec["snow_band"]["id"] = "S2A_T54SUE_20230517T013459_L2A"
    else:
        spec["windows"] *= 2
    monkeypatch.setattr(
        satellite, "acquire", lambda *args: pytest.fail("Unexpected read")
    )
    with pytest.raises(ValueError, match="Unregistered snow band"):
        relief.Mosaic(base, spec, tmp_path, recover_snow=True)


def test_other_scene_cannot_supply_the_registered_snow(imagery, tmp_path, monkeypatch):
    base, spec, path, _ = imagery
    band = spec["snow_band"]
    matched = spec["windows"][0]
    other = {**matched, "id": "S2A_T54SUE_20230517T013459_L2A"}
    spec["windows"] = [other, matched]

    def acquire(scene, epsg, bounds, cache):
        rgb = np.full((200, 300, 3), 255, "u1")
        cells = np.full((100, 150), 5, "u1")
        if scene["id"] != band["id"]:
            cells[36:52, 78:94] = 11
        return rgb, cells

    monkeypatch.setattr(satellite, "acquire", acquire)
    with pytest.raises(ValueError, match="No classified snow"):
        relief.Mosaic(base, spec, tmp_path, recover_snow=True)
    assert not path.exists()
