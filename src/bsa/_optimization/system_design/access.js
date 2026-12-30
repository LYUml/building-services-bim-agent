 const review=r.coverage.coordination.service_access;
 node(controls,"span",tr("Service access","检修条件")+" · "+review.requirement.requirement);
 for(const [k,en,cn] of [
  ["rooms_both_sides_clear","Rooms clear on both sides","两侧检修无阻的房间"],
  ["rooms_without_access","Rooms with no verified side","没有可确认检修侧的房间"],
  ["access_conflicts","Blocked panel options","受阻的检修面"]]){
  const unit=node(box,"div","");
  node(unit,"span",tr(en,cn));node(unit,"b",fmt(m[k],0));
 }
 link(links,"service-access.json",tr("Access checks for all layouts","全部布置的检修检查"));
 if(issued.has(row.id)){
  link(links,row.id+"/service-access.json",tr("Service sides","各机组检修侧"));
  if(ok(row))link(links,row.id+"/coordinated/combined.ifc",tr("Coordinated IFC","合并 IFC"));
 }
