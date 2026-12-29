// Diagnose the current observations with original checks and room protections held fixed.
function showConflict(screened,rules,bad){
 const panel=clear("conflict");
 panel.hidden=!!choice||bad||!screened.length;
 if(panel.hidden)return;
 const tests=rules.map(({metric:k,op,value:limit})=>{
  const atMost=op==="<=",unit=units(k),scale=factor(k);
  const pretty=v=>fmt(v*scale)+" "+unit;
  return {
   label:nameOf(k)+(atMost?" ≤ ":" ≥ ")+pretty(limit),
   pass:r=>atMost?r.metrics[k]<=limit:r.metrics[k]>=limit,
   closest:rows=>{
    const best=rows.reduce((a,b)=>(atMost?a.metrics[k]<=b.metrics[k]:a.metrics[k]>=b.metrics[k])?a:b);
    const v=best.metrics[k],gap=Math.abs(limit-v)*scale;
    const distance=fmt(gap)+(unit==="%"?" 个百分点":" "+unit);
    return best.id+" · "+(atMost?"最低 ":"最高 ")+pretty(v)+"，"+(atMost?"超出 ":"还差 ")+distance;
   }
  };
 });
 for(const k of Object.keys(preference.fixed_choices||{}).sort()){
  const option=preference.fixed_choices[k];
  tests.push({
   label:variableName(k)+"固定为 "+optionName(k,option),
   pass:r=>r.choices[k]===option,
   closest:rows=>rows[0].id+" · 可用 "+optionName(k,rows[0].choices[k])
  });
 }
 for(const k of Object.keys(preference.allowed_choices||{}).sort()){
  const ids=preference.allowed_choices[k];
  tests.push({
   label:variableName(k)+"仅可选 "+ids.map(v=>optionName(k,v)).join(" / "),
   pass:r=>ids.includes(r.choices[k]),
   closest:rows=>rows[0].id+" · 可用 "+optionName(k,rows[0].choices[k])
  });
 }
 for(const group of preference.equal_choices||[]){
  tests.push({
   label:equalLabel(group),
   pass:r=>equalSetting(r,group),
   closest:rows=>rows[0].id+" · "+[...new Set(group.map(k=>optionName(k,rows[0].choices[k])))].join(" / ")
  });
 }
 const without=(set,item)=>screened.filter(r=>set.every(t=>t===item||t.pass(r)));
 let core=tests.slice();
 for(const t of tests)if(!without(core,t).length)core=core.filter(x=>x!==t);
 add(panel,"h3",core.length===1?"这项限制单独就排除了所有可选方案":"有 "+core.length+" 项要求放在一起无法满足");
 add(panel,"p",(study.search_complete?"在已穷举的范围内，":"只看目前已计算的样本，")+"下方列出一组冲突。去掉其中任一项，其余列出的要求就有解。原检查和逐室保护始终保留。");
 for(const t of core){
  const row=add(panel,"div",null,"counterexample");
  add(row,"b",t.label);
  const others=without(tests,t),local=others.length?others:without(core,t);
  add(row,"span",(others.length?"保持其余全部要求":"仅保留其余冲突项")+"时有 "+fmt(local.length)+" 个候选。"+t.closest(local)+"。");
  if(!others.length)add(row,"span","还有其他限制，单改这一项仍然无解。","warn");
 }
 add(panel,"small","编号用于核对边界，均未满足本次全部要求。比较采用未舍入值，当前条件没有改变。");
}
