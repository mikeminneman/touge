# How ACR draws grass fields

**Minami research · 4.VG.009 · 29 December 2026**

The [Minami silvergrass pilot](GRASS.md) now tests a stage-specific pack against the existing ACR grass shader. The visual target is a hillside that stays covered from the road and from a stopped car inside the brush. The earlier eight-root check covered package structure. The field comparison adds 3,905 original patches and awaits a drive.

## What the local packages show

The offline check used the Build 43 reference view, the matching game mappings and the pinned reader. It examined material properties, parent chains, switch overrides, texture formats and mesh buffers. The custom opaque package was mounted separately from the original game installation. The figures below describe assets and settings. ACR has yet to draw the custom plant on the stage.

| Native example | Observed geometry and material | Lesson for Minami |
| --- | --- | --- |
| `SM_Greengrass_Extended_long_01` | 5.83 × 5.98 m plan bounds, top 0.82 m above pivot. 240, 108 and 64 triangles. One UV set. The lower levels use a separate material with wind, interaction and terrain blending disabled. | Reuse broad irregular patches on smooth ground. A bounding rectangle overstates actual leaf coverage. |
| `SM_Drygrass04a` | 2.35 × 1.74 m, 78 triangles, one UV set and no vertex colours. `SM_Drygrass04` uses the same material with a colour buffer. | Good matched controls for testing whether custom cards need painted vertex weights. |
| `SM_HighGrass_01` | 1.51 × 1.65 m, 27 triangles, six UV sets. Its foliage type specifies the field-area material, whereas the mesh has a different default slot. | A useful height and density reference. Copying the mesh reference alone can miss placement-level material overrides. |
| `SM_Grass01/03/04/09/17` | Each is a flat, four-triangle billboard with two UV sets. Their foliage types specify 20–40 m culling. | Try as short local fill. The stock examples do not establish that billboards are a distant LOD. |
| Original opaque bamboo control | 2.42 × 2.34 m, 1,800 triangles, single LOD, one UV set, no vertex colours. Its material resolves to `M_Simple` with instancing enabled. | A package and close-detail control. Filling an entire hillside with this version would be expensive. |

The reader resolved instancing support on 64 ground-cover meshes and five grass billboards. Two more ground-cover packages lacked readable LOD0 vertices and were excluded. The separate custom control also passed. Of 104 ground-cover material instances scanned, 103 lead to `M_GrassNew` and one leads to `M_Simple`. This includes the extended patch’s unusually named LOD material. The installed catalog lists 51 SM5 and 51 SM6 shader archive paths. These counts do not identify the active graphics target or prove a shader will draw in a mod.

## What to reuse

- **Grass and bamboo leaves.** `M_GrassNew` is masked, two-sided, uses foliage shading, has a 0.10 clip threshold and enables instanced static meshes. It references vertex colour and per-instance fade. Many native meshes carry root-to-tip gradients. The precise channel meanings are unverified. The browser trial uses a 0.40 cutoff, so check silhouette and coverage across mip levels instead of copying its alpha unchanged.
- **Cutout control.** `MI_FallenLeaf` has three direct texture inputs and explicitly disables wind, interaction and colour variation. Use original artwork. Its colour and opacity are sRGB BC3, normal and roughness linear BC3, and specular mask linear BC1. Do not assume a two-channel BC5 normal can preserve the same data. `MI_Sorrel` also disables terrain blending, but its source mesh has eight UV channels.
- **Wind and vehicle response.** `MI_Drygrass04` enables interaction, inherits wind settings and supplies a wind intensity of 0.006. Its specular texture uses sRGB BC1. `MI_Drygrass03` explicitly enables wind and interaction and disables runtime virtual texture (RVT) base colour. This is a useful comparison where the mod lacks the original landscape data. The latter also has extra texture inputs. An absent override can inherit a setting.
- **Billboards.** `M_GrassBillboard` uses separate opacity, detail, variation and normal textures. Test its native geometry first. An ordinary crossed card can have the wrong orientation or UV layout.
- **Trees and horizons.** `M_SpeedTree` and `M_Impostor` reference per-instance custom data. Tree billboards and `M_TreelineMaster` are candidates for distant silhouettes. Keep these out of the first near-ground test.

ACR’s interactive grass manager references a Niagara compute renderer, a car volume texture, a grass render target and a gameplay parameter collection with vehicle speed and position. The environment collection exposes global wind and foliage distance scale. This is evidence of an interaction system. Whether our stage feeds those inputs and custom placements respond correctly requires a drive. There is no evidence here that this system populates empty hillsides.

## Build the field before detailing it

[Outerra’s grass study](https://outerra.blogspot.com/2012/05/procedural-grass-rendering.html) derives both distant vegetation and nearby blades from one canopy description. Each coarser level halves blade count and doubles blade width. [Sucker Punch](https://blog.playstation.com/2021/01/12/how-stunning-visual-effects-bring-ghost-of-tsushima-to-life/) combines procedural grass with modelled plumes and coordinated gusts.

For the 200 m Minami study, generate a map of vegetation type, height, colour and cover offline. Fill suitable ground out to the recovery areas. Keep surveyed gaps, exposed rock, drainage, pavement, the toll floors, road sightlines and protected views open. Derive the distant colour and silhouette, the field patches and the detailed fringe from this same map. A terrain colour change alone cannot preserve height or hide objects behind tall grass. Use smaller patches across sharp slope changes and check multiple ground contacts across each footprint. Keep the driving surface and collision unchanged.

Compare the existing stage, stock grass patches and original masked patches with the same camera, light and coverage map. Measure what fraction of suitable ground shows through at each distance, changes in the outline while moving, and frame-time percentiles. Check both sides of the leaves, shadowed banks, weather, wind, the bumper and a stopped off-road view. The pinned builder applies its 100–150 m rule only to `/Game/Foliage/GroundCover/`. Set distances explicitly for custom assets and check that the material actually fades. Instancing saves submission work but overlapping masked surfaces can still be expensive.

## When to open Unreal

The [standalone UE 5.6.1 project](../integrations/grass_unreal.py) takes the same original meshes, masks and transformations as the native trial. A separate namespaced content pack preserves an existing shader variant and its expected inputs. The [pinned writer](https://github.com/icq4ever/ACRMapGenerator/blob/a956e4851bda3d8bf821878a00b4a785a4122e81/builder/tools/acr-ref/DropIn.cs#L170-L196) can rename three texture references. Offline readback resolved all three grass maps. Keep game references local and distribute only original or permitted content.

If existing variants cannot produce a stable cutout, suitable lighting or motion, cook a small original masked material with instancing enabled in a separate Windows project. Check the selected graphics target. Test inline shader code first. A shared library requires host discovery. [Epic’s material instance guide](https://dev.epicgames.com/documentation/en-us/unreal-engine/instanced-materials-in-unreal-engine?application_version=5.6), [packaging settings](https://dev.epicgames.com/documentation/en-us/unreal-engine/project-section-of-the-unreal-engine-project-settings?application_version=5.6) and [shader library API](https://dev.epicgames.com/documentation/en-us/unreal-engine/API/Runtime/RenderCore/FShaderCodeLibrary?application_version=5.6) explain the distinction.

ACR uses a [customized engine](https://assettocorsa.gg/assetto-corsa-rally-early-access-out-now-on-steam/). A successful editor preview or stock cook cannot certify game compatibility. The stock 5.6.1 editor is now installed locally. An editor project by itself would not add a runtime GPU grass generator to ACR. The lead retains packaging and drive coordination. The game installation remains unchanged by this pilot.
