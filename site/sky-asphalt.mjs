// Dry colour for the local Skyline preview. The caller supplies the shared
// highp h() and noise(), local ENU metres, UV0 and the pixel derivatives.
// Keep one weather film, one lighting pass and the existing triangle edges.
export const asphaltShader=`
float asphaltBand(float footprint,float frequency){
  // Fade a field before its cells are smaller than the long pixel axis.
  return 1.-smoothstep(.18,.68,footprint*frequency);
}
// A small irregular stone in a matrix of fines. Cap the neighbour search
// below one cell so that dropping the far row never introduces a seam.
float asphaltGrain(vec2 point,float width){
  vec2 cell=floor(point),local=fract(point);
  float first=.97,second=.97,tint=.5;
  for(int j=-1;j<=1;j++){
    for(int i=-1;i<=1;i++){
      vec2 stepCell=vec2(float(i),float(j));
      float seed=h(cell+stepCell);
      vec2 shift=fract(seed*vec2(157.,379.));
      vec2 q=local-stepCell-(.105+.79*shift);
      float d=dot(q,q);
      if(d<first){
        second=first;first=d;
        tint=seed+.087*q.x-.068*q.y;
      }else second=min(second,d);
    }
  }
  float border=min(second-first,.55+.17*tint-first);
  float core=smoothstep(.018,.19+.58*width,border);
  return mix(-.185,1.18*(tint-.5)+.126,core);
}
vec3 asphaltDetail(vec3 rgb,vec3 pos,vec3 norm,int face,float dist,mat2 pixelStep){
  bool white=face==6;
  if(!white&&face!=2&&face!=11)return rgb;
  // Preserve an unexpected coloured marking if another palette is selected.
  if(white&&(rgb.r-rgb.b>.18||min(rgb.r,rgb.g)<.55))return rgb;

  vec3 grey=vec3(.266,.267,.270);
  vec3 pigment=vec3(.755,.750,.731);
  vec3 mean=white?pigment:grey;
  if(dist>=185.)return mean;

  float slope=max(.50,abs(norm.z));
  float footprint=max(length(pixelStep[0]),length(pixelStep[1]))/slope;
  vec2 p=pos.xy;
  vec2 q=mat2(.8,.6,-.6,.8)*p;
  float sector=(noise(q*.091)-.5)*asphaltBand(footprint,.091);
  float fade=(noise(p*.77)-.5)*asphaltBand(footprint,.77);
  float course=(noise(q*3.63)-.5)*asphaltBand(footprint,3.63);
  float grit=0.,stone=0.,sand=0.;
  if(footprint<.040){
    grit=(noise(p*17.)-.5)*asphaltBand(footprint,17.);
    if(footprint<.0067){
      // Resolve individual facets up close, fade before subpixel sampling.
      stone=asphaltGrain(q*102.,footprint*102.)*asphaltBand(footprint,102.);
      if(footprint<.0036)
        sand=(noise(p*191.)-.5)*asphaltBand(footprint,191.);
    }
  }
  float range=1.-smoothstep(75.,185.,dist);
  if(white){
    // Thermoplastic wear remains opaque. Its relief follows the aggregate
    // beneath the line. Do not invent gaps or alter either line boundary.
    float worn=smoothstep(.08,.42,.63*fade+.31*course+.38*grit);
    float fleck=.040*course+.053*grit+.047*stone+.075*sand;
    float level=.014-.099*worn+.033*sector+fleck;
    return pigment+vec3(clamp(level,-.155,.085)*range);
  }

  float binder=.040*sector+.046*fade+.045*course+.061*grit;
  float mineral=.092*stone+.145*sand;
  vec3 tone=vec3(binder+mineral)+vec3(.007,.001,-.006)*(course-fade);
  if(face==11){
    // U increases across the existing narrow edge strip. The projection is
    // approximate, so ease the transition and suppress subpixel shoulders.
    float edge=smoothstep(.023,.218,uv.x)*(1.-smoothstep(.12,.64,footprint));
    float fines=.54+.55*fade+.28*course;
    tone+=edge*(vec3(-.017,-.018,-.021)+vec3(.019,.013,.006)*fines
          +vec3(.026*grit+.39*mineral));
  }
  return grey+clamp(tone,vec3(-.130),vec3(.193))*range;
}
`;
