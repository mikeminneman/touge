# Hakone and Minami toll islands

The survey locates **two long raised islands at Hakone**, **three shorter rows at Minami** and **six probable exterior supports at Hakone**. The roofs hid both cabin areas. Use the exposed island ends to constrain their placement. Keep cabin footprints, internal posts and buried foundations labelled as estimates.

## Inspect the models

Open the [Hakone cabin](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=booths&gate=hakone&view=hakoneClose&map=0&tolls=1), [Minami cabin](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=booths&gate=minami&view=southClose&map=0&tolls=1) or [both gates](http://127.0.0.1:8711/pass.html?project=skyline&layer=reference&vs=43&study=booths&gate=both&view=hakoneSign&map=0&tolls=1). Choose **Hakone** or **Minami** under **Revised gates** to reload that combination at the current camera. Turning both off keeps the road and signs study. Move **Split** to compare with Build 43 on the left. [Paved toll islands](TOLL_PAVING.md) controls surface appearance independently. These checks need the local study exports.

## Survey evidence

Shizuoka Prefecture's [Virtual Shizuoka FY2019](../DATA_SOURCES.md#sources-used) via AIGID supplies the airborne LP Ground LAS and 20 cm Ortho, processed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [guide](../routes/skylines.geojson) uses © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright). The [survey reader](../integrations/toll_survey.py) checks the guide and LAS archive hashes. Both sites use all LAS classes for the lower structure review. Class 2 alone would lose elevated features. Mobile coverage at Kojiri gives no evidence under these roofs.

Use EPSG:6676 east and north, original LAS Z and metres throughout. Each site has its own rigid guide tangent. Increasing `u` follows the guide toward Hakone Pass and increasing `v` goes left. This differs from the fitted driving stripe and the rotated roof axes. The numbers below round the registration for display.

| Site | Guide m | Sheet | Origin E, N | Forward E, N |
| --- | ---: | --- | --- | --- |
| Hakone | 749 | 08MF7057 | 43161.821, −82569.764 | 0.548936, −0.835864 |
| Minami | 12939.5 | 08NF0105 | 46055.310, −90232.561 | 0.622799, −0.782382 |

### Island limits

Read the orange dashed lines in the local plots as working bounds. They connect raised surfaces and round noses visible beyond the canopy. Drawn straight across the blind area, they omit the rounding and local changes in width. The lateral coordinate at Minami is `d = v + 0.111 u`. This follows a roughly −6.3° skew and gives `v = d` at the anchor. Widths are approximate transverse spans. The last decimal in a sample location has no implication for construction tolerance.

| Site and row from the driver's right | Approximate u range | Centre v at u = 0 | Width | Confidence |
| --- | --- | ---: | ---: | --- |
| Hakone, wide | −10.4 to +11.8 | −2.81 | 2.1 | High at both ends |
| Hakone, narrow | −10.4 to +11.8 | +2.35 | 1.5 | High at both ends |
| Minami, right | −8.35 to +7.88 | −1.25 | 1.7 | Moderate, far end faint |
| Minami, centre | −9.73 to +9.78 | +4.05 | 1.8 | High at the noses, moderate on width |
| Minami, left | −6.94 to +8.4 | +9.50 | 1.6 | Moderate, partly shadowed |

At Hakone the wide and narrow platforms near `u = −6` have typical Z of 958.75 and 958.66 m. Near `u = +7` the values are 958.85 and 958.84 m. The highest objects at the noses reach about 960.5 m. At Minami near `u = −6`, low surfaces on the right and centre are around 907.96 and 907.98 m, with sparser left-side evidence near 907.93 m. Localised clusters rise over a metre above the road in and beside the Minami openings. Possible vehicles, equipment and planting confound these high points. They do not establish the level of a continuous plinth.

**Keep the through lane and kerb review separate.** At Minami near `u = −6.15`, the [interpolated driving stripe](../routes/skylines.lanes.toml) spans about `v = 4.65…8.61`. The estimated centre island reaches `v ≈ 5.63` there. A direct extension of that envelope would encroach by roughly a metre. The station model retains the archived kerbs and noses. Recheck the full lane, clearance and collision if those boundaries move. The plots neither establish driving clearance nor replace a drive.

### Hakone exterior supports

Two longitudinal surfaces have median `v` of +7.509 m from 106 selected returns and −8.032 m from 84. There are three repeated projections along each surface, about 6 m apart. The table gives each projection's lower and upper median outward distances from the reference face at +7.51 or −8.02 m. The lower band is 958.6–959.5 m LAS Z and the upper band is 961.5–962.4 m. Counts cover the full 958.6–962.4 m window.

| Approximate u | Left returns | Left lower / upper m | Right returns | Right lower / upper m |
| ---: | ---: | ---: | ---: | ---: |
| −5.25 | 25 | 0.448 / 0.313 | 14 | 0.468 / 0.284 |
| +0.75 | 24 | 0.425 / 0.247 | 14 | 0.427 / 0.289 |
| +6.75 | 33 | 0.449 / 0.270 | 21 | 0.509 / 0.244 |

All six exterior profiles narrow with height. Symmetric bases around the screen lines would be roughly 0.9 m across, tapering to about 0.55 m at the upper band. The estimate has moderate confidence. The inward faces, section shape, top connections and footing depth remain unknown. Overhead occlusion limits the visible height. The highest screen return gives a lower bound only.

The airborne data have **zero returns between 2 and 4.7 m above the road plane** in either central test window. Hakone uses `|u| < 5, |v| < 6`. Minami uses `|u| < 3, −4 < v < 11.6`. Ground-level evidence would be needed to resolve the hidden cabin dimensions and Minami post layout. The [operator's reverse view](https://www.ashinoko-skyline.co.jp/2025/09/26/2025092602/) helps identify the Minami arrangement without establishing survey dimensions.

## Regenerate the local plots

Use the checkout root with the original FY2019 Ground and Ortho archives already present. The command reads local data and writes three plots under `.work/reviews/gate-bases/`. Keep these images and source archives private. Each island plot puts the ortho beside the returns below 4.7 m above the fitted road. Dark holes in the return plot indicate missing samples. Colours saturate at 0.8 m so small steps remain visible. The side elevation shows the 131 support candidates in orange. The selection boxes reproduce the review of this site only.

- [Hakone islands](../.work/reviews/gate-bases/hakone-islands.png)
- [Minami islands](../.work/reviews/gate-bases/minami-islands.png)
- [Hakone outer faces](../.work/reviews/gate-bases/hakone-supports.png)

<details>
<summary>Run the offline plot script in PowerShell</summary>

```powershell
@'
import hashlib
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from integrations import toll_survey as ts
from touge import aprons, survey

out = Path(".work/reviews/gate-bases")
out.mkdir(parents=True, exist_ok=True)
assert hashlib.sha256(ts.GUIDE.read_bytes()).hexdigest() == ts.GUIDE_SHA256
frame = aprons.frame(survey.route(ts.GUIDE))
credit = "Virtual Shizuoka FY2019, Shizuoka Prefecture via AIGID, CC BY 4.0. Processed by Touge. Guide (c) OpenStreetMap contributors, ODbL."
rows = {
    "hakone": [(-10.4,11.8,-2.81,2.1), (-10.4,11.8,2.35,1.5)],
    "minami": [(-8.35,7.88,-1.25,1.7), (-9.73,9.78,4.05,1.8), (-6.94,8.4,9.5,1.6)],
}
for site, (m, code, checksum) in ts.SITES.items():
    origin, axes = ts.frame(frame,m)
    p = ts.crop(origin,axes,code,checksum)
    u,v,z,_,_ = p.T
    road = ts.road_fit(site,p)
    h = z-road["z0_m"]-u*road["slope_u"]-v*road["slope_v"]
    north = site == "hakone"
    tilt = 0 if north else .111
    lo,hi = (-10,10) if north else (-6,14)
    inner = (abs(u)<(5 if north else 3)) & (v>(-6 if north else -4)) & (v<(6 if north else 11.6))
    print(site, "interior 2 to 4.7 m", np.count_nonzero(inner & (h>2) & (h<4.7)))
    grid = np.stack(np.meshgrid(np.arange(-13.9,14,.2),np.arange(lo+.1,hi,.2)),axis=-1)
    ortho = survey.RAW / "2019/LP/Ortho" / code[:2] / code[2:4] / code[4:6] / (code+".zip")
    rgb = survey.orthophoto([ortho],grid@axes+origin)
    fig,axs = plt.subplots(1,2,figsize=(15,6.7),layout="constrained")
    axs[0].imshow(rgb,extent=(-14,14,lo,hi),origin="lower")
    axs[0].set_title("Ortho at 20 cm per pixel")
    q = (h>-.15) & (h<4.7)
    sc = axs[1].scatter(u[q],v[q],c=h[q],s=4,cmap="viridis",vmin=-.1,vmax=.8)
    fig.colorbar(sc,ax=axs[1],shrink=.72,label="Height above fitted road (m)",extend="both")
    axs[1].set_title("Airborne returns below the roof")
    for ax in axs:
        ax.set(aspect="equal",xlim=(-14,14),ylim=(lo,hi),xlabel="u forward (m)",ylabel="v left (m)",facecolor="#17222d")
        ax.set_xticks(np.arange(-14,15,2))
        ax.set_yticks(np.arange(lo,hi+1,2))
        ax.grid(color="white",alpha=.18)
        for a,b,d,w in rows[site]:
            for side in [-1,1]:
                x = np.array([a,b])
                ax.plot(x,d-tilt*x+side*w/2,"--",color="#ff976e",lw=1.25)
    fig.suptitle(f"{site.title()}    /    {m:g} m    /    Dashed lines show estimated island limits",fontweight="bold")
    fig.get_layout_engine().set(rect=(0,.045,1,.955))
    fig.text(.5,.012,credit,ha="center",fontsize=8)
    fig.savefig(out/(site+"-islands.png"),dpi=130)
    plt.close(fig)
    if not north:
        continue
    fig,axs = plt.subplots(2,1,figsize=(13,7),layout="constrained")
    for ax,side,wall in zip(axs,[1,-1],[7.51,8.02]):
        e = side*v
        x = u-.75-6*np.rint((u-.75)/6)
        screen = (abs(x)>1)&(abs(u-.75)<5)&(abs(e-wall)<.17)&(z>959)&(z<962)
        print("screen",screen.sum(),round(np.median(v[screen]),3))
        support = (abs(x)<.48)&(abs(u-.75)<6.48)&(e>wall+.13)&(e<wall+.6)&(z>958.6)&(z<962.4)
        for c in [-5.25,.75,6.75]:
            k = support & (abs(u-c)<.48)
            print(c,k.sum(),[round(float(np.median(e[k & mask]))-wall,3) for mask in [z<959.5,z>=961.5]])
        q = (abs(e-wall)<.75)&(abs(u)<10)&(z>958.55)&(z<963.75)
        ax.scatter(u[q],z[q],c="#8796a5",s=10)
        ax.scatter(u[support],z[support],c="#b0431b",s=20)
        ax.set(xlim=(-10,10),ylim=(958.5,963.8),ylabel="LAS Z (m)",xlabel="u forward (m)",title=f"Screen near v = {side*wall:+.2f} m")
        ax.set_xticks(np.arange(-10,11))
        ax.grid(alpha=.2)
    fig.suptitle("Hakone    /    Six support candidates in orange    /    Gaps include roof occlusion",fontweight="bold")
    fig.get_layout_engine().set(rect=(0,.045,1,.955))
    fig.text(.5,.012,credit,ha="center",fontsize=8)
    fig.savefig(out/"hakone-supports.png",dpi=120)
    plt.close(fig)
'@ | uv run --offline --frozen python -B -
```

</details>
