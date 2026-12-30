"use strict";
const palette = {air:"#1268bd",water:"#008474",power:"#c25a11",light:"#a1701a"};
const visible = new Set(Object.keys(palette));
let exploded = false;
function controls(){
  const bar=$("toggles");
  bar.replaceChildren();
  for(const key of Object.keys(palette)){
    const label=dom("label","",bar);
    label.style.color=palette[key];
    const input=dom("input","",label);
    input.style.accentColor=palette[key];
    input.type="checkbox"; input.checked=visible.has(key); input.id="show-"+key;
    input.onchange=()=>{if(input.checked)visible.add(key);else visible.delete(key); drawPlan()};
    dom("span",names()[key],label);
  }
  for(const [value,title] of [[false,t("平面","Plan")],[true,t("分层","Layers")]]){
    const button=dom("button",title,bar);button.setAttribute("aria-pressed",exploded===value);
    button.onclick=()=>{exploded=value;controls();drawPlan()};
  }
}
function svg(parent,tag,attrs,text){
  const child=document.createElementNS("http://www.w3.org/2000/svg",tag);
  for(const [k,v] of Object.entries(attrs))child.setAttribute(k,v);
  if(text!=null)child.textContent=text;
  parent.appendChild(child);
  return child;
}
function drawPlan(){
  const root=$("plan");root.replaceChildren();
  const info=$("inspect");
  const prompt=t("方形为入口，圆点为末端，斜线为不同高度的障碍物。指向管段查看规格。","Squares mark feeds and circles mark terminals. Hatching includes obstacles below the routes. Point at a run for its section.");
  const explanation=exploded?t("高度按层次展开，水平路径保持不变。","Heights are separated for clarity. Plan positions are unchanged."):prompt;
  info.textContent=explanation;
  const incl=[...D.rooms,...D.transit];
  const points=incl.flatMap(room=>room.loops_m.flat());
  const xs=points.map(p=>p[0]),ys=points.map(p=>p[1]);
  const x0=Math.min(...xs),x1=Math.max(...xs),y0=Math.min(...ys),y1=Math.max(...ys);
  const sets=systems(active);
  const levels=sets.flatMap(([k,o,v])=>[v.z,...v.fixtures.map(f=>f[3])]);
  const zlist=[...new Set(levels)].sort((a,b)=>a-b);
  const sz=Math.min(824/((x1-x0)+(exploded?(y1-y0)*.55:0)), (exploded?192:327)/((y1-y0)*(exploded?.72:1)));
  const xp=(920-((x1-x0)+(exploded?(y1-y0)*.55:0))*sz)/2;
  const ht=exploded?210:0, yp=(424+sz*(y1-y0)*(exploded?.72:1)+ht)/2;
  function point(x,y,z){
    let n=exploded&&z!=null?(zlist.indexOf(z)+1)*ht/zlist.length:0;
    return [xp+sz*(x-x0)+(exploded?(y-y0)*sz*.55:0),yp-(y-y0)*sz*(exploded?.72:1)-n];
  }
  function shape(part,z){
    return part.loops_m.map(r=>"M"+r.map(p=>point(p[0],p[1],z).join(",")).join("L")+"Z").join("");
  }
  function line(a,b,style){
    return svg(root,"line",{x1:a[0],y1:a[1],x2:b[0],y2:b[1],...style});
  }
  function note(e,text){
    e.dataset.note=text;svg(e,"title",{},text);
    e.onpointerenter=e.onclick=()=>info.textContent=text;
    e.onpointerleave=()=>info.textContent=explanation;
  }
  const defs=svg(root,"defs",{}),pat=svg(defs,"pattern",{id:"hatch",width:7,height:7,patternUnits:"userSpaceOnUse"});
  svg(pat,"path",{d:"M-2 2L2 -2M0 7L7 0M5 9L9 5",stroke:"#aabcc7","stroke-width":1.4});
  for(const room of incl){
    const poly=room.loops_m[0],cx=poly.reduce((s,p)=>s+p[0],0)/poly.length;
    const top=Math.max(...poly.map(p=>p[1])),bottom=Math.min(...poly.map(p=>p[1]));
    svg(root,"path",{d:shape(room),fill:"#fff","fill-rule":"evenodd",stroke:"#8ca5b4","stroke-width":1.8});
    const [x,y]=point(cx,exploded?bottom:top);
    svg(root,"text",{x,y:y+(exploded?20:-11),fill:"#36596c","text-anchor":"middle","font-size":16,"font-weight":600},
        room.kind+"  ·  "+num(room.area_m2,1)+" m²");
  }
  for(const ob of D.obstacles){
    const item=svg(root,"path",{d:shape(ob),fill:"url(#hatch)",stroke:"#778c99","stroke-width":1,"fill-rule":"evenodd"});
    const z=ob.loops_m[0][0][2];
    note(item,ob.kind+"  ·  "+ob.id+"  ·  z "+num(z,2)+" – "+num(z+ob.height_m,2)+" m");
  }
  if(!exploded){
    const [x,y]=point(x0,y0),len=[10,5,2,1,.5,.1].find(n=>n*sz<172)||.1;
    line([x,y+25],[x+len*sz,y+25],{stroke:"#335369","stroke-width":2});
    for(const v of [x,x+len*sz])line([v,y+20],[v,y+29],{stroke:"#335369","stroke-width":2});
    svg(root,"text",{x:x+len*sz+8,y:y+30,"font-size":14,fill:"#335369"},len+" m");
  }
  for(const [key,option,layout] of sets.sort((a,b)=>a[2].z-b[2].z)){
    const color=palette[key],z=layout.z;
    if(key==="air"&&visible.has("light")){
      if(exploded){
        for(const h of new Set(layout.fixtures.map(f=>f[3]))){
          const [,y]=point(x0,y1,h);
          svg(root,"text",{x:14,y:y+14,fill:palette.light,"font-size":15,"font-weight":650},names().light+"  "+num(h,3)+" m");
        }
      }
      for(const [id,x,y,h] of layout.fixtures){
        const [u,v]=point(x,y,h);
        const item=svg(root,"rect",{x:u-4.5,y:v-4.5,width:9,height:9,fill:"#ffeba0",stroke:palette.light,"stroke-width":1.6});
        note(item,id+"  ·  z "+num(h,3)+" m");
      }
    }
    if(!visible.has(key))continue;
    if(exploded){
      for(const room of incl)svg(root,"path",{d:shape(room,z),fill:"none",stroke:color,"stroke-width":1.1,
        "stroke-dasharray":"5 5",opacity:.45});
      const [,y]=point(x0,y1,z);
      svg(root,"text",{x:14,y:y+14,fill:color,"font-size":15,"font-weight":650},names()[key]+"  "+num(z,3)+" m");
    }
    layout.runs.forEach(([x,y,u,v,q],i)=>{
      const [id,section,length,od]=option.segments[i],a=point(x,y,z),b=point(u,v,z);
      const width=Math.max(3,Math.min(12,od*sz));
      line(a,b,{stroke:"#fff","stroke-width":width+3,"stroke-linecap":"round"});
      const run=line(a,b,{stroke:color,"stroke-width":width,"stroke-linecap":"round"});
      note(run,[id,section,num(length,2)+" m",num(q,2)+(key==="power"?" kW":" L/s"),"z "+num(z,3)+" m"].join("   ·   "));
    });
    for(const [id,kind,x,y] of layout.nodes){
      const [u,v]=point(x,y,z);
      const node=kind==="source"?svg(root,"rect",{x:u-7,y:v-7,width:14,height:14,rx:2,stroke:"white",fill:color,"stroke-width":2})
        :svg(root,"circle",{cx:u,cy:v,r:kind==="terminal"?6:3.5,fill:kind==="terminal"?"white":color,stroke:color,"stroke-width":3});
      note(node,names()[key]+"   ·   "+id+"   ·   "+kind+"   ·   z "+num(z,3)+" m");
    }
  }
}
