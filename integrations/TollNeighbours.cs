// TOUGE NEIGHBOURS BEGIN
{
    const string directory = "touge_landmark_v2/";
    string HouseFile(string name) => Path.Combine(ir.Dir, "render", name);
    if (dr2 is null || objRep["triangles"]!.GetValue<int>() != 197929 ||
        ApronHash(HouseFile("touge_neighbours.bin")) != "@BINARY@" ||
        ApronHash(HouseFile("touge_neighbours.json")) != "@MANIFEST@")
        throw new InvalidDataException("Stale building inputs");
    using var streamN = new BinaryReader(File.OpenRead(HouseFile("touge_neighbours.bin")));
    double angleN = pl.ThetaDeg * Math.PI / 180;
    double cosN = Math.Cos(angleN), sinN = Math.Sin(angleN);

    ProcMesh.Section ReadHouse(int nv, int nf)
    {
        if (streamN.ReadInt32() != nv || streamN.ReadInt32() != nf)
            throw new InvalidDataException("Changed building layout");
        var dest = new ProcMesh.Section();
        for (int j = 0; j < nv; ++j)
        {
            var point = pl.ToPhysics(streamN.ReadSingle(), streamN.ReadSingle(), streamN.ReadSingle());
            dest.Pos.Add(PhysToUe(point.X, point.Y, point.Z));
            float nx = streamN.ReadSingle(), ny = streamN.ReadSingle(), nz = streamN.ReadSingle();
            var normal = new Vector3((float)(cosN*nx + sinN*nz), (float)(-sinN*nx + cosN*nz), ny);
            var uv = new Vector2(streamN.ReadSingle(), streamN.ReadSingle());
            if (!(Math.Abs(normal.LengthSquared()-1) < 0.0001f && uv.X >= 0 && uv.X <= 1 && uv.Y >= 0 && uv.Y <= 1))
                throw new InvalidDataException("Invalid building normal or UV");
            dest.Nrm.Add(normal);
            dest.Uv.Add(uv);
        }
        for (int j = 0; j < nf; ++j)
        {
            int a = streamN.ReadInt32(), b = streamN.ReadInt32(), c = streamN.ReadInt32();
            if ((uint)a >= nv || (uint)b >= nv || (uint)c >= nv)
                throw new InvalidDataException("Invalid building index");
            var normal = Vector3.Cross(dest.Pos[c]-dest.Pos[a], dest.Pos[b]-dest.Pos[a]);
            if (!(Vector3.Dot(normal,dest.Nrm[a]) > 0 && Vector3.Dot(normal,dest.Nrm[b]) > 0 &&
                Vector3.Dot(normal,dest.Nrm[c]) > 0))
                throw new InvalidDataException("Collapsed or inverted building face");
            dest.Idx.Add((uint)a);
            dest.Idx.Add((uint)b);
            dest.Idx.Add((uint)c);
        }
        return dest;
    }
    var namesN = new (int slot, string name, int old, int nv, int nf)[] { @ROWS@ };
    var bindN = new List<Action>();
    var checkN = new List<Action>();
    foreach (var (slot, name, prior, nv, nf) in namesN)
    {
        string file = name + ".dds";
        string key = "strip:render/" + file, replacement = "strip:render/" + directory + file;
        if (ApronHash(HouseFile(directory + file)) != "@TEXTURE@" ||
            !objSecs.Remove(key, out var old) || old.Collision || old.Idx.Count != 3*prior ||
            old.Pos.Count != 2*prior || old.Uv.Count != old.Pos.Count || old.Nrm.Count != old.Pos.Count)
            throw new InvalidDataException("Changed original landmark or facade atlas");
        var componentN = ReadHouse(nv, nf);
        objSecs.Add(replacement, componentN);
        var posN = componentN.Pos.ToArray();
        var normalsN = componentN.Nrm.ToArray();
        var indicesN = componentN.Idx.ToArray();
        var uvN = componentN.Uv.ToArray();
        bindN.Add(() =>
        {
            if (sections[slot] != componentN || sectionNames[slot]!.GetValue<string>() != "objects:" + replacement ||
                objRep[replacement]!.GetValue<string>() != $"{nf} triangles, render/{directory}{file} through a MIC" ||
                objRep.ContainsKey(key))
                throw new InvalidDataException("Wrong landmark section or texture");
            // The subfolder selects the trial DDS. Preserve the original material,
            // section identity and slot in the renderer and record the actual input.
            sectionNames[slot] = "objects:" + key;
            objRep.Remove(replacement);
            objRep[key] = $"{nf} triangles, render/{directory}{file} through a MIC";
            objSecs.Remove(replacement);
            objSecs.Add(key, componentN);
        });
        checkN.Add(() =>
        {
            if (sections[slot] != componentN || sectionNames[slot]!.GetValue<string>() != "objects:" + key ||
                componentN.Collision || !posN.SequenceEqual(componentN.Pos) || !indicesN.SequenceEqual(componentN.Idx) ||
                !normalsN.SequenceEqual(componentN.Nrm) || !uvN.SequenceEqual(componentN.Uv))
                throw new InvalidDataException("Changed building after UV wrap");
        });
    }
    var updatedN = ReadHouse(12728,5728);
    if (streamN.BaseStream.Position != streamN.BaseStream.Length)
        throw new InvalidDataException("Trailing building data");
    bindNeighbours = () => { foreach (var actionN in bindN) actionN(); };
    finishNeighbours = () =>
    {
        foreach (var actionN in checkN) actionN();
        // The original station guard has now verified every post-wrap parent
        // attribute. Replace only the first Hakone roof and keep the tail verbatim.
        const string keyN = "strip:render/touge_toll_stations.dds";
        var parentN = sections[35];
        if (parentN.Collision || parentN.Pos.Count != 44080 || parentN.Idx.Count != 20628*3 ||
            parentN.Nrm.Count != 44080 || parentN.Uv.Count != 44080 || parentN.Tan.Count != 0 ||
            parentN.Uv1.Count != 0 || parentN.Uv2.Count != 0 || parentN.Uv3.Count != 0 ||
            parentN.Colors.Count != 0 || parentN.TanFlip.Count != 0 ||
            sectionNames[35]!.GetValue<string>() != "objects:" + keyN ||
            objRep["triangles"]!.GetValue<int>() != 218157 ||
            objRep[keyN]!.GetValue<string>() != "20628 triangles, render/touge_toll_stations.dds through a MIC" ||
            r["touge_toll_stations"]!["sha256"]!.GetValue<string>() != "@CONTROL@" ||
            !parentN.Pos.Take(6192).SequenceEqual(updatedN.Pos.Take(6192)) ||
            !parentN.Nrm.Take(6192).SequenceEqual(updatedN.Nrm.Take(6192)) ||
            !parentN.Idx.Take(3096*3).SequenceEqual(updatedN.Idx.Take(3096*3)))
            throw new InvalidDataException("Wrong station roof or parent receipt");
        updatedN.Pos.AddRange(parentN.Pos.Skip(6192));
        updatedN.Nrm.AddRange(parentN.Nrm.Skip(6192));
        updatedN.Uv.AddRange(parentN.Uv.Skip(6192));
        foreach (uint ix in parentN.Idx.Skip(3096*3))
        {
            if (ix < 6192 || ix >= 44080) throw new InvalidDataException("Shared roof corner");
            updatedN.Idx.Add(ix + (12728u-6192u));
        }
        if (updatedN.Pos.Count != 50616 || updatedN.Idx.Count != 23260*3)
            throw new InvalidDataException("Missing station tail");
        sections[35] = updatedN;
        objSecs[keyN] = updatedN;
        objRep[keyN] = "23260 triangles, render/touge_toll_stations.dds through a MIC";
        objRep["triangles"] = 232291;
        r["touge_neighbours"] = JsonNode.Parse("""@RECEIPT@""");
    };
}
// TOUGE NEIGHBOURS END
