// Use only existing mesh imports. Append numbered, collision-free components
// to the existing actor. Bound each cluster tree to its own local square.
using System.Globalization;
using System.Numerics;
using System.Text.Json;
using CUE4Parse.FileProvider;
using CUE4Parse.MappingsProvider;
using static AcrRef.FoliageNative;

namespace AcrRef;

internal sealed record Layer(string path,string name,int metres,Dictionary<string,int[]> cull_cm);
internal sealed record Job(string cell,string output,string ids,string previous,Dictionary<string,string> models,
    Layer[] layers,Dictionary<string,double> placement);
internal readonly record struct Plant(string Id,double[] Matrix);

internal static partial class FoliageNative
{
    static double[] Pose(JsonElement row, StageBuild.Placement stage)
    {
        // Compute basis vectors without a large translation. Differencing two
        // float positions at 8 km can distort a short blade or tree trunk.
        double[] p = [row[2].GetDouble(),row[3].GetDouble(),row[4].GetDouble()];
        Quaternion q = new(row[5].GetSingle(),row[6].GetSingle(),row[7].GetSingle(),row[8].GetSingle());
        Vector3 scale = new(row[9].GetSingle(),row[10].GetSingle(),row[11].GetSingle());
        FoliageNative.Check(Math.Abs(q.LengthSquared()-1) < .0001 && scale.X > 0 && scale.Y > 0 && scale.Z > 0,
              "Invalid plant quaternion or scale");
        var local = Matrix4x4.CreateScale(scale) * Matrix4x4.CreateFromQuaternion(Quaternion.Normalize(q));
        var m = GameMeshInstances.UeMatrix(local, v => stage.ToUe([v.X,v.Y,v.Z]));
        var at = stage.ToUe(p);
        m[12] = at.X; m[13] = at.Y; m[14] = at.Z;
        FoliageNative.Check(m.All(double.IsFinite) && GameMeshInstances.Det(m)>0,"Non-finite or mirrored pose");
        return m;
    }

    static void Write(DefaultFileProvider provider,string path)
    {
        CultureInfo.CurrentCulture=CultureInfo.InvariantCulture;
        var job = JsonSerializer.Deserialize<Job>(File.ReadAllBytes(path))!;
        var p=job.placement;
        var stage=new StageBuild.Placement(p["theta_deg"],p["cx"],p["cz"],p["tx"],p["tz"],p["dy"],p["slack_m"]);
        var ids=new HashSet<string>(File.ReadLines(job.previous),StringComparer.Ordinal);
        var groups=new SortedDictionary<(int layer,string key,int x,int z),List<Plant>>();
        int total=0;
        for (int layer=0;layer<job.layers.Length;layer++)
        {
            var field=job.layers[layer];
            int start=total;
            foreach(var line in File.ReadLines(field.path))
            {
                using var tree=JsonDocument.Parse(line);
                var row=tree.RootElement;
                int count=row.GetArrayLength();
                FoliageNative.Check(count is 12 or 16,"Expected 12 or 16 columns");
                string id=row[0].GetString()!, key=row[1].GetString()!;
                FoliageNative.Check(!string.IsNullOrWhiteSpace(id) && ids.Add(id) && job.models.ContainsKey(key),$"Unknown template or duplicate id {id}");
                if (count==16)
                {
                    double radius=row[12].GetDouble(),height=row[13].GetDouble();
                    FoliageNative.Check(radius>0 && height>0 && double.IsFinite(radius+height) &&
                          !string.IsNullOrWhiteSpace(row[14].GetString()) && !string.IsNullOrWhiteSpace(row[15].GetString()),
                          $"Wrong QA fields {id}");
                }
                int x=checked((int)Math.Floor(row[2].GetDouble()/field.metres));
                int z=checked((int)Math.Floor(row[4].GetDouble()/field.metres));
                if(!groups.TryGetValue((layer,key,x,z),out var group))
                    groups[(layer,key,x,z)] = group=new List<Plant>();
                group.Add(new Plant(id,Pose(row,stage)));
                total++;
            }
            FoliageNative.Check(total>start,"Empty source layer");
        }
        var cell=new LegacyPackage(job.cell);
        var placements=new GameMeshInstances(()=>provider);
        placements.WritePlants(cell,provider.MappingsForGame!,job,groups,total);
        var saved=cell.Save();
        FoliageNative.Check(!File.Exists(job.output),"Existing output cell");
        Directory.CreateDirectory(Path.GetDirectoryName(job.output)!);
        File.WriteAllBytes(job.output,saved.uasset);
        File.WriteAllBytes(Path.ChangeExtension(job.output,".uexp"),saved.uexp);
    }
}

internal sealed partial class GameMeshInstances
{
    internal void WritePlants(LegacyPackage cell,TypeMappings mappings,Job job,
        SortedDictionary<(int layer,string key,int x,int z),List<Plant>> groups,int total)
    {
        var props=new Props(mappings);
        var (actor,actorClass)=Owner(cell);
        int root=Enumerable.Range(0,cell.ExportCount).Single(i => cell.ExportOuter(i)==actor+1 && cell.ExportName(i)=="Root")+1;
        FoliageNative.Check(actor==1753 && root==893 && cell.ExportCount==1892,"Wrong parent actor");
        int engine=cell.FindImport("/Script/CoreUObject","Package",0,"/Script/Engine");
        int cls=cell.FindImport("/Script/CoreUObject","Class",engine,HismClass);
        int cdo=cell.FindImport("/Script/Engine",HismClass,engine,"Default__"+HismClass);
        FoliageNative.Check(cls<0 && cdo<0,"HISM class not present");
        var taken=Enumerable.Range(0,cell.ExportCount).Select(cell.ExportName).ToHashSet();
        var ordinal=new Dictionary<string,int>();
        var children=new List<int>();
        long bytes=0;
        int nodes=0,seen=0;
        using var file=new FileStream(job.ids,FileMode.CreateNew,FileAccess.Write);
        using var output=new Utf8JsonWriter(file);
        output.WriteStartObject();
        output.WritePropertyName("component_list");
        output.WriteStartArray();
        foreach(var ((layer,key,x,z),group) in groups)
        {
            string path=job.models[key],shortName=path[(path.LastIndexOf('/')+1)..],prefix=HismPrefix+shortName;
            bool original=path is "/Game/TougeBrush/Hedge/SM_Hedge_Bamboo" or "/Game/TougeBrush/Hedge/SM_Hedge_Coppice";
            int package=original
                ? cell.FindOrAddImport("/Script/CoreUObject","Package",0,path)
                : cell.FindImport("/Script/CoreUObject","Package",0,path);
            int mesh=original
                ? cell.FindOrAddImport("/Script/Engine","StaticMesh",package,shortName)
                : cell.FindImport("/Script/Engine","StaticMesh",package,shortName);
            FoliageNative.Check(package<0 && mesh<0 && (original || taken.Contains(prefix)),$"Unregistered mesh {path}");
            var info=Info(path);
            FoliageNative.Check(Instanced(path,null).ok && info.LodCount>0 && info.Extent.All(n=>n>0),"Missing mesh, instancing or bounds");
            var field=job.layers[layer];
            var cull=field.cull_cm[key];
            foreach(var batch in group.Chunk(8192))
            {
                int number=ordinal.GetValueOrDefault(prefix);
                while(!taken.Add($"{prefix}_{number}")) number++;
                ordinal[prefix]=++number;
                string name=$"{prefix}_{number-1}";
                int perLeaf=Math.Clamp(16384/info.Lod0Vertices,1,1024);
                var tree=Tree.Build(batch.Select(r=>r.Matrix).ToList(),info,perLeaf);
                var rows=tree.Order.Select(i=>batch[i]).ToList();
                var data=props.Hism(mesh,null,root,rows.Select(r=>r.Matrix).ToList(),tree,info,
                    Seed(name),(cull[0],cull[1]),solid:false);
                var decoded=Parse(props,HismClass,data);
                FoliageNative.Check(decoded.Error is null && decoded.Creation==3 && decoded.Attach==root && decoded.Mesh==mesh &&
                      decoded.CullStart==cull[0] && decoded.CullEnd==cull[1] && decoded.CustomFloats==0 &&
                      decoded.Matrices.Count==rows.Count,"Incorrect component or cull range");
                if(TreeProblem(decoded,info) is string reason) throw new InvalidDataException(name+": "+reason);
                for(int i=0;i<rows.Count;i++)
                    FoliageNative.Check(decoded.Matrices[i].SequenceEqual(rows[i].Matrix),"Changed pose");
                int id=cell.AddExport(cls,cdo,actor+1,prefix,number,0,true,data);
                cell.SetExportDeps(id-1,[],[mesh,root],[cls,cdo],[actor+1]);
                FoliageNative.Check(cell.ExportName(id-1)==name,"Component name mismatch");
                children.Add(id);
                JsonSerializer.Serialize(output,new {
                    export=name, @class=HismClass, mesh=path, material=(string?)null, templates=new[]{key},
                    instances=rows.Count, bytes=data.Length, ids=rows.Select(i=>i.Id),
                    layer=field.name, square=new[]{x,z}, metres=field.metres, cull_cm=cull,
                    clusters=tree.Nodes.Count, vertices=info.Lod0Vertices, triangles=info.Lod0Triangles
                });
                output.Flush();
                bytes+=data.Length;
                nodes+=tree.Nodes.Count;
                seen+=rows.Count;
            }
            group.Clear();
        }
        output.WriteEndArray();
        output.WriteNumber("components",children.Count);
        output.WriteNumber("clusters",nodes);
        output.WriteNumber("instances",seen);
        output.WriteNumber("bytes",bytes);
        output.WriteEndObject();
        FoliageNative.Check(seen==total && total>0,"Missing instance");
        var owner=props.AppendInstanceComponents(cell.GetExportData(actor),actorClass,children);
        cell.SetExportData(actor,owner);
        cell.AddExportDeps(actor,"CBS",children);
        FoliageNative.Check(ReadInstanceComponents(props,actorClass,owner).Count==43+children.Count,"Wrong owner");
        Console.WriteLine($"Wrote {seen} placements, {children.Count} components, {nodes} clusters, {bytes} bytes");
    }
}
