// A matched comparison uses one set of thermostat options and one reference meter.
let heatingKeys=[],coolingKeys=[];
const equalSetting=(row,keys)=>keys.every(k=>row.choices[k]===row.choices[keys[0]]);
const equalLabel=keys=>keys[0].startsWith("heating.")?"七室供暖设定相同":keys.length===coolingKeys.length?"各组制冷设定相同":groupTitle([keys])+" 制冷设定相同";
function linkedRows(rows){
 const groups=[];
 if($("uniformHeating").checked)groups.push(heatingKeys);
 if($("uniformCooling").checked)groups.push(coolingKeys);
 else if($("linkFive").checked)groups.push(coolingKeys.filter(k=>k!=="cooling.warm_limit"));
 else if($("distribution").value)groups.push(...roomGroups[Number($("distribution").value)].filter(g=>g.length>1));
 if(!groups.length)return rows;
 preference.equal_choices=groups;
 return rows.filter(r=>groups.every(keys=>equalSetting(r,keys)));
}
function clearLinks(){
 $("step").value="";
 $("uniformHeating").checked=false;
 $("uniformCooling").checked=false;
 $("linkFive").checked=false;
 $("distribution").value="";
}
function useCap(heat=false,cool=false,step=""){
 if(!uniformReference)return;
 releaseChoices();
 $("step").value=step;
 $("uniformHeating").checked=heat;
 $("uniformCooling").checked=cool;
 baseline=uniformReference;$("reference").value=baseline.id;
 const measure=$("comfortMeasure").value;
 $("mode").value=Object.hasOwn(speedModes,measure)?measure:"order/"+measure+"/electricity_kwh";
 if(measure==="speed_mix")$("higherWeight").value=50;
 $("protection").value="";
 for(const {k,input} of extra)input.value=k==="electricity_kwh"?baseline.metrics.electricity_kwh:"";
 compute();$("headline").scrollIntoView({block:"center"});
}
function controlStudy(){
 clearLinks();
 heatingKeys=Object.keys(study.variables).filter(k=>k.startsWith("heating.")).sort();
 coolingKeys=Object.keys(study.variables).filter(k=>k.startsWith("cooling.")).sort();
 $("uniformHeating").onchange=compute;
 $("uniformCooling").onchange=()=>{if($("uniformCooling").checked){$("linkFive").checked=false;$("distribution").value=""}compute()};
 $("linkFive").onchange=()=>{if($("linkFive").checked){$("uniformCooling").checked=false;$("distribution").value=""}compute()};
 $("equalSettings").hidden=!uniformReference||heatingKeys.length<2;
 $("uniformCoolLabel").hidden=coolingKeys.length<2;
 $("linkFiveLabel").hidden=folder!=="room-cooling";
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
  if(!heat&&!cool)protectionCost(best);
  const tr=line(table,[heat?"统一":"七室分别设温",cool?"统一":"两组分别设温",fmt(rows.length),fmt(valid.length),fmt(allowed.length),
    visible(best,"electricity_kwh"),visible(best,"awake_discomfort_h"),visible(best,"sensitivity_discomfort_h"),""]);
  tr.dataset.heating=heat?"one":"seven";tr.dataset.cooling=cool?"one":"two";
  const button=add(tr.lastElementChild,"button",best.id);
  button.onclick=()=>{$("comfortMeasure").value="awake_discomfort_h";useCap(heat,cool)};
 }
}

// Preserve the best capped primary total, then price room-level protection in annual kWh.
// Only the annual cap is released. The reference and starting target are fixed at initialization.
function protectionCost(target){
 const panel=clear("costTable"),ref=uniformReference;
 const basis=study.rooms[ref.id],m=target.metrics;
 $("costBasis").textContent="保留 "+target.id+" 的主工况改善，全楼最多 "+fmt(m.awake_discomfort_h)+
   " 个不舒适房间小时。同时要求每间房在主工况下都不比 "+ref.id+" 差。取消年用电上限，求最低用电量。";
 line(panel,["要保留的全楼效果","可选","最低年用电 (kWh)","比 "+ref.id+" (kWh)","主工况 (房间小时)","较高风速 (房间小时)","载入比较"],"th");
 const safe=study.candidates.filter(r=>r.feasible&&r.metrics.awake_discomfort_h<=m.awake_discomfort_h&&
   Object.keys(basis).every(k=>study.rooms[r.id][k].outside<=basis[k].outside));
 for(const alternate of [false,true]){
  const rows=safe.filter(r=>!alternate||r.metrics.sensitivity_discomfort_h<=m.sensitivity_discomfort_h);
  const best=rows.sort((a,b)=>a.metrics.electricity_kwh-b.metrics.electricity_kwh||a.id.localeCompare(b.id))[0];
  const label=alternate?"同时限制较高风速总数":"仅限制主工况总数";
  const tr=line(panel,[label,fmt(rows.length),best?visible(best,"electricity_kwh"):"—",
    best?delta(best.metrics.electricity_kwh-ref.metrics.electricity_kwh):"—",
    best?visible(best,"awake_discomfort_h"):"—",best?visible(best,"sensitivity_discomfort_h"):"—",""]);
  const button=add(tr.lastElementChild,"button",best?best.id:"查看冲突");
  button.id=alternate?"protectTotals":"protectPrimary";
  button.onclick=()=>{
    releaseChoices();baseline=ref;$("reference").value=ref.id;
    $("mode").value="electricity_kwh";$("protection").value="primary";
    for(const {k,input} of extra){
      input.value=k==="awake_discomfort_h"||(alternate&&k==="sensitivity_discomfort_h")?m[k]:"";
    }
    compute();$("headline").scrollIntoView({block:"center"});
  };
 }
 $("costNote").textContent="第二行还要求较高风速下全楼不超过 "+fmt(m.sensitivity_discomfort_h)+
   " 个不舒适房间小时。这项总数限制允许个别房间在较高风速下变差。差值为模拟结果，未计入控制器、传感器和施工费用。";
}
