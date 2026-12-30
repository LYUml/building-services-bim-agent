function graph(){
  const canvas=$("graph");
  const ctx=canvas.getContext("2d"),dpi=window.devicePixelRatio||1;
  const width=canvas.clientWidth,height=canvas.clientHeight;
  if(!width||!height)return;
  canvas.width=width*dpi;canvas.height=height*dpi;
  ctx.scale(dpi,dpi);
  const rows=available(),cost=costIndex(), categories=new Map();
  for(const row of rows){
    const id=row[5]+"/"+row[cost];
    if(!categories.has(id)||rankBy(row,categories.get(id))<0)categories.set(id,row);
  }
  const ordered=[...categories.values()].sort((a,b)=>a[5]-b[5]||a[cost]-b[cost]);
  const efficient=[];
  let low=Infinity,maximum=0;
  for(const r of ordered){
    if(r[cost]<low){low=r[cost];efficient.push(r)}
    maximum=Math.max(maximum,r[cost]);
  }
  function range(min,max){
    const pad=Math.max((max-min)*.11,.05);
    return [min-pad,max+pad];
  }
  const [x0,x1]=range(ordered[0][5],full?ordered.at(-1)[5]:Math.max(efficient.at(-1)[5],active[5]));
  const [y0,y1]=range(low,full?maximum:Math.max(efficient[0][cost],active[cost]));
  const left=width>480?87:67,top=30,right=width-16,bottom=height-44;
  const X=v=>left+(v-x0)/(x1-x0)*(right-left);
  const Y=v=>bottom-(v-y0)/(y1-y0)*(bottom-top);
  function line(a,b,c,d,color){
    ctx.strokeStyle=color;ctx.beginPath();ctx.moveTo(a,b);ctx.lineTo(c,d);ctx.stroke();
  }
  ctx.font='11px "Segoe UI","Microsoft YaHei UI",sans-serif';
  ctx.fillStyle="#527080";ctx.textAlign="left";
  ctx.fillText(t("成本现值","Present cost")+" · "+S.currency,2,14);
  ctx.textAlign="center";ctx.fillText(t("年用电量","Annual electricity")+" · kWh",(left+right)/2,height-3);
  for(let i=0;i<=4;i++){
    const y=top+i*(bottom-top)/4;
    line(left,y,right,y,"#e2ebf0");
    ctx.textAlign="right";ctx.fillText(num(y1-(y1-y0)*i/4,y1-y0<5?2:0),left-9,y+4);
  }
  const ticks=width>540?5:3;
  for(let i=0;i<ticks;i++){
    const val=x0+(x1-x0)*(i+.5)/ticks;
    ctx.textAlign="center";ctx.fillText(num(val,x1-x0<4?2:1),X(val),bottom+18);
    line(X(val),top,X(val),bottom,"#eef3f6");
  }
  function dot(x,y,r,fill){
    ctx.fillStyle=fill;ctx.beginPath();ctx.arc(x,y,r,0,2*Math.PI);ctx.fill();
  }
  const hits=[];
  for(const r of ordered){
    const x=X(r[5]),y=Y(r[cost]);
    if(x<left||x>right||y<top||y>bottom)continue;
    dot(x,y,2.6,"#7899b77a");hits.push([x,y,r]);
  }
  ctx.lineWidth=1.6;ctx.beginPath();
  for(const r of efficient)ctx.lineTo(X(r[5]),Y(r[cost]));
  ctx.strokeStyle="#0b8a73";ctx.stroke();
  for(const r of efficient)dot(X(r[5]),Y(r[cost]),4,"#0b8a73");
  function marker(x,y){
    dot(x,y,8.5,"#fff");dot(x,y,7,"#da5915");dot(x,y,3,"white");
  }
  marker(X(active[5]),Y(active[cost]));
  function nearest(e){
    const rect=canvas.getBoundingClientRect();
    let hit,distance=18;
    for(const [x,y,r] of hits){
      const d=Math.hypot(x-e.clientX+rect.left,y-e.clientY+rect.top);
      if(d<distance){hit=r;distance=d}
    }
    return hit;
  }
  function hover(row){
    $("hover").textContent=row?row[0]+"  ·  "+num(row[5],2)+" kWh  ·  "+num(row[cost],2)+" "+S.currency:
      t("点选图中方案。重合点优先显示排名靠前的一项。","Select a point. Tied points show the first ranked option.");
  }
  hover();
  canvas.onpointermove=e=>hover(nearest(e));canvas.onpointerleave=()=>hover();
  canvas.onclick=e=>{const r=nearest(e);if(r)choose(r)};
  $("scope").textContent=t("绿色为成本与用电的帕累托前沿，橙色为当前方案。","Green marks the Pareto frontier. Orange marks the active choice.")+
    " "+num(efficient.length,0)+t(" 组不同的前沿数值。"," distinct frontier points.");
  $("zoom").textContent=full?t("放大前沿","Zoom to frontier"):t("显示全部","All designs");
}
