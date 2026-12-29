// The trace reveals one recorded result per adaptive query, at the original priorities.
function budgetAnalysis(){
 const trace=study.trace, section=$("budgetSection");
 section.hidden=!trace;
 if(!trace)return;
 const order=trace.order,n=order.length,ref=new Set(study.pareto_ids),total=ref.size;
 const index=new Map(study.candidates.map(row=>[row.id,row]));
 const target=index.get(study.selected_id);
 const dates=order.flatMap((uid,i)=>ref.has(uid)?[i+1]:[]);
 const last=dates.at(-1),initial=Number(ref.has(order[0]));
 const slider=$("budget"),svg=clear("curve");
 slider.max=n;slider.value=Math.min(n,study.live_trials||(room?36:24));
 const log=n>150;
 const x=i=>54+(log?Math.log(i)/Math.log(n):(i-1)/Math.max(n-1,1))*460;
 const y=p=>185-158*p;
 const path=(d,color,extra={})=>element(svg,"path",{d,stroke:color,"stroke-width":2,fill:"none",...extra});
 const txt=(px,py,text,anchor="middle")=>element(svg,"text",{x:px,y:py,"text-anchor":anchor},text);
 txt(54,16,"已找到的前沿方案占比","start");
 for(const p of [0,.25,.5,.75,1]){
    path("M54,"+y(p)+"H514","#dce6e2",{"stroke-width":1});
    txt(46,y(p)+4,100*p+"%","end");
 }
 const stops=log?[1,5,20,100,500,n]:[1,...[.25,.5,.75,1].map(p=>Math.max(1,Math.round(n*p)))];
 for(const i of new Set(stops))txt(x(i),204,fmt(i));
 txt(284,229,log?"已评估方案数（对数刻度）":"已评估方案数");
 const expected=i=>(initial+(i-1)/Math.max(n-1,1)*(total-initial))/total;
 const random=log?Array.from({length:n},(_,i)=>i+1):[1,n];
 path(random.map((i,j)=>(j?"L":"M")+x(i)+","+y(expected(i))).join(" "),"#879599",{"stroke-dasharray":"5 4"});
 let d="M54,185";
 dates.forEach((t,i)=>{d+="H"+x(t)+"V"+y((i+1)/total)});
 path(d+"H514","#08766c",{"stroke-width":2.8});
 const marker=element(svg,"line",{y1:27,y2:185,stroke:"#b9521d","stroke-width":1.5});
 const dot=element(svg,"circle",{r:6,fill:"#b9521d",stroke:"#fff","stroke-width":1.5});
 $("budgetNote").textContent=(study.live_trials?"前 "+study.live_trials+" 次与独立限次仿真的选择、指标和排除原因逐项一致。":"")+
 "回测使用已穷举的数据，每次只向算法提供一个方案的结果。虚线为保留基准后随机无放回抽取的期望值。上方权重与限制不会改变本图，其他项目需要另行验证。";
 function show(i){
    slider.value=i;
    $("budgetCount").textContent=fmt(i)+" / "+fmt(n)+" 次";
    const k=dates.filter(t=>t<=i).length;
    const prev=trace.changes.filter(([t])=>t<=i).at(-1);
    const best=prev&&index.get(prev[1]);
    const found=i>=trace.first;
    $("incumbent").textContent=best?(found?"已找到原权重下的最优解 ":"当时的首选 ")+best.id:"尚未找到可行方案";
    $("budgetStats").textContent="已找到 "+k+" / "+total+" 个前沿方案，覆盖率 "+fmt(k/total*100)+"%。";
    $("budgetDelta").textContent=best?(found?"首次命中在第 "+trace.first+" 次。找齐前沿方案需要 "+last+" 次。":
      "与穷举首选相比，"+axes.map(a=>nameOf(a)+" "+delta(value(best,a)-value(target,a))+" "+units(a)).join("，")+"。"):"原始约束仍然生效。";
    marker.setAttribute("x1",x(i));marker.setAttribute("x2",x(i));
    dot.setAttribute("cx",x(i));dot.setAttribute("cy",y(k/total));
 }
 slider.oninput=()=>show(Number(slider.value));
 $("firstBest").onclick=()=>show(trace.first);
 $("fullFront").onclick=()=>show(last);
 show(Number(slider.value));
}
