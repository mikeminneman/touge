"""The optional viewer trees need no private stage build for the mesh tests."""

import json
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial import ConvexHull


@pytest.fixture(scope="module")
def lab():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
        from integrations import sky_canopy as art
        from integrations import sky_canopy_fine as fine
        from integrations import sky_canopy_guard as guard
        from integrations import sky_canopy_transition as handoff

        yield art, fine, guard, handoff


@pytest.fixture(scope="module")
def trial(lab):
    art, fine, _, _ = lab
    base = np.full((1536, 1536, 4), 87, dtype="u1")
    near, atlas = fine.kit(base)
    return art.meshes(), near, base, atlas


def test_bases_and_scale(lab, trial):
    art = lab[0]
    for option, cost in zip(
        trial[:2],
        [[1214, 1218, 912, 912, 1206, 1210], [1102, 1106, 848, 848, 1094, 1098]],
        strict=True,
    ):
        stats = [art.validate(s, *m) for s, m in zip(art.SHAPES, option, strict=True)]
        assert [m["control"] for m in stats] == [926, 930, 722, 722, 1000, 1004]
        assert [m["canopy"] for m in stats] == cost
        assert all(0.7 < m["radius"] <= 1 and 0.75 < m["height"] <= 1 for m in stats)


def test_branchlets_do_not_overwrite_bark_or_bushes(lab, trial):
    art, fine = lab[:2]
    base, atlas = trial[2:]
    assert np.all(base == 87)
    assert np.all(atlas[:, 1152:] == 87) and np.all(atlas[1152:] == 87)
    leaves = atlas[:1152, :1152]
    assert art.kit.sha(leaves.tobytes()) == fine.LEAVES
    for tile in (
        leaves.reshape(3, 384, 3, 384, 4)
        .transpose(0, 2, 1, 3, 4)
        .reshape(9, 384, 384, 4)
    ):
        alpha = tile[:, :, 3]
        assert not (
            alpha[:5].any()
            or alpha[-5:].any()
            or alpha[:, :5].any()
            or alpha[:, -5:].any()
        )
        assert 0.05 < np.mean(alpha >= 86) < 0.6
    with pytest.raises(ValueError, match="RGBA"):
        fine.kit(atlas[:1152])


@pytest.mark.parametrize(
    ("field", "idx", "bad", "reason"),
    [
        ("vertices", 2, 0.2, "tree base"),
        ("vertices", -6, 1.001, "admitted volume"),
        ("vertices", -4, -0.001, "admitted volume"),
        ("vertices", -3, -0.1, "Atlas crossing"),
        ("vertices", -1, float("nan"), "topology"),
        ("indices", -1, 1, "topology"),
        ("indices", -1, 1.5, "integer face"),
        ("indices", -1, 999999, "topology"),
    ],
)
def test_unregistered_geometry_fails(lab, trial, field, idx, bad, reason):
    ref, example = trial[1][4]
    candidate = {**example, field: example[field].copy()}
    candidate[field][idx] = bad
    with pytest.raises(ValueError, match=reason):
        lab[0].validate(21, ref, candidate)


def test_wrong_leaf_or_bark_family_fails(lab, trial):
    ref, example = trial[1][4]
    for bark in [True, False]:
        v = np.asarray(example["vertices"]).reshape(-1, 6).copy()
        take = (np.arange(len(v)) > 95) & ((v[:, 4] >= 0.75) == bark)
        assert take.any()
        v[take, 3 if bark else 4] -= 0.25
        with pytest.raises(ValueError, match="atlas family"):
            lab[0].validate(21, ref, {**example, "vertices": v.ravel()})


def test_indices_fail_closed(lab):
    js = """
import {canopyIndex as old} from "./site/sky-canopy.mjs";
import {canopyFine as mesh,canopyFineIndex as fine} from "./site/sky-canopy-fine.mjs";
import assert from "node:assert/strict";
const f="0030585e6096ef7dd0e57b2693deb3277162847fdbedfc16ee1d12f541be44c6.bin";
for(const [file,r] of [
 ["807f793b5ecdf063ba32e95c562fb52c37e96df003ab3a41afc6e02559c0c3de.bin",1],
 ["bda5d429e5b4fd0236cdfd79cc35fd2d8946f520b26ba17bad8c5891dfc5d61b.bin",33]]){
  assert.equal(old(66,file,r),5);
  assert.equal(fine(66,file,r),-1);
}
for(const pick of [old,fine]){
  for(const n of [-1,1.5,6,8,9,13])assert.equal(pick(51,f,n),-1);
  assert.equal(pick(51,"missing.bin",0),-1);
  for(let b=0;b<87;b++)assert.equal(pick(b,f,0),b>=51&&b<=66&&b%3===0?b/3-17:-1);
}
for(const s of [16,23,19.5])assert.throws(()=>mesh(s),RangeError);
console.log(true);
"""
    assert json.loads(lab[0].node(js))


def test_holds_are_local_to_packet(lab):
    ledger = lab[2].manifest
    packets = [("parent", {"file": "b", "n": 2}), ("proposal", {"file": "a", "n": 3})]
    keep = np.array([True, False, False, True, True])
    assert ledger(packets, keep) == [["a", 3, [1, 2]], ["b", 2, [0]]]
    with pytest.raises(ValueError, match="Duplicate"):
        ledger(packets + packets, np.tile(keep, 2))
    with pytest.raises(ValueError, match="Incomplete"):
        ledger(packets, keep[:3])
    with pytest.raises(ValueError, match="boolean"):
        ledger(packets, keep.astype(int))


def test_hull_guard_includes_parallel_grazing_but_excludes_extensions(lab):
    faces = ConvexHull(
        np.array(np.meshgrid([-1, 1], [-1, 1], [0, 1])).reshape(3, -1).T
    ).equations
    root = np.array([101, -49, 740])
    lines = (
        np.array(
            [
                [[-5, 2.25, 2], [5, 2.25, 2]],
                [[-5, 2.26, 2], [5, 2.26, 2]],
                [[0, 0, 4.25], [0, 1, 4.25]],
                [[0, 0, 4.26], [0, 1, 4.26]],
                [[-5, 0, 2], [-2.3, 0, 2]],
                [[0, 0, 2], [0, 0, 2]],
            ]
        )
        + root
    )
    expected = [True, False, True, False, False, True]
    for order in [lines, lines[:, ::-1]]:
        assert lab[2].clip(order, root, 2, 4, 0, faces).tolist() == expected


def test_handoff_comparisons_match(lab):
    metrics = lab[3].metrics
    first = [17, 30, 0, 100, 90, 90]
    second = [17, 30, 1, 90, 90, 90]
    result = metrics([first, second])
    assert result["mean_iou"] == [0.9, 1.0]
    assert result["mean_changed_pixels"] == [10.0, 0.0]
    for bad in (
        [18, 30, 1, 90, 90, 90],
        [17, 35, 1, 90, 90, 90],
        [17, 30, 1, 50, 90, 90],
    ):
        with pytest.raises(ValueError):
            metrics([first, bad])


def test_taper_remains_inside_stock_hull(lab):
    from integrations import sky_canopy_taper as taper

    pairs, rows = taper.kit()
    assert all(v["max_escape"] < 1e-7 and v["control"] == v["canopy"] for v in rows)
    old, model = pairs[0]
    vertex = np.asarray(model["vertices"]).reshape(-1, 6)
    mark = np.flatnonzero(vertex[:, 4] < 0.75)[-1]
    vertex[mark, :3] = [0.96, 0.0, 0.99]
    with pytest.raises(ValueError, match="hull"):
        taper.check(17, old, {**model, "vertices": vertex.ravel()})


@pytest.fixture(scope="module")
def ranges(lab):
    raw = lab[0].node("""
import {crown} from "./site/growth-crown.mjs";
import {canopyTrim,canopyTrimIndex} from "./site/sky-canopy-trim.mjs";
import {canopyFine} from "./site/sky-canopy-fine.mjs";
import assert from "node:assert/strict";
const f="0030585e6096ef7dd0e57b2693deb3277162847fdbedfc16ee1d12f541be44c6.bin";
for(let i=0;i<99;i++){
  const target=i>=51&&i<=68?Math.floor((i-51)/3)+6*(i%3):-1;
  assert.equal(canopyTrimIndex(i,f,0),target);
  assert.equal(canopyTrimIndex(i,f,8),-1);
  assert.equal(canopyTrimIndex(i,"unknown",0),-1);
  assert.equal(canopyTrimIndex(i,"807f793b5ecdf063ba32e95c562fb52c37e96df003ab3a41afc6e02559c0c3de.bin",1),-1);
}
for(const [s,l] of [[16,1],[23,0],[21,-1],[22,3],[17,1.5]]){
  assert.throws(()=>canopyTrim(s,l),RangeError);
}
console.log(JSON.stringify([17,18,19,20,21,22].map(s=>{
 assert.deepEqual(canopyTrim(s),canopyFine(s));
 return [1,2].map(l=>[crown(s,l),canopyTrim(s,l)]);
})));
""")
    return json.loads(raw)


def test_same_roots_fewer_faces_and_reused_branchlets(lab, trial, ranges):
    from integrations import sky_canopy_range as check

    for i, (middle, far) in enumerate(ranges):
        for level, pair in enumerate((middle, far), 1):
            stats = check.check(i + 17, level, *pair, trial[1][i][1])
            if level == 1:
                assert stats["triangles"] == ([154, 76] if i in (2, 3) else [130, 72])
            else:
                assert stats["triangles"] == ([34, 34] if i in (2, 3) else [30, 30])
        a = lab[0].arrays(middle[1])[0][12:]
        b = lab[0].arrays(far[1])[0][8:]
        assert np.array_equal(a[: len(b)], b)


@pytest.mark.parametrize(
    ("offset", "message"), [(0, "trunk"), (48, "hull"), (52, "distance tile")]
)
def test_unregistered_distant_edits_rejected(lab, trial, ranges, offset, message):
    from integrations import sky_canopy_range as check

    old, model = ranges[1][1]
    v = model["vertices"].copy()
    v[offset] = 1.2
    with pytest.raises(ValueError, match=message):
        check.check(18, 2, old, {**model, "vertices": v}, trial[1][1][1])
