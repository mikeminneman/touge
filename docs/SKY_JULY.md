# July afternoon on Skyline

At **16:30 JST on 15 July 2025** the sun is about 7° north of west, 28° above the horizon. In the [preview’s coordinate frame](../site/sky-shadow.mjs#L8-L26), a one-metre post on level ground casts a shadow 1.86 m east and 0.23 m south. Look for the shadow on the opposite side of the post under the legacy **Low east** setting, formerly labelled Late light (110° azimuth, 26° elevation).

## Direction toward the sun

The stage’s archived sky and start agree on 35.257136590881906° N, 138.9715727098027° E, UTC+9. The spec supplies the date. The afternoon hour is an artistic choice. The calculation uses 07:30 UTC, or 9,326.8125 days after J2000.0.

| Quantity | Calculated value |
|---|---:|
| Azimuth clockwise from true north | 277.478063° |
| Grid convergence | +0.272218° |
| Azimuth clockwise from grid north | **277.205845°** |
| Elevation of the solar centre before refraction | **28.135193°** |
| Unit vector in grid east, north, up order | (−0.874872562, +0.110612777, +0.471553617) |

The [stage export](../src/touge/acr.py#L266-L275) derives the start from the projected road. The [preview](../scripts/growth_view.py#L1-L9) uses local east, north and up in metres relative to that survey frame. Japan Plane Rectangular CS VIII (JGD2011, EPSG:6676) has a small grid rotation here. Subtract the convergence from the true bearing. As a sign check, project points 0.001° north and south at the same longitude. Their northward chord points 0.272218° west of grid north. The separate 66° game fit has no place in this calculation. [PROJ projection factors](https://proj.org/en/stable/development/reference/functions.html#c.proj_factors) and [pyproj coordinate order](https://pyproj4.github.io/pyproj/stable/api/proj.html#pyproj.Proj.get_factors).

## Independent check

The [offline calculation](../integrations/sky_july.py) follows NOAA’s Meeus method using solar declination 21.464152°, equation of time −6.019152 minutes and local hour angle 69.966785°. [NOAA calculation details and daily spreadsheet](https://gml.noaa.gov/grad/solcalc/calcdetails.html).

A second calculation uses the US Naval Observatory’s shorter solar orbit approximation. It resolves the equatorial vector against the local meridian and rotates into the grid using the projected chord. This yields 277.203641° and 28.134265°, an angular separation of 0.002153° from the first result. [USNO solar coordinates](https://aa.usno.navy.mil/faq/sun_approx) and [horizon conventions](https://aa.usno.navy.mil/faq/alt_az).

Extra decimal places support repeatable rendering. The agreement is between two models, with no measured sky or shadow observations. The preview holds a single direction across the route. Local relief, cloud cover and shelter affect direct illumination. Atmospheric refraction is omitted and could raise the apparent centre by about 0.03° under NOAA’s standard model. These checks establish no native ACR lighting or weather behavior.

## Replay

```powershell
uv run --frozen python -m integrations.sky_july
uv run --frozen pytest -q tests/test_sky_july.py
```

The optional `--spec` argument takes the private `tougeskylinepilot.json` (SHA-256 beginning `f4dc2a46`). It checks the entire digest, date, time zone and start coordinates. Omit it for a public replay. Both modes print JSON and leave the viewer and game untouched.
