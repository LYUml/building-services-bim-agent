const $=id=>document.getElementById(id);
const D=JSON.parse($("data").textContent),S=D.summary;
const query=new URLSearchParams(location.search);
let en=query.get("lang")==="en",costCase=D.reference,mode=S.criterion,full=false,hands="*",weight=D.policy.electricity_weight;
let active,manual=false,ranking=[];
const t=(zh,english)=>en?english:zh;
const num=(v,d=0)=>Number(v).toLocaleString("en-US",{minimumFractionDigits:d,maximumFractionDigits:d});
function names(){return {air:t("送风","Air"),water:t("给水","Water"),power:t("配电","Power"),light:t("照明","Lighting")}}
function modes(){return {weighted:t("成本与节电","Cost + energy"),electricity:t("最低用电","Least electricity"),cost:t("最低总成本","Least life cycle cost"),capital:t("最低初投资","Least capital"),minimax_regret:t("最小化各情景的最大成本损失","Minimize worst cost regret")}}
function dom(tag,text,parent,cls){
  const node=document.createElement(tag);
  node.textContent=text;
  if(cls)node.className=cls;
  if(parent)parent.appendChild(node);
  return node;
}
function link(parent,label,path,cls){
  const el=dom("a",label,parent,cls);el.href=path;return el;
}
function systems(row){
  return ["air","water","power"].map((key,i)=>{
    const pool=D.groups[key],option=pool.options[row[i+1]];
    return [key,option,pool.layouts[option.g]];
  });
}
function costIndex(){return 9+D.scenarios.indexOf(costCase)}
function feeds(row){
  return ["air","water","power"].map((key,i)=>D.groups[key].options[row[i+1]].values.source_count).join("/");
}
const pool=D.points||[],index=new Map(pool.map(x=>[x[0],x])),subsets=new Map([["*",pool]]);
for(const row of pool){
  const k=feeds(row);if(!subsets.has(k))subsets.set(k,[]);
  subsets.get(k).push(row);
}
function available(){return subsets.get(hands)}
function objective(row){
  switch(mode){
    case "capital":return row[4];
    case "electricity":return row[5];
    case "cost":return row[costIndex()];
    case "minimax_regret":return row[8];
    default:return row[costIndex()]+weight*row[5];
  }
}
function rankBy(a,b){
  const p=objective(a)-objective(b)||a[costIndex()]-b[costIndex()]||a[5]-b[5]||a[4]-b[4];
  if(p)return p;
  for(let i=1;i<=3;i++){if(a[i]!==b[i])return a[i]<b[i]?-1:1}
  return 0;
}
function numTies(){
  const v=objective(ranking[0]);
  return ranking.filter(r=>Math.abs(objective(r)-v)<=Math.max(1e-7,Math.abs(v)*1e-12)).length;
}
function decisions(){
  const switches=$("modes");switches.replaceChildren();
  for(const [id,label] of Object.entries(modes())){
    const button=dom("button",label,switches);button.dataset.mode=id;
    button.setAttribute("aria-pressed",id===mode);
    button.onclick=()=>{mode=id;refresh()};
  }
  const s=$("scenario");s.replaceChildren();
  for(const k of D.scenarios)dom("option",k+(k===D.reference?t(" · 参考"," · Reference"):""),s).value=k;
  s.value=costCase;
  s.onchange=()=>{costCase=s.value;refresh()};
  const h=$("topology");h.replaceChildren();
  for(const key of [...subsets.keys()].sort())dom("option",key==="*"?t("全部","All"):key.split("/").join(" / "),h).value=key;
  h.value=hands;
  h.onchange=()=>{hands=h.value;refresh()};
  $("weightPanel").hidden=mode!=="weighted";
  const w=$("weight");w.max=Math.max(25,D.policy.electricity_weight);w.value=weight;
  $("wt").textContent=num(weight,2)+" "+S.currency;
  w.oninput=()=>{weight=Number(w.value);refresh()};
}
function refresh(){
  manual=false;ranking=available().slice().sort(rankBy);active=ranking[0];draw();
}
function choose(row){
  manual=true;active=row;
  if(hands!=="*"&&hands!==feeds(row)){hands="*";ranking=available().slice().sort(rankBy)}
  draw();
}
function meter(parent,label,value,note){
  const tile=dom("div","",parent);
  dom("span",label,tile);dom("b",value,tile);dom("small",note,tile);
}
function showMetrics(){
  const metrics=$("metrics"),r=active;
  const sets=systems(r),m=sets[0][1].values;
  metrics.replaceChildren();
  meter(metrics,t("年用电量","Annual import")+" · kWh",num(r[5],2),t("含线损 ","Cable loss ")+num(r[7],2)+" kWh");
  meter(metrics,S.period_years+t(" 年成本现值"," yr present cost")+" · "+S.currency,num(r[costIndex()],2),t("初投资 ","Capital ")+num(r[4],2));
  meter(metrics,t("同时用电峰值","Coincident peak")+" · kW",num(r[6],3),t("逐时核对 ","Checked ")+num(S.hours)+t(" 小时"," hours"));
  const verified=D.native[r[0]];
  if(verified){
    meter(metrics,t("跨系统最小净距","Minimum cross-service gap")+" · mm",num(verified.checks.minimum_gap_m*1000,1),
      t("要求至少 ","Minimum ")+num(D.gap*1000,1)+" mm");
  }else{
    meter(metrics,t("核对的净距下限","Gap threshold")+" · mm","≥ "+num(D.gap*1000,1),t("候选包络检查","Reservation checks"));
  }
  $("design").textContent=r[0]+"   ·   "+feeds(r);
  const panel=$("system");panel.replaceChildren();
  for(const [key,opt,layer] of sets){
    const v=opt.values,bar=dom("div","",panel);bar.style.borderColor=palette[key];
    dom("strong",names()[key]+"  "+num(key==="air"?v.duct_length_m:v.length_m,2)+" m",bar);
    dom("small","z "+num(layer.z,3)+" m  ·  "+v.source_count+t(" 源"," feeds"),bar);
    const extra={air:()=>num(v.fan_pressure_pa)+" Pa",water:()=>num(v.flow_l_s,2)+" L/s",power:()=>num(v.max_drop_percent,3)+"% "+t("电压降","drop")};
    dom("small",extra[key](),bar);
  }
  const reason=mode==="weighted"?t("按成本现值加上年用电量乘以所选权重排序。","Ranked by present cost plus the selected value times annual kWh."):
    mode==="minimax_regret"?t("对每套设计，找出各情景相对最低成本的最大差额。","Largest premium over each scenario’s cheapest admitted design across all feed counts."):
    t("在已通过原始约束的组合内重排。","Reranked among combinations passing the original constraints.");
  $("priority").textContent=reason+" "+num(numTies())+t(" 项并列最优。"," at the optimum.")+(manual?t(" 当前为手动查看。"," Inspecting a design."):"");
  $("count").textContent=num(ranking.length)+t(" 个可选组合"," choices");
  const file=$("evidence");file.replaceChildren();
  if(verified){
    dom("b",t("已重开 IFC · 已复核水力和电路","IFC reopened · water and power checked"),file);
    dom("p",num(verified.checks.volumes)+t(" 个实体 · "," volumes · ")+num(verified.checks.contacts)+t(" 对连接"," port pairs"),file);
    const ls=dom("div","",file,"links");
    link(ls,t("联合 IFC ↗","Combined IFC ↗"),verified.checks.model,"primary");
    link(ls,t("工程量","Quantities"),verified.checks.schedule);
    link(ls,t("现金流","Cash flows"),r[0]+"/cashflows.csv");
    link(ls,t("净距","Gaps"),r[0]+"/clearance.json");
  }else{
    dom("b",t("计算候选，未单独导出 IFC","Calculated option without separate IFC"),file);
    dom("p",t("使用原始目标或下表查看已核验的代表方案。","Use the original criteria or table to inspect a native issue."),file);
  }
  const item=[r[1],r[2],r[3]].join(" / ");
  dom("p",item,file,"sub");
  const lighting=m.luminaire_count?t("照明 ","Lighting ")+m.luminaire_count+t(" 盏，最低照度 "," units, minimum ")+num(m.minimum_lux,1)+" lx · ":"";
  dom("p",lighting+t("有人时温差积分 ","Occupied discomfort ")+num(m.occupied_discomfort_kh,3)+" K·h",file);
}
function showMoney(){
  const node=$("money"),cash=$("cash");node.replaceChildren();cash.replaceChildren();
  const r=active,c=costCase,issued=D.native[r[0]];
  $("currency").textContent=c+" · "+S.currency;
  function line(label,value,cls){
    const row=dom("div","",node,"line "+(cls||""));
    dom("span",label,row);dom("b",num(value,2),row);
  }
  const labels={
    installed:t("初投资","Initial capital"),electricity:t("电量费","Electricity"),peak:t("需量费","Demand charges"),
    water:t("用水费","Water"),maintenance:t("维护","Maintenance"),replacement:t("更换","Replacement"),
    removal:t("拆除","Removal"),residual_credit:t("期末残值抵扣","Residual credit")
  };
  if(issued){
    const pv=issued.pv[c],mx=Math.max(1,...Object.values(pv).map(Math.abs));
    for(const [key,label] of Object.entries(labels)){
      line(label,pv[key]);
      const bar=dom("i","",dom("div","",node,"bar"));
      bar.style.width=(Math.abs(pv[key])*100/mx)+"%";
      if(pv[key]<0)bar.style.background="#7c96ad";
    }
    line(t("成本现值","Present cost"),r[costIndex()],"total");
    const flows=issued.flows[c];
    dom("strong",t("逐年现金流 · 折现后","Discounted annual charges"),cash);
    const chart=svg(cash,"svg",{viewBox:"0 0 320 90",preserveAspectRatio:"none"});
    const max=Math.max(...flows.map(v=>v[2]),0),min=Math.min(...flows.map(v=>v[2]),0),dx=312/flows.length;
    const y=v=>6+78*(max-v)/Math.max(1,max-min);
    flows.forEach(([year,raw,v],i)=>{
      const bar=svg(chart,"rect",{x:4+i*dx,y:y(Math.max(v,0)),width:dx*.78,height:Math.max(.2,Math.abs(y(v)-y(0))),rx:1.5,fill:v<0?"#c97a3b":i?"#5892ae":"#173d58"});
      svg(bar,"title",{},t("第 ","Year ")+year+t(" 年 · "," · ")+num(v,2)+" "+S.currency);
    });
    const ends=dom("div","",cash,"row");
    dom("span",t("建造","Build"),ends);dom("span",t("第 ","Year ")+S.period_years+t(" 年",""),ends);
  }else{
    for(const [i,label] of D.scenarios.entries())line(label,r[9+i]);
    line(t("当前情景","Selected case"),r[costIndex()],"total");
    dom("p",t("逐年明细随已导出的代表方案提供。","Annual breakdowns accompany the issued comparisons."),cash);
  }
  const water=systems(r)[1][1].values;
  dom("p",t("年用水 ","Annual water ")+num(water.water_m3,2)+" m³ · "+t("增压泵 ","Booster ")+num(water.booster_w,2)+" W",cash);
}
function showTable(){
  const header=$("head");header.replaceChildren();
  const head=dom("tr","",header);
  for(const label of [t("方案","Design"),t("风 / 水 / 电","A / W / E"),"kWh",S.currency,t("最大损失","Regret"),"IFC"])dom("th",label,head);
  const table=$("table");table.replaceChildren();
  const ids=new Set([active[0],ranking[0][0],...Object.keys(D.native)]);
  for(const id of ids){
    const row=index.get(id),tr=dom("tr","",table,id===active[0]?"selected":"");
    const btn=dom("button",id,dom("td","",tr));btn.onclick=()=>choose(row);
    for(const value of [feeds(row),num(row[5],2),num(row[costIndex()],2),num(row[8],2)])dom("td",value,tr);
    const file=dom("td","",tr);if(D.native[id])link(file,"IFC ↗",D.native[id].checks.model);
  }
  $("jump").value=active[0];
}
function showScope(){
  $("project").textContent=D.frame+"  /  "+S.period_years+t(" 年比较期"," year study");
  $("summary").textContent=num(S.counts.eligible)+t(" 种可行组合   ·   "," eligible combinations   ·   ")+num(S.pareto_count)+t(" 个成本与用电前沿方案   ·   "," nondominated designs   ·   ")+num(S.issued.length)+t(" 份已核验 IFC"," verified IFC issues");
  const funnel=$("funnel");funnel.replaceChildren();
  for(const [val,label] of [
    [S.source_designs,t("全年与布置候选","Annual and layout candidates")],
    [S.annual_eligible,t("通过原始约束","Pass original criteria")],
    [S.counts.pooled,t("各系统初筛后的组合","Independent combinations")],
    [S.counts.eligible,t("通过净距和预算","Pass clearances and budget")]]){
    const tile=dom("div","",funnel);dom("b",num(val),tile);dom("span",label,tile);
  }
  const ties=S.ties[S.criterion],text=t("原始决策","Original decision")+" "+S.selected_id+
    " · "+num(ties)+t(" 个同分方案。"," tied designs. ");
  $("bound").textContent=text+t("按逐时电表重建回路负荷。对同一组候选再做混合整数规划，核对成本、年用电、初投资、加权目标和最大损失的最优值。","Hourly meters underpin circuit demands. A separate mixed-integer model checks cost, electricity, capital, weighted and worst-regret optima on the same set.");
  $("assumptions").textContent=t("只对已生成并计算的候选比较。改变布点、允许入口、气象或造价，选择都可能改变。","The comparison covers generated candidates. Other positions, supply points, weather or prices can change the ranking.")+(S.currency==="XTS"?t(" XTS 为算例计价单位。"," XTS is a test currency."):"");
  $("sources").textContent=D.source+" "+D.basis;
}
function draw(){
  decisions();showMetrics();controls();drawPlan();showMoney();showTable();graph();
}
function init(){
  document.documentElement.lang=en?"en":"zh-Hans";
  document.title=t("机电系统联合优化","Integrated services design")+" · BSA";
  document.querySelectorAll("[data-zh]").forEach(el=>el.textContent=t(el.dataset.zh,el.dataset.en));
  $("lang").textContent=t("English","中文");$("lang").onclick=()=>{en=!en;init()};
  if(!pool.length){
    const empty=$("no");empty.hidden=false;empty.replaceChildren();
    dom("h2",t("未找到同时满足约束的组合","No jointly admissible design"),empty);
    dom("p",S.stop,empty,"code");
    dom("p",t("约束和预算保持原样。请核对各服务的输入、可用高度和不可达区域。","The original limits remain in force. Review service inputs, usable levels and disconnected rooms."),empty);
    dom("p",JSON.stringify(S.counts),empty);
    if(D.diagnostics)dom("p",JSON.stringify(D.diagnostics),empty);
    link(empty,t("设计条件","Design brief"),"brief.json");
    return;
  }
  $("content").hidden=false;
  $("reset").onclick=()=>{costCase=D.reference;mode=S.criterion;weight=D.policy.electricity_weight;hands="*";full=false;
    Object.keys(palette).forEach(k=>visible.add(k));exploded=false;refresh()};
  $("zoom").onclick=()=>{full=!full;graph()};
  $("jump").onchange=e=>{
    const k=e.target.value.trim().toUpperCase();
    if(index.has(k)){choose(index.get(k))}
    else{$("hover").textContent=t("没有该可行编号。","No such eligible ID.");e.target.value=active[0]}
  };
  showScope();
  if(!active){
    ranking=available().slice().sort(rankBy);
    active=index.get(query.get("id"))||index.get(S.selected_id);manual=active!==index.get(S.selected_id);
  }
  draw();
}
init();
if(pool.length)window.addEventListener("resize",graph);
