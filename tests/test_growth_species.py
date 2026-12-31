"""Coverage, limits and registration for the original eleven bindings."""

import json
from dataclasses import fields
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def gs(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import growth_species

    return growth_species


def test_legend_and_roles(gs):
    groups = gs.habitat_groups(
        ["ハコネダケ群落", 250200, "wood", "managed", "city", "190000"]
    )
    assert list(groups) == ["bamboo", "grass", "wood", "managed", "unknown", "scrub"]
    c = gs.select_many(100, 400, 10, groups, layer="middle", height_m=1.5)
    assert c.inferred.tolist() == [False, False, False, True, True, False]
    assert (c.visible_m[c.inferred] <= 0.321).all()
    assert not np.any(c.role[[0, 2, 3, 4]] == "plume")
    assert gs.select_many([], [], 10, "wood").key.size == 0


def test_vector_permutation_tiles_scalar(gs):
    rng = np.random.default_rng(435)
    a = rng.uniform(-9300, 9300, size=(2, 1200))
    d = rng.uniform(0.1, 24, size=a.shape[1])
    l = rng.choice(gs.LAYERS, len(d))
    g = rng.choice(list(gs.HABITATS), len(d))
    target = rng.uniform(0.12, 2.2, size=len(d))
    light = rng.random(len(d))

    def batch(ix):
        return gs.select_many(
            *a[:, ix],
            d[ix],
            g[ix],
            layer=l[ix],
            height_m=target[ix],
            exposure=light[ix],
            seed=-44,
        )

    full = batch(slice(None))
    for ix in np.array_split(rng.permutation(len(d)), 7):
        subset = batch(ix)
        for f in fields(full):
            np.testing.assert_array_equal(
                getattr(full, f.name)[ix], getattr(subset, f.name)
            )
    one = gs.select(
        *a[:, 0],
        d[0],
        g[0],
        layer=l[0],
        height_m=target[0],
        exposure=light[0],
        seed=-44,
    )
    assert all(getattr(one, f.name) == getattr(full, f.name)[0] for f in fields(one))


def test_height_and_templates(gs):
    rng = np.random.default_rng(700)
    n = 100_000
    x, y = rng.uniform(-7000, 7000, size=(2, n))
    l = rng.choice(gs.LAYERS, n)
    d = rng.uniform(0.8, 18, n)
    g = rng.choice(["grass", "250105", "mixed", "wood", "scrub"], n)
    c = gs.select_many(
        x, y, d, g, layer=l, height_m=rng.uniform(0.1, 2, n), exposure=rng.random(n)
    )
    assert set(c.key.tolist()) == set(gs.PALETTE)
    assert np.all(c.scale_xy > 0) and np.all(c.scale_z > 0)
    assert np.all(c.scale_xy[c.native] == c.scale_z[c.native])
    assert np.all((c.yaw_rad >= 0) & (c.yaw_rad < 2 * np.pi))
    assert set(c.key[l == "mow"].tolist()) == {gs.COVER}
    assert np.max(c.height_m[l == "mow"]) + 0.015 < 0.18
    assert np.all(c.visible_m[l == "cut"] <= 0.32001)
    assert np.all((d[c.role == "plume"] > 5.4) & (l[c.role == "plume"] == "middle"))
    for key, spec in gs.PALETTE.items():
        mask = c.key == key
        np.testing.assert_allclose(c.radius_m[mask], c.scale_xy[mask] * spec.radius_m)
        np.testing.assert_allclose(c.height_m[mask], c.scale_z[mask] * spec.height_m)
        np.testing.assert_allclose(c.bottom_m[mask], c.scale_z[mask] * spec.bottom_m)
        np.testing.assert_allclose(
            c.visible_m[mask],
            np.minimum(c.visible_m[mask], c.height_m[mask] - spec.sink_m),
        )


def test_stands_vary_by_distance_and_light(gs):
    x = np.arange(-1200, 1200, 0.35)
    y = np.sin(x / 31) * 9
    c = gs.select_many(x, y, 12, "grass", layer="middle")
    assert np.corrcoef(c.visible_m[1:], c.visible_m[:-1])[0, 1] > 0.86
    assert abs(np.corrcoef(c.visible_m[151:], c.visible_m[:-151])[0, 1]) < 0.25
    assert np.ptp(c.visible_m) > 0.65
    for kwargs in [{"season": 0}, {"shade": 1}, {"exposure": 0.1}]:
        leaf = gs.select_many(x, y, 12, "grass", layer="middle", **kwargs)
        assert "plume" not in leaf.role
        np.testing.assert_array_equal(leaf.yaw_rad, c.yaw_rad)
    target = gs.select_many(x, y, 10, "bamboo", layer="middle", height_m=1.4)
    np.testing.assert_allclose(target.visible_m, 1.4)
    assert "plume" not in target.role


@pytest.mark.parametrize(
    "kwargs",
    [
        {"layer": "trees"},
        {"height_m": np.nan},
        {"exposure": 1.2},
        {"shade": -0.1},
        {"season": np.inf},
    ],
)
def test_invalid(gs, kwargs):
    with pytest.raises(ValueError):
        gs.select(0, 0, 8, "wood", **kwargs)
    with pytest.raises(TypeError):
        gs.select(0, 0, 8, "wood", seed=3.5)


PROBE = Path(".work/skyline/foliage-native/probe/bounds.json")
ASSETS = Path(".work/reviews/brush/sward/v1/assets/hashes.json")


@pytest.mark.skipif(not PROBE.exists(), reason="local binding receipt")
def test_measured_boxes(gs):
    data = json.loads(PROBE.read_bytes())
    for key, s in gs.PALETTE.items():
        row = data[key]
        assert row["instanced"] and row["path"] == s.mesh
        assert tuple(v["triangles"] for v in row["lods"]) == s.triangles
        o, e = np.asarray(row["origin_m"]), np.asarray(row["extent_m"])
        assert s.height_m + 1e-9 >= o[1] + e[1] and s.bottom_m - 1e-9 <= o[1] - e[1]
        half = (abs(o) + e)[[0, 2]]
        assert np.all(half <= s.half_xy_m)
        if s.native:
            assert s.radius_m >= np.linalg.norm(half)


@pytest.mark.skipif(not ASSETS.exists(), reason="local authoring kit")
def test_all_lods_and_alpha(gs):
    from integrations import sward_field as sf

    models, tops = sf.load_models()
    tops["Cover"] = sf.height.heights(
        models["Cover"][0], sf.ROOT / "Nagao/studio/Study/long_color.png"
    )
    for name, levels in models.items():
        s = gs.PALETTE["touge_susuki_" + name.lower()]
        xyz = np.vstack([m["pos"] for m in levels]) / 100.0
        assert np.linalg.norm(xyz[:, :2], axis=1).max() <= s.radius_m
        assert s.bottom_m <= xyz[:, 2].min() <= xyz[:, 2].max() <= s.height_m
        np.testing.assert_allclose(
            [s.leaf_m, s.visible_m], [tops[name][0], max(tops[name])], atol=1e-7
        )
