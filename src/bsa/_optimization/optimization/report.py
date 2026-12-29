"""Offline report, with fixed code and untrusted data confined to text nodes."""

import json
from pathlib import Path


def render(result, mapping=None):
    if mapping:
        result = dict(result, shared=mapping["assignments"], counts=mapping["counts"])
    data = json.dumps(result, ensure_ascii=True, allow_nan=False, separators=(",", ":"), sort_keys=True)
    page = Path(__file__).with_name("report.html").read_text(encoding="utf8")
    # Retain byte-identical reports for existing direct studies.
    page = page.replace("/* shared links */", _LINKS if mapping else "")
    page = page.replace("/* shared summary */", _SUMMARY if mapping else "")
    return page.replace("<!--study-->", data.replace("<", r"\u003c"))


_LINKS = """
 if(row!==selected && row!==base){
  const source=r.shared[row.id],air="air/"+source.air+"/",annual="annual/"+source.annual+"/";
  node(files,"a","IFC").href=air+"model.ifc";
  node(files,"a","Pressure").href=air+"pressure.json";
  node(files,"a","Shared annual results").href=annual+"result.json";
  node(files,"a","Shared hourly CSV").href=annual+"hourly.csv";
  node(files,"a","Evidence map").href="factorization.json";
  if(r.inputs.optics){
    const i=r.variables.lighting.indexOf(row.choices.lighting)+1;
    node(files,"a","Lighting checks").href="lighting/L"+String(i).padStart(3,"0")+"/summary.json";
  }
  return;
 }
"""
_SUMMARY = """
$("summary").textContent+=" · "+r.counts.air_designs+" IFC designs · "+r.counts.annual_requests+
  " distinct annual inputs · direct baseline and selection";
$("filter").value="Front";
"""
