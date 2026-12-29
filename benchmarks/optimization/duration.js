// The cheapest surviving command stays optimal until its certified allowance is exceeded.
function energyIntervals(rows,maximum){
 const ordered=rows.slice().sort((a,b)=>a.metrics.electricity_kwh-b.metrics.electricity_kwh||
   a.metrics.awake_discomfort_h-b.metrics.awake_discomfort_h||a.id.localeCompare(b.id));
 const intervals=[];
 let start=0;
 for(const row of ordered){
   const end=row.metrics[hourBudget];
   if(end<start)continue;
   intervals.push({start,end,row});
   start=end+1;
 }
 if(start<=maximum)intervals.push({start,end:maximum,row:null});
 return intervals;
}
function loadDuration(hours){
 releaseChoices();
 $("protection").value="";
 baseline=uniformReference;$("reference").value=baseline.id;
 $("mode").value="order/electricity_kwh/awake_discomfort_h";
 for(const {k,input} of extra){
   input.value=k==="electricity_kwh"?baseline.metrics.electricity_kwh:k===hourBudget?hours:"";
 }
 $("duration").open=true;
 compute();$("headline").scrollIntoView({block:"center"});
}
function highlightDuration(){
 if(!study.hourly||!uniformReference)return;
 const limit=preference.additional_constraints.find(r=>r.metric===hourBudget)?.value;
 for(const row of $("durationTable").querySelectorAll("tr[data-start]")){
   const applies=limit>=+row.dataset.start&&limit<=+row.dataset.end&&(choice?.id||"")===row.dataset.id;
   row.classList.toggle("selected",applies);
 }
}
function durationTable(){
 const target=clear("durationTable");
 $("duration").open=false;
 $("duration").hidden=!study.hourly||!uniformReference;
 if($("duration").hidden)return;
 const maximum=study.hourly.evidence.awake_h_per_room;
 const options=study.candidates.filter(r=>r.feasible&&r.metrics.electricity_kwh<=uniformReference.metrics.electricity_kwh);
 const intervals=energyIntervals(options,maximum);
 line(target,["每室须承受的时长 (h)","最低年用电 (kWh)","比首行增加 (kWh)","主工况不舒适 (房间小时)","载入该区间下限"],"th");
 for(const {start,end,row} of intervals){
   const range=start===end?fmt(start):fmt(start)+" – "+fmt(end);
   const values=row?[visible(row,"electricity_kwh"),delta(row.metrics.electricity_kwh-intervals[0].row.metrics.electricity_kwh),
     visible(row,"awake_discomfort_h")]:["—","—","—"];
   const tr=line(target,[range,...values,""]);
   Object.assign(tr.dataset,{start,end,id:row?.id||""});
   const button=add(tr.lastElementChild,"button",row?row.id:"查看冲突","secondary");
   button.dataset.hours=start;
   button.onclick=()=>loadDuration(start);
 }
}
