// Apply the same endpoint settings to every subset of the actual changes.
let crossed=null;
function effectCases(screened){
 const a=baseline.choices,b=choice.choices,keys=Object.keys(a);
 const changed=keys.filter(k=>a[k]!==b[k]).sort(),required=2**changed.length;
 const matched=new Map();
 for(const r of study.candidates){
  if(keys.some(k=>r.choices[k]!==a[k]&&r.choices[k]!==b[k]))continue;
  let mask=0;
  for(let i=0;i<changed.length;i++)if(r.choices[changed[i]]===b[changed[i]])mask+=2**i;
  matched.set(mask,r);
 }
 const keep=new Set(screened),allowed=new Set(eligible);
 const passed=Array.from(matched.values()).filter(r=>keep.has(r));
 const usable=passed.filter(r=>allowed.has(r)).length;
 return {a,b,changed,required,matched,passed:passed.length,usable};
}
function marginalChanges(k){
 const {changed,matched,required}=crossed,n=changed.length;
 const weights=[1/n];
 for(let s=1;s<n;s++)weights.push(weights[s-1]*s/(n-s));
 const values=Array.from({length:required},(_,i)=>matched.get(i).metrics[k]);
 const effects=[];
 for(let i=0;i<n;i++){
  let lo=Infinity,hi=-Infinity,mean=0,correction=0;
  for(let j=0;j<values.length;j++){
   if(j&(1<<i))continue;
   let previous=0;
   for(let mask=j;mask;mask&=mask-1)previous++;
   const d=values[j|(1<<i)]-values[j],y=weights[previous]*d-correction;
   const next=mean+y;
   correction=next-mean-y;mean=next;
   lo=Math.min(lo,d);hi=Math.max(hi,d);
  }
  effects.push({key:changed[i],mean,minimum:lo,maximum:hi});
 }
 return effects;
}
function showEffects(screened){
 const block=$("effects"),picker=$("effectMetric"),before=picker.value;
 crossed=null;block.hidden=!choice||choice===baseline;
 clear("effectRows");clear("effectNote");clear("effectSum");
 clear("effectMetric");picker.hidden=true;
 if(block.hidden)return;
 crossed=effectCases(screened);
 const {changed,required,matched,passed,usable}=crossed;
 $("effectTitle").textContent=baseline.id+" → "+choice.id+" · "+changed.length+" 项改动";
 const status=$("effectStatus");
 if(required!==matched.size||passed!==required){
  status.textContent="两组设定可以交叉出 "+fmt(required)+" 种组合，已模拟 "+fmt(matched.size)+" 种，"+fmt(passed)+" 种满足原检查和启用的逐室保护。无法完整分解，保留上方整体差值。";
  return;
 }
 let orders=1;
 for(let i=2;i<=changed.length;i++)orders*=i;
 status.textContent=fmt(required)+" 种组合都通过原检查和启用的逐室保护。按 "+fmt(orders)+" 种改动顺序等权平均。"+
  (usable===required?"":"其中 "+fmt(usable)+" 种符合当前全部附加条件，其余仅用于比较。");
 picker.hidden=false;
 const keys=new Set([...axes,...goals,...Object.keys(study.units).filter(k=>Object.hasOwn(names,k))]);
 for(const k of keys)opt("effectMetric",k,keyTitle(k));
 if(keys.has(before))picker.value=before;
 picker.onchange=drawEffects;
 drawEffects();
}
function drawEffects(){
 const body=clear("effectRows"),k=$("effectMetric").value,scale=factor(k);
 const unit=units(k)==="%"?"个百分点":units(k);
 const signed=n=>delta(n*scale);
 const rows=marginalChanges(k).sort((a,b)=>Math.abs(b.mean)-Math.abs(a.mean)||a.key.localeCompare(b.key));
 const {a,b}=crossed;
 const magnitude=Math.max(...rows.map(r=>Math.abs(r.mean)))||1;
 const total=choice.metrics[k]-baseline.metrics[k];
 const groupNames={duct:"风管尺寸",heating:"供暖设定",cooling:"制冷设定"};
 const groups=new Map();
 for(const {key,mean,minimum,maximum} of rows){
  const group=key.split(".")[0];
  if(!groups.has(group))groups.set(group,{count:0,sum:0});
  const item=groups.get(group);item.sum+=mean;item.count++;
  const row=add(body,"div",null,"effectRow");
  const heading=add(row,"div");
  add(heading,"b",variableName(key));
  add(heading,"small",optionName(key,a[key])+" → "+optionName(key,b[key]));
  const values=add(row,"div",null,"effectRange");
  add(values,"b","平均 "+signed(mean)+" "+unit);
  add(values,"small",minimum===maximum?"各顺序的变化相同":"范围 "+signed(minimum)+" 至 "+signed(maximum)+" "+unit);
  const track=add(row,"div",null,"effectTrack");
  const band=add(track,"div",null,mean<0?"minus":"plus");
  band.style.width=(Math.abs(mean)/magnitude*100)+"%";
 }
 const partial=Array.from(groups,([g,v])=>v.count>1?(groupNames[g]||g)+"合计 "+signed(v.sum)+" "+unit:null).filter(Boolean);
 $("effectSum").textContent=[nameOf(k)+"净变化 "+signed(total)+" "+unit,...partial].join("  ·  ");
 $("effectNote").textContent="每次只改一项，记录前后的差值。平均值分摊各项之间的相互影响，未舍入时合计为总差值。范围来自改动的先后顺序，不代表统计置信区间。条长表示平均变化的绝对值。";
}
