// Two constant whole-building air speeds, expressed in the same room-hour unit.
const comfortPair=["awake_discomfort_h","sensitivity_discomfort_h"];
const speedModes={speed_mix:"两种风速 · 加权不舒适时间",speed_regret:"两种风速 · 最小化最大后悔值"};
const twoSpeeds=()=>Object.hasOwn(speedModes,$("mode").value);
function setupSpeedModes(){
 if(study.rooms)for(const [key,label] of Object.entries(speedModes))opt("mode",key,label);
 $("higherWeight").value=50;
 $("higherWeight").oninput=compute;
}
function speedObjectives(objectives,regret){
 $("speedWeights").hidden=!twoSpeeds()||regret;
 if(!twoSpeeds())return;
 const higher=+$("higherWeight").value;
 $("speedShare").textContent=(100-higher)+"% / "+higher+"%";
 for(const [i,k] of comfortPair.entries()){
  objectives[k]={sense:"min",unit:"h",scale:1,weight:regret?1:i?higher:100-higher};
 }
 $("explain").textContent=regret?
  "分别找出两种风速下最少的不舒适房间小时。每个方案有两个差距，选择其中较大差距最小的方案。两项均按房间小时比较。":
  "每个风速情景都覆盖全楼一整年。两个权重表示重要程度，不代表风速出现的时长或概率。两项相同单位，以整数权重加总。";
}
// For every candidate i solve a_i + w*(b_i-a_i) <= a_j + w*(b_j-a_j)
// for every j. Keep equality, and exclude choices tied only at a zero weight.
function speedShares(rows){
 const points=new Map();
 for(const row of rows){
  const [a,b]=comfortPair.map(k=>row.metrics[k]);
  const key=a+"/"+b;
  if(!points.has(key))points.set(key,{a,b,ids:[]});
  points.get(key).ids.push(row.id);
 }
 const allowed=[];
 for(const {a,b,ids} of points.values()){
  let lo=0,hi=1;
  for(const {a:c,b:d} of points.values()){
   const gap=(b-a)-(d-c);
   if(gap>0)hi=Math.min(hi,(c-a)/gap);
   else if(gap<0)lo=Math.max(lo,(c-a)/gap);
   else if(a>c)hi=-1;
   if(lo>hi)break;
  }
  if(lo<=hi&&lo<1&&hi>0)allowed.push({lo,hi,ids:ids.sort()});
 }
 return allowed.sort((u,v)=>u.lo-v.lo||u.hi-v.hi);
}
function explainSpeeds(panel,regret){
 const ranges=speedShares(front);
 const supported=new Set(ranges.flatMap(r=>r.ids));
 if(regret){
   add(panel,"p","最小的最大后悔值为 "+fmt(choice.total)+" 房间小时。"+
     (supported.has(choice.id)?"":"当前首选不能靠两个正权重加总选出。"));
 }
 add(panel,"p","在当前限制下，"+fmt(front.length)+" 个前沿方案中有 "+fmt(supported.size)+
   " 个可通过改变两个正权重胜出或并列。下列区间按较高风速的权重划分，交界处并列，显示值经过舍入。");
 const block=add(panel,"div",null,"flex");
 const pct=x=>fmt(x*100)+"%";
 for(const {lo,hi,ids} of ranges){
  const label=lo===hi?pct(lo):pct(lo)+" – "+pct(hi);
  add(block,"span",label+"　"+ids.join("、"),"chip");
 }
}
function plotMetrics(){
 return twoSpeeds()?comfortPair:preference.priority_order||axes;
}
