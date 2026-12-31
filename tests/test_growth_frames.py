"""Public synthetic fixtures for the local camera-pair diagnostic."""

import base64
import io
import json

import numpy as np
import pytest
from PIL import Image

from scripts import growth_frames as frames

BOX = [(5, 5), (45, 5), (45, 45), (5, 45)]
ANCHOR = (460, 240, 565, 350)


def _capture():
    data = np.zeros((554, 982, 3), np.float32)
    data[517:529, 35:52] = 200
    data[260:330, 500:530] = 200
    return data


def test_regions_exclude_hud_and_keep_context():
    assert set(frames.REGIONS) == set(range(len(frames.SHOTS))) == set(range(18))
    count = 0
    for areas in frames.REGIONS.values():
        for _, kind, points in areas:
            assert kind in {"ground", "hold", "contact", "lip"}
            region, mask = frames.polygon(points, (554, 982))
            if kind == "ground":
                y, x = np.nonzero(mask)
                y += region[0].start
                x += region[1].start
                assert not np.any((x < 250) & (y > 505))
                assert not np.any((x < 118) & (y < 44))
                assert not np.any((x > 370) & (x < 614) & (y < 52))
                assert not np.any((x > 650) & (y > 499))
                count += 1
    assert count == 18


def test_polygon_orientation_and_limits():
    region, mask = frames.polygon(BOX, (50, 50))
    assert region == (slice(5, 45), slice(5, 45))
    assert mask.all() and mask.size == 1600
    assert np.array_equal(mask, frames.polygon(BOX[::-1], (50, 50))[1])
    for points in ([], [1, 2, 3], BOX[:2], BOX + [(51, 30)], [(0, 1), (3, 1), (3, 4)]):
        with pytest.raises(ValueError):
            frames.polygon(points, (50, 50))


def test_metrics_no_change_preserves_clearance():
    a = np.zeros((50, 50, 3), np.float32)
    b = a.copy()
    b[:5, :] = 255
    same = frames.metrics(a, b, BOX)
    assert same["pixels"] == 1600
    assert same["changed_pct"] == [0, 0, 0]
    assert same["dominant_pct"] is None and same["components16"] == 0
    assert same["circle"][2] == 20
    assert same["edge_p90"] == [0, 0]


def test_shadow_and_colour_are_separate_diagnostics():
    a = np.full((50, 50, 3), 250, dtype=np.uint8)
    dimmer = frames.metrics(a, a - 14, BOX)
    assert dimmer["changed_pct"] == [100, 100, 0]
    assert dimmer["green_shift"] == 0 and dimmer["lightness_shift"] == -14
    assert dimmer["circle"][2] == 0 and dimmer["dominant_pct"] == 100
    green = frames.metrics(a, a - np.array([20, 0, 20]), BOX)
    assert green["green_shift"] == 20 and green["lightness_shift"] < 0


def test_distinct_islands_and_diagonal_touch():
    a = np.zeros((50, 50, 3), np.float32)
    b = a.copy()
    b[8:20, 8:20] = 150
    b[30:42, 30:42] = 150
    out = frames.metrics(a, b, BOX)
    assert out["components16"] == 2 and out["dominant_pct"] == 50
    assert out["edge_p90"][1] > out["edge_p90"][0]
    mask = np.zeros((20, 20), bool)
    mask[:4, :4] = True
    mask[4:8, 4:8] = True
    mask[16:19, 16:19] = True
    assert frames._component(mask) == (1, 32)


def test_rejects_shifted_camera_and_missing_markers():
    a = _capture()
    assert frames.registration(a, a, ANCHOR) == [0, 0]
    for start, end in ((260, 330), (517, 529)):
        b = a.copy()
        b[start:end] = np.roll(b[start:end], 4, axis=1)
        with pytest.raises(ValueError, match="Camera or crop"):
            frames.registration(a, b, ANCHOR)
    with pytest.raises(ValueError, match="Missing visible"):
        frames.registration(a * 0, a * 0, ANCHOR)


@pytest.mark.parametrize("fmt,size", [("PNG", (982, 554)), ("JPEG", (981, 554))])
def test_rejects_wrong_capture_format_or_size(fmt, size):
    f = io.BytesIO()
    Image.new("RGB", size).save(f, fmt)
    with pytest.raises(ValueError, match="982"):
        frames.decode(f.getvalue())


def test_capture_rejects_stale_index_and_changed_baseline(tmp_path, monkeypatch):
    meta = {
        "frame": frames.FRAME,
        "mesh": frames.MESH,
        "release": "4.201",
        "id": "0" * 16,
        "ticket": "a" * 64,
    }
    data = json.dumps(meta).encode()
    path = tmp_path / "index.json"
    path.write_bytes(data)
    with pytest.raises(ValueError, match="Unexpected capture index"):
        frames.capture(tmp_path, "bad")
    monkeypatch.setattr(frames, "SHOTS", frames.SHOTS[:1])
    for side in ("before", "after"):
        (tmp_path / f"{side}0.jpg").write_bytes(side.encode())
    pin = frames.digest(data)
    source, _ = frames.capture(tmp_path, pin)
    monkeypatch.setattr(frames, "V4_INDEX", pin)
    monkeypatch.setattr(frames, "V4_HASHES", source["sets"])
    (tmp_path / "after0.jpg").write_bytes(b"different")
    with pytest.raises(ValueError, match="V4 capture changed"):
        frames.capture(tmp_path, pin)
    bad = json.dumps({**meta, "mesh": "wrong"}).encode()
    path.write_bytes(bad)
    with pytest.raises(ValueError, match="Unexpected stage registration"):
        frames.capture(tmp_path, frames.digest(bad))


def test_pairing_uses_same_polygons_and_separate_control_check(monkeypatch):
    monkeypatch.setattr(frames, "SHOTS", (("View", 0, 1, 2, ANCHOR, "tag", "note"),))
    monkeypatch.setattr(
        frames, "REGIONS", {0: [("Ground", "ground", BOX), ("Rock", "hold", BOX)]}
    )
    base = _capture()

    def capture(path, pin, habitat_sha=None):
        offset = 15 if path.name == "v5" else 0
        return {"sets": {"after": "other"}}, {
            "before": [base + offset],
            "after": [base + offset + 20],
            "habitat": [base + offset + 33],
        }

    monkeypatch.setattr(frames, "capture", capture)
    monkeypatch.setattr(frames, "decode", lambda raw: raw)
    info, _ = frames.compare("v5", "b" * 64)
    view = info["views"][0]
    assert view["next_note"] is None
    assert view["results"]["between"][0]["lightness_shift"] == 15
    assert view["results"]["control"][0]["lightness_shift"] == 15
    assert view["results"]["v5"][0]["lightness_shift"] == 20
    assert all(pair[1] is None for pair in view["results"].values())
    study, _ = frames.compare("v5", "b" * 64, "c" * 64)
    checks = study["views"][0]
    assert checks["habitat_note"] is None
    assert checks["results"]["habitat"][0]["lightness_shift"] == 13
    assert checks["habitat_scene"]["changed"] == 982 * 440
    assert not checks["same_control"]
    assert checks["control_scene"]["peak"] == 15
    with pytest.raises(ValueError, match="habitat pin"):
        frames.compare("v4", None, "c" * 64)
    with pytest.raises(ValueError, match="Pin"):
        frames.compare("v5")
    with pytest.raises(ValueError, match="version"):
        frames.compare("../v6", "a" * 64)


def test_habitat_requires_source_and_ordered_hash(tmp_path, monkeypatch):
    meta = {
        "frame": frames.FRAME,
        "mesh": frames.MESH,
        "release": "4.201",
        "id": "0" * 16,
        "ticket": "a" * 64,
    }
    path = tmp_path / "index.json"
    path.write_text(json.dumps(meta))
    files = [b"one", b"two"]
    pin = frames.set_hash(files)
    with pytest.raises(ValueError, match="Missing habitat"):
        frames.capture(tmp_path, frames.digest(path.read_bytes()), pin)
    study = {"type": "summit-review", "default": True}
    path.write_text(json.dumps({**meta, "habitat": study}))
    with pytest.raises(ValueError, match="Missing habitat"):
        frames.capture(tmp_path, frames.digest(path.read_bytes()), pin)
    study["default"] = False
    path.write_text(json.dumps({**meta, "habitat": study}))
    index_sha = frames.digest(path.read_bytes())
    monkeypatch.setattr(frames, "SHOTS", frames.SHOTS[:2])
    for side in ("before", "after", "habitat"):
        for i, blob in enumerate(files):
            (tmp_path / f"{side}{i}.jpg").write_bytes(blob)
    info, shots = frames.capture(tmp_path, index_sha, pin)
    assert shots["habitat"] == files and info["sets"]["habitat"] == pin
    with pytest.raises(ValueError, match="Habitat capture changed"):
        frames.capture(tmp_path, index_sha, frames.set_hash(files[::-1]))


def test_scene_changes_exclude_all_badges():
    a = _capture()
    b = a.copy()
    b[12:47, 375:610] = 255
    b[514:530, :240] = 0
    assert frames.scene_changes(a, b)["changed"] == 0
    b[200:300, 220:270] = 90
    assert frames.scene_changes(a, b)["changed"] > 4500


def _v7_records():
    records = []
    for i, (_, metres, yaw, pitch, *_) in enumerate(frames.SHOTS):
        m = 13596.883 if metres == 13597 else metres
        common = (
            f"?m={m}&yaw={yaw}&pitch={pitch}&height=1.4&side=-1.45&fov=81"
            "&width=1440&trees=1&air=1&woods=1&fields=1&paving=1"
        )
        row = {"i": i}
        for key, mode in (
            ("before", "before"),
            ("after", "after"),
            ("habitat", "after&habitat=thickets"),
        ):
            row[key] = {"url": common + "&mode=" + mode, "m": m}
        records.append(row)
    return records


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("air=1", "air=0"),
        ("fields=1", "fields=0"),
        ("woods=1", "woods=0"),
        ("paving=1", "paving=0"),
        ("m=0", "m=8"),
        ("yaw=0", "yaw=2"),
        ("height=1.4", "height=1.5"),
        ("thickets", "off"),
    ],
)
def test_v7_rejects_wrong_renderer_mode_and_pose(old, new):
    rows = _v7_records()
    sides = ("before", "after", "habitat")
    frames._v7_views(rows, sides)
    rows[0]["habitat"]["url"] = rows[0]["habitat"]["url"].replace(old, new)
    with pytest.raises(ValueError, match="Unexpected V7"):
        frames._v7_views(rows, sides)


def test_v7_requires_every_camera_once():
    rows = _v7_records()
    with pytest.raises(ValueError, match="Repeated"):
        frames._v7_views(rows + rows[:1], ("before", "after"))
    with pytest.raises(ValueError, match="Missing view"):
        frames._v7_views(rows[:-1], ("before", "after"))


def test_sunlit_marker_rejects_shift_without_hud_motion():
    a = _capture()
    a[290:370, 836:845] = 240
    assert frames.registration(a, a, frames.V7_CENTRE) == [0, 0]
    b = a.copy()
    b[290:370] = np.roll(b[290:370], 3, axis=1)
    with pytest.raises(ValueError, match="Camera or crop"):
        frames.registration(a, b, frames.V7_CENTRE)


def test_ridge_controls_require_ordered_corner_positions_and_ridge_disabled():
    rows = []
    for m, *_ in frames.BONUS:
        url = (
            f"?m={m}&yaw=0&pitch=-4&height=1.4&side=-1.45&fov=81"
            "&width=1440&trees=1&air=1&woods=1&fields=1&paving=1&mode=after&ridge=0"
        )
        rows.append(
            {
                "i": m,
                "after": {"m": m, "url": url},
                "habitat": {"m": m, "url": url + "&habitat=thickets"},
            }
        )
    frames._v7_views(rows, ("after", "habitat"), corners=True, flat=True)
    with pytest.raises(ValueError, match="Unexpected"):
        frames._v7_views(rows, ("after", "habitat"), corners=True)
    with pytest.raises(ValueError, match="Missing"):
        frames._v7_views(rows[:1], ("after", "habitat"), corners=True, flat=True)


def test_changed_corner_control_fails_even_when_each_local_capture_is_pinned(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(frames, "CAPTURES", tmp_path)
    pins = {}
    for run in ("v7", "v8-flat", "v8"):
        folder = tmp_path / run
        folder.mkdir()
        files = []
        for m, *_ in frames.BONUS:
            image = f"{run} {m}".encode()
            files.append(image)
            (folder / f"after{m}.jpg").write_bytes(image)
        pins[run] = {"after": frames.set_hash(files)}
    monkeypatch.setattr(frames, "BONUS_PINS", pins)
    with pytest.raises(ValueError, match="Mismatched no-ridge"):
        frames._corner_images()
    (tmp_path / "v7" / "after11742.jpg").write_bytes(b"stale")
    with pytest.raises(ValueError, match="Changed v7 corner"):
        frames._corner_images()


def test_forward_check_compares_only_extra_occlusions():
    def sweep(first):
        targets = [
            {
                "d": d,
                "height": 0.4,
                "lateral": -1.45,
                "status": "",
                "strict": int(d != 25),
                "control": int(d != 25),
                "study": int(d != 25 and d < first),
            }
            for d in range(10, 56)
        ]
        return frames._v7_sightlines(
            [{"m": m, "targets": targets} for m in (7999.63, 11250, 11742)],
            extended=True,
        )

    previous, current = sweep(31), sweep(40)
    assert (
        previous[-1]["first_hidden_m"]
        == current[-1]["first_hidden_m"]
        == {"control": 25, "strict": 25, "study": 25}
    )
    assert frames._match_forward(previous, current)[11742] == {
        "v7": list(range(31, 56)),
        "v8": list(range(40, 56)),
        "eligible": 45,
    }
    current[0]["strict"][0] = 25
    with pytest.raises(ValueError, match="Changed strict"):
        frames._match_forward(previous, current)


def test_sightline_comparison_separates_first_occlusion_from_unseen_samples():
    targets = [
        {
            "d": d,
            "height": 0.4,
            "lateral": -1.45,
            "status": "",
            "control": 1,
            "strict": 1,
            "study": int(d != 33),
        }
        for d in range(10, 56)
    ]
    poses = [{"m": m, "targets": targets} for m in (7999.63, 11250)]
    result = frames._v7_sightlines(poses)
    assert result[0]["first_hidden_m"] == {"control": None, "strict": None, "study": 33}
    targets[0]["status"] = "off-screen"
    with pytest.raises(ValueError, match="Incomplete"):
        frames._v7_sightlines(poses)


def test_v9_forward_control_stays_independent_and_reports_zero_loss():
    previous = [{"m": 7999.63, "strict": [30, 31, 32], "newly_hidden": [30, 31]}]
    current = [{"m": 7999.63, "strict": [30, 31, 32], "newly_hidden": []}]
    result = frames._match_forward(previous, current, "v9")
    assert result == {7999.63: {"v7": [30, 31], "v9": [], "eligible": 3}}


def test_v9_renderer_separates_exports_and_notes_by_revision_and_capture():
    source = {
        "preview": {
            "forward_checks": {
                7999.63: {"eligible": 32, "v7": [30, 31], "v9": [], "high_hidden": []},
                11742: {
                    "eligible": 45,
                    "v7": [31, 32],
                    "v9": [44, 45],
                    "high_hidden": [45],
                },
            }
        }
    }
    page = frames.render({"revision": "v9", "sources": {"v9": source}}, {})
    assert 'rev+"-"+r.sources[rev].id' in page
    assert "revision:rev" in page
    assert "V9 thickets" in page and "V8 thickets" not in page
    assert "5.7 km" in page and "8.34 km" in page
    assert "<td>44–45 m</td><td>45 m</td>" in page
    assert "__CORNER_" not in page and "__STORAGE_SCOPE__" not in page


def test_wrong_archive_cannot_be_used_as_registered_corner_comparison():
    source = {"index_sha256": frames.V8_INDEX, "sets": frames.V8_SETS}
    with pytest.raises(ValueError, match="registered sweep"):
        frames.corner_receipt("v9", source)


def test_embedded_bytes_and_private_fresh_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(frames, "WORK", tmp_path)
    monkeypatch.setattr(frames, "OUT", tmp_path / "private")
    report = {"views": [{"note": "</script><b>unsafe</b>"}]}
    monkeypatch.setattr(
        frames, "compare", lambda *_: (report, {"v4": {"after": [b"exact bytes"]}})
    )
    with pytest.raises(ValueError):
        frames.run("../escape")
    result = frames.run("scratch")
    folder = tmp_path / "private/scratch"
    page = (folder / "index.html").read_bytes()
    assert result["sha256"] == frames.digest(page)
    assert b"<b>unsafe" not in page
    payload = json.loads(page.split(b'id="records">')[1].split(b"</script>")[0])
    assert (
        payload["report"] == json.loads((folder / "review.json").read_bytes()) == report
    )
    assert base64.b64decode(payload["images"]["v4"]["after"][0]) == b"exact bytes"
    with pytest.raises(ValueError, match="Unsafe or existing"):
        frames.run("scratch")
