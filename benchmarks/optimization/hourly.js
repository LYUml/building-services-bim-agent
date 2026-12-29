// Reuse the two aligned comfort tests. Electrical loads remain those from each annual run.
const hourlyKeys=["min_hourly_speed_comfort_fraction","worst_hourly_speed_discomfort_h","hourly_speed_allowance_h"];
const [roomFloor,adverseTotal,hourBudget]=hourlyKeys;
const hourlyPriorities={
 maximin:[roomFloor,adverseTotal,"electricity_kwh"],
 allowance:[hourBudget,"awake_discomfort_h","electricity_kwh"],
 total:[adverseTotal,"electricity_kwh"],
};
const hourMode=keys=>"order/"+keys.join("/");
function setupHours(){
 if(!study.hourly)return;
 const {values,units}=study.hourly;
 Object.assign(study.units,units);
 for(const r of study.candidates)if(values[r.id])Object.assign(r.metrics,values[r.id]);
 for(const [key,order] of Object.entries(hourlyPriorities)){
  const title={maximin:"逐时变风速 · 先保护最差房间，再减少总不舒适时间",
   allowance:"逐时变风速 · 先增加可承受时长，再减少主工况不舒适",
   total:"逐时变风速 · 先减少总不舒适时间，再比用电"}[key];
  opt("mode",hourMode(order),title);
 }
}
function hourGoals(objectives,order){
 if(!order||!hourlyKeys.includes(order[0]))return;
 for(const key of order){
  const sense=key===roomFloor||key===hourBudget?"max":"min";
  objectives[key]={unit:study.units[key],sense,scale:1,weight:1};
 }
 $("explain").textContent="按顺序比较 "+order.map(k=>nameOf(k)+(objectives[k].sense==="max"?" ↑":" ↓")).join("、")+"。假设风速可按房间和清醒时段分别变化。";
}
function loadHours(key){
 releaseChoices();
 $("protection").value="";
 baseline=uniformReference;$("reference").value=baseline.id;
 const cap=["capped","total","allowance","protection","comfort"].includes(key);
 const strict=["required","protection","comfort","improve","gains"].includes(key);
 const order=hourlyPriorities[key==="capped"?"maximin":key];
 if(key==="gains")$("mode").value=hourMode(["electricity_kwh","awake_discomfort_h"]);
 else if(key==="comfort")$("mode").value=hourMode(["awake_discomfort_h","electricity_kwh"]);
 else $("mode").value=strict?"electricity_kwh":hourMode(order);
 for(const {k,input} of extra){
  if((key==="gains"&&comfortPair.includes(k))||(key==="improve"&&k===comfortPair[0]))input.value=baseline.metrics[k]-1;
  else input.value=k==="electricity_kwh"&&cap?baseline.metrics.electricity_kwh:k===roomFloor&&strict?80:"";
 }
 compute();$("headline").scrollIntoView({block:"center"});
}
function showHours(){
 const block=$("hourly");
 block.hidden=!study.hourly;
 if(block.hidden)return;
 const {profiles,evidence}=study.hourly;
 const p=clear("hourlyChoice"),table=clear("hourlyTable");
 $("hourlyActions").hidden=!uniformReference;
 if(uniformReference){
  for(const b of $("hourlyActions").querySelectorAll("button"))b.onclick=()=>loadHours(b.dataset.key);
  $("hourlyReference").textContent="以下预设将替换现有附加条件。限电时以 "+uniformReference.id+" 的年用电 "+visible(uniformReference,"electricity_kwh")+" kWh 为上限，实际使用未舍入值。要求两项总数都下降时，0.1 和 0.2 m/s 各须比参照少至少 1 个不舒适房间小时。";
 }
 if(!choice){
  add(p,"span","当前没有可选方案。可解除附加限制或试选下方其他目标。");
  return;
 }
 const rooms=Object.entries(profiles[choice.id]);
 const worst=Math.max(...rooms.map(([,r])=>r.worst_deficit_h));
 const peak=rooms.filter(([,r])=>r.worst_deficit_h===worst).map(([key])=>key).join("、");
 const excess=worst-evidence.maximum_deficit_h_per_room;
 const deficit=excess>0?"。比每室上限多 "+fmt(excess)+" 小时。":"。各室均达到逐时变化下的 80% 目标。";
 add(p,"b",choice.id+" · "+peak+" 的最差舒适率为 "+visible(choice,roomFloor)+"%"+deficit,excess>0?"warn":"");
 add(p,"span","七室合计最多 "+visible(choice,adverseTotal)+" 个不舒适房间小时。若每间房采用较高风速的时间不超过 "+visible(choice,hourBudget)+" 小时，无论落在哪些清醒时段，各室都能达到 80%。");
 line(table,["房间","主工况未通过 (h)","较高风速未通过 (h)","两种均未通过 (h)","逐时最差 (h)","最差舒适率","可承受时长 (h)"],"th");
 for(const [key,r] of rooms){
  const tr=line(table,[key,...[r.primary_deficit_h,r.sensitivity_deficit_h,r.both_fail_h,r.worst_deficit_h].map(fmt),
   fmt(100*r.comfort_fraction)+"%",fmt(r.allowance_h)]);
  if(r.comfort_fraction<evidence.comfort_target)tr.children[5].className="warn";
 }
}
