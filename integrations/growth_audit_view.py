"""Projected visibility of the fixed grid. This is a diagnostic projection
over packed faces, not a renderer for game assets. Does not load a game.
"""

CAMERA = r"""
record struct Station(float Guide,float Width,float Time,P C,Q L,Q R);
record struct Tri(P A,P B,P C,int Slot);
record struct RaySample(int Seen,int Plant,int Exposed);
record struct Vertex(P Eye,Q ST);
static partial class Probe {
    const int W=256,H=144;
    const float Focal=149.87035f;
    const float Near=.15f;
    const float Far=120f;
    const int Step=5;
    static readonly float[] zbuf=new float[W*H],blades=new float[W*H];
    static readonly int[] mask=new int[W*H];
    static P Eye,Forward,Right,Up;
    static readonly Dictionary<(int,int),List<Tri>> sectors=new();
    static readonly Dictionary<(int,int),List<Instance>> roots=new();
    static int Sector(float v)=>(int)MathF.Floor(v/16f);
    static P View(P v){
        P a=v-Eye;
        return new(P.Dot(a,Right),P.Dot(a,Up),P.Dot(a,Forward));
    }
    static Q Pixel(P v)=>new(W*.5f+Focal*v.X/v.Z,H*.5f-Focal*v.Y/v.Z);
    static Vertex Cut(Vertex a,Vertex b){
        float w=(Near-a.Eye.Z)/(b.Eye.Z-a.Eye.Z);
        return new(P.Lerp(a.Eye,b.Eye,w),Q.Lerp(a.ST,b.ST,w));
    }
    static void Draw(Vertex a,Vertex b,Vertex c,int slot) {
        int bits=(a.Eye.Z<Near?1:0)+(b.Eye.Z<Near?2:0)+(c.Eye.Z<Near?4:0);
        if(bits==7)return;
        if(bits==0){Triangle(a,b,c,slot);return;}
        if(bits==2||bits==5)(a,b,c)=(b,c,a);
        else if(bits==4||bits==3)(a,b,c)=(c,a,b);
        Vertex x=Cut(a,b),y=Cut(a,c);
        if(a.Eye.Z<Near){Triangle(x,b,c,slot);Triangle(x,c,y,slot);}
        else Triangle(a,x,y,slot);
    }
    static void Triangle(Vertex a,Vertex b,Vertex c,int slot){
        Q q=Pixel(a.Eye),u=Pixel(b.Eye),v=Pixel(c.Eye);
        Q lo=Q.Min(Q.Min(q,u),v),hi=Q.Max(Q.Max(q,u),v);
        if(hi.X<.5f||hi.Y<.5f||lo.X>W-.5f||lo.Y>H-.5f)return;
        int x0=Math.Max(0,(int)Math.Ceiling(lo.X-.5f)),x1=Math.Min(W-1,(int)Math.Floor(hi.X-.5f));
        int y0=Math.Max(0,(int)Math.Ceiling(lo.Y-.5f)),y1=Math.Min(H-1,(int)Math.Floor(hi.Y-.5f));
        if(x1<x0||y1<y0)return;
        u-=q;v-=q;
        float det=Cross(u,v);
        if(Math.Abs(det)<1e-8f)return;
        float ia=1/a.Eye.Z,ib=1/b.Eye.Z,ic=1/c.Eye.Z;
        for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++){
            var w=new Q(x+.5f-q.X,y+.5f-q.Y);
            float s=Cross(w,v)/det;
            if(s<0||s>1)continue;
            float t=Cross(u,w)/det;
            if(t<0||t+s>1)continue;
            float d=(1-s-t)*ia+s*ib+t*ic;
            int i=y*W+x;
            if(d<=zbuf[i])continue;
            if(slot<0) {
                if(d<=blades[i])continue;
                Q st=(a.ST*((1-s-t)*ia)+b.ST*(s*ib)+c.ST*(t*ic))/d;
                if(Opaque(st,-slot-1))blades[i]=d;
            } else {
                zbuf[i]=d;mask[i]=slot;
            }
        }
    }
    static void Terrain() {
        foreach(var m in Meshes()){
            foreach(var f in m.F){
                P a=m.V[f.A],b=m.V[f.B],c=m.V[f.C];
                Q p=Horiz((a+b+c)/3);
                var key=(Sector(p.X),Sector(p.Y));
                if(!sectors.TryGetValue(key,out var all))sectors.Add(key,all=new());
                all.Add(new(a,b,c,m.Slot));
            }
        }
    }
    static void Stems(string file){
        foreach(var r in Read<Instance>(file)){
            var key=(Sector(r.Root.X),Sector(r.Root.Y));
            if(!roots.TryGetValue(key,out var all))roots.Add(key,all=new());
            all.Add(r);
        }
    }
    static bool InFront(P v,float r) =>
        v.Z>=-r&&v.Z<=Far+r&&Math.Abs(v.X)<=.855f*v.Z+1.4f*r&&Math.Abs(v.Y)<=.481f*v.Z+1.2f*r;
    static readonly Vertex[] sv=new Vertex[512];
    static float[] radii=Array.Empty<float>();
    static void Render(Station a,Station b){
        Eye=a.C+new P(0,0,1.33f);
        P tangent=P.Normalize(b.C-a.C);
        Right=P.Normalize(P.Cross(tangent,P.UnitZ));
        Forward=P.Normalize(tangent-.044f*P.Cross(Right,tangent));
        Up=P.Cross(Right,Forward);
        Array.Fill(zbuf,1/Far);Array.Clear(blades);Array.Clear(mask);
        int x=Sector(Eye.X),y=Sector(Eye.Y);
        for(int i=x-10;i<=x+10;i++)for(int j=y-10;j<=y+10;j++){
            P centre=View(new P(i*16+8,j*16+8,Eye.Z));
            if(!InFront(centre,45))continue;
            if(!sectors.TryGetValue((i,j),out var chunk))continue;
            foreach(var tri in chunk){
                P p=View(tri.A),q=View(tri.B),r=View(tri.C);
                if(Math.Max(Math.Max(p.Z,q.Z),r.Z)<Near)continue;
                Draw(new(p,default),new(q,default),new(r,default),tri.Slot);
            }
        }
        for(int i=x-8;i<=x+8;i++)for(int j=y-8;j<=y+8;j++){
            if(!roots.TryGetValue((i,j),out var plants))continue;
            foreach(var inst in plants){
                P root=View(inst.Root);
                float d=root.Length();
                if(!InFront(root,4)||d>100)continue;
                int name=(int)inst.Id;
                float radius=radii[name]*Math.Max(inst.X.Length(),Math.Max(inst.Y.Length(),inst.Z.Length()));
                float screen=radius*(Focal/(H*.5f))/Math.Max(.25f,d);
                int lod=screen>.105f?0:screen>.043f?1:2;
                var m=model[name,lod];
                for(int v=0;v<m.V.Length;v++)sv[v]=new(View(inst.Place(m.V[v].Point)),m.V[v].UV);
                foreach(var f in m.F)Draw(sv[f.A],sv[f.B],sv[f.C],-1-name);
            }
        }
    }
    static partial void Drive(){
        Models();Terrain();
        radii=Read<float>(Input+"/radii.bin");
        Array.Resize(ref radii,13);
        if(hedge.Length!=0)Read<float>(Work+"/hedge-radii.bin").CopyTo(radii,8);
        if(mat.Length!=0)Read<float>(Work+"/mat-radii.bin").CopyTo(radii,10);
        Stems(Input+"/original.bin");
        if(File.Exists(Work+"/cards.bin"))Stems(Work+"/cards.bin");
        probe=Read<Q>(Input+"/samples.bin");
        ground=Read<Ground>(Input+"/surface.bin");
        var route=Read<Station>(Input+"/axis.bin");
        var data=new RaySample[probe.Length];
        using var receipt=new StreamWriter(Work+"/drive.csv");
        receipt.WriteLine("guide_m,timed_m,visible_ground_px,grass_px,road_px,grass_over_road_px");
        for(int n=0;n<route.Length-1;n+=Step){
            Render(route[n],route[Math.Min(route.Length-1,n+5)]);
            int low=0,visible=0,road=0,over=0;
            for(int i=0;i<zbuf.Length;i++){
                bool plant=blades[i]>0;
                if(plant)low++;
                if(mask[i] is 1 or 5 or 12 or 13 or 14)visible++;
                if(mask[i] is 2 or 6 or 10 or 11) { road++; if(plant)over++; }
            }
            receipt.WriteLine(FormattableString.Invariant($"{route[n].Guide:F3},{route[n].Time:F3},{visible},{low},{road},{over}"));
            int limit=Math.Min(probe.Length,(n+125)*128);
            for(int k=n*128;k<limit;k++){
                if(ground[k].Surface==0)continue;
                P q=View(new P(probe[k],ground[k].Z+.02f));
                float d=q.Length();
                if(q.Z<.25||d>=100)continue;
                Q pix=Pixel(q);
                if(pix.X<0||pix.Y<0||pix.X>=W||pix.Y>=H)continue;
                int i=(int)pix.X+(int)pix.Y*W;
                if(mask[i] is not(1 or 5 or 12 or 13 or 14))continue;
                // Tolerance is for the adjacent raster sample. 4.0 m at 100 m,
                // 0.2 m at the lip. Any visible sample is retained permanently.
                if(Math.Abs(1/zbuf[i]-q.Z)>.2f+.038f*d)continue;
                int bit=d<25?1:d<60?2:4;
                ref RaySample ray=ref data[k];ray.Seen|=bit;
                if(blades[i]>0)ray.Plant|=bit;
                else ray.Exposed|=bit;
            }
        }
        Write(Work+"/view.bin",data);
    }
}
"""
