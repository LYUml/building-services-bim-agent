// An actuator can accept a subset of already simulated commands. Never round a trial.
const stepChoices={"100":"1","50":"0.5","25":"0.25","10":"0.1"};
function availableOptions(step){
 if(!step)return {};
 const allowed={};
 for(const key of [...heatingKeys,...coolingKeys]){
  const values=study.thermostats[key.split(".")[0]];
  const options=study.variables[key].filter(id=>{
   const hundredths=values[id]*100;
   return Number.isInteger(hundredths)&&hundredths%Number(step)===0;
  });
  if(options.length!==study.variables[key].length)allowed[key]=options;
 }
 return allowed;
}
function matchesSteps(rules,row){
 return Object.entries(rules).every(([key,options])=>options.includes(row.choices[key]));
}
function restrictSteps(rows){
 const step=$("step").value;
 if(!step)return rows;
 const allowed=availableOptions(step);
 if(Object.keys(allowed).length)preference.allowed_choices=allowed;
 return rows.filter(row=>matchesSteps(allowed,row));
}
function commandTable(){
 $("step").onchange=compute;
 $("step").value="";
 const shown=folder==="seasonal-zones"&&uniformReference&&study.search_complete;
 $("controllerLimit").hidden=!shown;
 $("controller").hidden=!shown;
 if(!shown)return;
 const table=clear("controllerTable"),ref=uniformReference.metrics;
 line(table,["可用步长","组合数","通过原筛查","用电未超限","年用电 (kWh)","主工况 (房间小时)","较高风速 (房间小时)","载入比较"],"th");
 for(const step of ["","10","25","50","100"]){
  const rules=availableOptions(step);
  const rows=study.candidates.filter(r=>matchesSteps(rules,r));
  const valid=rows.filter(r=>r.feasible);
  const allowed=valid.filter(r=>r.metrics.electricity_kwh<=ref.electricity_kwh);
  const best=allowed.sort((a,b)=>a.metrics.awake_discomfort_h-b.metrics.awake_discomfort_h||
    a.metrics.electricity_kwh-b.metrics.electricity_kwh||a.id.localeCompare(b.id))[0];
  const tr=line(table,[step?stepChoices[step]+"°C":"原全部档位",fmt(rows.length),fmt(valid.length),fmt(allowed.length),
    ...["electricity_kwh","awake_discomfort_h","sensitivity_discomfort_h"].map(k=>best?visible(best,k):"—"),""]);
  tr.dataset.step=step;
  const button=add(tr.lastElementChild,"button",best?best.id:"查看冲突");
  button.onclick=()=>{$("comfortMeasure").value="awake_discomfort_h";useCap(false,false,step)};
 }
 const change=$("toHalf");
 change.hidden=!cases["half-degree"]?.rooms;
 change.onclick=()=>{history.pushState(null,"","#half-degree/comfort");openCase()};
}
