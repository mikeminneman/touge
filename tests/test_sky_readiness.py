"""Public checks use synthetic material names, an eastbound road and local buffers."""

import json
import os
import shutil
import zlib
from hashlib import sha256

import numpy as np
import pytest

from integrations import sky_readiness as audit
from scripts import growth_view as view


def _road():
    t = np.array([-1.0, 0.0, 49.0, 50.0, 100.0, 109.0, 110.0])
    return np.column_stack((t, t, np.zeros((len(t), 2)), t, t))


def _row(x, name=view.MATS[0], north=2):
    return [
        f"p{x}",
        name,
        x,
        view.control.ORIGIN[2],
        -north,
        0,
        0,
        0,
        1,
        1,
        1,
        1,
        0.3,
        1,
        "grass",
        "synthetic",
    ]


def _deflate(folder, data):
    raw = zlib.compress(data)
    file = sha256(raw).hexdigest() + ".bin"
    (folder / file).write_bytes(raw)
    return {"file": file, "size": len(data), "bytes": len(raw), "compressed": True}


def test_kit_rejects_swapped_models_and_colour(tmp_path, monkeypatch):
    monkeypatch.setattr(view, "SITE", tmp_path)
    kit = {"maps": {}}
    pins = {}
    geometry = [
        [{"key": model, "level": n} for n in range(3)] for model in ("Tree", "Grass")
    ]
    for group in geometry:
        for level in group:
            key = f"{level['key']}/grass-{level['level']}.json"
            local = tmp_path / key
            local.parent.mkdir(exist_ok=True)
            local.write_bytes(json.dumps(level).encode())
            pins[key] = view.sha(local)
    for key in ("color", "spec", "normal"):
        kit["maps"][key] = _deflate(tmp_path, key.encode())
        pins[key + ".dds"] = sha256(key.encode()).hexdigest()
    manifest = tmp_path / "hashes.json"
    manifest.write_bytes(json.dumps(pins).encode())
    kit["lod"] = _deflate(tmp_path, json.dumps(geometry).encode())
    kit["sha256"] = view.sha(manifest)
    audit._check_kit(kit, tmp_path, kit["sha256"], ("Tree", "Grass"))
    with pytest.raises(ValueError, match="Model order"):
        audit._check_kit(kit, tmp_path, kit["sha256"], ("Grass", "Tree"))
    kit["maps"]["color"] = kit["maps"]["spec"]
    with pytest.raises(ValueError, match="kit map"):
        audit._check_kit(kit, tmp_path, kit["sha256"], ("Tree", "Grass"))


def test_strip_lattice_has_signed_sides_and_short_finish():
    path = audit.Corridor(_road(), 109)
    points = np.array(
        [
            (0, 35),
            (49, -35),
            (50, 2),
            (100, -2),
            (109, 1),
            (110, 1),
            (-1, 1),
            (50, 35.01),
        ]
    )
    keep, i, j = path.assign(points)
    assert keep.tolist() == [True] * 5 + [False] * 3
    assert i.tolist() == [0, 0, 1, 2, 2]
    assert j.tolist() == [0, 1, 0, 1, 0]
    poses = list(audit._poses(path, ()))
    assert [p["m"] for p in poses[:6]] == [25, 25, 75, 75, 104.5, 104.5]


def test_bad_guide_and_camera():
    road = _road()
    road[3, 4] = road[2, 4]
    with pytest.raises(ValueError, match="axis"):
        audit.Corridor(road, 109)
    axis = audit.Corridor(_road(), 109)
    with pytest.raises(ValueError, match="camera"):
        list(audit._poses(axis, [(0, 0, 0, float("nan"))]))


def test_whole_layer_identity_and_unsupported_model():
    layer = {"name": "sample", "sha256": "a", "tile_m": 384}
    counts = {"old": 4}
    tiers = {"sample": counts}

    def status(other, amounts):
        return audit.classify(other, amounts, [layer], tiers)

    assert status(layer, counts) == "same_v3_layer"
    with pytest.raises(ValueError, match="model counts"):
        status(layer, {"old": 3})
    assert status({**layer, "tile_m": 192}, counts) == "model_only"
    assert status({**layer, "cull_m": {"mat": [70, 105]}}, counts) == "unused_mat_cull"
    assert status({}, {view.MATS[1]: 2}) == "preview_mat"
    assert status({}, {view.MATS[1]: 2, "old": 1}) == "unverified"
    assert status({}, {"elsewhere": 1}) == "unverified"


def test_distance_check_does_not_mutate_selection(monkeypatch):
    def check(rows, models):
        assert "mat" not in rows[0]["cull_m"]
        assert rows[0]["cull_m"]["sward"] == [100, 150]
        return [{"metres": 384, "cull_cm": {"test": [10000, 15000]}}]

    monkeypatch.setattr(audit.foliage_native, "_layers", check)
    source = {"cull_m": {"mat": [70, 105], "sward": [100, 150]}}
    field = {"metres": 384, "cull_cm": {"test": [10000, 15000]}}
    audit._check_culls(source, field, {"test": 1}, "unused_mat_cull")
    assert source["cull_m"]["mat"] == [70, 105]
    field["cull_cm"]["test"][0] = 9999
    with pytest.raises(ValueError, match="distance"):
        audit._check_culls(source, field, {"test": 1}, "unused_mat_cull")


@pytest.mark.parametrize("fault", ["cell", "model", "fade", "order", "height", "seed"])
def test_replay_rejects_packet_change(fault):
    r = audit.Replay()
    rows = [_row(-0.1), _row(-2)]
    for item in rows:
        r.add(item, 0, 1)
    raw = bytearray(b"".join(view.encode_patch(item) for item in rows))
    key = (-1, 0, False)
    if fault == "cell":
        key = (0, 0, False)
    elif fault == "order":
        raw = raw[36:] + raw[:36]
    else:
        raw[{"model": 30, "fade": 31, "height": 28, "seed": 32}[fault]] ^= 4
    with pytest.raises(ValueError, match="Viewer"):
        r.check(key, raw)


def test_proposal_assigns_each_root_once(tmp_path, monkeypatch):
    monkeypatch.setattr(view, "SITE", tmp_path)
    axis = audit.Corridor(_road(), 109)
    replay = audit.Replay()
    items = [_row(0), _row(50, view.MODELS[0]), _row(100, view.MODELS[0], north=39)]
    for i, item in enumerate(items):
        replay.add(item, 0, int(i > 0))
    packed = b"".join(view.encode_patch(i) for i in items)
    row = {**_deflate(tmp_path, packed), "xy": [0, 0], "n": 3, "trees": False}
    expected = np.zeros((3, 2, 3), int)
    expected[:2, 0, 0] = 1
    field = {"cells": [row], "total": 3, "density": expected.tolist()}
    counts, status, totals = audit._count(
        axis, field, replay, [{"status": "preview_mat"}, {"status": "same_v3_layer"}]
    )
    assert totals["outside_corridor"] == 1
    zero = np.zeros_like(counts)
    sectors = list(audit._sector_rows(axis, zero, counts, zero, status))
    assert sectors[0]["preview_mat"] == sectors[0]["skirt"] == 1
    assert sectors[2]["same_v3_layer"] == sectors[2]["without_mats"] == 1
    assert sectors[-1]["end_m"] == 109
    assert len(audit._csv(sectors).splitlines()) == 7
    with pytest.raises(ValueError, match="Histogram"):
        audit._count(axis, {**field, "total": 2})
    with pytest.raises(ValueError, match="Invalid cell"):
        audit._count(axis, {**field, "cells": [row, row]})
    (tmp_path / row["file"]).write_bytes(b"bad")
    with pytest.raises(ValueError, match="Changed"):
        audit._count(axis, field)


def test_climate_donor_guard():
    spec = {
        "Id": "X",
        "Location": {"Template": "example"},
        "Track": {"Template": "WalesS4HafrenSouth"},
        "Variants": [{"Template": "WelesS4HafrenSouthFullForward"}],
        "Sky": {
            "Latitude": 35,
            "Longitude": 139,
            "TimeZone": 9,
            "Year": 2025,
            "Month": 7,
            "Day": 15,
        },
    }
    raw = audit._weather_templates(spec)
    assert raw["explicit_region"] is None and raw["runtime_verified"] is False
    for changes in (
        {"Weather": "Greece"},
        {"Variants": []},
        {"Track": {"Template": "New"}},
    ):
        with pytest.raises(ValueError, match="inference"):
            audit._weather_templates({**spec, **changes})


@pytest.mark.skipif(
    not shutil.which("node"), reason="Needs Node for offline driver projection"
)
def test_javascript_selection_no_browser(tmp_path, monkeypatch):
    monkeypatch.setattr(view, "SITE", tmp_path)
    # Match the decoder's sample count with a synthetic, uncurved eastbound route.
    t = np.arange(-100, 17391, dtype="<f8")
    path = np.column_stack((t, t, np.zeros((len(t), 2)), t, t))
    rows = [
        _row(8),
        _row(30, view.MATS[1]),
        _row(70, view.MATS[2]),
        _row(12, view.MODELS[0]),
        _row(125),
        _row(10, north=100),
    ]
    cell = {
        **_deflate(tmp_path, b"".join(view.encode_patch(r) for r in rows)),
        "xy": [0, 0],
        "trees": False,
        "n": len(rows),
        "reach": 105,
    }
    fake = {k: {"lods": [{"triangles": n} for n in (30, 20, 10)]} for k in view.MATS}
    monkeypatch.setattr(audit.mat, "measurements", lambda: fake)
    meta = {
        "models": list(view.TEMPLATES),
        "drive": _deflate(tmp_path, path.tobytes()),
        "proposal": {"cells": [cell], "ranges": [[70, 105]]},
    }
    pose = {"m": 0, "yaw": 0, "pitch": 0, "height": 1.4, "lateral": 0, "fov": 90}
    fwd, back = audit._cameras(meta, [pose, {**pose, "yaw": 180}])
    assert fwd["main"] == 4 and fwd["without_mats"] == 1
    assert [
        fwd[k] for k in ("skirt", "leaf", "straw", "mat_lod0", "mat_lod1", "mat_lod2")
    ] == [1] * 6
    assert fwd["mat_triangles"] == 60
    assert back["main"] == back["mat_triangles"] == 0
    (tmp_path / cell["file"]).write_bytes(b"bad")
    with pytest.raises(ValueError, match="Packet drift"):
        list(audit._cameras(meta, [pose]))


@pytest.mark.skipif(
    os.environ.get("TOUGE_READINESS_REPLAY") != "1", reason="Full private replay"
)
def test_registered_replay():
    r, sections, cameras = audit.build()
    assert len(sections) == 544 and len(cameras) == 544 + len(audit.WITNESSES)
    assert r["strict_status"] == {
        "same_v3_layer": 142308,
        "model_only": 349766,
        "unused_mat_cull": 8287,
        "preview_mat": 715672,
        "unverified": 0,
    }
    assert r["v9_native"]["unproven_models"] == sorted(view.MATS)
    assert r["weather"]["runtime_verified"] is False
    assert r["v9_native"]["performance"] is None
    for name, key in (
        ("parent", "parent"),
        ("proposal", "main"),
        ("habitat_separate", "optional_only"),
    ):
        assert (
            sum(row[key] for row in sections) + r[name]["outside_corridor"]
            == r[name]["total"]
        )
    assert all(
        row["without_mats"] + row["skirt"] + row["leaf"] + row["straw"] == row["main"]
        for row in sections + cameras
    )
    p = next(row for row in cameras if row["m"] == 450 and row["yaw"] == -31)
    assert (p["main"], p["without_mats"], p["mat_triangles"]) == (8888, 1802, 70908)
    assert (
        sha256(audit._csv(sections)).hexdigest()
        == "62960842d493520f8a82a5673f16d19cd7fd865488b3cf85a0abafd93f91a116"
    )
    assert (
        sha256(audit._csv(cameras)).hexdigest()
        == "498c2401208b2b71e7bbf5e1aaa3baa67617ea57b28a11ce68292e28ab084a41"
    )
    meta = audit._read(view.SITE / "index.json", audit.preview.INDEX)
    result = audit._project(meta, cameras, audit.CAMERA_SETUP + GAP_TEST)
    assert result == {"poses": 556, "memberships": 14584829, "other_tuft_views": 546}


# Exercise actual CPU draw bins separately from the ledger's per-root prediction.
# Use the same key across both changes, even though the renderer also varies it.
GAP_TEST = r"""
import assert from 'node:assert/strict';
import {makeBins} from './site/growth-plants.mjs';
import {packInfo, rootBounds, sideDistance} from './site/growth-model.mjs';
import {tuftGather, tuftProfiles} from './site/sky-tufts.mjs';
const tiles = cells.map(record=>{
  const data=roots(packet(record),record,1,true,ranges,true);
  return {record,data,bounds:rootBounds(data),box:packInfo(record)};
});
const camera=makeBins(ranges), shadow=makeBins(ranges);
const fans=tuftProfiles.map(()=>({count:0,data:new Float32Array(0),version:0}));
const stats={poses:views.length,memberships:0,other_tuft_views:0};

function fingerprint(bins,keepAll){
  const hash=createHash('sha256');
  for(const [i,bin] of bins.entries()){
    if(!keepAll && i>=42 && i<=50)continue;
    hash.update(i+'-'+bin.count+'#');
    hash.update(new Uint8Array(bin.data.buffer,0,64*bin.count));
  }
  return hash.digest('hex');
}
function inspect(view,active,group,cast,key){
  const {gather,bins}=group;
  const draw=omit=>gather(view,active,cast,true,key,null,omit);
  function tuftCounts(){
    return tuftProfiles.map((profile,i)=>{
      tuftGather(view,bins,fans[i],profile);
      return fans[i].count;
    });
  }
  const count=draw(false), full=fingerprint(bins,true), keep=fingerprint(bins,false);
  const initial=cast?null:tuftCounts();
  let omitted=0;
  for(const [i,bin] of bins.entries()){
    const hidden=i>=42 && i<=50;
    if(hidden)omitted+=bin.count;
    for(let j=0;j<bin.count;j++){
      const source=bin.data[j*16+13];
      assert.equal(source>=26&&source<=28,hidden);
    }
  }
  if(!cast){
    assert.equal(count,poses[key].main);
    assert.equal(count-omitted,poses[key].without_mats);
  }
  assert.equal(draw(true),count-omitted);
  assert.equal(draw(true),count-omitted);
  assert.ok(bins.slice(42,51).every(bin=>!bin.count));
  assert.equal(fingerprint(bins,false),keep);
  if(!cast){
    assert.deepEqual(tuftCounts(),initial.map((n,i)=>tuftProfiles[i][0]>=26?0:n));
    if(initial.some((n,i)=>n && tuftProfiles[i][0]<26))stats.other_tuft_views++;
  }
  assert.equal(draw(false),count);
  assert.equal(fingerprint(bins,true),full);
  if(!cast)assert.deepEqual(tuftCounts(),initial);
  stats.memberships+=count;
}
for(const [i,view] of views.entries()){
  const active=tiles.filter(tile=>{
    tile.dist=sideDistance(view.eye[0],view.eye[1],tile.box);
    return tile.dist<=Math.max(tile.record.reach,170);
  });
  inspect(view,active,camera,false,i);
  inspect(view,active,shadow,true,i);
}
process.stdout.write(JSON.stringify(stats));
"""
