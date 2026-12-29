// Only local, predefined questions are addressable. Links cannot supply paths or measurements.
function questions(){
 const list=clear("questions");
 const best=["seasonal-zones","seasonal"].find(k=>cases[k]?.rooms);
 const entries=[
  ["branches/energy","三室 · 节电优先"],
  ["branches","三室 · 综合权重"],
  ["equipment","七室 · 选机组"],
  [best?best+"/comfort":"","七室 · 用电不增加，优先改善舒适"],
  [best?best+"/speed-regret":"","七室 · 兼顾两种风速"],
  [cases["half-degree"]?.rooms?"half-degree/comfort":"","七室 · 半度设温"],
  [best&&cases[best].hourly?best+"/hourly-capped":"","七室 · 逐时风速"],
  [cases.targeted?.hourly?"targeted/hourly-comfort":"","七室 · 两组制冷守住 80%"],
  [cases["room-cooling"]?.hourly?"room-cooling/hourly-comfort":"","七室 · 五室独立制冷守住 80%"],
  ["robust","风管 · 三种工况"]
 ].filter(([key])=>Object.hasOwn(cases,key.split("/")[0]));
 list.hidden=entries.length<2;
 if(list.hidden)return;
 for(const [key,title] of entries){
  const link=add(list,"a",title);
  link.href="#"+key;
  link.onclick=e=>{
   if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey||e.button!==0)return;
   e.preventDefault();history.pushState(null,"","#"+key);openCase();
  };
 }
}
function openCase(){
 const [key,preset="",...unknown]=location.hash.slice(1).split("/");
 const valid=Object.hasOwn(cases,key);
 if(valid)$("case").value=key;
 init();
 if(!key||!preset&&valid)return;
 let applied=valid&&!unknown.length;
 if(applied){
  const measures={comfort:"awake_discomfort_h",mix:"speed_mix","speed-regret":"speed_regret",common:"worst_common_speed_discomfort_h",
   independent:"worst_independent_speed_discomfort_h",higher:"sensitivity_discomfort_h"};
  if(preset==="energy"&&study.inputs.optics)$("energyFirst").click();
  else if(preset==="conflict"&&folder==="branches")$("conflictExample").click();
  else if(preset==="pressure"&&!$("pressureReserve").hidden)$("pressureReserve").click();
  else if(["protect-cost","protect-totals"].includes(preset)&&!$("zoning").hidden){
   $(preset==="protect-cost"?"protectPrimary":"protectTotals").click();
  }else if(folder==="room-cooling"&&study.hourly&&uniformReference&&preset==="shared-five"){
   loadHours("comfort");$("linkFive").checked=true;compute();
  }else if(retainedGroup!==null&&/^groups-(comfort|improve|gains)$/.test(preset)){
   useGroups(preset.slice(7));
  }else if(study.hourly&&uniformReference&&/^hours-(0|[1-9][0-9]{0,3})$/.test(preset)&&
     Number(preset.slice(6))<=study.hourly.evidence.awake_h_per_room){
   loadDuration(Number(preset.slice(6)));
  }else if(study.hourly&&uniformReference&&preset.startsWith("hourly-")&&
     ["maximin","capped","total","allowance","protection","required","comfort","improve","gains"].includes(preset.slice(7))){
   loadHours(preset.slice(7));
  }else if(preset.startsWith("step-")&&!$("controller").hidden&&Object.hasOwn(stepChoices,preset.slice(5))){
   useCap(false,false,preset.slice(5));
  }else if(preset==="regret"){$("mode").value="minimax_regret";compute()}
  else if(Object.hasOwn(measures,preset)&&uniformReference){
   $("comfortMeasure").value=measures[preset];$("comfortCap").click();
  }else if(["primary","both"].includes(preset)&&uniformReference){
   $("protectEnergy").click();$("protection").value=preset;compute();
  }else applied=false;
 }
 if(!applied)add($("info"),"span","未识别这个预设，当前显示算例的原设置。","warn");
 window.scrollTo(0,0);
}
function resetCase(){
 history.replaceState(null,"","#"+$("case").value);
 init();
}
