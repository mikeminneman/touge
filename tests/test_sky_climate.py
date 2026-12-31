"""Climate assignments are a forecast of one builder, never a game observation."""

import pytest

from scripts.sky_climate import forecast, inspect, settings


def stage():
    return {
        "Id": "Example",
        "Sky": {
            "Year": 2026,
            "Month": 2,
            "Day": 1,
            "Latitude": 35,
            "Longitude": 139,
            "TimeZone": 9,
        },
        "Location": {"Template": "land"},
        "Track": {"Template": "road"},
        "Variants": [{"Template": "variant"}],
    }


def test_weather_templates_are_independent_from_sky_location():
    data = inspect(stage())
    assert data["explicit_region"] is None and data["runtime_verified"] is False
    assert data["sky"]["date"] == "2026-02-01"
    assert inspect({**stage(), "Weather": "coast"})["explicit_region"] == "coast"
    for bad in (False, {}, "  "):
        with pytest.raises(ValueError):
            inspect({**stage(), "Weather": bad})
    for key, value in (
        ("Latitude", 91),
        ("Longitude", float("nan")),
        ("TimeZone", True),
        ("Day", 30),
    ):
        raw = stage()
        raw["Sky"][key] = value
        with pytest.raises(ValueError):
            inspect(raw)


def test_read_literal_assignments_only(tmp_path):
    file = tmp_path / "settings.py"
    for src in ("X = f()", "X = 1\nX = 2", "UNRELATED = 1"):
        file.write_text(src, encoding="utf8")
        with pytest.raises(ValueError):
            settings(file, {"X"})
    file.write_text("raise RuntimeError()\nX: int = 2", encoding="utf8")
    assert settings(file, {"X"}) == {"X": 2}


def test_country_palette_default_precedence(tmp_path):
    (tmp_path / "weather.py").write_text(
        "TEMPLATE='control'\nREGIONS=['east','south','west']\nCOUNTRY_REGION={'AA':'east'}\nPALETTE_REGION={'forest':'west','plain':'south'}",
        encoding="utf8",
    )
    (tmp_path / "export").mkdir()
    (tmp_path / "export" / "scenery.py").write_text(
        "COUNTRY_PALETTE={'AA':'forest','BB':'forest'}\nDEFAULT_PALETTE='plain'",
        encoding="utf8",
    )
    for code, basis, result in (
        ("AA", "country", "east"),
        ("bb", "palette", "west"),
        ("ZZ", "fallback", "south"),
    ):
        doc = forecast(tmp_path, code)
        assert (doc["basis"], doc["auto_inference"]) == (basis, result)
        assert len(doc["source_pins"]) == 2
    with pytest.raises(ValueError):
        forecast(tmp_path, "JPX")
