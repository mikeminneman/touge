# Touge on the web

[Open the public case study](https://mikeminneman.com/touge/). The static page and the [Shakushi experiment](https://mikeminneman.com/touge/shoulder.html) are in `showcase/`. They run independently of the local workboard and game. No analytics or external scripts are loaded.

## Package an existing checkout

```powershell
uv run --frozen python -m pytest -q tests/test_showcase.py
uv run --frozen python -m scripts.package_showcase
uv run --frozen python -m http.server 8726 --bind 127.0.0.1 --directory showcase
```

Inspect the profile and the shoulder study at [the local preview](http://127.0.0.1:8726). Deploy only the seven entries of `dist/touge-showcase.zip` to a static HTTPS origin. Relative links support a dedicated host or a path ending with a slash. Never deploy the repository root, game packages or the dashboard's generated tree.

## Regenerate the illustrations

With the local [Skyline](SKYLINE_ROUTE.md) and [terrain study](ROUTE_ART.md) inputs available, run the following.

```powershell
uv run --frozen python -m scripts.public_profile
uv run --frozen python -m scripts.portfolio_hero --output .work/portfolio-release
```

The profile takes 681 equal-time-distance samples from the timed start to the flying finish, spaced about 20 m apart. Each triplet is east and north in metres relative to the start and the model's survey elevation in metres, rounded to whole metres. The cursor interpolates between samples. The illustration shows the ridge bends with 2 m contours, vertical scale 1.18×, and a stylized road colour. Review and copy only the full-size hero into `showcase/` before packaging. The schematic in `shoulder.html` is a controlled example based on the Build 43 review.

## Credit

The illustrations and profile use processed Shizuoka Prefecture FY2019 Virtual Shizuoka data via AIGID ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Route guide © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). The [derived profile](../showcase/skyline.json) and [guide](../routes/skylines.geojson) are available under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Retain the survey and map credits. See the [source register](../DATA_SOURCES.md).
