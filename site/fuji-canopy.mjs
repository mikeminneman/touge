// Browser proxies in the existing ENU cylinders. Tree rows are [x,y,z,height,radius].
// Keep far on screen and fade in only the extra near rows and branches at close
// range. Shared rows have identical object identity, card orientation and colour.
const tau=2*Math.PI;

function randomAt(x,y) {
  // Mix both axes first. Many adjacent trees sit on the same survey grid.
  let s=Math.imul(Math.round(x*100),0x9e3779b1)^Math.imul(Math.round(y*100),0x85ebca77);
  return ()=>{
    s=(s+0x6d2b79f5)|0;
    let a=Math.imul(s^(s>>>15),s|1);
    a^=a+Math.imul(a^(a>>>7),a|61);
    return ((a^(a>>>14))>>>0)/4294967296;
  };
}

export function canopy(trees,openCrown=false) {
  const near=[],far=[],branches=[];
  for(const [x,y,z,h,r] of trees){
    if(![x,y,z,h,r].every(Number.isFinite)||h<=0||r<=0)
      throw Error("Invalid tree envelope");
    const rnd=randomAt(x,y);
    const lean=tau*rnd(), phase=tau*rnd();
    const slim=Math.min(1,Math.max(0,(h/r-2.8)/3));
    // Stagger the low limb so a hillside group has no horizontal cut line.
    const floor=(openCrown?.255:.085)+.105*rnd()+.025*slim;
    const arms=3+Math.floor(.63+1.72*rnd()); // favour four, with three or five on either side
    const sector=tau/arms;

    // Radius and horizontal travel are fractions of r. Heights are fractions
    // of h. Each card fits its clump, including the splayed secondary cards.
    function clump(permanent,angle,travel,width,top,depth,drift=0){
      const row=[x+r*(travel*Math.cos(angle)+drift*Math.cos(lean)),
        y+r*(travel*Math.sin(angle)+drift*Math.sin(lean)),
        z+h*(top-depth),r*width,h*depth,3,Math.floor(rnd()*16777216)];
      near.push(row);
      if(permanent)far.push(row);
    }

    // The axis clump encloses the trunk tip. The tallest tuft drifts off-axis
    // but still overlaps it, including on the narrowest measured trees.
    clump(true,0,0,.61+.09*rnd(),.80+.03*rnd(),.42+.05*rnd()-.115*slim);
    const drift=.11+.14*rnd();
    clump(true,lean,drift,.46+.12*rnd(),1,.33+.04*rnd()-.09*slim);

    for(let i=0;i<arms;i++){
      const a=(phase+sector*(i+.46*(rnd()-.5))+tau)%tau;
      const rank=i===0?0:i===Math.floor(arms/2)?1:rnd();
      const bridge=i===arms-1;
      const width=(bridge ? .56 : .49)+.095*rnd();
      const travel=(1-width)*(.73+.26*rnd())*(bridge ? .78 : 1);
      const depth=(.39+.066*rnd())*(1-.33*slim);
      const low=floor+.5*depth+.025*rnd();
      // Keep a middle limb between the low skirt and high crown even on
      // unusually narrow trees. It remains visible in the distant group.
      const high=.685+.055*rnd();
      const mid=bridge ? .435+rank*(.095-.07*slim) : low+rank*(high-low);
      const top=Math.min(.95,mid+.5*depth);
      clump(true,a,travel,width,top,depth);

      // From trunk centre to the lower half of this particular lateral clump.
      // Shader displacement at its tip is rise * leanRatio * (cos(a),sin(a)).
      const end=top-.57*depth;
      const base=Math.max(.075,Math.min(.52,end-.16-.13*rnd()));
      const rise=h*(end-base);
      const wood=Math.min(.28,.083*r)*(.20+.19*rnd())*(openCrown?.7:1);
      branches.push([x,y,z+h*base,wood,rise,a,r*travel/rise,rnd()]);

      // A low hanging tip and an upward fan on opposite sides of each limb.
      // Narrow trees get shorter sprays to avoid long vertical plumes.
      const side=rnd()<.5?-1:1;
      for(const sign of [-1,1]){
        const w=.29+.115*rnd();
        const d=(.19+.075*rnd())*(1-.36*slim);
        const shoulder=mid+sign*depth*(.18+.16*rnd())+d*.5;
        clump(false,a+sign*side*(.29+.37*rnd()),(1-w)*(.74+.25*rnd()),
          w,Math.min(.95,Math.max(floor+d,shoulder)),d);
      }
    }
    // Break the outline above the shoulders without raising the tree.
    const tips=arms===3?3:2;
    for(let i=0;i<tips;i++){
      clump(false,lean+tau*i/tips+.45+.70*rnd(),.31+.14*rnd(),
        .265+.105*rnd(),.88+.105*rnd(),(.19+.075*rnd())*(1-.35*slim),drift*.5);
    }
  }
  return {near,far,branches};
}
