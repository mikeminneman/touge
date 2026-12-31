# Autumn on the Hakone ridgeline

A roadside colour study for the local V9 preview. The target is a cool November drive with tawny grass, pockets of copper and gold, a few red crowns and plenty of remaining green. The driver should still be able to distinguish bamboo, silver grass and an evergreen pocket at speed.

## Compare the same planting

Use **After** and toggle autumn to compare with the same trees, grass and viewing direction. Starting views use the private local site.

Choose **Autumn** for colour based on form and elevation alone. Choose **Autumn woodland** to include historical vegetation communities on the same trees. Both settings are off when the page opens without query options. The two versions are mutually exclusive. On a split screen the colour change stays on the proposal side.

At the [1 km bend](http://127.0.0.1:8711/growth.html?m=1000&mode=after&fields=1&woods=1&leaf=1&autumnZones=1), watch the smaller trees just beyond the right fence. Compare with [form alone](http://127.0.0.1:8711/growth.html?m=1000&mode=after&fields=1&woods=1&leaf=1&autumn=1), then follow the road to [2 km](http://127.0.0.1:8711/growth.html?m=2000&mode=after&fields=1&woods=1&leaf=1&autumnZones=1) for more green between the crowns.

- [Nagao rise](http://127.0.0.1:8711/growth.html?m=105&yaw=-22&pitch=-6&mode=after&fields=1&woods=1&botany=1&autumn=1) for the silver heads over drying lower blades.
- [Upper forest](http://127.0.0.1:8711/growth.html?m=1900&yaw=15&pitch=-3&mode=after&fields=1&woods=1&leaf=1&autumn=1) and [the high bends](http://127.0.0.1:8711/growth.html?m=8000&mode=after&fields=1&woods=1&leaf=1&autumn=1) for stronger colour in the crowns.
- [Sheltered growth](http://127.0.0.1:8711/growth.html?m=4800&yaw=31&pitch=-7&mode=after&fields=1&woods=1&leaf=1&autumn=1) for olive bamboo beside mixed shrubs.
- [Lake opening](http://127.0.0.1:8711/growth.html?m=11940&yaw=-66&pitch=0&mode=after&fields=1&woods=1&leaf=1&autumn=1) to inspect the boundary with the unchanged summer background.

## Local references

The [Hakone Tourism Association](https://www.hakone.or.jp/1804) identifies the Kojiri lake approach as a foliage spot and gives early to mid-November as the usual start of colour at the southern lakeshore. [Hakone Navi](https://www.hakonenavi.jp/feature/8118) describes colour moving from the lake and Sengokuhara toward lower Hakone-Yumoto over several weeks. The [lake is at 724 m](https://hakone.or.jp/6415). The registered road here runs roughly 845–1,022 m above the stage's vertical reference. The shader gives higher stands a greater chance of advanced colour. Local weather, exposure and exact species could all shift that timing.

Japan's [Ministry of the Environment](https://www.env.go.jp/nature/nationalparks/list/fuji-hakone-izu/feature/) describes natural deciduous woodland around Hakone volcano, including beech and zelkova. [Kojiri's lakeside paths](https://www.hakonenavi.jp/feature/8091) also have red and orange broadleaf trees. The latter is evidence for local colour variety only. There is no basis for assigning a continuous avenue of maples to this road.

The ridge has important evergreen forms. [Katsumata and Akasaka's field survey](https://www.jstage.jst.go.jp/article/ajg/2020s/0/2020s_123/_pdf) recorded wind-shaped trees including Japanese holly and hinoki. Both [Japanese holly](https://www.ffpri.go.jp/kys/business/jumokuen/jumoku/zukan/inutuge.html) and [hinoki cypress](https://www.ffpri.go.jp/kys/business/jumokuen/jumoku/zukan/hinoki.html) are evergreen. The wind study selected deformed trees, so its species frequencies cannot establish the composition of the complete route.

At nearby Sengokuhara, autumn light gives [silver grass a pale sheen](https://hakone-japan.com/discover/national-park/area-information/sengokuhara-the-highlands-of-hakone/). The [local visitor guide](https://hakone-japan.com/plan-your-trip/stories/experience/autumn-spots-in-hakone/) also describes its golden colour. Small-leaved [Hakone bamboo](https://www.ffpri.go.jp/fsm/business/jumokuen/06_ha/hakonedake.html) grows in the area. [Yokohama National University research](https://ynu.repo.nii.ac.jp/record/4922/files/kato_masashi-thesis.pdf#page=5) describes communities around 800–1,000 m and mixed stands with silver grass. Hokkaido University describes [the parent bamboo](https://hosho.ees.hokudai.ac.jp/tsuyu/top/plt/grass/pleioblastus/chi.html) as evergreen or semi-evergreen.

[Zachary Allen's seasonal vegetation work](https://zacharyallen.artstation.com/projects/kwElPK) illustrates how a game artist varies individual vegetation types and regions. All colours and code in this study are original. No pictures, material data, meshes or code from that game enter the preview.

## What the renderer knows

The [grove selector](../integrations/growth_groves.py) and [hillside selector](../integrations/growth_hills_field.py) choose useful forms based on height, habitat, canopy support and variation. A model name tells us a tree's silhouette. It cannot establish the botanical identity of that individual. Several shorter broad crowns also stand in for thickets.

The [shader](../site/sky-season.mjs) uses existing local east, north and up metres relative to a 907.927 m vertical origin. Oblique variations at different wavelengths give nearby plants shared timing and slightly different pigments. Root seed and crown height add finer variation. All three levels of detail use the same root result. Elevation and the seed control timing, while the existing sun, leaf transmission, shadow and wetness controls still determine how bright the plant appears.

| Form | Response |
| --- | --- |
| Conifer | Keep the existing evergreen colour. |
| Broad crown | Vary from lingering green through gold and copper to russet. Reserve stronger reds for small groups. |
| Low shrub and coppice | Muted olive and bronze. Retain more green in lower forms. |
| Bamboo | Gentle olive shift. Keep a green canopy. |
| Tall grass | Warm the green blades toward oat and silver straw. Protect neutral and bright flower tips. |
| Short skirt, cut grass and leafy mats | Reduced dry response, with ochre accents on some leafy cover. Existing cut straw stays unchanged. |

One flat vector carries the root parameters to the colour pass. A colour mask uses the original sample before shading to exclude neutral highlights and brown twig pixels. Solid branch triangles and the bark atlas region bypass the effect. The study changes no alpha, depth, position, wind, LOD, weather, road, rock, water, sky, ground tint mask or planting record. A wet road may reflect a changed tree. As this first study works only on individual plants, distant textured hills and unplanted green surfaces can still look out of season. The canopy keeps its summer silhouette, including all leaves.

## Autumn woodland

The optional [habitat join](../integrations/sky_season.py) uses Touge's processed [現存植生図2024 (環境省生物多様性センター)](https://www.biodic.go.jp/ikimonomap.html) under the [Biodiversity Center terms](https://www.biodic.go.jp/copyright/terms_of_service.html). The connected route's 100 m clip contains 64 polygons, five from 2002 and 59 from 2004. Communities on this historical map are clues about groups of plants. They cannot identify the species, autumn date or present state of any tree.

For each registered V9 tree form, the join converts local east and north metres to the existing JGD2011 zone 8 survey grid using the recorded origin, then checks for a single containing polygon. It keeps the original up coordinate for the altitude calculation. Positions on an edge, in an overlap or in an unrecognised class follow the mixed response.

| Historic community | Existing tree forms | Strong colour recipes | Artist's interpretation |
| --- | ---: | ---: | --- |
| Conifer plantation, 540100 or 541101 | 4,029 | 0 | Green, including shorter crowns and all 1,874 explicit conifer models. |
| Hakone bamboo, 250105 | 3,826 | 0 | Olive to muted yellow with some scattered woody forms. |
| Beech, chestnut and oak groups, 130101, 220102 or 410101 | 1,808 | 886 | Vary local timing. Shorter crowns turn gradually with less orange. |
| Exposed rocky or windswept shrubland, 190000 | 27,997 | 10,253 | Broken stands of warm and green foliage with isolated crimson accents. |
| Mixed or unresolved | 15,101 | 5,963 | Reduce warmth and red. This includes 15,029 outside the mapped clip. |

The [loader](../site/sky-season-habitat.mjs) checks the V9 route and geometry, ordered file names and counts, then the bytes of the compressed and uncompressed packets. The 6,618 byte compressed packet holds one byte per tree in 541 original files. The asset costs 52,761 uncompressed bytes plus map bookkeeping. A colour draw copies the class into spare fractional bits of the existing tree channel, leaving the integer class at two. The vertex code reads those bits after selection. The shadow pass uses the original values. Compact distant trees use their original row number for the same class, crown treatment and wind hold. No extra texture unit or vertex attribute is needed.

## Private checks

```powershell
uv run --frozen pytest -q tests/test_sky_season.py
node --test --test-concurrency=1 site/sky-season*.test.mjs
uv run --frozen python -m integrations.sky_season
$env:TOUGE_SEASON_REPLAY='1'
node --test --test-concurrency=1 site/sky-season*.test.mjs
Remove-Item Env:TOUGE_SEASON_REPLAY
```

The optional replay checks hashes for V9's 26,632 base and 1,216,033 proposal root records. It excludes later optional layers. Among 52,761 tree forms, 16,740 have pigment strength below 0.22, 10,503 between 0.22 and 0.62 and 25,518 at least 0.62. The strong group includes 1,586 red recipes. These strengths precede texture masking and lighting. Only 1,966 of 8,110 trees at 850–899 m reach the strong group, compared with 5,241 of 7,381 at 1,000–1,049 m. These are design parameters on simulated roots, with no interpretation as observed seasonal percentages.

All 1,874 conifer forms and 51,763 existing straw mats bypass the pigment change. The 27,072 bamboo forms average a 14.8% olive blend before texture masking. Root counts alone cannot verify rendered colours, moving transitions or frame cost.

Private generation writes to `.work/skyline/lab/season`. Repeating with `--label confirm` produced a byte-identical manifest and packet. The [registration](../site/sky-season-habitat.mjs) accepts manifest SHA-256 `f9a122814fcd83568faa1fbe6b147cac6da072f0130ea2f5d30195b238cd4e3d`. The replay needs the original V9 stream and long-fade trial. It checks the registered order and all 192 long-fade tree identities, including the distant substitutes used when source cells leave the stream.

With the woodland option, 19,496 trees are below 0.22, 16,163 are in the middle band, and 17,102 reach 0.62. The latter include 721 crimson recipes. These counts apply before pigment masks and lighting.

## Review notes

The first woodland trial was checked at 18 daylight and 14 low-sun views. Each previous green and form-only image matched its counterpart pixel for pixel. All 18 daylight views also restored their green control exactly. Plant counts, submitted triangle counts and draw calls matched, although these counts alone say little about GPU time.

The problem spot was the right fence at 1 km. Measured over a whole daylight image, the share of pixels changing by 32 or more in any RGB channel fell from 4.36% to 3.58% on average across the route, but only from 15.33% to 15.10% at that bend. Most nearby tree forms projected along the fence fell inside the same broadleaf polygon. Shorter trees were turning as brightly as the highest crown. At the opening, the scrub rule also dulled a distinctive crimson tree.

The revised version varies broadleaf timing and colour with height, local cluster and seed. It retains a few strong red accents in windswept patches. In a paired CPU comparison with the earlier woodland version only 1,808 broadleaf and 1,469 scrub recipes changed. All 1,242,665 form-only recipes matched exactly, as did every tagged conifer, bamboo and unresolved tree.

The latest paired views use eight unchanged daylight poses from `autumn3`, ten recaptured at the correct field of view in `autumn3match`, and 14 from `autumn3low`. Ten daylight shots had inherited a different lens. Those first attempts were excluded. At matching positions and lenses, all 32 green and all 32 form-only images matched the prior version exactly. Every daylight return to green was also exact. Of the ten recaptures only stations 3, 4, 7 and 9 changed in the woodland trial.

| Camera | Daylight pixels changing by at least 32 levels against green, earlier → revised | Reading |
| --- | ---: | --- |
| Start lights | 7.95% → 9.05% | The left crown recovers a deep crimson. |
| Fuji opening | 10.34% → 10.41% | A stronger red in front of Fuji. Most foliage stays as before. |
| 1,000 m | 15.10% → 14.19% | More variation above the road. The right fence still has a bright stand. Low sun falls from 12.17% to 11.20%. |
| 2,000 m | 5.70% → 5.81% | Small groups of red and green around the amber woodland. |

## Optional colour on more distant forest

The [autumn hill study](../site/sky-season-vista.mjs) tests a separate colour change on the distant landscape only. It preserves the existing display luma of each supported sample. World coordinates group olive and bronze crowns. The colour fades in from 255 to 420 m, then fades out between 1,450 and 2,600 m. Strongly blue, very bright or very dark terrain is protected. The ground pass applies this after the two stand treatments and before weather. The plant studies above remain independent.

The [mask generator](../integrations/sky_season_vista.py) reads the existing uncut [Ministry of the Environment vegetation map](https://www.biodic.go.jp/ikimonomap.html) response used by the earlier relief study. Touge processed 現存植生図2024 (環境省生物多様性センター) under the [Biodiversity Center terms](https://www.biodic.go.jp/copyright/terms_of_service.html). Of 281 features, 83 are in the same three beech, oak and chestnut groups. The source dates are 2002 for 21 and 2004 for 62. The generator subtracts overlapping classifications and requires recent evidence for tall vegetation. Unknown, bamboo, plantation and exposed scrub land cannot qualify. It does not extend the near-tree clip to fill blank areas.

Sources include modified Copernicus Sentinel data 2023 and the local Shizuoka survey. 出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）, processed by Touge, Shizuoka Prefecture via [AIGID](https://registry.opendata.aws/virtualshizuoka/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Lake and exclusions © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). The [project source notes](../DATA_SOURCES.md) describe the input surveys.

The registered 20 m relief mask provides 976 qualifying cells. Each needs at least eight valid ground samples, at least 56% high cover, a low open-land score, no prior civil exclusion and at least 130 m of road clearance. The two 4 m stand masks supply 10,586 and 2,632 eligible samples after screening their neighbours. The highest confidence wins where sources overlap. A taper softens only the inside of the support. Each filtered 4 m sample's entire 8 m square must stay at least 5 m inside the mapped area.

The resulting R8 page has 30,578 active texels. It occupies 16,402 compressed bytes and 1,116,000 texture bytes. It uses the existing soil sampler on slot 38 only. All other materials need the original soil binding. There is no change to the existing two-channel inputs or the terrain, relief UVs, sky, road or depth. Leave the colour trial off when assessing the original controls.

For a private replay with the earlier relief and stand inputs present, run the following commands.

```powershell
uv run --frozen python -m integrations.sky_season_vista
uv run --frozen python -m integrations.sky_season_vista_review
uv run --frozen pytest -q tests/test_sky_season_vista.py
$env:TOUGE_SEASON_REPLAY='1'
node --test --test-concurrency=1 site/sky-season-vista.test.mjs
Remove-Item Env:TOUGE_SEASON_REPLAY
```

The [CPU replay](../integrations/sky_season_vista_review.py) uses 544 archived 327 × 184 terrain depth maps. With distance, relief edge and both forest studies active, 108 views have a change of at least four levels in any RGB channel under the original sun and 107 under low sun. In both cases 32 views have at least 100 changed samples. All eligible samples retained their incoming display luma to within 0.000001 levels. This screening precedes individual plant occlusion and final weather and does not measure frame rate.

Try a 94° field of view, pitch −7°, height 1.4 m and lateral offset −1.45 m. At 150 m and 6,350 m look right 31°. At 8,850 m look left 31°. The strongest estimated change at 150 m is on trees roughly 595 m away. Mean RGB shifts from 64/79/74 to 92/72/54 in the 970 qualifying terrain samples. Large areas of the summer vista intentionally stay cool where independent support is absent.

## Checking the distant pass in the viewer

[Zachary Allen's account of seasonal foliage for Forza Horizon 6](https://zacharyallen.artstation.com/projects/kwElPK?album_id=14953798) describes separate seasonal assets and textures. His [vegetation breakdown](https://zacharyallen.artstation.com/projects/RqEndm?album_id=14953798) also identifies billboards, alternate levels of detail and material setup. The transferable test here is whether the same stand reads consistently from different distances. Touge deliberately retains the summer geometry. It does not model leaf loss or claim to identify each tree from the air.

Across 24 matched camera and sun combinations, twelve showed visible changes. At 6,800 m looking right, 2,645 pixels changed. At 8,650 m looking left, 2,560 changed. The largest measured change in weighted display luminance was 1.27 levels out of 255. All original views returned exactly after disabling the distant colour, with the same plant, triangle and drawing counts. The narrow warm patch above the 8,650 m bend follows the mapped stand. The grey opening below it remains unclassified.
