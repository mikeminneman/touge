// Optional build-time smoothing of the internal rock boundary. Positions
// are centimetres, the result is an interpolation fraction on a welded edge.
// No edits to the source vertices, underlying plane, or class decisions.
internal static class TougeCutbank
{
    private sealed class Cut
    {
        internal int Count;
        internal (int, int) Left, Right;
        internal float T, Next, Low, High;
        internal Vector3 Start, Edge, Point;
        internal bool Interior;
    }

    internal static Dictionary<(int, int), float> Fractions(
        IReadOnlyList<Vector3> positions, IReadOnlyList<uint> indices,
        int[] ids, IReadOnlyList<int> first, float[] degrees)
    {
        var nodes = new Dictionary<(int, int), Cut>();
        void Link((int, int) key, (int, int) other)
        {
            if (!nodes.TryGetValue(key, out var cut))
            {
                var (i, j) = key;
                float t = (55f - degrees[i]) / (degrees[j] - degrees[i]);
                var a = positions[first[i]];
                var edge = positions[first[j]] - a;
                var length = edge.Length();
                if (!(length > 0.00001f && t >= 0 && t <= 1))
                    throw new InvalidDataException("Invalid cutbank crossing");
                // Reserve one millimetre for single-precision stage coordinates.
                float limit = Math.Min(.35f, 24.9f / length);
                cut = new Cut {
                    Start = a, Edge = edge, T = t,
                    Interior = t > .001f && t < .999f && Math.Min(degrees[i], degrees[j]) > 35f,
                    Low = Math.Min(t, Math.Max(.05f, t - limit)),
                    High = Math.Max(t, Math.Min(.95f, t + limit))
                };
                nodes.Add(key, cut);
            }
            if (cut.Count == 0) cut.Left = other;
            if (cut.Count == 1) cut.Right = other;
            cut.Count++;
        }

        // A mixed triangle has one vertex on one side and two on the other.
        // Keep exact 55 degree ties as fixed endpoints for nearby segments.
        static (int, int) Pair(int a, int b) => a < b ? (a, b) : (b, a);
        for (int k = 0; k < indices.Count; k += 3)
        {
            int a = ids[indices[k]], b = ids[indices[k + 1]], c = ids[indices[k + 2]];
            bool pa = degrees[a] >= 55f, pb = degrees[b] >= 55f, pc = degrees[c] >= 55f;
            if (pa == pb && pb == pc) continue;
            if (pa == pb) (a, c) = (c, a);
            else if (pa == pc) (a, b) = (b, a);
            var ab = Pair(a, b);
            var ac = Pair(a, c);
            Link(ab, ac);
            Link(ac, ab);
        }

        // Simultaneous updates prevent changes with face order. Project the
        // length-weighted target onto the original edge and cap total travel.
        for (int pass = 0; pass < 2; pass++)
        {
            foreach (var p in nodes.Values)
                p.Point = p.Start + p.T * p.Edge;
            foreach (var p in nodes.Values)
            {
                p.Next = p.T;
                if (!p.Interior || p.Count != 2 || p.Left == p.Right) continue;
                var l = nodes[p.Left].Point - p.Point;
                var r = nodes[p.Right].Point - p.Point;
                float dl = l.Length(), dr = r.Length();
                if (dl + dr < 1e-7f) continue;
                var offset = (dr * l + dl * r) / (dl + dr);
                float step = Vector3.Dot(offset, p.Edge) / p.Edge.LengthSquared();
                p.Next = Math.Clamp(p.T + .55f * step, p.Low, p.High);
            }
            foreach (var p in nodes.Values) p.T = p.Next;
        }
        return nodes.ToDictionary(pair => pair.Key, pair => pair.Value.T);
    }
}
