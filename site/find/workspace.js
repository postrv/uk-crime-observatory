(()=>{
"use strict";
const $=id=>document.getElementById(id), e=x=>String(x??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const today=()=>new Date().toISOString().slice(0,10);
const date=d=>new Date(d).toLocaleDateString("en-GB",{day:"numeric",month:"short",year:"numeric",timeZone:"UTC"});
const month=d=>new Date(d+"-01").toLocaleDateString("en-GB",{month:"short",year:"numeric",timeZone:"UTC"});
const range=x=>date(x.start)+(x.start===x.end?"":" – "+date(x.end));
const n=x=>x.toLocaleString("en-GB"), storage="observatory.public-filter.v6";
let manifest,index,providers,classes,regional=null,request=0,confirmed=new Set(),current=null;
let example=false;
function options(id,values){$(id).replaceChildren(...values.map(([x,label])=>new Option(label,x)))}
async function read(url){const r=await fetch(url,{cache:"no-store",credentials:"omit"});if(!r.ok)throw Error("Public source unavailable.");return r}
const force=()=>$("force").value;
const provider=()=>providers[force()];
const category=()=>$("category").value;
const valid=x=>x.checked<=today()&&x.expires>=today();
const active=()=>index.items.filter(valid);
function intro(){
  $("results").innerHTML=`<section class="paper prompt"><span class="k">How to read the results</span><h2>Start with an appeal you can check.</h2><p>We look for details you confirm in police appeals. When a force publishes a reference, you can quote it directly.</p><p>Monthly records give local context. Their dates and locations are approximate and they have no description to compare.</p></section>
  <section class="paper"><span class="k">Source snapshot</span><h2>What’s included?</h2>
  <p><b>${active().length} appeal entries across ${new Set(active().map(x=>x.force)).size} forces.</b> This is a selected collection, last checked ${date(index.checked)}. It does not cover every public appeal. Multiple entries may share a source.</p>
  <p><b>Six months of property records through ${month(manifest.archive.month)}.</b> Each force has its own gaps. A missing month or an empty list cannot rule out related incidents.</p>
  <details><summary>See participating forces and counts</summary>${Object.keys(providers).filter(k=>active().some(x=>x.force===k)).map(k=>`<p>${e(providers[k].name)} · ${active().filter(x=>x.force===k).length}</p>`).join("")}</details>
  <hr><h3>Keep control of your information</h3><p class="muted">Searching appeals uses the index already on this page. Loading monthly data requests the whole force file from this site. The server sees that force and ordinary connection details. Street, dates, search words and selections stay on this device. Following a source link opens the force’s website.</p></section>`;
}
function invalidate(){
  if(current){intro()}
  current=null;$("handoff").hidden=true;$("note").value="";$("printed").textContent="";$("saved").textContent="";$("message").textContent="";
}
function setPlace(){
  const places=Array.from(new Set(active().filter(x=>x.force===force()&&x.category===category()).map(x=>x.place))).sort();
  options("place",[["",places.length?"Anywhere in this force":"No indexed places for this selection"],...places.map(x=>[x,x])]);
}
function tags(){
  const hints=Appeals.suggest($("story").value);
  const offered=new Set([...confirmed,...hints]);
  const render=a=>a.map(x=>`<label><input type="checkbox" value="${e(x)}" ${confirmed.has(x)?"checked":""}>${e(x)}</label>`).join("");
  $("suggestions").innerHTML=render([...offered]);
  $("more").innerHTML=render(Appeals.tags.filter(x=>!offered.has(x)));
}
function setForce(){
  request++;regional=null;$("district").replaceChildren();$("street").value="";$("dataset").hidden=true;
  setPlace();const f=provider(),cov=f?.coverage||{};
  const months=Object.keys(cov).filter(k=>cov[k]?.total);
  $("load").disabled=!f?.size;
  $("load").textContent=f?.size?`Load ${f.name} data · ${Math.ceil(f.size/1024)} KB`:"No regional download";
  $("availability").textContent=!f?"Choose a force to see coverage.":months.length?`Published months in this archive include ${months.map(month).join(", ")}. This site will see the force you request. Your filters stay on this device.`:"No monthly street file here for this force. You can still check indexed appeals.";
}
async function load(){
  const seq=++request,slug=force(),p=provider();
  $("load").disabled=true;$("load").textContent="Checking download…";
  try{
    const buf=await (await read("/data/context/"+slug+".bin")).arrayBuffer();
    const hash=[...new Uint8Array(await crypto.subtle.digest("SHA-256",buf))].map(x=>x.toString(16).padStart(2,"0")).join("");
    if(hash!==p.sha256)throw Error("File changed");
    const unpacked=new Blob([buf]).stream().pipeThrough(new DecompressionStream("gzip"));
    const data=await new Response(unpacked).json();
    if(seq!==request)return;
    regional=data;invalidate();
    const areas=[...new Set(data.map(x=>x[1]))].sort();
    options("district",[["","Choose a district"],...areas.map(d=>[d,d])]);
    $("dataset").hidden=false;$("load").textContent="✓ Area file checked";
    $("district").focus();
  }catch(_){
    if(seq!==request)return;
    $("load").disabled=false;$("load").textContent="Try download again";
    $("message").textContent="Could not open the area file in this browser. Appeal search is still available.";
  }
}
function query(){
  return {force:force(),category:category(),start:$("start").value,end:$("end").value||$("start").value,
    days:Number($("days").value),place:$("place").value,tags:[...confirmed]};
}
function context(q){
  const p=provider(),dist=$("district").value,street=$("street").value.trim();
  const data=MonthlyContext.compare(regional||[],{...q,district:dist,street},p.coverage||{});
  const requested=MonthlyContext.bounds(q),late=requested.filter(x=>x>manifest.archive.month);
  let html=`<section class="paper"><span class="k">Monthly records · Separate source</span><h2>${e(dist||p.name)} · ${e(classes[q.category])}</h2>
  <p class="muted">${data.available.length} of ${requested.length} requested months in this archive. ${data.available.length?"Available here · "+data.available.map(month).join(", "):"No compatible month available."}</p>
  ${data.missing.length?`<p class="warning">Outside coverage or unavailable · ${data.missing.map(month).join(", ")}. ${late.length?"Check again after a later release.":""}</p>`:""}`;
  const count=data.groups.reduce((s,r)=>s+r.lines.length,0);
  if(!Object.values(manifest.categories).includes(q.category))html+="<p>This offence has no comparable monthly series here.</p>";
  else if(!regional||!dist)html+=`<p>${p.size?"Load the optional area file and choose a district to include monthly records.":"No monthly file to compare. See the national series for aggregate trends."}</p>`;
  else if(data.available.length){
    html+=`<p>${n(data.all)} rows across covered months in this district and category. ${street?"After your place filter, ":""}${n(data.held)} withheld in the incident month or months because your own report could be present.</p>
    <p class="info">${n(count)} other rows in ${n(data.groups.length)} groups. ${count?"Grouped by month, district, offence and published place text. Equal month gaps are tied. A shared label may cover different places.":"A missing comparison cannot establish that there were no relevant incidents."}</p>`;
    const gaps=Array.from(new Set(data.groups.map(x=>x.gap)));
    for(const gap of gaps){
      const group=data.groups.filter(x=>x.gap===gap);
      html+=`<details><summary>${gap} month${gap===1?"":"s"} away · ${group.length} group${group.length===1?"":"s"}</summary>${group.map(r=>`<p><b>${month(r.month)} · ${e(r.location)}</b><br>${r.lines.length} row${r.lines.length===1?"":"s"} · CSV data row${r.lines.length===1?"":"s"} ${r.lines.join(", ")}</p>`).join("")}</details>`;
    }
    html+=`<p class="muted">The first data row after the header is 1. Find each group in the corresponding YYYY-MM-${e(q.force)}-street.csv in the <a target="_blank" rel="noreferrer" href="https://data.police.uk/data/archive/">${month(manifest.archive.month)} archive</a>. These are file positions only. This comparison cannot use descriptions, exact days or police references. It may overlap with appeals.</p>`;
  }
  return html+"</section>";
}
function run(){
  invalidate();const q=query();
  if(!q.force||!provider()||!q.category||!q.start||q.end<q.start||q.end>today()||q.start<"2000-01-01"){
    $("message").textContent="Choose a force, offence and a valid incident date or range from 2000 to today.";return;
  }
  const r=Appeals.search(index,q);
  const list=r.matches.filter(valid);
  current={q,list,asOf:today()};
  const covered=active().filter(x=>x.force===q.force&&x.category===q.category&&(!q.place||x.place===q.place)).length;
  const show=list.length?Math.max(3,list.filter((x,i)=>i<3||x.tie===list[2]?.tie).length):0;
  const card=(x,i)=>`<article class="entry"><div class="line"><span class="k">${e(x.place)}</span><span class="badge">${x.shared.length} shared ${x.shared.length===1?"detail":"details"}</span></div>
    <h3>${range(x)}</h3><p>${e(x.summary)}</p><p><b>In common</b> · ${e(x.shared.join(", "))}</p>
    ${x.missing.length?`<p>Unconfirmed here · ${e(x.missing.join(", "))}</p>`:""}
    ${x.extra.length?`<p>Also in the appeal · ${e(x.extra.join(", "))}</p>`:""}
    <p><strong>${e(x.ref?x.refType+" · "+x.ref:"No public reference stated")}</strong></p>
    <p class="muted">${x.published?"Published "+date(x.published)+" · ":""}Checked ${date(x.checked)} · <a href="${e(x.url)}" target="_blank" rel="noreferrer">Read police source ↗</a></p>
    <label><input type="checkbox" data-index="${i}">Include in my note</label></article>`;
  $("results").innerHTML=`<section class="paper">
    <div class="line"><span class="k">Police appeals · ${e(provider().name)}</span>${example?'<span class="badge">Example search</span>':""}</div>
    <h2>${list.length?list.length+" appeal "+(list.length===1?"entry":"entries")+" to check":"No appeal suggested"}</h2>
    <p>${e(classes[q.category])} · ${range(q)} · within ${q.days} days either side${q.place?" · "+e(q.place):""}</p>
    <p class="muted">${covered} current entries for this area and category before date and detail checks. ${r.held||0} possible own reports held aside. Collection checked ${date(index.checked)}.</p>
    ${!covered?'<p class="warning">No current coverage for this selection. This does not mean no crime occurred.</p>':!q.tags.length?'<p class="warning">Confirm at least one property or method detail to compare appeals.</p>':list.length?'<p class="info">These reports share details you confirmed. The overlap cannot establish a connection or a common offender. Check differences and quote only the force’s published reference.</p>':'<p class="warning">No sufficiently similar entry in the selected public collection and window. You could try a wider period or the whole force.</p>'}
    ${list.slice(0,show).map(card).join("")}
    ${show<list.length?`<details><summary>${list.length-show} more entries</summary>${list.slice(show).map((x,i)=>card(x,i+show)).join("")}</details>`:""}
    <details><summary>How did you compare these?</summary><p>We compare confirmed details with a checked vocabulary in the same force and offence. General settings alone do not qualify. Shared detail count comes first, then rarity in this collection, then the gap between incident dates. Overlapping dates and related shared references are held back. A selected place refers only to the appeal. Check the current police page before quoting a reference. Widen the search by removing it. No comparison can establish that another report concerns your own case.</p></details>
  </section>`+context(q);
  $("results").focus({preventScroll:true});$("results").scrollIntoView({block:"nearest"});
}

function select(){
  const items=[...$("results").querySelectorAll("input:checked")].map(el=>current.list[Number(el.dataset.index)]).filter(valid);
  $("note").value=items.length?[
    example?"EXAMPLE ONLY · Do not submit":"Follow-up to my existing report",
    "Could you check whether any of the following public appeals are relevant? They share the details listed below. I do not know whether the incidents are connected.",
    ...items.map(x=>[provider().name+" · "+x.place+" · "+range(x),x.ref?x.refType+" · "+x.ref:"No reference published", "Shared details · "+x.shared.join(", "),x.missing.length?"Unconfirmed in this appeal · "+x.missing.join(", "):"","Source checked "+date(x.checked),x.url].filter(Boolean).join("\n")),
    "Several entries may refer to the same appeal."
  ].join("\n\n"):"";
  $("handoff").hidden=!items.length;$("saved").textContent="";
}
function download(text,name,type){
  const href=URL.createObjectURL(new Blob([text],{type}));
  const a=document.createElement("a");a.href=href;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(href),5000);
}
function reminder(){
  const when=new Date(Date.now()+28*86400000);when.setUTCDate(Math.min(28,when.getUTCDate()));
  const at=when.toISOString().slice(0,10).replaceAll("-","");
  const stamp=new Date().toISOString().split(".")[0].replace(/[-:]/g,"")+"Z";
  download(["BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//UK Crime Observatory//Data reminders//EN","BEGIN:VEVENT",
    "UID:"+crypto.randomUUID()+"@uk-crime-observatory","DTSTAMP:"+stamp,"DTSTART;VALUE=DATE:"+at,
    "RRULE:FREQ=MONTHLY;COUNT=6;BYMONTHDAY="+Math.min(28,Number(at.slice(-2))),
    "SUMMARY:Check the public data release","URL:"+location.origin+"/find/","END:VEVENT","END:VCALENDAR",""].join("\r\n"),
    "release-reminder.ics","text/calendar");
}
function forget(){
  try{localStorage.removeItem(storage)}catch(_){}
  $("returning").textContent="";$("forget").hidden=true;
}
function remember(){
  if(!current||example){$("returning").textContent="Compare your own selections before saving.";return}
  try{
    localStorage.setItem(storage,JSON.stringify({until:Date.now()+30*86400000,q:current.q,
      checked:index.checked,month:manifest.archive.month,ids:current.list.map(x=>x.id)}));
    $("returning").textContent="Filters saved on this browser. Reopen this page to repeat your appeal search.";
    $("forget").hidden=false;
  }catch(_){$("returning").textContent="This browser has blocked local storage."}
}
function restore(q){
  $("force").value=q.force;$("category").value=q.category;setForce();
  if(!provider()||!classes[category()])throw Error("Selection unavailable");
  for(const key of ["start","end","days","place"])$(key).value=q[key]||"";
  if((q.place&&$("place").value!==q.place)||!$("days").value)throw Error("Selection unavailable");
  $("story").value="";confirmed=new Set(q.tags.filter(x=>Appeals.tags.includes(x)));tags();run();
}
function clear(){
  forget();example=false;invalidate();
  for(const id of ["force","start","end","story","street"])$(id).value="";
  $("category").value="burglary";$("days").value="90";$("catalogue").open=false;
  confirmed.clear();tags();setForce();intro();$("force").focus();
}
async function boot(){
  [manifest,index]=await Promise.all(["/data/context/index.json","/data/appeals.json"].map(async url=>(await read(url)).json()));
  providers={...manifest.providers,scotland:{name:"Police Scotland",coverage:{}}};
  classes=Object.fromEntries(Object.entries(manifest.categories).map(([name,k])=>[k,name]));
  options("force",[["","Choose a force"],...Object.entries(providers).map(([k,v])=>[k,v.name]).sort((a,b)=>a[1].localeCompare(b[1]))]);
  options("category",Object.entries(classes));
  $("start").max=$("end").max=today();$("start").min=$("end").min="2000-01-01";
  $("inputs").addEventListener("input",ev=>{
    example=false;invalidate();const t=ev.target;
    if(t.id==="force")setForce();
    if(t.id==="category"){setPlace();confirmed.clear();tags()}
    if(t.id==="story"){confirmed.clear();tags()}
    if(t.type==="checkbox"){if(t.checked)confirmed.add(t.value);else confirmed.delete(t.value)}
  });
  $("example").disabled=!active().some(x=>x.id==="A106");
  $("handoff").addEventListener("click",ev=>{
    if(current?.asOf!==today()){
      ev.stopImmediatePropagation();ev.preventDefault();invalidate();
      $("message").textContent="The date has changed. Compare again to check for expired sources.";
    }
  },true);
  $("clear").onclick=clear;$("load").onclick=load;$("search").onclick=run;
  $("example").onclick=()=>{
    example=true;
    restore({force:"dorset",place:"Poole",category:"burglary",days:90,start:"2026-12-12",end:"2026-12-12",tags:["window damage","pressure washer"]});
  };
  $("results").onchange=select;
  $("save").onclick=()=>download($("note").value,"public-appeals-note.txt","text/plain");
  $("copy").onclick=async()=>{
    try{await navigator.clipboard.writeText($("note").value);$("saved").textContent="Copied. Review before sharing."}
    catch(_){$("note").select();$("saved").textContent="Use your device’s Copy command."}
  };
  $("print").onclick=()=>{$("printed").textContent=$("note").value;window.print();$("printed").textContent=""};
  $("calendar").onclick=reminder;$("remember").onclick=remember;$("forget").onclick=forget;
  setForce();tags();intro();$("boot").hidden=true;$("grid").hidden=false;
  try{
    const saved=JSON.parse(localStorage.getItem(storage));
    if(saved&&saved.until>Date.now()){
      restore(saved.q);
      const before=new Set(saved.ids),after=new Set(current.list.map(x=>x.id));
      $("returning").textContent=`Saved appeal filters reapplied locally. ${[...after].filter(x=>!before.has(x)).length} new entries, ${[...before].filter(x=>!after.has(x)).length} no longer shown. Monthly archive ${saved.month===manifest.archive.month?"unchanged":"updated"}. Reload any area file separately.`;
      $("forget").hidden=false;
    }else if(saved)forget();
  }catch(_){forget();$("message").textContent="Saved filters could not be restored. Check your selections before searching again."}
  window.addEventListener("pageshow",event=>{if(event.persisted)location.reload()});
}
boot().catch(()=>{$("boot").hidden=false;$("boot").textContent="The public index could not be opened. Reload this page or check official police sources."});
})();
