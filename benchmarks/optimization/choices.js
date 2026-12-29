// Additional design restrictions operate only on already measured candidates.
let locks=[];
function variableName(key){
 const labels={heating:"供暖",cooling:"制冷",lighting:"照明",equipment:"设备容量",system:"机组系列",fan_control:"风压控制",
  "duct.supply":"成套风管","duct.north":"北支管","duct.south":"南支管","duct.trunk":"主风管",
  "duct.oa1":"第一段主风管","duct.oa2":"第二段主风管","duct.west":"办公室支管","duct.east":"东室支管",
  "duct.annex":"附室支管","heating.sensitive":"Z001 供暖","heating.other_bedrooms":"其余卧室供暖","heating.shared":"客厅及餐厅供暖"};
 const extra={"heating.pair":"Z003、Z006 供暖","heating.remaining":"Z001、Z002、Z004、Z005 供暖",
  "heating.all":"统一供暖","cooling.warm_limit":"Z005、Z007 制冷","cooling.remaining":"其余五室制冷"};
 if(/^cooling\.Z[0-9]{3}$/.test(key))return key.slice(8)+" 制冷";
 return labels[key]||extra[key]||(key.startsWith("heating.")?key.slice(8)+" 供暖":key);
}
function optionName(k,v){
 if(k.startsWith("duct.")&&/^D[0-9]+$/.test(v))return v.slice(1)+" mm";
 const kind=k.split(".")[0];
 if(study.thermostats?.[kind]?.[v]!=null)return study.thermostats[kind][v]+"°C";
 if(k.startsWith("heating"))return (room?({warm:23,base:22.8,reference:22})[v]:(v==="base"?20:18))+"°C";
 if(k==="cooling")return (room?(v==="base"?24.5:25.5):(v==="base"?24:26))+"°C";
 const lookup={"duct.supply":{base:"基准",compact:"紧凑",medium:"中等",small:"小管径"},
  lighting:{dense:"34 盏密布",distributed:"17 盏分散",linear:"17 盏线性",base:"12 W/m²",efficient:"6 W/m²"},
  equipment:{minimum:"最低容量档",reserve:"放大一档"},fan_control:{fixed:"定压",reset:"风压重设"}};
 return lookup[k]?.[v]||v;
}
function setupChoices(){
 const container=clear("choices");locks=[];
 $("lockPanel").open=false;
 for(const [key,options] of Object.entries(study.variables)){
  if(options.length<2)continue;
  const row=add(container,"label");
  add(row,"span",variableName(key));
  const select=add(row,"select");select.dataset.key=key;
  add(select,"option","自动选择").value="";
  for(const v of options)add(select,"option",optionName(key,v)).value=v;
  select.onchange=compute;
  locks.push({key,select,options});
 }
 const keep=$("keepDucts");
 keep.hidden=!locks.some(x=>x.key.startsWith("duct."));
 keep.onclick=()=>{for(const {key,select} of locks)if(key.startsWith("duct."))select.value=baseline.choices[key];compute()};
 $("release").onclick=()=>{releaseChoices();compute()};
}
function releaseChoices(){
 clearLinks();
 for(const {select} of locks)select.value="";
}
function applyChoices(rows){
 const fixed=locks.filter(l=>l.select.value);
 const hit=(r,l)=>r.choices[l.key]===l.select.value;
 const allowed=rows.filter(r=>fixed.every(l=>hit(r,l)));
 if(fixed.length)preference.fixed_choices=Object.fromEntries(fixed.map(l=>[l.key,l.select.value]));
 const forced=[];
 for(const l of locks){
  const {key,select,options}=l;
  const filtered=select.value?rows.filter(r=>fixed.every(f=>f===l||hit(r,f))):allowed;
  const count=new Map(options.map(v=>[v,0]));
  for(const r of filtered)count.set(r.choices[key],count.get(r.choices[key])+1);
  select.options[0].textContent="自动选择 · "+fmt(filtered.length);
  for(const item of Array.from(select.options).slice(1))item.textContent=optionName(key,item.value)+" · "+fmt(count.get(item.value));
  const used=options.filter(v=>count.get(v));
  if(!select.value&&used.length===1)forced.push(variableName(key)+" "+optionName(key,used[0]));
 }
 $("lockTitle").textContent="固定部分设计"+(fixed.length?" · 已固定 "+fixed.length+" 项":"");
 $("forced").textContent=forced.length?(study.search_complete?"满足当前条件的方案都采用":"已评估的可选方案都采用")+forced.join("、")+"。":"";
 $("release").disabled=!fixed.length&&!preference.equal_choices&&!preference.allowed_choices;
 return allowed;
}
