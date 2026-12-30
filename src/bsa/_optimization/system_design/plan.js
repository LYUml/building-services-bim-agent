"use strict";
const palette=["#007971","#7254a2","#ce5d21","#2061a8","#9c446e","#45691d"];
function plan(row){
 const svg=$("plan"); svg.replaceChildren();
 const rooms=[...r.rooms,...r.transit_rooms], pts=rooms.flatMap(v=>v.loops_m[0]);
 const coord=axis=>pts.map(p=>p[axis]), x=Math.min(...coord(0)),y=Math.max(...coord(1));
 const w=Math.max(...coord(0))-x,h=y-Math.min(...coord(1)),pad=Math.max(w,h)*.035;
 svg.setAttribute("viewBox",[-pad,-pad,w+2*pad,h+2*pad].join(" "));
 const pt=([a,b])=>[a-x,y-b],xy=k=>pt(r.points[k]),u=Math.min(w/42,h/19);
 function add(tag,attrs,caption){
  const el=document.createElementNS("http://www.w3.org/2000/svg",tag);
  for(const k in attrs) el.setAttribute(k,attrs[k]);
  if(caption){const t=document.createElementNS(el.namespaceURI,"title");t.textContent=caption;el.appendChild(t)}
  svg.appendChild(el);return el
 }
 function area(loop,color,stroke,size){
  add("path",{d:loop.loops_m.map(ring=>"M"+ring.map(p=>pt(p).join(" ")).join("L")+"Z").join(" "),
   fill:color,stroke,"stroke-width":size,"fill-rule":"evenodd"},loop.kind+" · "+loop.id)
 }
 function line(a,b,color,weight,tip,other={}){
  const [x1,y1]=xy(a),[x2,y2]=xy(b);
  add("line",{x1,y1,x2,y2,stroke:color,"stroke-width":weight,"stroke-linecap":"round",...other},tip)
 }
 function rect(p,size,color,tip,outline="white"){
  add("rect",{x:p[0]-size/2,y:p[1]-size/2,width:size,height:size,rx:.025,fill:color,stroke:outline,"stroke-width":u*.075},tip)
 }
 rooms.forEach(room=>area(room,room.flow_l_s?"#fff":"#e7efee","#91aba8",u*.04));
 for(const ob of r.obstacles) if(ob.in_layer)area(ob,"#c4cece","#869b9b",u*.025);
 if($("grid").checked)r.edges.forEach(([a,b])=>line(a,b,"#c9d9dc",u*.032));
 if($("ghost").checked&&row!==base)for(const k of r.layouts[base.c.layout]){
  r.trees[k].runs.forEach(([a,b])=>line(a,b,"#728685",u*.28,null,{"stroke-dasharray":u*.7+" "+u*.5}))
 }
 const legend=$("planlabels");legend.replaceChildren();
 for(const [i,id] of r.layouts[row.c.layout].entries()){
  const tree=r.trees[id],color=palette[i%palette.length];
  const spot=node(legend,"i","");spot.className="dot";spot.style.background=color;node(legend,"span",tree.source);
  for(const [a,b,q,len,cross] of tree.runs){
   const code=r.options.sizing[row.c.sizing].find(band=>band.through_l_s+1e-9>=q).section;
   const title=[tree.source,code,fmt(q,1)+" L/s",fmt(len,3)+" m"].join(" · ");
   line(a,b,color,Math.max(.045,r.options.sections[code].inside_m*.75),title);
   const [sx,sy]=xy(a),[ex,ey]=xy(b),ax=ex-sx,ay=ey-sy,d=Math.hypot(ax,ay);
   if(d>u*3){
    const xx=(sx+ex)/2,yy=(sy+ey)/2,m=Math.min(d/5,u*.64);
    const arrow=[[m,0],[-m,.65*m],[-m,-.65*m]].map(([p,q])=>[xx+(p*ax-q*ay)/d,yy+(p*ay+q*ax)/d].join(",")).join(" ");
    add("polygon",{points:arrow,fill:color},title)
   }
   for(const hole of cross){
    const t=(hole.entry_m+hole.exit_m)/(2*d);
    rect([sx+ax*t,sy+ay*t],u*.86,"#e88918",tr("Proposed opening","拟开孔")+" "+hole.opening)
   }
  }
  for(const [k,kind] of Object.entries(tree.nodes)){
   const [cx,cy]=xy(k),inlet=kind==="source";
   if(inlet)rect([cx,cy],u*1.46,color,tree.source);
   else if(kind==="terminal"){
    const terminal=r.terminals.find(t=>t.node===k&&Object.values(tree.outlets).includes(t.id));
    add("circle",{cx,cy,r:u*.57,fill:"white",stroke:color,"stroke-width":u*.22},terminal.id+" · "+terminal.room)
   }else if(kind==="tee")add("circle",{cx,cy,r:u*.25,fill:color})
  }
 }
 node(legend,"span",tr("■ feed   ○ terminal   ▪ orange opening","■ 供风口　○ 末端　橙色方块为拟开孔"));
}
function plot(){
 if(!selected)return;
 const canvas=$("scatter"),ctx=canvas.getContext("2d"),scale=window.devicePixelRatio||1;
 const w=canvas.clientWidth,h=canvas.clientHeight;if(w<110||h<90)return;
 canvas.width=Math.ceil(w*scale);canvas.height=Math.ceil(h*scale);ctx.scale(scale,scale);
 const rows=$("rejected").checked?all:eligible.length?eligible:all;
 const left=68,right=w-20,top=35,bottom=h-53;
 let a=Infinity,b=-Infinity,c=Infinity,d=-Infinity;
 for(const row of rows.concat(selected,base)){
  const {electricity_kwh:x,life_cycle_cost:y}=row.m;
  a=Math.min(a,x);b=Math.max(b,x);c=Math.min(c,y);d=Math.max(d,y)
 }
 const dx=(b-a||1)*.06,dy=(d-c||1)*.06;a-=dx;b+=dx;c-=dy;d+=dy;
 const X=t=>left+(right-left)*(t-a)/(b-a),Y=t=>bottom-(bottom-top)*(t-c)/(d-c);
 const point=row=>[X(row.m.electricity_kwh),Y(row.m.life_cycle_cost)];
 ctx.font="12px system-ui,sans-serif";ctx.fillStyle="#456461";ctx.strokeStyle="#dae5e3";ctx.lineWidth=1;
 ctx.textAlign="left";ctx.fillText(tr("Present cost","现值")+" · "+r.prices.currency,4,15);
 ctx.textAlign="center";ctx.fillText(tr("Annual electricity","年用电量")+" · kWh",(right+left)/2,h-5);
 for(let i=0;i<=4;i++){
  const u=i/4,xx=left+(right-left)*u,yy=bottom-(bottom-top)*u;
  ctx.textAlign="right";ctx.fillText(fmt(c+(d-c)*u,d-c<10?2:0),left-8,yy+4);
  ctx.beginPath();ctx.moveTo(left,yy);ctx.lineTo(right,yy);ctx.stroke();
  if(w>395||i%2===0){ctx.textAlign="center";ctx.fillText(fmt(a+(b-a)*u,b-a<10?2:b<1000?1:0),xx,bottom+20)}
 }
 for(const row of rows){
  let [x,y]=point(row);ctx.fillStyle=ok(row)?"#6b969655":"#d9653f50";ctx.fillRect(x-1,y-1,2.5,2.5)
 }
 function mark(row,radius,fill,stroke,weight=1.4){
  const [x,y]=point(row);ctx.beginPath();ctx.arc(x,y,radius,0,Math.PI*2);
  if(fill){ctx.fillStyle=fill;ctx.fill()}ctx.strokeStyle=stroke;ctx.lineWidth=weight;ctx.stroke()
 }
 for(const id of r.front)mark(index.get(id),3.5,"#007e77","#eef9f9",.85);
 mark(base,9,null,"#173335",1.8);mark(selected,6,"#d55229","white",1.8);
 canvas.onclick=event=>{
  let best=Infinity,chosen=null;
  for(const row of rows){const [x,y]=point(row),d=(event.offsetX-x)**2+(event.offsetY-y)**2;if(d<best){best=d;chosen=row}}
  if(chosen&&best<400)show(chosen)
 }
}
