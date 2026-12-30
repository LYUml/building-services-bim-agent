const $=id=>document.getElementById(id);
const r=JSON.parse($("data").textContent),money=r.prices.currency,issued=new Set(r.costs.issued_ids);
const prefs=new URLSearchParams(location.search);
let zh=(prefs.get("lang")||navigator.language).startsWith("zh"),selected,page=0,filtered=[];
const tr=(en,cn)=>zh?cn:en,fmt=(v,n=2)=>v.toLocaleString(zh?"zh":"en",{maximumFractionDigits:n,minimumFractionDigits:n});
const ok=row=>!r.reasons[row.f].length;
const all=r.rows.map(([id,f,c,m])=>({id,f,c:Object.fromEntries(r.choices.map((key,i)=>[key,c[i]])),
 m:Object.fromEntries(r.metrics.map((key,i)=>[key,m[i]]))}));
const eligible=all.filter(ok),index=new Map(all.map(row=>[row.id,row])),base=index.get(r.baseline);
const front=new Set(r.front);
function node(parent,name,text){
 const e=document.createElement(name);e.textContent=text;parent.appendChild(e);return e
}
function link(parent,url,text){const a=node(parent,"a",text);a.href=url;return a}
function pick(parent,id,label){
 if(!id)return;
 const b=node(parent,"button",label||id);b.dataset.id=id;
 b.onclick=()=>show(index.get(id));b.title=id;return b
}
function table(parent,headers){
 parent.replaceChildren();
 const t=node(parent,"table",""),h=node(t,"thead",""),tr=node(h,"tr","");
 headers.forEach(label=>node(tr,"th",label));return node(t,"tbody","")
}
function annual(row){
 const t=r.coverage.thermal;
 if(!t)return;
 $("annualcase").hidden=false;
 $("simulations").textContent=t.count+tr(" annual cases"," 次全年计算")+" · "+t.assignment_count+tr(" alternatives"," 个设计");
 const box=$("measures");box.replaceChildren();
 const m=row.m;
 for(const [key,en,cn] of [
  ["peak_electric_kw","Facility peak","用电峰值"],
  ["ventilation_fan_kwh","Intake fans","新风机"],
  ["ptac_kwh","Room units","房间空调"],
  ["hvac_kwh","HVAC","空调系统"],
  ["lighting_kwh","Lighting","照明用电"],
  ["occupied_discomfort_kh","Occupied discomfort","有人时温差积分"],
  ["awake_discomfort_h","Awake room-hours outside target","不舒适房间小时"],
  ["max_zone_unmet_h","Worst zone unmet","最差区未满足时间"],
  ["min_comfort_fraction","Minimum comfort","最低舒适时段占比"],
  ["min_sensitivity_fraction","Higher-speed comfort","较高风速最低舒适占比"],
  ["room_air_gap_m","Room equipment clearance","与房内机组和管线净距"],
  ["lowest_room_average_lux","Lowest room mean","最低房间平均照度"],
  ["minimum_uniformity","Minimum uniformity","最低均匀度"],
  ["luminaire_count","Luminaires","灯具数量"]]){
  if(!(key in m))continue;
  const value=m[key],unit=r.units[key],pct=["min_comfort_fraction","min_sensitivity_fraction"].includes(key);
  const measure=node(box,"div","");node(measure,"span",tr(en,cn));
  node(measure,"b",pct?fmt(value*100,1)+"%":key==="room_air_gap_m"?fmt(value*1000,1)+" mm":unit==="count"?fmt(value,0):fmt(value,key==="occupied_discomfort_kh"?4:2)+" "+unit)
 }
 const controls=$("setpoints");controls.replaceChildren();
 for(const [k,v] of Object.entries(row.c))if(!["layout","sizing","fan","control"].includes(k)){
  const label=k.replace(/^heating/,tr("Heating","供热")).replace(/^cooling/,tr("Cooling","制冷")).replace(/^lighting$/,tr("Lighting","照明")).replace(/^equipment$/,tr("Equipment","设备"));
  node(controls,"span",label+" · "+v)
 }
 const links=$("simulationlinks");links.replaceChildren();
 link(links,"simulations.json",tr("Annual records","全年指标与对应关系"));
 if(t.lighting_layouts)link(links,"lighting/reservations.json",tr("Fixture positions","灯具位置"));
 if(r.coverage.coordination)link(links,"coordination.json",tr("Clearance checks","净距记录"));
/* access extension */ const run=t.issued[row.id];
 if(run){
  for(const file of ["source.json","result.json",t.method==="annual"?"hourly.csv":"zones.csv"])
   link(links,"annual/"+run+"/"+file,run+" / "+file);
  if(r.coverage.coordination)link(links,row.id+"/clearance.json",tr("Equipment gaps","设备间距"))
 }
 $("simulationnote").textContent=tr("Supply fan use is already included in facility electricity. ","整栋用电已包含新风机。")+
  (t.method==="roomair"?tr("Intakes serve selected rooms only. Comfort is checked across all modelled rooms. Verify background ventilation and access on site.","仅所列房间增加机械新风。舒适度检查覆盖全部模拟房间。背景换气和检修空间仍须现场核实。"):
  tr("Comfort is measured against the stated occupied temperature band. Lighting checks use the declared calculation grid.","舒适度按有人时段目标温度带计算。若有照明校核，结果对应设定的测量网格。"))
}
function show(row){
 if(!row)return;
 selected=row;
 const c=row.c,m=row.m;
 $("active").textContent=row.id+" / "+[c.layout,c.sizing,c.fan,c.control].join(" · ");
 $("status").textContent=!ok(row)?tr("Rejected","淘汰"):front.has(row.id)?tr("On front","位于前沿"):tr("Passes study checks","通过研究筛查");
 $("status").className=ok(row)?"good":"";
 $("lookup").value=row.id;
 $("reasons").hidden=ok(row);$("reasons").textContent=r.reasons[row.f].join(" · ");
 const cards=$("cards");cards.replaceChildren();
 for(const [key,label,unit] of [
  ["life_cycle_cost",tr("Present cost","成本现值"),money],
  ["electricity_kwh",tr("Annual electricity","年用电量"),"kWh"],
  ["duct_length_m",tr("Straight duct","直管长度"),"m"],
  ["fan_pressure_pa",tr("Highest fan rise","最大风机压升"),"Pa"]]){
  const div=node(cards,"div","");div.className="card";node(div,"span",label+" · "+unit);
  node(div,"strong",fmt(m[key]));let delta=m[key]-base.m[key];
  node(div,"span",tr("vs reference ","相对基准 ")+(delta>0?"+":"")+fmt(delta))
 }
 annual(row);plan(row);plot();
 $("assignment").textContent=tr("Tees ","三通 ")+m.tee_count+" · "+tr("Elbows ","弯头 ")+m.elbow_count+" · "+tr("Proposed openings ","拟开孔 ")+m.opening_count;
 const body=table($("systems"),[tr("Feed","供风口"),tr("Room","房间"),tr("Use","用途"),tr("Terminal","末端"),"L/s"]);
 for(const tid of r.layouts[row.c.layout]){
  const tree=r.trees[tid]; for(const [room,terminal] of Object.entries(tree.outlets)){
   const roomdata=r.rooms.find(v=>v.id===room),line=node(body,"tr","");
   [tree.source,room,roomdata.kind,terminal,fmt(roomdata.flow_l_s,1)].forEach(value=>node(line,"td",value))
  }
 }
 const links=$("links");links.replaceChildren();
 if(issued.has(row.id)){
  for(const file of ["model.ifc","model.json","readback.json","ducts.csv","network.json","quantities.csv","cashflows.csv","costs.json"]){
   link(links,row.id+"/"+file,file)
  }
 }else node(links,"span",tr("Calculated option. IFC files are issued for the highlighted comparisons.","已计算此候选。可下载的 IFC 仅覆盖已重开的代表方案。"));
 const lines=[
  ["initial_cost",tr("Installation","初装")],["energy_pv",tr("Electricity","电费")],["maintenance_pv",tr("Maintenance","维护")],
  ["replacement_pv",tr("Replacements","更新")],["removal_pv",tr("Removal","拆除")],["residual_credit_pv",tr("Residual value","残值抵扣")]];
 const peak=Math.max(1,...lines.map(([k])=>Math.abs(m[k])));$("waterfall").replaceChildren();
 for(const [key,text] of lines){
  const x=node($("waterfall"),"div","");x.className="costrow";node(x,"span",text);
  const track=node(x,"div",""),bar=node(track,m[key]<0?"em":"b","");bar.style.width=100*Math.abs(m[key])/peak+"%";node(x,"strong",fmt(m[key]))
 }
 $("costnote").textContent=r.prices.period_years+tr(" years at "," 年，实际折现率 ")+fmt(100*r.prices.scenarios[r.prices.reference].real_discount_rate,2)+"% · "+r.prices.basis_date+" · "+money;
 for(const b of document.querySelectorAll("button[data-id]"))b.classList.toggle("current",b.dataset.id===row.id);
 drawTable()
}
function quote(){
 if(!eligible.length)return;
 const cost=Number($("tariff").value);
 let use=r.costs.tariff_intervals[0];
 for(const x of r.costs.tariff_intervals)if(x.from_per_kwh<=cost)use=x;
 $("pricelabel").textContent=tr("Year-one price ","首年电价 ")+fmt(cost,4)+" "+money+"/kWh";
 const box=$("quote");box.replaceChildren();pick(box,use.ids[0]);
 node(box,"span"," · "+fmt(use.fixed+cost*use.discounted_kwh)+" "+money+(use.ids.length>1?tr(" · tied designs "," · 并列方案 ")+use.ids.length:""));
 $("pricehelp").textContent=tr("Least present cost with eligibility fixed. ","保持可行集合不变，按现值最低选择。")+
  (use.until_per_kwh===null?tr("No higher switch.","继续涨价不会换方案。"):tr("Next change near ","下一次切换约在 ")+fmt(use.until_per_kwh,4)+" "+money+"/kWh")
}
function filter(){
 const what=$("subset").value;page=0;
 filtered=what==="front"?r.front.map(k=>index.get(k)):what==="all"?all:what==="ok"?eligible:what==="out"?all.filter(x=>!ok(x)):all.filter(x=>issued.has(x.id));
 drawTable()
}
function drawTable(){
 const body=table($("rows"),[tr("Design","设计"),tr("Feeds","接口数"),tr("Duct m","直管 m"),"kWh",tr("Initial","初装"),tr("Present cost","成本现值"),tr("Spare Pa","余压 Pa"),tr("Checks","筛查")]);
 for(const x of filtered.slice(10*page,10*page+10)){
  const line=node(body,"tr",""),m=x.m;
  if(x===selected)line.className="chosen";
  pick(node(line,"td",""),x.id);
  [m.source_count,fmt(m.duct_length_m),fmt(m.electricity_kwh),fmt(m.initial_cost),fmt(m.life_cycle_cost),fmt(m.pressure_margin_pa),ok(x)?tr("Pass","通过"):tr("Rejected","淘汰")].forEach(v=>node(line,"td",v))
 }
 $("page").textContent=filtered.length?(page*10+1)+"–"+Math.min(filtered.length,page*10+10)+" / "+filtered.length:"0";
 $("prev").disabled=!page;$("next").disabled=page*10+10>=filtered.length
}
function language(){
 document.documentElement.lang=zh?"zh-CN":"en";
 $("language").textContent=tr("中文","English");
 document.querySelectorAll("[data-words]").forEach(e=>e.textContent=tr(...e.dataset.words.split("|")));
 const c=r.coverage,price=r.prices,bin=r.options.operation.method==="bins";
 $("mode").textContent=tr("Design study","设计研究")+" / "+(bin?tr("Supply fans only","仅供风风机"):tr("Annual simulation","全年模拟"));
 $("title").textContent=tr("Routes, systems and life cycle cost","管线路径、系统拓扑与全生命周期成本");
 $("limit").textContent=(money==="XTS"?tr("Test prices · ","示例价格 · "):"")+tr("Engineering review required","须工程复核");
 $("scope").textContent=[c.layout_count+tr(" layouts"," 种布置"),all.length+tr(" evaluated"," 个已算方案"),eligible.length+tr(" feasible"," 个可行方案"),r.front.length+tr(" on front"," 个前沿方案")].join("  /  ");
 const notes=$("assumptions");notes.replaceChildren();
 node(notes,"p",c.scope==="generated_candidates_only"?tr("The search covers generated candidates only. A finer grid or a different route can change the answer.","结论只覆盖已生成并完成计算的候选。调整网格或路径集合可能改变结果。"):tr("The comparison covers the declared grid and catalogue.","本次比较覆盖声明的网格与目录。"));
 for(const text of [price.source,r.policy.source,r.options.operation.source,r.options.source,r.options.losses.source,c.source.credit,c.source.height_basis])if(text)node(notes,"p",text);
 $("geometry").textContent=tr("Centreline diagram in the local routing plane. Boxes reserve interfaces. Verify each opening, plant position and clearance.","本地布管平面上的轴线示意。方框表示接口预留。开孔、机组位置和净空须另行核实。");
 $("design").hidden=!all.length;$("empty").hidden=!!all.length;
 if(!all.length){$("empty").textContent=[tr("No layout in this search.","本次搜索没有可用布置。"),...c.site_failures].join(" · ");return}
 const shortcuts=$("shortcuts");shortcuts.replaceChildren();
 pick(shortcuts,r.selected,tr("Selected","推荐"));pick(shortcuts,r.baseline,tr("Reference","基准"));
 pick(shortcuts,r.costs.scenario_optima[price.reference]?.[0],tr("Least cost","成本最低"));
 pick(shortcuts,r.costs.least_electricity_id,tr("Least electricity","用电最低"));pick(shortcuts,r.costs.minimax_ids[0],tr("Minimax regret","最小最大后悔值"));
 for(const [n,data] of Object.entries(r.costs.by_source_count))pick(shortcuts,data.weighted_id,n+tr(n==="1"?" feed":" feeds"," 个供风口"));
 const choices=$("examples");choices.replaceChildren();for(const id of issued)node(choices,"option",id).value=id;
 const subsets=$("subset");subsets.replaceChildren();
 for(const [id,label] of [["issue",tr("Issued","有模型")],["front",tr("Policy front","目标前沿")],["ok",tr("Feasible","可行")],["out",tr("Rejected","淘汰")],["all",tr("All","全部")]])node(subsets,"option",label).value=id;
 const prices=$("prices");prices.replaceChildren();
 for(const [id,ids] of Object.entries(r.costs.scenario_optima))pick(prices,ids[0],id+" · "+ids[0]);
 const tariff=$("tariff"),ref=price.scenarios[price.reference].electricity_per_kwh;
 tariff.disabled=!eligible.length;tariff.max=Math.max(1,ref*4,...Object.values(price.scenarios).map(v=>v.electricity_per_kwh*1.5));tariff.value=ref;
 if(!eligible.length)node(prices,"span",tr("No eligible design. Check the failures below.","没有合格方案，请核对淘汰原因。"));
 filter();show(selected||index.get(prefs.get("id"))||index.get(r.selected)||base);quote()
}
$("language").onclick=()=>{zh=!zh;language()};$("print").onclick=()=>window.print();
$("tariff").oninput=quote;$("grid").onchange=$("ghost").onchange=()=>plan(selected);
$("rejected").onchange=plot;$("subset").onchange=filter;
$("prev").onclick=()=>{page--;drawTable()};$("next").onclick=()=>{page++;drawTable()};
$("lookup").onchange=event=>{
 const value=event.target.value.trim().toUpperCase(),item=index.get(value);
 if(item)show(item);else event.target.value=selected.id
};
window.addEventListener("resize",plot);language();
