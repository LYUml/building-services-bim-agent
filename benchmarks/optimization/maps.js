// Data are numeric values and survey coordinates from the checked local examples.
function element(parent,tag,attributes,label){
 const e=document.createElementNS("http://www.w3.org/2000/svg",tag);
 for(const [k,v] of Object.entries(attributes))e.setAttribute(k,v);
 if(label!==undefined)e.textContent=label;
 parent.append(e);
 return e;
}
function swatch(color,label){
 const box=add($("maplegend"),"span");
 add(box,"i","","legend").style.background=color;
 add(box,"span",label);
}
function spatial(){
 const holder=clear("maps");
 clear("maplegend");
 $("setpointMap").hidden=!room;
 $("spatial").hidden=!choice||(!study.rooms&&!study.grids);
 if($("spatial").hidden)return;
 holder.className=room?"":"optical";
 if(room)drawRooms(holder);else drawLux(holder);
}
function drawRooms(holder){
 const mode=$("setpointMap").value;
 $("maptitle").textContent="各房间的"+(mode==="heat"?"供暖":"制冷")+"设定 · "+choice.id;
 const areas=surveys[study.inputs.model], current=study.rooms[choice.id],base=study.rooms[baseline.id];
 const byId=new Map(Object.keys(current).map(k=>[current[k].room,k]));
 const palette=mode==="heat"?{23.5:"#ef9874",23:"#efb184",22.8:"#89cdc0",22.5:"#89cdc0",22:"#9cbce1"}:
   {24:"#88b7dc",24.5:"#89cdc0",24.75:"#c2d99b",25:"#f3d887",25.5:"#efb184"};
 const uses={BEDROOM:"卧室",LIVING_ROOM:"客厅",DINING:"餐厅"};
 for(const t of [...new Set(Object.values(current).map(r=>r[mode]))].sort((a,b)=>a-b))swatch(palette[t],t+"°C");
 swatch("#e1e6e1","未纳入服务范围");
 const levels=add(holder,"div",null,"levels"),list=add(holder,"div",null,"scroll");
 const table=add(list,"table");
 line(table,["房间","供暖 / 制冷 °C","0.1 m/s","0.2 m/s","主工况 h","差值 h","高风速差值 h"],"th");
 const entries={};
 for(const [key,r] of Object.entries(current)){
  const change=r.outside-base[key].outside,alt=r.alternate-base[key].alternate;
  const tr=line(table,[key+" "+uses[areas[r.room].use],r.heat+" / "+r.cool,fmt(r.primary*100)+"%",fmt(r.sensitivity*100)+"%",fmt(r.outside),delta(change),delta(alt)]);
  tr.children[0].style.borderLeft="4px solid "+palette[r[mode]];
  if(r.sensitivity<.8)tr.children[3].className="warn";
  if(change>0)tr.children[5].className="warn";
  if(alt>0)tr.children[6].className="warn";
  entries[key]=tr;
 }
 const xy=Object.values(areas).flatMap(a=>a.rings.flat());
 const xs=xy.map(v=>v[0]),ys=xy.map(v=>v[1]);
 const w=320,h=324,cx=(Math.min(...xs)+Math.max(...xs))/2,cy=(Math.min(...ys)+Math.max(...ys))/2;
 const scale=Math.min((w-28)/(Math.max(...xs)-Math.min(...xs)),(h-22)/(Math.max(...ys)-Math.min(...ys)));
 const project=([x,y])=>[w/2+(x-cx)*scale,h/2-(y-cy)*scale];
 const floors=[...new Set(Object.values(areas).map(a=>a.level))].sort((a,b)=>a-b);
 for(const z of floors){
  const fig=add(levels,"figure"),caption="原始标高 "+z+" m";
  const svg=element(fig,"svg",{viewBox:"0 0 "+w+" "+h,role:"group","aria-label":caption+" 服务区域"});
  for(const [id,area] of Object.entries(areas).sort(([a],[b])=>Number(byId.has(a))-Number(byId.has(b)))){
   if(area.level!==z)continue;
   const k=byId.get(id),r=current[k];
   const g=element(svg,"g",k?{tabindex:0,class:"selectable",role:"img","aria-label":k+" 供暖 "+r.heat+" 度 制冷 "+r.cool+" 度"}:{});
   const d=area.rings.map(ring=>"M"+ring.map(p=>project(p).join(",")).join("L")+"Z").join(" ");
   element(g,"path",{d,fill:k?palette[r[mode]]:"#e1e6e1","fill-rule":"evenodd",stroke:k?"#34574f":"#aabcb5","stroke-width":k?1.1:.6});
   if(!k)continue;
   const [x,y]=project(area.center);
   element(g,"title",{},k+" "+uses[area.use]+" · 供暖 "+r.heat+"°C · 制冷 "+r.cool+"°C · "+r.outside+" h");
   const text=element(g,"text",{x,y:y+4,"text-anchor":"middle",style:"font-weight:650;fill:#152f33;font-size:12.5px"},k);
   text.style.pointerEvents="none";
   g.onmouseenter=g.onfocus=()=>entries[k].classList.add("hover");
   g.onmouseleave=g.onblur=()=>entries[k].classList.remove("hover");
   entries[k].onmouseenter=()=>g.firstChild.setAttribute("stroke-width","3");
   entries[k].onmouseleave=()=>g.firstChild.setAttribute("stroke-width","1.1");
  }
  element(svg,"path",{d:"M20,32V10 M15,19L20,10L25,19",fill:"none",stroke:"#365752","stroke-width":1.5});
  element(svg,"text",{x:29,y:20},"N");
  element(svg,"path",{d:"M"+(w-14-5*scale)+",303v6h"+(5*scale)+"v-6",stroke:"#365752","stroke-width":1.4,fill:"none"});
  element(svg,"text",{x:w-15-5*scale,y:300},"5 m");
  add(fig,"figcaption",caption);
 }
 $("mapnote").textContent="按调查图形绘制，北向朝上。灰色区域不计入本次空调能耗。百分比为清醒时段舒适率。右侧三列依次为主工况不舒适小时数、主工况变化和较高风速下的变化。与 "+baseline.id+" 相比，正值表示不舒适或缺失小时数增加。";
}
function drawLux(holder){
 const layout=choice.choices.lighting,rooms=study.grids[layout];
 $("maptitle").textContent="照度与灯位 · "+choice.id;
 const colors=["#3b527d","#398f9d","#84c9b8","#e9b257"];
 ["< 500 lx","500 至 <750 lx","750 至 <1,000 lx","≥ 1,000 lx"].forEach((v,i)=>swatch(colors[i],v));
 add($("maplegend"),"span","＋ 灯位");
 const lowest=choice.metrics.minimum_lux;
 let where="";
 for(const r of rooms){
  const [w,h]=r.size,plot=add(holder,"figure"),scale=60;
  const svg=element(plot,"svg",{viewBox:[0,0,w*scale,h*scale].join(" "),role:"img","aria-label":r.name+" 照度测点与灯具"});
  element(svg,"rect",{x:0,y:0,width:w*scale,height:h*scale,stroke:"#a8bdb6","stroke-width":2,fill:"#f4f7f6"});
  for(let i=1;i<w;i++)element(svg,"path",{d:"M"+(i*scale)+",0v"+h*scale,stroke:"#d8e1dc"});
  for(let i=1;i<h;i++)element(svg,"path",{d:"M0,"+(i*scale)+"h"+w*scale,stroke:"#d8e1dc"});
  for(const [x,y,v] of r.sensors){
   const selected=v===lowest;
   if(selected)where=r.name+" ("+fmt(x)+", "+fmt(y)+") m";
   const g=element(svg,"g",{});
   element(g,"title",{},r.name+" · ("+x+", "+y+") m · "+fmt(v)+" lx");
   element(g,"circle",{cx:x*scale,cy:(h-y)*scale,r:21,fill:colors[v<500?0:v<750?1:v<1000?2:3]});
   if(selected)element(g,"circle",{cx:x*scale,cy:(h-y)*scale,r:25,fill:"none",stroke:"#a54114","stroke-width":3});
  }
  for(const [x,y] of r.lights){
   element(svg,"path",{d:"M-8,0h16M0,-8v16",transform:"translate("+x*scale+","+(h-y)*scale+")",stroke:"#142f34","stroke-width":3.5,fill:"none"});
  }
  const lux=r.sensors.map(p=>p[2]);
  add(plot,"figcaption",r.name+" · "+r.lights.length+" 盏 · 最低 "+fmt(Math.min(...lux))+" lx");
 }
 $("mapnote").textContent="红圈标出最低照度 "+fmt(lowest)+" lx，位置 "+where+"。图中使用各房间局部坐标，测点高度 0.8 m。每个圆点对应一次计算，色阶仅用于读图。";
}
