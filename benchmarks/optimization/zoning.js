// A matched comparison uses one set of thermostat options and one reference meter.
let heatingKeys=[],coolingKeys=[];
const equalSetting=(row,keys)=>keys.every(k=>row.choices[k]===row.choices[keys[0]]);
const equalLabel=keys=>keys[0].startsWith("heating.")?"七室供暖设定相同":"两组制冷设定相同";
function linkedRows(rows){
 const groups=[];
 if($("uniformHeating").checked)groups.push(heatingKeys);
 if($("uniformCooling").checked)groups.push(coolingKeys);
 if(!groups.length)return rows;
 preference.equal_choices=groups;
 return rows.filter(r=>groups.every(keys=>equalSetting(r,keys)));
}
function clearLinks(){
 $("uniformHeating").checked=false;
 $("uniformCooling").checked=false;
}
function useCap(heat=false,cool=false){
 if(!uniformReference)return;
 releaseChoices();
 $("uniformHeating").checked=heat;
 $("uniformCooling").checked=cool;
 baseline=uniformReference;$("reference").value=baseline.id;
 $("mode").value="order/"+$("comfortMeasure").value+"/electricity_kwh";$("protection").value="";
 for(const {k,input} of extra)input.value=k==="electricity_kwh"?baseline.metrics.electricity_kwh:"";
 compute();$("headline").scrollIntoView({block:"center"});
}
function controlStudy(){
 clearLinks();
 heatingKeys=Object.keys(study.variables).filter(k=>k.startsWith("heating.")).sort();
 coolingKeys=Object.keys(study.variables).filter(k=>k.startsWith("cooling.")).sort();
 $("uniformHeating").onchange=compute;$("uniformCooling").onchange=compute;
 $("equalSettings").hidden=!uniformReference||heatingKeys.length!==7;
 $("uniformCoolLabel").hidden=coolingKeys.length!==2;
 const table=clear("zoningTable");
 $("zoning").hidden=folder!=="seasonal-zones"||!uniformReference||!study.search_complete;
 if($("zoning").hidden)return;
 const ref=uniformReference.metrics;
 $("zoningBasis").textContent="固定以 "+uniformReference.id+" 的模拟年用电量为上限（约 "+fmt(ref.electricity_kwh)+" kWh）。每种控制方式都可选择相同的两档供暖、五档制冷。先减少主工况不舒适房间小时，再比用电。";
 line(table,["供暖","制冷","组合数","通过原筛查","用电未超限","年用电量 (kWh)","主工况 (房间小时)","较高风速 (房间小时)","载入比较"],"th");
 for(const [heat,cool] of [[true,true],[false,true],[true,false],[false,false]]){
  const rows=study.candidates.filter(r=>(!heat||equalSetting(r,heatingKeys))&&(!cool||equalSetting(r,coolingKeys)));
  const valid=rows.filter(r=>r.feasible);
  const allowed=valid.filter(r=>r.metrics.electricity_kwh<=ref.electricity_kwh);
  const best=allowed.sort((a,b)=>a.metrics.awake_discomfort_h-b.metrics.awake_discomfort_h||
    a.metrics.electricity_kwh-b.metrics.electricity_kwh||a.id.localeCompare(b.id))[0];
  const tr=line(table,[heat?"统一":"七室分别设温",cool?"统一":"两组分别设温",fmt(rows.length),fmt(valid.length),fmt(allowed.length),
    visible(best,"electricity_kwh"),visible(best,"awake_discomfort_h"),visible(best,"sensitivity_discomfort_h"),""]);
  tr.dataset.heating=heat?"one":"seven";tr.dataset.cooling=cool?"one":"two";
  const button=add(tr.lastElementChild,"button",best.id);
  button.onclick=()=>{$("comfortMeasure").value="awake_discomfort_h";useCap(heat,cool)};
 }
}
