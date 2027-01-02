(()=>{
"use strict";
const el=id=>document.getElementById(id);
const pct=n=>n===null?"—":(100*n).toFixed(1)+"%";
const points=x=>(x>0?"+":"")+(100*x).toFixed(1);
const date=(s,year=false)=>new Date(s+"T00:00Z").toLocaleDateString("en-GB",{day:"numeric",month:"short",year:year?"numeric":undefined,timeZone:"UTC"});
const num=id=>Number(el(id).value);
const label={former:"v0.6 · shared count",newScore:"v0.7 · whole force",current:"v0.7 · prefer town",strict:"v0.7 · town + stricter rule",date:"Closest date",area:"Same town, then date",bm25:"BM25 · shared terms"};
const optionText={normal:"Property and entry method",missing:"Property only",common:"Cash only",remote:"Companion in another town",absent:"No companion"};
const names={cnc:"Civil Nuclear Constabulary",cumbria:"Cumbria", "west-yorkshire":"West Yorkshire"};
let data;
function dates(){
  const pair=data.dates.find(x=>x.offset===num("offset"));
  const a=pair.former,b=pair.current.find(x=>x.margin===num("margin"));
  el("dates").innerHTML=`<div class="readout"><div>v0.6<b>${a.own}</b></div>
    <strong aria-hidden="true">→</strong><div>v0.7<b>${b.own}</b></div></div>
    <p>Times the original appeared among the main suggestions in ${a.queries} searches.</p>
    <p>${a.otherPage} searches returned a different source page in v0.6 and ${b.otherPage} in v0.7. A different page could still describe the same incident.</p>`;
}
function supply(){
  const pair=data.replay.find(r=>r.current.days===num("days")&&r.current.place===(el("area").value==="place"));
  el("supply").innerHTML=`<table><thead><tr><th scope="col">Of ${pair.current.queries} searches</th><th scope="col">v0.6</th><th scope="col">v0.7</th></tr></thead>
   <tbody>${[["eligible","Eligible candidate"],["any","Any suggestion"],["otherPage","Different source page"],["multiplePages","Two or more result pages"]].map(([k,name])=>`<tr><th scope="row">${name}</th><td>${pair.former[k]}</td><td>${pair.current[k]}</td></tr>`).join("")}</tbody></table>`;
}
function graph(){
  const scenario=data.synthetic.scenarios.find(s=>s.kind===el("scenario").value);
  const absent=scenario.kind==="absent",control=el("measure");
  for(const o of control.options)o.disabled=absent&&["first","three"].includes(o.value);
  if(control.selectedOptions[0]?.disabled||!control.value)control.value="none";
  const metric=control.value,cost=metric==="cost";
  const scale=cost?3:1,format=x=>cost?x.toFixed(2):pct(x);
  const saying=absent?"All the candidates are background bulletins. Any suggestion is a distraction in this simulation.":
    "One candidate per trial is a planted companion. The remaining bulletins are unrelated by design.";
  el("simulation").textContent=`${scenario.draws} trials, with ${data.synthetic.neighbours} background bulletins per trial. ${saying}`;
  const bars=data.synthetic.methods.map(key=>{
    const v=scenario.table[key][metric];
    return `<div class="metric ${["current","newScore","strict"].includes(key)?"now":""}"><span>${label[key]}</span><div class="track" aria-hidden="true"><span class="bar" data-width="${100*v/scale}"></span></div><strong>${format(v)}</strong></div>`;
  });
  const t=scenario.table;
  let message=absent?
    `The default search suggested something in ${Math.round((1-t.newScore.none)*scenario.draws)} of ${scenario.draws} searches without a companion. The stricter rule did so in ${Math.round((1-t.strict.none)*scenario.draws)}.`:
    `With a town preference, ${pct(t.current.three)} of companions were found in the first three openings. Requiring two kinds of detail changed this to ${pct(t.strict.three)}.`;
  if(scenario.kind==="missing"||scenario.kind==="common")message+=" A single confirmed detail cannot meet the stricter requirement.";
  if(!absent&&metric==="three"){
    const interval=scenario.paired.current;
    message+=` Against v0.6, the town preference version changed recovery by ${points(interval.delta)} percentage points. The 95% paired resampling range was ${points(interval.lower)} to ${points(interval.upper)} points.`;
  }
  el("graph").innerHTML=`<div class="chart">${bars.join("")}</div><p class="note">${message}</p>`;
  // The page's content security policy blocks inline style attributes.
  for(const bar of el("graph").querySelectorAll(".bar"))bar.style.width=bar.dataset.width+"%";
  el("precision").textContent=cost?"Scale from zero to three pages per query.":metric==="none"?"Scale from 0% to 100%. A high rate can mean genuine restraint or missed results.":"Scale from 0% to 100%. Higher values mean better recovery under these test assumptions.";
}
async function init(){
  const response=await fetch("/data/evaluation7.json",{credentials:"omit"});
  if(!response.ok)throw Error("Missing test data");
  data=await response.json();
  if(data.version!=="0.7.0")throw Error("Unexpected evaluation version");
  const r=data.register,v=data.vocabulary;
  el("stamp").textContent=`${r.entries} entries on ${r.pages} pages · ${r.forces} forces · ${date(data.snapshot,true)}`;
  el("vocab").textContent=`The earlier vocabulary test used ${v.queries} paraphrases from ${v.groups} source groups. ${v.independent} had an independent target page. An overlapping date or shared source and reference excluded the intended comparison for ${v.held} of those queries. The vocabulary score cannot measure retrieval of independent cases.`;
  for(const s of data.synthetic.scenarios)el("scenario").add(new Option(optionText[s.kind],s.kind));
  el("future").textContent=`${data.prospective.groups} independently labelled investigations at release`;
  el("auditTitle").textContent=`Discovery audit calendar · ${data.audit.length} planned force-days`;
  for(const force of new Set(data.audit.map(d=>d.force))){
    const container=document.createElement("div"),title=document.createElement("b");
    title.textContent=names[force]||force;
    container.append(title);
    for(const x of data.audit.filter(x=>x.force===force)){
      if(x.type==="weekday")container.append(document.createElement("br"));
      container.append((x.type==="weekend"?" and ":"")+date(x.day,true));
    }
    el("plan").append(container);
  }
  for(const [ids,refresh] of [[["days","area"],supply],[["offset","margin"],dates],[["scenario","measure"],graph]]){
    ids.forEach(id=>el(id).addEventListener("change",refresh));refresh();
  }
  el("loading").hidden=true;el("panels").hidden=false;
}
init().catch(()=>{el("loading").textContent="The test results are unavailable. Please reload or use the aggregate download below."});
})();
