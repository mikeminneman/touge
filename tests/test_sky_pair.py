"""Synthetic reports exercise both camera sweeps without a viewer or private data."""

import copy
import io
import json
import shutil

import pytest
from PIL import Image

from scripts import sky_pair as pair


def jpeg(level, size=(982, 552)):
    stream = io.BytesIO()
    Image.new("RGB", size, (level, 40, 90)).save(stream, "JPEG")
    return stream.getvalue()


def write(path, raw):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(raw)
    return pair.digest(raw)


def camera(m, side, ref, after):
    base = {
        "guide": m + 42.5,
        "w": 982,
        "h": 552,
        "plants": [20, 25],
        "strata": [[10, 5, 5], [10, 5, 10]],
        "added": 0,
        "extended": 0,
        "crests": 0,
        "tufts": 0,
        "rolled": 0,
        "branches": 0,
        "sha256": ref,
    }
    lab = dict(
        base,
        plants=[20, 32],
        strata=[[10, 5, 5], [13, 6, 13]],
        added=4,
        crests=1,
        extended=2,
        tufts=4,
        rolled=1,
        branches=2,
        sha256=after,
    )
    return {
        "m": m,
        "side": side,
        "file": f"{m}-{side}.jpg",
        "yaw": -31 if side == "L" else 31,
        "height": 1.4,
        "pitch": -7,
        "lateral": -1.45,
        "fov": 94,
        "views": [base, lab],
    }


@pytest.fixture
def study(tmp_path, monkeypatch):
    addresses = [(0, "L"), (0, "R"), (1300, "R"), (13550, "R")]
    monkeypatch.setattr(pair.review, "EXPECTED", set(addresses))
    work, gallery = tmp_path / "lab", tmp_path / "sky-review"
    monkeypatch.setattr(pair.gv, "SITE", tmp_path / "growth")
    photos = [jpeg(20 + n * 12) for n in range(12)]
    pins, reports, old = {}, {}, {}
    parent = {
        "schema": 1,
        "control": pair.CONTROL,
        "runs": {},
        "rows": [{"m": m, "side": side} for m, side in addresses],
    }
    for k, (name, previous) in enumerate(pair.MODES.items()):
        src = {
            "index.json": pair.CONTROL,
            pair.review.SPRAYS + ".bin": pair.review.SPRAYS,
        }
        common = [*pair.review.DRIVE_PACKS, *pair.review.TOUR_PACKS]
        if k:
            common.append("runoff")
        for file in (
            "woods",
            "ridge",
            "surface",
            "hardstanding",
            *("lab-" + f for f in common),
        ):
            src[file + ".json"] = write(pair.gv.SITE / (file + ".json"), b"{}")
        query = pair.review.QUERIES[previous]
        old[previous] = {
            "id": "bceeb93f22d4a11d",
            "length": 13596.883177445034,
            "flags": [{"mode": "split", "ref": "v9", "split": 100}, {"mode": "after"}],
            "sources": src,
            "query": query,
            "frames": [],
        }
        latest = reports[name] = copy.deepcopy(old[previous])
        latest["version"] = "test-123"
        for key in (
            "growth.mjs",
            "growth-render.mjs",
            "growth-shaders.mjs",
            "sky-scenes.mjs",
        ):
            latest["sources"][key] = pair.digest(key.encode())
        flags = pair.EXTRAS.split() + (
            ["wetGrain", "impacts", "filmEdges"] if k else []
        )
        for flag in flags:
            query += "&" + flag + "=1"
        latest["query"] = query
        pins[name] = pair.digest(query.encode())
        for flag in ("ink", "landmark", "threshold", "rim", "course"):
            digest = pair.digest(flag.encode())
            file = "lab-" + flag + ".json"
            packet = digest + (".dds" if flag == "landmark" else ".bin")
            latest["sources"][packet] = digest
            latest["sources"][file] = write(
                pair.gv.SITE / file, pair.gv.encode({"packet": {"file": packet}})
            )
        for i, (m, side) in enumerate(addresses):
            filename = f"{m}-{side}.jpg"
            pin = pair.digest(photos[i])
            write(gallery / "v9" / (pin + ".jpg"), photos[i])
            write(work / name / "v9" / filename, photos[i])
            test = write(work / name / "lab" / filename, photos[i + 4 + k * 4])
            orig = camera(m, side, pin, pair.digest((previous + filename).encode()))
            old[previous]["frames"].append(orig)
            parent["rows"][i][previous] = pair.images(orig)
            latest["frames"].append(camera(m, side, pin, test))
        latest["frames"].reverse()
        write(work / name / "report.json", pair.gv.encode(latest))
        parent["runs"][previous] = write(
            work / (previous + "01gallery") / "report.json",
            pair.gv.encode(old[previous]),
        )
    monkeypatch.setattr(
        pair, "PARENT", write(gallery / "index.json", pair.gv.encode(parent))
    )
    return parent, old, reports, pins


def publish(tmp_path, pins, dest="sky-pair", fallback=None):
    work = tmp_path / "lab"
    runs = {k: work / k for k in pair.MODES}
    return pair.build(
        runs, pins, work, tmp_path / "sky-review", tmp_path / dest, fallback=fallback
    )


def test_one_whole_rerun_pair_never_a_single_photo(study, tmp_path, monkeypatch):
    _, _, reports, pins = study
    first = tmp_path / "lab/rainy"
    second = tmp_path / "lab/second"
    shutil.copytree(first, second)
    report = reports["rainy"]
    fallback = copy.deepcopy(report)
    fault = report["frames"][1]
    new = fallback["frames"][1]
    assert fault["file"] == pair.RETRY_FILE
    fault["views"][0]["sha256"] = write(first / "v9" / fault["file"], jpeg(198))
    new["views"][1]["sha256"] = write(second / "lab" / new["file"], jpeg(214))
    # A valid control elsewhere in the primary sweep must win even if the
    # fallback has fresh drift there.
    other = fallback["frames"][0]
    other["views"][0]["sha256"] = write(second / "v9" / other["file"], jpeg(230))
    monkeypatch.setattr(
        pair,
        "RERUN",
        {
            "primary": write(first / "report.json", pair.gv.encode(report)),
            "fallback": write(second / "report.json", pair.gv.encode(fallback)),
        },
    )
    with pytest.raises(ValueError, match="Different V9"):
        publish(tmp_path, pins)
    result = publish(tmp_path, pins, fallback=second)
    gallery = tmp_path / "sky-pair"
    index = json.loads(pair.gv.checked(gallery / "index.json", result))
    assert index["rows"][2]["rainy"] == pair.images(new)
    assert index["rows"][3]["rainy"] == pair.images(report["frames"][0])
    assert index["runs"]["rainy"] == pair.RERUN["primary"]
    assert index["rerun"] == {
        **pair.RERUN,
        "file": new["file"],
        "primaryControl": fault["views"][0]["sha256"],
        "primaryCandidate": fault["views"][1]["sha256"],
        "fallbackControl": new["views"][0]["sha256"],
        "fallbackCandidate": new["views"][1]["sha256"],
    }
    assert not (gallery / pair.images(fault)["images"][1]).exists()
    write(second / "lab" / new["file"], jpeg(213))
    with pytest.raises(ValueError, match="Changed"):
        publish(tmp_path, pins, fallback=second)
    assert pair.sha(gallery / "index.json") == result


def test_reshoot_rejects_new_settings_drift_retargeting_or_clean_original(study):
    _, older, reports, pins = study
    original = reports["rainy"]

    def test_pair(a, b):
        with pytest.raises(ValueError):
            pair.rerun(a, b, older["storm"], pins["rainy"])

    test_pair(original, original)
    fault = copy.deepcopy(original)
    fault["frames"][1]["views"][0]["sha256"] = "a" * 64
    test_pair(fault, fault)
    for key, value in (("version", "test-124"), ("query", ""), ("sources", {})):
        test_pair(fault, {**original, key: value})
    mismatch = copy.deepcopy(original)
    mismatch["frames"][1]["views"][1]["guide"] += 1
    test_pair(fault, mismatch)
    fault["frames"][2]["views"][0]["sha256"] = "b" * 64
    test_pair(fault, original)


def test_content_addressed_addition_can_repeat_without_changing_original(
    study, tmp_path
):
    parent, _, reports, pins = study
    gallery = tmp_path / "sky-review"
    before = {p: pair.sha(p) for p in gallery.rglob("*") if p.is_file()}
    result = publish(tmp_path, pins)
    assert result == publish(tmp_path, pins)
    output = tmp_path / "sky-pair"
    doc = json.loads(pair.gv.checked(output / "index.json", result))
    assert doc["parent"] == pair.PARENT
    assert len(list(output.rglob("*.jpg"))) == 12
    for i, row in enumerate(doc["rows"]):
        assert row["ridge"]["images"][0] == parent["rows"][i]["tour"]["images"][0]
        for name in pair.MODES:
            assert doc[name + "Query"] == reports[name]["query"]
            assert row[name]["count"] == 7
            assert row[name]["crests"] == 1
            assert row[name]["extended"] == 2
            assert row[name]["changed"]
            for path in row[name]["images"]:
                assert pair.sha(output / path) == (output / path).stem
    assert before == {p: pair.sha(p) for p in gallery.rglob("*") if p.is_file()}
    assert str(tmp_path) not in str(doc)
    with pytest.raises(ValueError, match="separate"):
        publish(tmp_path, pins, "sky-review")


@pytest.mark.parametrize(
    "file", ["rainy/lab/0-R.jpg", "ridge/v9/13550-R.jpg", "tour01gallery/report.json"]
)
def test_bad_source_never_replaces_index(study, tmp_path, file):
    index = tmp_path / "sky-pair/index.json"
    write(index, b"unchanged")
    write(tmp_path / "lab" / file, b"corrupt")
    with pytest.raises(ValueError, match="Changed"):
        publish(tmp_path, study[-1])
    assert index.read_bytes() == b"unchanged"


def test_sample_is_never_a_sweep(study, tmp_path):
    folder = tmp_path / "lab/rainy"
    (folder / "report.json").rename(folder / "sample.json")
    with pytest.raises(FileNotFoundError):
        publish(tmp_path, study[-1])


@pytest.mark.parametrize(
    "change",
    [
        "camera",
        "clock",
        "query",
        "split",
        "pixels",
        "population",
        "strata",
        "guide",
        "original",
        "packet",
        "extension",
        "incomplete",
        "duplicate",
        "views",
        "sources",
    ],
)
def test_must_be_registered_shots_of_the_same_planting(study, change):
    parent, _, reports, pins = study
    revised = reports["rainy"]
    frame = revised["frames"][0]
    a, b = frame["views"]
    if change == "camera":
        frame["pitch"] += 1
    elif change == "clock":
        revised["query"] = revised["query"].replace("phase=10", "phase=7")
        pins["rainy"] = pair.digest(revised["query"].encode())
    elif change == "query":
        revised["query"] += "&width=982"
    elif change == "split":
        revised["flags"][0]["split"] = 90
    elif change == "pixels":
        for candidate in reports.values():
            candidate["frames"][0]["views"][0]["sha256"] = "f" * 64
    elif change == "population":
        b["added"] += 1
    elif change == "strata":
        b["strata"][1] = [12, 7, 13]
    elif change == "guide":
        a["guide"] = b["guide"] = a["guide"] + 0.001
    elif change == "original":
        parent["rows"][0]["tour"]["count"] += 1
    elif change == "packet":
        del revised["sources"][pair.digest(b"threshold") + ".bin"]
    elif change == "extension":
        b["crests"], b["extended"] = 2, 1
    elif change == "incomplete":
        revised["frames"].pop()
    elif change == "duplicate":
        b["sha256"] = revised["frames"][1]["views"][1]["sha256"]
    elif change == "views":
        b["rolled"] = 0
    elif change == "sources":
        revised["sources"]["growth-render.mjs"] = "e" * 64
    with pytest.raises(ValueError):
        pair.paired(*study)


def test_decode_checks_the_image_not_just_the_receipt(tmp_path):
    path = tmp_path / "test.jpg"
    with pytest.raises(ValueError, match="framing"):
        pair.photo(path, write(path, jpeg(132, (23, 50))))
    with pytest.raises(ValueError, match="Truncated"):
        pair.photo(path, write(path, jpeg(100)[:-2]))


@pytest.mark.parametrize("bad", ["..", "x/y", "../report", "a.jpg", "C:\\path"])
def test_only_local_run_names(bad):
    with pytest.raises(ValueError):
        pair.local(bad)


@pytest.mark.parametrize("name", ["ridge", "rainy"])
def test_frozen_settings_are_exact(name):
    base = pair.review.QUERIES[pair.MODES[name]]
    extra = "".join("&" + flag + "=1" for flag in pair.EXTRAS.split())
    query = base.replace("atlasEdges=1", "atlasEdges=1" + extra).replace(
        "wetAprons=1", "wetAprons=1&wetGrain=1&impacts=1&filmEdges=1"
    )
    assert pair.option(query, name, pair.PINS[name])["course"] == "1"
    with pytest.raises(ValueError, match="scene query"):
        pair.option(base, name, pair.PINS[name])
