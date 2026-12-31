// Separate mounted reader. Read only the added components and their mesh
// references. No game files or material payloads are copied to the report.
using System.Text.Json;
using CUE4Parse.FileProvider;
using CUE4Parse.UE4.Assets;
using CUE4Parse.UE4.Assets.Exports.Component.StaticMesh;
using CUE4Parse.UE4.Assets.Exports.StaticMesh;
using CUE4Parse.UE4.Objects.UObject;

namespace AcrRef;

internal static partial class FoliageNative
{
    static void CheckMount(DefaultFileProvider db,string path,string folder)
    {
        var pkg=(IoPackage)db.LoadPackage(path);
        using var proof=JsonDocument.Parse(File.ReadAllBytes(Path.Combine(folder,"hism.json")));
        var receipt=proof.RootElement.GetProperty("component_list");
        Check(pkg.ExportMap.Length==1892+receipt.GetArrayLength(),"Wrong mounted component count");
        var seen=new HashSet<string>();
        using var data=new BinaryWriter(new FileStream(Path.Combine(folder,"mounted.bin"),FileMode.CreateNew,FileAccess.Write));
        int total=0,clusters=0;
        for(int i=0;i<pkg.ExportMap.Length;i++)
        {
            var name=pkg.CreateFNameFromMappedName(pkg.ExportMap[i].ObjectName).Text;
            if(i<1892) { seen.Add(name); continue; }
            var record=receipt[i-1892];
            Check(seen.Add(name) && name==record.GetProperty("export").GetString(),"Duplicate or changed export "+name);
            if(pkg.ExportsLazy[i].Value is not UHierarchicalInstancedStaticMeshComponent h) throw new InvalidDataException(name);
            var owner=h.GetOrDefault<FPackageIndex>("AttachParent")?.ResolvedObject;
            var mesh=h.GetOrDefault<FPackageIndex>("StaticMesh")?.Load<UStaticMesh>();
            var cull=record.GetProperty("cull_cm");
            Check(owner?.Name.Text=="Root" && owner.Outer?.Name.Text.StartsWith("SplinesActor")==true &&
                mesh?.GetPathName().Split('.')[0]==record.GetProperty("mesh").GetString() &&
                h.GetOrDefault<bool>("bDisableCollision") && (h.OverrideMaterials?.Length ?? 0)==0 &&
                h.GetOrDefault<int>("InstanceStartCullDistance")==cull[0].GetInt32() &&
                h.GetOrDefault<int>("InstanceEndCullDistance")==cull[1].GetInt32() &&
                h.GetOrDefault<int>("NumCustomDataFloats")==0,"Wrong attachment, mesh, collision or culling "+name);
            int count=record.GetProperty("instances").GetInt32();
            Check(h.PerInstanceSMData?.Length==count && h.GetOrDefault<int>("NumBuiltInstances")==count &&
                  h.ClusterTree?.Length==record.GetProperty("clusters").GetInt32(),"Wrong native cluster or root count "+name);
            foreach(var item in h.PerInstanceSMData!)
            {
                var t=item.TransformData;
                data.Write((float)t.Translation.X); data.Write((float)t.Translation.Y); data.Write((float)t.Translation.Z);
                data.Write((float)t.Scale3D.X); data.Write((float)t.Scale3D.Y); data.Write((float)t.Scale3D.Z);
                data.Write((float)t.Rotation.X); data.Write((float)t.Rotation.Y); data.Write((float)t.Rotation.Z); data.Write((float)t.Rotation.W);
            }
            total+=count; clusters+=h.ClusterTree!.Length;
        }
        Console.WriteLine($"Mounted {total} original additions in {clusters} cluster nodes");
    }
}
