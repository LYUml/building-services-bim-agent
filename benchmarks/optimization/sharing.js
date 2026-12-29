// A group shares an annual cooling command. All seven thermal zones remain distinct.
let roomGroups=[], retainedGroup=null;
const groupCode=g=>g.map(block=>block.map(k=>Number(k.slice(9))).join("+")).join(" / ");
const groupTitle=g=>g.map(block=>block.map(k=>k.slice(8)).join("、")).join(" / ");
function partitions(keys){
 if(!keys.length)return [[]];
 const [key,...rest]=keys,out=[];
 for(const p of partitions(rest)){
  out.push([[key],...p]);
  p.forEach((_,i)=>out.push(p.map((b,j)=>i===j?[key,...b]:b)));
 }
 return out;
}
function restrictCooling(i){
 $("uniformCooling").checked=false;
 $("linkFive").checked=i===0;
 $("distribution").value=i>0&&i<roomGroups.length-1?String(i):"";
}
function useGroups(key){
 loadHours(key);
 restrictCooling(retainedGroup);
 $("sharing").open=true;
 compute();
}
// Find the coarsest partition preserving the chosen IDs under all three named priorities.
function sharingTable(){
 const section=$("sharing"),select=clear("distribution");
 roomGroups=[];retainedGroup=null;
 section.hidden=$("distributionLabel").hidden=folder!=="room-cooling"||!study.hourly||!uniformReference||!study.search_complete;
 section.open=false;
 if(section.hidden)return;
 const keys=coolingKeys.filter(k=>k!=="cooling.warm_limit");
 const valid=study.candidates.filter(r=>r.feasible&&r.metrics[roomFloor]>=study.hourly.evidence.comfort_target);
 const [primary,higher]=comfortPair,energy="electricity_kwh",base=uniformReference.metrics;
 const plans=[
  ["comfort","限电量，先比主工况",m=>m[energy]<=base[energy],[primary,energy]],
  ["improve","主工况改善，先比用电",m=>m[primary]<base[primary],[energy]],
  ["gains","两项改善，先比用电",m=>m[primary]<base[primary]&&m[higher]<base[higher],[energy,primary]]
 ];
 const best=plans.map(([,,meets,order])=>valid.filter(r=>meets(r.metrics))
  .sort((a,b)=>order.reduce((d,k)=>d||a.metrics[k]-b.metrics[k],0)||a.id.localeCompare(b.id))[0]);
 if(best.some(x=>!x)){section.hidden=$("distributionLabel").hidden=true;return}
 roomGroups=partitions(keys).sort((a,b)=>a.length-b.length||groupTitle(a).localeCompare(groupTitle(b)));
 opt("distribution","","按上方选项或分别设定");
 const counts=Array.from({length:keys.length},()=>[0,0,0,0,0]);
 roomGroups.forEach((groups,i)=>{
  if(i&&groups.length<keys.length)opt("distribution",i,groups.length+" 组 · "+groupCode(groups));
  const row=counts[groups.length-1];
  row[0]++;
  const keep=best.map(r=>groups.every(g=>equalSetting(r,g)));
  keep.forEach((v,j)=>{if(v)row[j+1]++});
  if(keep.every(Boolean)){
   row[4]++;
   if(retainedGroup===null)retainedGroup=i;
  }
 });
 select.onchange=()=>{if(select.value)restrictCooling(Number(select.value));compute()};
 const groups=roomGroups[retainedGroup];
 $("groupBasis").textContent="将五室分成 "+groups.length+" 组就能保留三种首选。每一组内各室按相同温度制冷。各室仍各用一台机组，Z005、Z007 另成一组。";
 const planTable=clear("sharedPlans");
 line(planTable,["预设目标",...groups.map(g=>groupTitle([g])+" (°C)"),"按共同分组重选"],"th");
 plans.forEach(([key,title],j)=>{
  const r=best[j];
  const tr=line(planTable,[title,...groups.map(g=>fmt(study.rooms[r.id][g[0].slice(8)].cool)),""]);
  const b=add(tr.lastElementChild,"button",r.id);
  b.onclick=()=>useGroups(key);
 });
 const table=clear("groupCounts");
 line(table,["五室分组数","分法","保留 "+best[0].id,"保留 "+best[1].id,"保留 "+best[2].id,"三者都保留"],"th");
 counts.forEach((row,i)=>{line(table,[String(i+1),...row.map(fmt)]).classList.toggle("selected",groups.length===i+1)});
}
