"""Only synthetic JPEGs and cached manifests, no network calls."""

import hashlib
import json
import zipfile
from pathlib import Path

import pytest
from PIL import Image

from touge import preview, references


def test_licensed_import_and_local_menu(tmp_path, monkeypatch):
    data = references.catalog(Path("routes/hakone.references.json"))
    item = data["photos"][0]
    source = tmp_path / "sample.jpg"
    Image.new("RGB", (64, 45), (87, 121, 85)).save(source)
    raw = source.read_bytes()
    item["sha256"] = hashlib.sha256(raw).hexdigest()
    data["photos"] = [item]
    manifest = tmp_path / "routes/hakone.references.json"
    manifest.parent.mkdir()
    manifest.write_text(json.dumps(data))
    calls = []

    class Download:
        content = raw

        def raise_for_status(self):
            pass

    def get(url, **kwargs):
        assert kwargs["allow_redirects"] is False
        calls.append(url)
        return Download()

    monkeypatch.setattr(references.requests, "get", get)
    assert references.import_photos(tmp_path, "other", menu_only=True) is None
    local, _ = references.import_photos(tmp_path, "hakone", site=True)
    photo = references.import_photos(tmp_path, "hakone", menu_only=True)
    assert calls == [item["download"]]
    assert (tmp_path / "site/generated/references" / item["file"]).read_bytes() == raw
    bundle = tmp_path / "site/generated/references.zip"
    with zipfile.ZipFile(bundle) as archive:
        assert archive.read(item["file"]) == raw
        assert json.loads(archive.read("references.json")) == data
        credit = archive.read("CREDITS.txt").decode()
        assert item["creator"] in credit and item["terms"] in credit
    before = bundle.read_bytes()
    references.import_photos(tmp_path, "hakone", site=True)
    assert bundle.read_bytes() == before
    stage = {
        "name": "Test",
        "coordinates": {"origin": {"crs": "EPSG:6676"}},
        "sources": {"attribution": ["Terrain"]},
    }
    path = tmp_path / "stage.json"
    path.write_text(json.dumps(stage))
    preview.prepare(tmp_path, tmp_path / "no-cloud.npz", photo)
    result = json.loads(path.read_bytes())
    assert result["validation"]["menu_photo"]["sha256"] == item["sha256"]
    for name, size in [("art.png", (1920, 1080)), ("tile.png", (812, 1474))]:
        with Image.open(tmp_path / "menu" / name) as im:
            assert im.size == size and im.mode == "RGB"
            assert im.getpixel((0, 0)) == im.getpixel((400, 500))
            credit = im.info["Copyright"]
            assert all(
                item[key] in credit for key in ("creator", "source", "license", "terms")
            )
            assert credit in result["sources"]["attribution"]
    local.write_bytes(b"changed content")
    with pytest.raises(ValueError, match="Unreviewed content"):
        references.import_photos(tmp_path, "hakone")


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("file", "../escape.jpg"),
        ("creator", " "),
        ("download", "https://example.org/test"),
        ("terms", "https://example.org/"),
        ("license", "unknown"),
        ("sha256", "bad"),
    ],
)
def test_incomplete_or_unreviewed_references(tmp_path, key, value):
    data = references.catalog(Path("routes/hakone.references.json"))
    data["photos"][0][key] = value
    manifest = tmp_path / "bad.json"
    manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        references.catalog(manifest)
