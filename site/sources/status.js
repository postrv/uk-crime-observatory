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
function card(f){
 const channel=f.enabled?f.adapter.toUpperCase()+" · every "+f.interval_hours+"h":"Manual review";
 const description=f.active?f.categories.map(x=>x.replaceAll("-"," ")).join(", "):"No current entries. Check the official source.";
 return `<details>
 <summary class="grid">
  <div><b>${esc(f.force)}</b><small>${esc(f.area)}</small></div>
  <div>${f.active+(f.active===1?" entry":" entries")}<small>${count(f.pages,"source page")}</small></div>
  <div><span class="chip ${healthy(f)?"good":issue(f)?"check":""}">${esc(states[f.state]||"Unknown")}</span><small>${esc(channel)}</small></div>
  <div>${f.enabled?count(f.queue,"candidate"):"—"}<small>${f.due_pages?count(f.due_pages,"renewal")+" due":" "}</small></div>
 </summary>
 <div class="detail"><div><p><b>Comparison coverage</b><br>${esc(description)}</p>
 ${f.next_expiry?`<p>Earliest review valid through ${dates(f.next_expiry)}.</p>`:""}
 ${link(f.listing,"Official listing")}${link(f.feed,"Feed")}${link(f.terms,"Publisher terms")}</div>
 <div><p><b>Collection policy</b><br>${esc(f.reason)}</p>
 ${f.enabled?`<p>Latest attempt · ${dates(f.last_attempt,true)}<br>Latest success · ${dates(f.last_success,true)}<br>Items at last successful check · ${f.items??"Unknown"}</p>`:""}
 ${f.gap_since?`<p>Overlap missing since ${dates(f.gap_since,true)}.</p>`:""}
 ${f.oldest_pending?`<p>Earliest pending candidate · ${dates(f.oldest_pending,true)}</p>`:""}</div></div></details>`;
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
   const rows=forces.filter(f=>(!area||area===f.area)&&(!scope||filters[scope](f))&&
    [f.force,f.slug,f.area,f.slug==="northern-ireland"?"psni":""].join(" ").toLowerCase().includes(q));
   $("count").textContent=count(rows.length,"force")+" · "+count(sum(rows,"pages"),"reviewed page");
   $("rows").innerHTML=rows.map(card).join("")||'<p style="padding:20px">No forces meet these filters.</p>';
 }
 for(const id of ["term","area","scope"])$(id).oninput=show;
 $("reset").onclick=()=>{$("area").value=$("scope").value=$("term").value="";show();$("term").focus()};
 show();$("view").hidden=false;$("loading").hidden=true;
}
start().catch(()=>{$("loading").textContent="Current source status is unavailable. Please try again or use the national directory above."});
window.addEventListener("pageshow",e=>{if(e.persisted)location.reload()});
})();
