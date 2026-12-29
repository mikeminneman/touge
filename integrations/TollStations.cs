// TOUGE STATIONS BEGIN
{
    string StationFile(string file) => Path.Combine(ir.Dir, "render", "touge_toll_stations." + file);
    if (dr2 is null || objRep["triangles"]!.GetValue<int>() != 197929 ||
        ApronHash(Path.Combine(ir.Dir, "stage.json")) != "@STAGE@" ||
        ApronHash(Path.Combine(ir.Dir, "collision.glb")) != "@COLLISION@" ||
        ApronHash(StationFile("json")) != "@MANIFEST@" ||
        ApronHash(StationFile("bin")) != "@BINARY@" ||
        ApronHash(StationFile("dds")) != "@TEXTURE@")
        throw new InvalidDataException("Changed B43 toll station input");

    const string stationKey = "strip:render/touge_toll_stations.dds";
    string PlazaKey(string role) => "strip:render/touge_plaza_" + role + ".dds";
    var stationParent = new Dictionary<string, int> { @PARENT@ };
    foreach (var (role, count) in stationParent)
    {
        var source = objSecs[PlazaKey(role)];
        if (source.Collision || source.Idx.Count != 3 * count ||
            source.Nrm.Count != source.Pos.Count || source.Uv.Count != source.Pos.Count ||
            source.Tan.Count != 0 || source.Uv1.Count != 0 || source.Uv2.Count != 0 ||
            source.Uv3.Count != 0 || source.Colors.Count != 0 || source.TanFlip.Count != 0)
            throw new InvalidDataException("Unexpected toll strip layout: " + role);
    }

    using var stationBin = new BinaryReader(File.OpenRead(StationFile("bin")));
    Vector3 ReadStationPoint()
    {
        var point = pl.ToPhysics(stationBin.ReadSingle(), stationBin.ReadSingle(), stationBin.ReadSingle());
        return PhysToUe(point.X, point.Y, point.Z);
    }
    Vector2 ReadStationUv() => new(stationBin.ReadSingle(), stationBin.ReadSingle());

    // One front and one back per native quad. Both use the original four
    // corners and strip UVs. Validate every range before deleting in reverse.
    var replacements = new (string role, int first, int count)[] { @RANGES@ };
    int[] stripOrder = [0,2,1,0,3,2,4,5,6,4,6,7];
    foreach (var (role, first, count) in replacements)
    {
        var source = objSecs[PlazaKey(role)];
        for (int at = first; at < first + count; at += 4)
        {
            int vertex = at * 2;
            for (int j = 0; j < 12; ++j)
                if (source.Idx[at * 3 + j] != vertex + stripOrder[j])
                    throw new InvalidDataException("Changed original toll winding");
            for (int j = 0; j < 4; ++j)
            {
                int front = vertex + j, back = front + 4;
                var expectedPoint = ReadStationPoint();
                var expectedUv = ReadStationUv();
                if (Vector3.Distance(source.Pos[front], expectedPoint) > 0.20f ||
                    Vector2.Distance(source.Uv[front], expectedUv) > 0.00001f ||
                    source.Pos[front] != source.Pos[back] || source.Uv[front] != source.Uv[back] ||
                    source.Nrm[front] != -source.Nrm[back])
                    throw new InvalidDataException("Changed native plaza position, UV or normal");
            }
        }
    }
    foreach (var (role, first, count) in replacements.Reverse())
    {
        var source = objSecs[PlazaKey(role)];
        int offset = first * 2, size = count * 2;
        source.Idx.RemoveRange(first * 3, count * 3);
        source.Pos.RemoveRange(offset, size);
        source.Nrm.RemoveRange(offset, size);
        source.Uv.RemoveRange(offset, size);
        for (int j = 0; j < source.Idx.Count; ++j)
        {
            uint old = source.Idx[j];
            if (old >= offset + size) source.Idx[j] = old - (uint)size;
            else if (old >= offset) throw new InvalidDataException("Protected face shared a removed corner");
        }
    }

    // Stage IR is east, LAS Z, south in metres. UE swaps the last two
    // components, and its clockwise front winding needs no further flip.
    double theta = pl.ThetaDeg * Math.PI / 180.0;
    double cosT = Math.Cos(theta), sinT = Math.Sin(theta);
    void ReadStationPart(ProcMesh.Section destination, int vertices, int triangles)
    {
        if (stationBin.ReadInt32() != vertices || stationBin.ReadInt32() != triangles)
            throw new InvalidDataException("Wrong station stream layout");
        int start = destination.Pos.Count;
        for (int j = 0; j < vertices; ++j)
        {
            destination.Pos.Add(ReadStationPoint());
            float nx = stationBin.ReadSingle(), ny = stationBin.ReadSingle(), nz = stationBin.ReadSingle();
            var normal = new Vector3((float)(cosT*nx + sinT*nz), (float)(-sinT*nx + cosT*nz), ny);
            if (!(Math.Abs(normal.LengthSquared() - 1) < 0.0001f))
                throw new InvalidDataException("Invalid station normal");
            destination.Nrm.Add(normal);
            destination.Uv.Add(ReadStationUv());
        }
        int ReadIndex()
        {
            uint value = stationBin.ReadUInt32();
            if (value >= vertices) throw new InvalidDataException("Invalid station index");
            return start + (int)value;
        }
        for (int j = 0; j < triangles; ++j)
        {
            int ia = ReadIndex(), ib = ReadIndex(), ic = ReadIndex();
            var normal = Vector3.Cross(destination.Pos[ic] - destination.Pos[ia], destination.Pos[ib] - destination.Pos[ia]);
            if (!(normal.LengthSquared() > 0 &&
                Vector3.Dot(normal, destination.Nrm[ia]) > 0 &&
                Vector3.Dot(normal, destination.Nrm[ib]) > 0 &&
                Vector3.Dot(normal, destination.Nrm[ic]) > 0))
                throw new InvalidDataException("Collapsed or reversed toll face");
            destination.Idx.Add((uint)ia);
            destination.Idx.Add((uint)ib);
            destination.Idx.Add((uint)ic);
        }
    }
    ReadStationPart(objSecs[PlazaKey("kerb")], 244, 224);
    var stationSection = new ProcMesh.Section();
    ReadStationPart(stationSection, @VERTICES@, 20628);
    if (stationBin.BaseStream.Position != stationBin.BaseStream.Length || !objSecs.TryAdd(stationKey, stationSection))
        throw new InvalidDataException("Unexpected or repeated station geometry");
    objRep["triangles"] = 218157;

    // Inspect every protected corner after material assignment and UV wrapping.
    var stationChecks = new List<Action>();
    void WatchStation(string key, int count)
    {
        var current = objSecs[key];
        if (current.Idx.Count != 3 * count || current.Collision)
            throw new InvalidDataException("Bad toll output count");
        var positions = current.Pos.ToArray();
        var normals = current.Nrm.ToArray();
        var coords = current.Uv.ToArray();
        var indices = current.Idx.ToArray();
        stationChecks.Add(() =>
        {
            int at = sections.IndexOf(current);
            if (at < 0 || sections.LastIndexOf(current) != at || current.Collision ||
                sectionNames[at]!.GetValue<string>() != "objects:" + key ||
                !positions.SequenceEqual(current.Pos) || !indices.SequenceEqual(current.Idx) ||
                !normals.SequenceEqual(current.Nrm) || !coords.SequenceEqual(current.Uv))
                throw new InvalidDataException("Changed station section after wrapping: " + key);
        });
    }
    foreach (var (role, count) in new Dictionary<string, int> { @RESULT@ })
        WatchStation(PlazaKey(role), count);
    WatchStation(stationKey, 20628);
    tollStationFinish = () =>
    {
        foreach (var checkStation in stationChecks) checkStation();
        r["touge_toll_stations"] = JsonNode.Parse("""@RECEIPT@""");
    };
}
// TOUGE STATIONS END
