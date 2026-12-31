// Private, offline CPU visibility sampling of signed, original terrain only.
// A horizontal sample carries a union of continuous vertical slope intervals.
// This keeps narrow silhouette holes between raster rows detectable. Four
// cardinal passes handle the road in both directions without facing assumptions.
using System.Numerics;
using System.Runtime.InteropServices;
using System.Runtime.CompilerServices;
using P=System.Numerics.Vector3;
record struct Face(int A,int B,int C);
record Part(int Id,P Lo,P Hi,P[] V,Face[] F,byte[] Bins);
record struct Camera(int Width,int Height,float Fx,P Eye,P Forward,P Right,P Up);
record struct Interval(float a,float b);
class Curtain {
    int w;
    P[] pts;
    int[] len;
    Interval[][] mask;
    ushort[] choices;
    float err;
    public Curtain(int width,int verts,float epsilon){
        w=width;pts=new P[verts];len=new int[w];mask=new Interval[w][];
        for(int i=0;i<w;i++)mask[i]=new Interval[12];
        choices=Array.Empty<ushort>();
        err=epsilon;
    }
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    void Insert(int x,float lo,float hi){
        var arr=mask[x];int n=len[x],j=0;
        while(j<n&&arr[j].b<lo-err)j++;
        if(j==n||arr[j].a>hi+err){
            if(n==arr.Length)Array.Resize(ref mask[x],n*2);
            arr=mask[x];
            for(int k=n;k>j;k--)arr[k]=arr[k-1];
            arr[j]=new(lo,hi);len[x]++;
            return;
        }
        lo=MathF.Min(arr[j].a,lo);
        hi=MathF.Max(arr[j].b,hi);
        int merge=j+1;
        while(merge<n&&arr[merge].a<hi+err){hi=MathF.Max(hi,arr[merge].b);merge++;}
        if(merge>j+1){
            for(int k=merge;k<n;k++)arr[k-merge+j+1]=arr[k];
            len[x]=n-(merge-j-1);
        }
        arr[j]=new(lo,hi);
    }
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    bool Visible(int x,float lo,float hi){
        var arr=mask[x];int n=len[x];
        for(int k=0;k<n;k++){
            if(arr[k].b<lo-err)continue;
            return arr[k].a>lo+err||arr[k].b<hi-err;
        }
        return true;
    }
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    bool Strip(int x0,int x1,P a,P v,P b,P u,bool probe){
        float slope0=v.Y/v.X,slope1=u.Y/u.X;
        for(int x=x0;x<=x1;x++){
            float low=a.Y+(x-a.X)*slope0,high=b.Y+(x-b.X)*slope1;
            if(low>high)(low,high)=(high,low);
            if(probe){
                if(Visible(x,low,high))return true;
            }else Insert(x,low,high);
        }
        return false;
    }
    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    bool Triangle(P a,P b,P c,bool probe){
        if(a.Z==0||b.Z==0||c.Z==0)return false;
        if(a.X>b.X)(a,b)=(b,a);if(a.X>c.X)(a,c)=(c,a);
        if(a.X>=w)return false;
        if(b.X>c.X)(b,c)=(c,b);
        if(c.X<0)return false;
        int x0=Math.Max(0,(int)MathF.Ceiling(a.X)), x1=Math.Min(w-1,(int)MathF.Floor(c.X));
        if(x1<x0||a.X==c.X)return false;
        int xmid=(int)MathF.Floor(b.X);
        P v=c-a;
        if(b.X>a.X&&x0<=xmid&&Strip(x0,Math.Min(x1,xmid),a,v,a,b-a,probe))return true;
        if(c.X>b.X&&x1>xmid&&Strip(Math.Max(xmid+1,x0),x1,a,v,b,c-b,probe))return true;
        return false;
    }
    // A conservative reject only. Any partially uncovered column reaches Triangle.
    bool Box(P lo,P hi){
        float left=float.PositiveInfinity,right=float.NegativeInfinity,low=left,high=right;
        for(int j=0;j<4;j++){
            float z=j<2?lo.X:hi.X, u=(j&1)==0?lo.Y:hi.Y;
            if(z<=.05f)return true;
            float x=(1+u/z)*(.5f*w)-.5f;
            left=MathF.Min(left,x);right=MathF.Max(right,x);
            low=MathF.Min(low,lo.Z/z);high=MathF.Max(high,hi.Z/z);
        }
        int a=Math.Max(0,(int)MathF.Ceiling(left-.02f)),b=Math.Min(w-1,(int)MathF.Floor(right+.02f));
        for(int i=a;i<=b;i++)if(Visible(i,low-.00001f,high+.00001f))return true;
        return false;
    }
    static P Axes(P d,int side)=>side switch{
        0=>d,
        1=>new P(d.Y,-d.X,d.Z),
        2=>new P(-d.X,-d.Y,d.Z),
        _=>new P(-d.Y,d.X,d.Z)
    };
    public ushort[] Render(Part[] world,int count,P eye,ushort[] allow,int row){
        choices=new ushort[count*16];
        int offset=row*count*16;
        for(int side=0;side<4;side++){
            Array.Clear(len);
            // Pass zero writes V3 coverage. Pass one queries omitted whole faces.
            for(int pass=0;pass<2;pass++){
                bool probe=pass!=0;
                foreach(var part in world){
                    if(probe&&part.Id<0)continue;
                    int at=offset+part.Id*16;
                    bool full=part.Id<0||!allow.AsSpan(at,16).ContainsAnyExcept((ushort)65535);
                    if(probe&&full)continue;
                    if(!probe&&!full&&!allow.AsSpan(at,16).ContainsAnyExcept((ushort)0))continue;
                    P a=Axes(part.Lo-eye,side),b=Axes(part.Hi-eye,side);
                    P lo=P.Min(a,b),hi=P.Max(a,b);
                    if(hi.X<.05f||lo.Y>hi.X+.01f||hi.Y< -hi.X-.01f)continue;
                    if(probe&&!Box(lo,hi))continue;
                    for(int i=0;i<part.V.Length;i++){
                        P p=Axes(part.V[i]-eye,side);
                        // Ignore faces crossing the eye plane as potential occluders.
                        if(p.X<.05f){pts[i]=default;continue;}
                        float inv=1f/p.X;
                        pts[i]=new((1+p.Y*inv)*(.5f*w)-.5f,p.Z*inv,1);
                    }
                    for(int k=0;k<part.F.Length;k++){
                        var f=part.F[k];
                        if(full){Triangle(pts[f.A],pts[f.B],pts[f.C],false);continue;}
                        int bin=part.Bins[k],x=bin>>4,bit=1<<(bin&15);
                        if(((allow[at+x]&bit)==0)!=probe)continue;
                        int dest=part.Id*16+x;
                        if(probe&&(choices[dest]&bit)!=0)continue;
                        if(Triangle(pts[f.A],pts[f.B],pts[f.C],probe))choices[dest]|=(ushort)bit;
                    }
                }
            }
        }
        return choices;
    }
    static T[] Read<T>(BinaryReader file,int n)where T:unmanaged{
        var data=new T[n];file.BaseStream.ReadExactly(MemoryMarshal.AsBytes(data.AsSpan()));
        return data;
    }
    public static void Main(string[] args){
        var parts=new List<Part>();
        int count;
        using(var f=new BinaryReader(File.OpenRead(args[0]))){
            count=f.ReadInt32();
            if(count!=282)throw new InvalidDataException("Unexpected V9 tile count");
            while(f.BaseStream.Position<f.BaseStream.Length){
                int id=f.ReadInt32(),nv=f.ReadInt32(),nf=f.ReadInt32();
                if(id< -1||id>=count||nv<1||nf<1||nv>2000000||nf>3000000)throw new InvalidDataException();
                P[] box=Read<P>(f,2);
                parts.Add(new Part(id,box[0],box[1],Read<P>(f,nv),Read<Face>(f,nf),Read<byte>(f,nf)));
            }
        }
        Camera[] cameras;
        using(var f=new BinaryReader(File.OpenRead(args[1]))){
            int n=f.ReadInt32();
            if(n<1||n>1200)throw new InvalidDataException("Unexpected camera count");
            cameras=Read<Camera>(f,n);
            if(f.BaseStream.Position!=f.BaseStream.Length)throw new InvalidDataException();
        }
        ushort[] masks;
        using(var f=new BinaryReader(File.OpenRead(args[3]))){
            masks=Read<ushort>(f,cameras.Length*count*16);
            if(f.BaseStream.Position!=f.BaseStream.Length)throw new InvalidDataException();
        }
        var world=parts.ToArray();
        int capacity=world.Max(p=>p.V.Length),width=int.Parse(args[4]);
        float err=float.Parse(args[5],System.Globalization.CultureInfo.InvariantCulture);
        if((width!=1792&&width!=2048)||!float.IsFinite(err)||err<0||err>.001f)
            throw new InvalidDataException("Unexpected sample settings");
        var records=new ushort[cameras.Length][];
        int completed=0;var watch=System.Diagnostics.Stopwatch.StartNew();
        Parallel.ForEach(Enumerable.Range(0,cameras.Length),new ParallelOptions{MaxDegreeOfParallelism=2},
                ()=>new Curtain(width,capacity,err),
                (i,_,pass)=>{
                    records[i]=pass.Render(world,count,cameras[i].Eye,masks,i);
                    int done=Interlocked.Increment(ref completed);
                    if(done%100==0||done==records.Length)
                        Console.WriteLine($"{done}/{records.Length} {watch.Elapsed.TotalSeconds:F1}s");
                    return pass;
                },_=>{});
        using(var target=File.Open(args[2],FileMode.CreateNew,FileAccess.Write)){
            foreach(var row in records)target.Write(MemoryMarshal.AsBytes(row.AsSpan()));
        }
    }
}
