(()=>{
"use strict";
const $=id=>document.getElementById(id);
const esc=value=>String(value).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const dates=(s,clock=false)=>s?new Intl.DateTimeFormat("en-GB",{timeZone:"UTC",day:"numeric",month:"short",year:"numeric",...(clock?{hour:"2-digit",minute:"2-digit"}:{})}).format(new Date(s))+(clock?" UTC":""):"No check recorded";
const states={manual:"Manual",pending:"Awaiting check",ok:"Checked",unchanged:"Unchanged",blocked:"Access blocked",gap:"Coverage gap",stale:"Overdue",review:"Check needed",unavailable:"Unavailable"};
const healthy=f=>["ok","unchanged"].includes(f.state);
const issue=f=>f.enabled&&!healthy(f)&&f.state!=="pending";
const count=(n,what)=>n+" "+what+(n===1?"":"s");
const sum=(rows,key)=>rows.reduce((v,x)=>v+x[key],0);
const filters={active:f=>f.active>0,empty:f=>!f.active,enabled:f=>f.enabled,issue,manual:f=>!f.enabled,soon:f=>f.due_pages>0};
const link=(href,title)=>href&&href.startsWith("https://")?`<a rel="noreferrer" href="${esc(href)}">${title} ↗</a>`:"";
const routeLabels={
 existing:"Live reader",observed:"Portal seen",documented:"Filter listed",
 shared:"Shared service",general:"General updates",manual:"Manual only"
};
let selected="",discovery=new Map();
function routeCard(f){
 const d=discovery.get(f.slug);
 if(!d)return "";
 const signal={
   observed:"A local portal appeared in a one-off public RSS sample. This route is not monitored.",
   documented:`The publisher listed a filter for this area (site ${d.example_site_id}). No corresponding portal was identified in the sample. Current availability is unverified.`,
   existing:"The automated check uses the official feed above.",
   shared:"A shared service exists. The sample did not identify a distinct portal for this area.",
   general:"General publications may include updates.",
   manual:"Use the public listing or local service to check manually."
 }[d.route];
 const sampled=d.host?`<p>${count(d.messages,"message")} on ${esc(d.host)} in the sample. These can include general updates. The number of relevant appeals is unknown.</p>`:"";
 return `<div class="directorylink"><span class="k">Route study · ${routeLabels[d.route]}</span>
   <b>${link(d.url,esc(d.service))}</b>
   <p>${esc(signal)}${d.note?" "+esc(d.note):""}</p>${sampled}</div>`;
}
async function loadRoutes(forces,show){
 // The study is optional. An unavailable or inconsistent snapshot cannot
 // disable the live directory or affect the search index.
 const res=await fetch("/data/discovery8.json",{credentials:"omit",redirect:"error"});
 if(!res.ok)return;
 const report=await res.json();
 const records=new Map(report.forces.map(r=>[r.slug,r]));
 if(report.schema!==1||report.scheduled!==false||report.forces.length!==forces.length||
   records.size!==forces.length||forces.some(f=>!Object.hasOwn(routeLabels,records.get(f.slug)?.route))||
   report.forces.reduce((s,r)=>s+(r.messages||0),0)!==report.messages)return;
 const buttons=Object.entries(routeLabels).map(([key,label])=>{
   const btn=document.createElement("button");
   const n=report.forces.filter(x=>x.route===key).length;
   btn.type="button";btn.dataset.route=key;btn.setAttribute("aria-pressed","false");
   btn.innerHTML=`<strong>${n}</strong>${label}`;
   btn.onclick=()=>{selected=selected===key?"":key;show()};
   return btn;
 });
 $("surveyDate").textContent="Route study · "+dates(report.checked);
 $("summary").innerHTML=`A single sample from a ${link(report.guide,"public RSS service")} contained ${report.messages} local police messages across ${report.forces.filter(x=>x.host).length} portals. Only ${report.appeal_in_title} titles included “appeal”. The service is outside our live checks. Each force appears in one group below.`;
 $("routes").replaceChildren(...buttons);
 discovery=records;
 $("survey").hidden=false;
 show();
}
function card(f){
 const channel=f.enabled?f.adapter.toUpperCase()+" · every "+f.interval_hours+"h":"Manual review";
 const description=f.active?f.categories.map(x=>x.replaceAll("-"," ")).join(", "):"No current entries. Check the official source.";
 return `<details data-slug="${esc(f.slug)}">
 <summary class="grid">
  <div><b>${esc(f.force)}</b><small>${esc(f.area)}</small></div>
  <div>${f.active+(f.active===1?" entry":" entries")}<small>${count(f.pages,"source page")}</small></div>
  <div><span class="chip ${healthy(f)?"good":issue(f)?"check":""}">${esc(states[f.state]||"Unknown")}</span><small>${esc(channel)}</small></div>
  <div>${f.enabled?count(f.queue,"candidate"):"—"}<small>${f.due_pages?count(f.due_pages,"renewal")+" due":" "}</small></div>
 </summary>
 <div class="detail"><div><p><b>Comparison coverage</b><br>${esc(description)}</p>
 ${f.next_expiry?`<p>Earliest review valid through ${dates(f.next_expiry)}.</p>`:""}
 ${link(f.listing,"Official listing")}${f.slug==="cnc"||f.slug==="mdp"?"":`<a href="/dossier/?force=${esc(f.slug)}">Force dossier</a>`}${link(f.feed,"Feed")}${link(f.terms,"Publisher terms")}</div>
 <div><p><b>Collection policy</b><br>${esc(f.reason)}</p>
 ${f.enabled?`<p>Latest attempt · ${dates(f.last_attempt,true)}<br>Latest success · ${dates(f.last_success,true)}<br>Items at last successful check · ${f.items??"Unknown"}</p>`:""}
 ${f.gap_since?`<p>Overlap missing since ${dates(f.gap_since,true)}.</p>`:""}
 ${f.oldest_pending?`<p>Earliest pending candidate · ${dates(f.oldest_pending,true)}</p>`:""}</div>${routeCard(f)}</div></details>`;
}
async function start(){
 const res=await fetch("/v1/appeal-sources",{credentials:"omit",cache:"no-store"});
 if(!res.ok)throw Error();
 const {forces,as_of}=await res.json();
 if(!Array.isArray(forces)||forces.length!==48)throw Error();
 $("metrics").innerHTML=[
   [sum(forces,"active"),"Reviewed entries"],
   [forces.filter(f=>f.active).length+" / "+forces.length,"Forces with entries"],
   [forces.filter(healthy).length+" / "+forces.filter(f=>f.enabled).length,"Automated routes current"],
   [sum(forces,"queue"),"Candidates to review"]
 ].map(([n,title])=>`<div><strong>${n}</strong>${title}</div>`).join("");
 $("date").textContent="Register as of "+dates(as_of)+" UTC";
 for(const a of new Set(forces.map(f=>f.area)))$("area").add(new Option(a,a));
 function show(){
   const q=$("term").value.trim().toLowerCase(),area=$("area").value,scope=$("scope").value;
   for(const b of $("routes").children)b.setAttribute("aria-pressed",String(b.dataset.route===selected));
   const rows=forces.filter(f=>(!selected||discovery.get(f.slug)?.route===selected)&&(!area||area===f.area)&&(!scope||filters[scope](f))&&
    [f.force,f.slug,f.area,discovery.get(f.slug)?.service,discovery.get(f.slug)?.host,f.slug==="northern-ireland"?"psni":""].join(" ").toLowerCase().includes(q));
   $("count").textContent=count(rows.length,"force")+" · "+count(sum(rows,"pages"),"reviewed page")+(selected?" · "+routeLabels[selected]:"");
   const open=new Set([...$("rows").querySelectorAll("details[open]")].map(d=>d.dataset.slug));
   $("rows").innerHTML=rows.map(card).join("")||'<p style="padding:20px">No forces meet these filters.</p>';
   for(const d of $("rows").querySelectorAll("details"))if(open.has(d.dataset.slug))d.open=true;
 }
 for(const id of ["term","area","scope"])$(id).oninput=show;
 $("reset").onclick=()=>{selected="";$("area").value=$("scope").value=$("term").value="";show();$("term").focus()};
 show();$("view").hidden=false;$("loading").hidden=true;
 // A fragment keeps the chosen force out of server logs.
 const focusForce=()=>{
   const slug=location.hash.slice(1);
   if(!forces.some(f=>f.slug===slug))return;
   selected="";$("area").value=$("scope").value=$("term").value="";show();
   const row=[...$("rows").children].find(d=>d.dataset.slug===slug);
   row.open=true;row.scrollIntoView({block:"center"});
 };
 focusForce();window.addEventListener("hashchange",focusForce);
 loadRoutes(forces,show).catch(()=>{});
}
start().catch(()=>{$("loading").textContent="Current source status is unavailable. Please try again or use the national directory above."});
window.addEventListener("pageshow",e=>{if(e.persisted)location.reload()});
})();
