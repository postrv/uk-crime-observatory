(()=>{
"use strict";
const $=id=>document.getElementById(id), e=x=>String(x??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const today=()=>new Date().toISOString().slice(0,10);
const date=d=>new Date(d).toLocaleDateString("en-GB",{day:"numeric",month:"short",year:"numeric",timeZone:"UTC"});
const month=d=>new Date(d+"-01").toLocaleDateString("en-GB",{month:"short",year:"numeric",timeZone:"UTC"});
const range=x=>date(x.start)+(x.start===x.end?"":" – "+date(x.end));
const n=x=>x.toLocaleString("en-GB"), storage="observatory.public-filter.v6";
let manifest,index,providers,classes,regional=null,request=0,current=null,example=false;
let directory={},borders={},loadedDay="",loadedAt=0,refreshing=false,offline=false;
const choices=FinderDetails.selections(),cache=new Map();
let confirmed=new Set(),negative=new Set(),manual=new Set(),pending=null,timer;
function options(id,values){$(id).replaceChildren(...values.map(([x,label])=>new Option(label,x)))}
async function read(url,signal){
  const r=await fetch(url,{cache:"no-store",credentials:"omit",redirect:"error",signal:signal?AbortSignal.any([signal,AbortSignal.timeout(15000)]):AbortSignal.timeout(15000)});
  if(!r.ok)throw Error("Public source unavailable.");
  return r;
}
async function getIndex(){
  const data=await (await read("/v1/appeals")).json();
  if(!Array.isArray(data.items)||data.stale||data.error)throw Error("Index unavailable");
  return data;
}
const same=(a,b)=>a.lineage?.version===b.lineage?.version&&JSON.stringify(a.items)===JSON.stringify(b.items);
const force=()=>$("force").value;
const provider=()=>providers[force()];
const name=k=>providers[k]?.name||k;
const category=()=>$("category").value;
const valid=x=>x.checked<=today()&&x.expires>=today()&&!x.withdrawn;
const active=()=>index.items.filter(valid);
const outage="The live appeal index is unavailable, so appeals cannot be checked just now.";
function goOffline(){offline=true;index={items:[],checked:today()}}
function intro(){
  const data=active();
  $("results").innerHTML=`<section class="paper prompt"><span class="k">Private comparison</span>
    <h2>What details stand out?</h2>
    <p>Describe how someone got in and what was taken. We’ll tick the details we recognise. Confirm them to give them priority. Nearby dates stay separate in case they refer to your own report.</p>
    <button type="button" class="secondary" id="demo">Try a fictional example →</button></section>
  <section class="paper"><div class="line"><span class="k">Reviewed sources</span><a href="/sources/">Check every force ↗</a></div>
  ${offline?`<p class="warning">${outage} You can still try the example or use monthly context. We will try again when you compare.</p>`:`<div class="counts">${metrics([[data.length,"Entries"],[new Set(data.map(x=>x.url)).size,"Pages"],[new Set(data.map(x=>x.force)).size,"Forces"]])}</div>
  <p>${data.length?"Latest review "+date(index.checked)+". This selected collection does not cover every appeal.":"No current appeal entries. You can still try the example or use monthly context."}</p>
  <details><summary>See forces and counts</summary>${Object.keys(providers).filter(k=>data.some(x=>x.force===k)).map(k=>`<p>${e(name(k))} · ${data.filter(x=>x.force===k).length}</p>`).join("")||"No current coverage."}</details>`}
  <hr><h3>Monthly context</h3>
  <p>Six months of property records through ${month(manifest.archive.month)}. These approximate locations have no description or exact day to compare. Coverage varies.</p>
  <hr><h3>Keep control of your information</h3><p class="muted">The full appeal index loads on this page. You can turn off automatic monthly downloads before choosing your force. Loading them requests the whole force file, so the server sees the force and ordinary connection details. Street, dates, search words and selections stay on your device. Following a source link opens the force’s website.</p></section>`;
  $("demo").onclick=demo;
}
function invalidate(){
  if(current)intro();
  current=null;$("handoff").hidden=true;$("note").value="";$("printed").textContent="";$("saved").textContent="";$("message").textContent="";
}
function setPlace(keep=""){
  const places=Array.from(new Set(active().filter(x=>x.force===force()&&x.category===category()).map(x=>x.place))).sort();
  // An outage says nothing about whether a chosen place still exists.
  if(offline&&keep&&!places.includes(keep))places.push(keep);
  options("place",[["",offline&&!places.length?"Places unavailable just now":places.length?"Anywhere in this force":"No indexed places for this selection"],...places.map(x=>[x,x])]);
  if(keep&&places.includes(keep))$("place").value=keep;
  $("preferPlace").disabled=!$("place").value;
  describeScope();
}
function describeScope(){
  support();
  const areas=[force(),...extras()],rows=active().filter(r=>areas.includes(r.force)&&r.category===category());
  const fallback="You can still try the example or use monthly context.";
  $("localCoverage").textContent=!example&&offline?outage+" "+fallback:
    !example&&!active().length?"There are no current appeal entries for any force. "+(force()?"A related crime is still possible. ":"")+fallback:
    force()?`${rows.length} current ${rows.length===1?"entry":"entries"} before place and date filters.${rows.length?"":" A related crime is still possible."}`:"";
  $("scopeCount").textContent=areas.length>1?`· ${areas.length} forces`:$("place").value?"· place selected":"";
}
function support(){
  const areas=[force(),...extras()];
  const allowed=active().filter(x=>areas.includes(x.force)&&x.category===category()&&
    (!$("place").value||$("preferPlace").checked||x.force!==force()||x.place===$("place").value));
  const unsupported=[...confirmed].filter(t=>!allowed.some(x=>x.tags.includes(t)));
  $("support").textContent=!example&&force()&&allowed.length&&unsupported.length?
    "No indexed entry for this offence and area carries "+unsupported.join(", ")+". This can reflect missing detail.":"";
}
function tags(){
  const d=choices.resolve($("story").value);
  confirmed=d.chosen;negative=d.absent;manual=d.manual;
  // Terms dropped as negated stay on offer, unticked, in case the wording was misread.
  const unsure=[...new Set([...d.review,...(d.veto||[])])];
  const offered=new Set([...d.auto,...manual,...unsure]);
  const render=(a,set,block)=>a.map(x=>{
    const automatic=set===confirmed&&set.has(x)&&!manual.has(x);
    return `<span class="chip"><label><input type="checkbox" autocomplete="off" name="${set===confirmed?"yes":"no"}" value="${e(x)}" ${set.has(x)?"checked":""} ${block.has(x)?"disabled":""}>${e(x)}${automatic?' <small>auto</small>':""}</label>${automatic?`<button type="button" data-confirm="${e(x)}" aria-label="Confirm ${e(x)}">Confirm</button>`:""}</span>`;
  }).join("");
  $("suggestions").innerHTML=render([...offered].filter(x=>!unsure.includes(x)||manual.has(x)||confirmed.has(x)),confirmed,negative);
  const check=unsure.filter(x=>!manual.has(x)&&!confirmed.has(x));
  $("review").innerHTML=render(check,confirmed,negative);
  $("clarify").hidden=!check.length;
  $("more").innerHTML=render(Appeals.tags.filter(x=>!offered.has(x)),confirmed,negative);
  $("absent").innerHTML=render(Appeals.tags,negative,confirmed);
  $("selectionBar").hidden=!$("story").value.trim()&&!confirmed.size;
  $("selectedCount").textContent=confirmed.size?`${confirmed.size} ticked · ${manual.size} confirmed`:"No details ticked";
  $("confirmTags").hidden=confirmed.size===manual.size;
  $("fine").textContent=d.info.length?"Also recognised · "+d.info.join(", ")+". Only the broader ticked details can be compared.":"";
  support();
}
function editTag(t){
  const {name,value,checked}=t;
  choices.change(value,name==="yes",checked);
  tags();
  const replacement=Array.from(document.getElementsByName(name)).find(x=>x.value===value);
  if(replacement?.checkVisibility?.()!==false)replacement?.focus({preventScroll:true});
  else $("catalogue").querySelector("summary").focus({preventScroll:true});
}

function extras(){
  return [...new Set([...($("neighbours").checked?borders[force()]||[]:[]),$("secondForce").value].filter(k=>k&&k!==force()))];
}
function setForce(){
  stopDownload();regional=null;$("loadStatus").textContent="";
  for(const id of ["district","secondDistrict"])$(id).replaceChildren();
  $("street").value="";$("dataset").hidden=true;
  $("neighbours").checked=false;
  const nearby=borders[force()]||[];
  $("neighbours").disabled=!nearby.length;
  $("border").textContent=nearby.length?nearby.map(name).join(", ")+". Based on approximate force boundaries.":"No bordering area listed for this selection.";
  options("secondForce",[["","None"],...forceOptions().filter(([k])=>k!==force())]);
  setPlace();
  const f=provider(),cov=f?.coverage||{};
  const months=Object.keys(cov).filter(k=>cov[k]?.total);
  loadButton();
  $("availability").textContent=!f?"Choose a force to see coverage.":months.length?`Published months in this archive include ${months.map(month).join(", ")}. This site will see the force you request. Your filters stay on this device.`:"No monthly street file here for this force. You can still check indexed appeals.";
}
function stopDownload(){
  request++;clearTimeout(timer);pending?.abort();pending=null;
}
function loadButton(){
  const f=provider();
  $("load").disabled=!f?.size||!!regional||!!pending;
  $("load").textContent=regional?"✓ Area file checked":pending?"Checking download…":
    f?.size?`Load ${f.name} data · ${Math.ceil(f.size/1024)} KB`:"No regional download";
}
// Explains an empty window that falls after the end of this force's archive.
function afterArchive(q,p){
  const covered=Object.keys(p?.coverage||{}).filter(m=>p.coverage[m]?.total>0).sort();
  const last=covered.at(-1);
  if(!p?.size||!last||q.start.slice(0,7)<=last)return "";
  const reaches=days=>MonthlyContext.bounds({...q,days}).some(m=>p.coverage[m]?.total>0);
  if(reaches(q.days))return "";
  const wider=[31,90,180,400].find(days=>days>q.days&&reaches(days));
  return `Monthly records here end in ${month(last)}, before your search window. `+
    (wider?`A window of ${wider} days either side would reach them. Change “Search either side” under Dates and own-report checks.`:
      "Even the widest window does not reach them.");
}
function planLoad(){
  clearTimeout(timer);
  const p=provider(),status=$("loadStatus");
  if(!p?.size||example||regional)return;
  let relevant=false,beyond="";
  const q=query();
  try{
    const usable=q.end<=today()&&$("start").validity.valid&&$("end").validity.valid;
    relevant=usable&&
      MonthlyContext.bounds(q).some(m=>p.coverage[m]?.total>0&&(m<q.start.slice(0,7)||m>q.end.slice(0,7)));
    if(usable&&!relevant)beyond=afterArchive(q,p);
  }catch(_){/* Incomplete date while typing. */}
  if(!$("autoLoad").checked||!relevant){
    if(pending&&pending.auto)stopDownload();
    loadButton();
    if(!pending)status.textContent=beyond?beyond:!$("autoLoad").checked?"Manual download available below.":
      q.start?"No other covered month in this window. Check your dates or try a wider window.":"Set an incident date to check available months.";
    return;
  }
  if(pending)return;
  status.textContent=`Preparing ${p.name} context · ${Math.ceil(p.size/1024)} KB`;
  timer=setTimeout(()=>load(true),275);
}
async function load(auto=false){
  const slug=force(),p=provider();
  if(!p?.size||regional||pending)return;
  clearTimeout(timer);
  const seq=++request,controller=new AbortController();
  pending=controller;pending.auto=auto;loadButton();
  $("loadStatus").textContent="Checking monthly records…";
  try{
    let data=cache.get(slug);
    if(!data){
      const buf=await (await read("/data/context/"+slug+".bin",controller.signal)).arrayBuffer();
      const hash=[...new Uint8Array(await crypto.subtle.digest("SHA-256",buf))].map(x=>x.toString(16).padStart(2,"0")).join("");
      if(hash!==p.sha256)throw Error("File changed");
      const unpacked=new Blob([buf]).stream().pipeThrough(new DecompressionStream("gzip"));
      data=await new Response(unpacked).json();
      if(seq!==request||slug!==force())return;
      if(cache.size>=2)cache.delete(cache.keys().next().value);
      cache.set(slug,data);
    }
    regional=data;pending=null;loadButton();
    const areas=[...new Set(data.map(x=>x[1]))].sort();
    options("district",[["","All districts"],...areas.map(d=>[d,d])]);
    options("secondDistrict",[["","None"],...areas.map(d=>[d,d])]);
    if(areas.length===1)$("district").value=areas[0];
    $("secondDistrict").disabled=!$("district").value;
    $("dataset").hidden=false;
    $("loadStatus").textContent=`✓ ${p.name} file checked · ${areas.length} ${areas.length===1?"district":"districts"}. Refine below if needed.`;
    if(current&&!example&&current.q.force===slug)$("areaResult").innerHTML=context(current.q);
    if(!auto)$("district").focus();
  }catch(_){
    if(seq!==request)return;
    pending=null;loadButton();
    $("load").textContent="Try download again";
    $("loadStatus").textContent="Area file unavailable. Retry in monthly context below. Appeals still work.";
    if(current&&!example)$("areaResult").innerHTML=context(current.q);
  }
}

function showWindow(){
  $("timingLabel").textContent=`· ±${$("days").value} days · ${$("margin").selectedOptions[0]?.textContent||""}`;
}
function query(){
  return {force:force(),category:category(),start:$("start").value,end:$("end").value||$("start").value,
    days:Number($("days").value),place:$("place").value,ranking:'reviewed',tags:[...confirmed],confirmed:[...manual],absent:[...negative],
    strict:$("strict").checked,margin:Number($("margin").value),preferPlace:$("preferPlace").checked,
    neighbours:$("neighbours").checked,secondForce:$("secondForce").value,forces:extras()};
}
function context(q){
  const main=$("district").value,other=$("secondDistrict").value;
  return districtContext(q,main)+(main&&other&&other!==main?districtContext(q,other):"");
}
function overview(q,p,requested){
  const first=q.start.slice(0,7),last=q.end.slice(0,7);
  const counts=new Map(),street=$("street").value.trim().normalize("NFKC").toLowerCase().replace(/\s+/g," ");
  let held=0;
  for(const [m,,cat,location,lines] of regional){
    if(cat!==q.category||!requested.includes(m)||!p.coverage[m]?.total)continue;
    if(street&&!location.normalize("NFKC").toLowerCase().replace(/\s+/g," ").includes(street))continue;
    if(first<=m&&m<=last){held+=lines.length;continue}
    counts.set(m,(counts.get(m)||0)+lines.length);
  }
  const bins=requested.filter(m=>(m<first||m>last)&&p.coverage[m]?.total);
  return `<p>All districts${street?" with your place filter":""} · ${n(held)} rows withheld in your incident months to avoid counting your own report.</p>`+
    (bins.length?`<div class="counts">${metrics(bins.map(m=>[counts.get(m)||0,month(m)]))}</div>`:"")+
    `<p class="muted">These are mapped rows, not linked cases. Locations are approximate and a window includes whole months. Choose a district to inspect groups and CSV rows.</p>`;
}

const trends={"greater-manchester":["gmp","Greater Manchester district figures"],scotland:["annual","official Scottish figures"],
  "northern-ireland":["psni","official Northern Ireland figures"]};
function trendLink(slug){
  // The two specialist forces added here have no series in UK trends.
  if(!Object.hasOwn(trends,slug)&&!Object.hasOwn(manifest.providers,slug))return "No monthly file to compare.";
  const [source,label]=trends[slug]||["providers","provider figures"];
  return `No monthly file to compare. <a href="/?source=${source}#nations">See ${label} in UK trends</a>.`;
}
function districtContext(q,dist){
  const p=provider(),street=$("street").value.trim();
  const data=MonthlyContext.compare(dist&&regional?regional:[],{...q,district:dist,street},p.coverage||{});
  const requested=MonthlyContext.bounds(q),late=p.size?requested.filter(x=>x>manifest.archive.month):[];
  const beyond=afterArchive(q,p);
  let html=`<section class="paper"><span class="k">Monthly records · Separate source</span><h2>${e(dist||p.name)} · ${e(classes[q.category])}</h2>
  <p class="muted">${data.available.length} of ${requested.length} requested months in this archive. ${data.available.length?"Available here · "+data.available.map(month).join(", "):"No compatible month available."}</p>
  ${data.missing.length?`<p class="warning">Outside coverage or unavailable · ${data.missing.map(month).join(", ")}. ${late.length?"Check again after a later release.":""}</p>`:""}${beyond?`<p>${beyond}</p>`:""}`;
  const count=data.groups.reduce((s,r)=>s+r.lines.length,0);
  if(!Object.values(manifest.categories).includes(q.category))html+="<p>This offence has no comparable monthly series here.</p>";
  else if(!regional)html+=beyond?"":`<p>${p.size?e($("loadStatus").textContent||"Load an area file under monthly context."):trendLink(q.force)}</p>`;
  else if(!dist)html+=overview(q,p,requested);
  else if(data.available.length){
    html+=`<p>${n(data.all)} rows across covered months in this district and category. ${street?"After your place filter, ":""}${n(data.held)} withheld in the incident month or months because your own report could be present.</p>
    <p class="info">${n(count)} other rows in ${n(data.groups.length)} groups. ${count?"Grouped by month, district, offence and published place text. Equal month gaps are tied. A shared label may cover different places.":"A missing comparison cannot establish that there were no relevant incidents."}</p>`;
    const gaps=Array.from(new Set(data.groups.map(x=>x.gap)));
    for(const gap of gaps){
      const group=data.groups.filter(x=>x.gap===gap);
      html+=`<details><summary>${gap} month${gap===1?"":"s"} away · ${group.length} group${group.length===1?"":"s"}</summary>${group.length>75?"<p>Showing the first 75 groups alphabetically. Narrow the place filter to see others.</p>":""}${group.slice(0,75).map(r=>`<p><b>${month(r.month)} · ${e(r.location)}</b><br>${r.lines.length} row${r.lines.length===1?"":"s"} · CSV data row${r.lines.length===1?"":"s"} ${r.lines.join(", ")}</p>`).join("")}</details>`;
    }
    html+=`<p class="muted">The first data row after the header is 1. Find each group in the corresponding YYYY-MM-${e(q.force)}-street.csv in the <a target="_blank" rel="noreferrer" href="https://data.police.uk/data/archive/">${month(manifest.archive.month)} archive</a>. These are file positions only. This comparison cannot use descriptions, exact days or police references. It may overlap with appeals.</p>`;
  }
  return html+"</section>";
}

function metrics(a){
  return a.map(([count,label])=>`<span><b>${n(count)}</b>${label}</span>`).join("");
}
function explain(r,q){
  if(!r.covered)return "No current coverage here. This cannot rule out a related incident. Check the force directory or change the area.";
  if(!r.inWindow)return "No entries fall in your date window. You could check a longer period.";
  if(!r.eligible)return "No independent comparison was available. Every entry in this window was set aside because of the dates or a shared source.";
  if(!q.tags.length)return "Confirm at least one item or method to compare appeals. Tick the terms or choose from the full list.";
  if(!r.matches.length)return q.strict?"No eligible entry shares two kinds of detail under all your filters. You can turn off that requirement.":"No eligible entry shares a ticked item or method. A setting alone cannot qualify.";
  return "Compare the items and circumstances on each official page. Shared details alone cannot show that the crimes are linked.";
}
const flags=x=>x.conflicts.length?"Details differ":x.weak?"Common overlap":x.dimensions===1?(x.specifics>1?x.specifics+" details of one kind":"One kind of detail"):x.dimensions+" kinds of detail";
function eventDetails(x,index,held){
  const select=held||x.conflicts.length?"":`<label class="check"><input type="checkbox" data-index="${index}">${example?"Preview a fictional note":"Include this entry in my note"}</label>`;
  return `<div class="line"><span class="k">${e(name(x.force))} · ${e(x.place)}</span>
    <span class="badge ${x.weak||x.conflicts.length?"caution":""}">${flags(x)}</span></div>
    <h3>${range(x)}</h3><p class="muted">${x.days===0?"Overlapping dates":x.days+" days apart"}${x.days>180?" · Historical comparison":""}</p><p>${e(x.summary)}</p>
    <p><b>In common</b> · ${e(x.shared.join(", "))}</p>
    ${x.draft?.length?`<p class="muted">Auto-ticked · ${e(x.draft.join(", "))}. Verify these before sharing.</p>`:""}
    ${x.conflicts.length?`<p class="warning"><b>In the appeal, ruled out in your report</b> · ${e(x.conflicts.join(", "))}</p>`:""}
    ${x.missing.length?`<p>Unconfirmed in this appeal · ${e(x.missing.join(", "))}</p>`:""}
    ${x.extra.length?`<p>Also in the appeal · ${e(x.extra.join(", "))}</p>`:""}
    <p><strong>${e(x.refType)} · ${e(x.ref)}</strong></p>
    ${/^shared|operation/i.test(x.refType)?'<p class="muted">A shared reference can cover several incidents. Group details may not apply to each event.</p>':""}
    ${example?"":`<p class="muted">${x.published?"Published "+date(x.published):"Publication date unknown"} · Checked ${date(x.checked)} · <a href="${e(x.url)}" target="_blank" rel="noreferrer">Read police source ↗</a></p>`}
    ${select}`;
}
function otherChecks(q,list){
  if(example)return "";
  const link=directory[q.force],options=[];
  const urls=new Set(list.flatMap(x=>[x,...x.others]).map(x=>x.url));
  function offer(id,label,changes){
    const more=Appeals.search(index,{...q,...changes}).matches.filter(x=>
      !x.conflicts.length&&![x,...x.others].some(y=>urls.has(y.url)));
    if(more.length)options.push(`<button class="secondary" data-extend="${id}">${label} · ${more.length} more ${more.length===1?"group":"groups"}</button>`);
  }
  if(q.tags.length){
    if(q.days<180)offer("days","Try 180 days",{days:180});
    if(!q.neighbours&&borders[q.force]?.length)offer("neighbours","Include bordering forces",{forces:[...new Set([...q.forces,...borders[q.force]])]});
    if(q.strict)offer("strict","Check limited overlaps",{strict:false});
  }
  const supporting=list.filter(x=>[x,...x.others].some(y=>y.reviewedKinds>0)).length;
  const draft=q.confirmed.length&&q.confirmed.length<q.tags.length&&list.length?
    `<p class="muted">${supporting} of ${list.length} groups share a detail you’ve confirmed, excluding settings. Check the auto-ticked terms before sharing.</p>`:"";
  return draft+(link?`<p><a href="${e(link)}" target="_blank" rel="noreferrer">Check ${e(name(q.force))} publications ↗</a></p>`:"")+
    (options.length?`<details class="options"><summary>More groups are available if you change the filters</summary><p>These checks run in your browser. Changing filters resets the note and can bring in weaker overlaps.</p><div class="actions">${options.join("")}</div></details>`:"");
}

function moreContext(q){
  if(example)return "";
  const b=FinderBackground.assess(index,q);
  const extra=FinderRelated.compare(index,q);
  const link=r=>`<p><b>${e(name(r.force))} · ${e(r.place)}</b><br>${range(r)} · ${r.days} days apart<br>${e(r.summary)}</p>
    <p><a href="${e(r.url)}" rel="noreferrer" target="_blank">${e(r.refType)} ${e(r.ref)} ↗</a></p>`;
  const past=extra.past.slice(0,3).map(x=>`<article class="prior">${link(x)}
    <p class="muted">Shared · ${e(x.shared.filter(t=>Appeals.kind(t)!=="setting").join(", "))}</p></article>`).join("");
  const broader=extra.similar.map(x=>`<article class="prior">${link(x)}
    <p class="muted">Other ${e(x.families.join(", "))} · ${e(x.broader.join(", "))}</p></article>`).join("");
  return `<section class="paper related">
    <span class="k">How common is this?</span><h2>${e(b.summary)}</h2><p class="muted">${e(b.detail)}</p>
    ${past?`<hr><div class="line"><h3>Earlier appeals sharing details</h3><span class="badge caution">Outside your dates</span></div>
      <p>${extra.past.length} older ${extra.past.length===1?"group shares":"groups share"} at least one item or method within 400 days. ${extra.past.length>3?"Showing the first three. ":""}Check the exact objects and circumstances before widening the search.</p>
      ${past}<button data-extend="history" class="secondary">Compare across 400 days</button><p class="muted">Changing dates resets any draft note.</p>`:""}
    ${broader?`<hr><details class="backgroundList"><summary>Other reports in the same broad property category</summary>
      <p>Up to four groups, closest in time. None share a selected item or access detail. They provide context only and cannot be added to your note.</p>${broader}</details>`:""}
    </section>`;
}

function run(){
  invalidate();const q=query();
  if(!q.force||!provider()||!q.category||!q.start||q.end<q.start||q.end>today()||q.start<"2000-01-01"||
    !$("start").validity.valid||!$("end").validity.valid){
    $("message").textContent="Choose a force, offence and a valid incident date or range from 2000 to today.";return;
  }
  const down=offline&&!example;
  const r=Appeals.search(example?fiction():index,q);
  const list=r.matches,rows=list.flatMap(x=>[x,...x.others]);
  const primary=list.filter(x=>x.priority),limited=list.filter(x=>!x.priority);
  current={q,list,rows,asOf:today()};
  const card=(x,held=false)=>{
    const each=row=>eventDetails(row,held?-1:rows.indexOf(row),held);
    return `<article class="entry">${each(x)}
      ${x.others.length?`<details><summary>${x.others.length} more from this bulletin or reference</summary>
        ${x.others.map(other=>"<hr>"+each(other)).join("")}</details>`:""}
      </article>`;
  };
  const block=(items,title)=>{
    if(!items.length)return "";
    const show=items.filter((x,i)=>i<3||x.tie===items[2]?.tie).length;
    return (title?`<h3 class="sectionTitle">${title}</h3>`:"")+items.slice(0,show).map(x=>card(x)).join("")+
      (show<items.length?`<details><summary>${items.length-show} more groups</summary>${items.slice(show).map(x=>card(x)).join("")}</details>`:"");
  };
  $("results").innerHTML=(down?`<section class="paper">
    <div class="line"><span class="k">Police appeals · ${e(provider().name)}</span></div>
    <h2>Appeal index unavailable</h2>
    <p>${e(classes[q.category])} · ${range(q)} · ${q.days} days either side</p>
    <p class="warning">${outage} This does not mean there are no appeals. Select Compare reports to try again. Monthly context is below.</p>
    ${otherChecks(q,list)}
  </section>`:`<section class="paper">
    <div class="line"><span class="k">Police appeals · ${e(provider().name)}</span>${example?'<span class="badge caution">Fictional example</span>':""}</div>
    <h2>${primary.length?primary.length+" appeal "+(primary.length===1?"group":"groups")+" with several shared details":limited.length?"Details to check · limited overlap":"No direct match in your dates"}</h2>
    <p>${e(classes[q.category])} · ${range(q)} · ${q.days} days either side${q.place?" · "+e(q.place)+(q.preferPlace?" preferred":" only"):""}</p>
    ${q.forces.length?`<p>Other forces · ${e(q.forces.map(name).join(", "))}</p>`:""}
    <div class="counts">${metrics([[r.covered,"Indexed"],[r.inWindow,"In range"],[r.held,"Set aside"],[r.eligible,"Eligible"]])}</div>
    <p class="muted">Counts are entries before detail checks. One group can cover several entries. ${example?"These examples are invented.":"<a href='/sources/'>Check coverage ↗</a>"}</p>
    <p class="${list.length?"info":"warning"}">${explain(r,q)}</p>
    ${otherChecks(q,list)}
    ${block(primary.filter(x=>!x.outside),q.forces.length?"In your selected force":"")}
    ${block(primary.filter(x=>x.outside),"In other forces")}
    ${limited.length?`<details class="secondaryMatches" ${!primary.length?"open":""}><summary>${limited.length} ${limited.length===1?"group":"groups"} with limited or conflicting details</summary>
    <p>Check which details overlap. A single kind of detail, common terms or an unconfirmed match can be misleading. Entries with conflicts stay out of your note.</p>
    ${block(limited.filter(x=>!x.outside),q.forces.length?"In your selected force":"")}
    ${block(limited.filter(x=>x.outside),"In other forces")}</details>`:""}
    ${r.near.length?`<details class="aside"><summary>Check dates first · ${r.near.length} possible own-report ${r.near.length===1?"group":"groups"}</summary>
    <p>The dates overlap, fall within ${q.margin} ${q.margin===1?"day":"days"}, or share a source or reference with such an entry. These are excluded from your note.</p>
    ${r.near.map(x=>card(x,true)).join("")}</details>`:""}
    <details><summary>How did you compare these?</summary><p>We group repeated references and bulletins. The main list requires two kinds of detail, a term outside the common list and no explicit conflict. Cash, car, jewellery, forced entry, phone, tools and bicycle count as common. Within lists we favour fewer differences, then more confirmed kinds of detail, then more kinds overall. If you confirm any scored details, the main list also requires a shared confirmed detail. When the kinds of evidence tie, a less common term and then more shared details come first. We downweight common terms and count just the strongest term per kind. Rarer details in this collection get more weight. A preferred place, the selected force and then closer dates break ties. Results in additional forces are shown separately. <a href="/evidence/">See the tests.</a></p></details>
  </section>`+moreContext(q))+(example?"":`<div id="areaResult">${context(q)}</div>`);
  $("results").focus({preventScroll:true});$("results").scrollIntoView({block:"nearest"});
}
function select(){
  if(!current)return;
  const items=[...$("results").querySelectorAll("input:checked")].map(el=>current.rows[Number(el.dataset.index)]).filter(valid);
  $("note").value=items.length?[
    example?"FICTIONAL EXAMPLE · Do not submit":"Follow-up to my existing report",
    "Could you check whether any of these public appeals are relevant? I do not know whether the incidents are connected.",
    ...items.map(x=>[name(x.force)+" · "+x.place+" · "+range(x),x.refType+" · "+x.ref,
      "Shared details · "+x.shared.join(", "),x.weak?"Only a common overlap":"",
      x.draft?.length?"Automatically suggested details to verify · "+x.draft.join(", "):"",
      x.conflicts.length?"In appeal but ruled out in my report · "+x.conflicts.join(", "):"",
      x.missing.length?"Unconfirmed in this appeal · "+x.missing.join(", "):"",
      x.published?"Published "+date(x.published):"Publication date unknown",
      "Checked "+date(x.checked),example?"Fictional source":x.url].filter(Boolean).join("\n")),
    "Several entries may refer to the same appeal. Grouped accounts can cover several incidents."
  ].join("\n\n"):"";
  $("handoff").hidden=!items.length;$("saved").textContent=example?"Example notes cannot be exported.":"";
  for(const id of ["save","copy","print"])$(id).disabled=example;
}
async function exportNote(method){
  const state=current,content=$("note").value;
  if(example||offline||!state||!content||refreshing)return;
  refreshing=true;$("saved").textContent="Checking for changes…";
  try{
    const fresh=await getIndex();
    if(current!==state)return;
    if(state.asOf!==today()||!same(fresh,index)||!state.rows.every(valid)){
      index=fresh;loadedDay=today();loadedAt=Date.now();
      invalidate();setPlace();
      $("results").insertAdjacentHTML("afterbegin",'<p class="warning" role="alert">The index or date changed. Review your place and compare again before sharing.</p>');
      return;
    }
    if(content!==$("note").value)return;
    if(method==="save")download(content,"public-appeals-note.txt","text/plain");
    if(method==="print"){
      $("printed").textContent=content;
      try{window.print()}finally{$("printed").textContent=""}
    }
    if(method==="copy"){
      try{await navigator.clipboard.writeText(content)}
      catch(_){$("saved").textContent="Clipboard access is unavailable. Try Download note instead.";return}
    }
    $("saved").textContent=method==="copy"?"Copied. Review before sharing.":"Index checked. Review before sharing.";
  }catch(_){
    if(current===state)$("saved").textContent="The live index could not be checked. Export paused. Try again when online.";
  }finally{refreshing=false}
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
  if(offline){$("returning").textContent="Filters cannot be saved while the live appeal index is unavailable.";return}
  try{
    localStorage.setItem(storage,JSON.stringify({until:Date.now()+30*86400000,q:current.q,
      autoLoad:$("autoLoad").checked,checked:index.checked,month:manifest.archive.month,ids:current.list.map(x=>x.id)}));
    $("returning").textContent="Filters saved on this browser. Reopen this page to repeat your appeal search.";
    $("forget").hidden=false;
  }catch(_){$("returning").textContent="This browser has blocked local storage."}
}
function restore(q){
  $("force").value=q.force;$("category").value=q.category;setForce();
  if(!provider()||!classes[category()])throw Error("Selection unavailable");
  if(offline&&q.place&&!example)setPlace(q.place);
  for(const key of ["start","end","days","place","secondForce","margin"])$(key).value=q[key]??(key==="margin"?1:"");
  // A preferred place only breaks ties, so losing it need not discard the search.
  const dropped=q.place&&$("place").value!==q.place&&q.preferPlace?q.place:"";
  if(dropped)q={...q,place:""};
  $("strict").checked=!!q.strict;
  $("preferPlace").checked=!!q.preferPlace;$("preferPlace").disabled=!q.place;
  $("neighbours").checked=!!q.neighbours&&!$("neighbours").disabled;
  if((q.place&&$("place").value!==q.place)||!$("days").value||!$("margin").value||
      JSON.stringify([...(q.forces||[])].sort())!==JSON.stringify(extras().sort()))throw Error("Selection unavailable");
  $("story").value="";choices.reset();
  for(const t of q.tags)choices.change(t,true,true);
  for(const t of q.absent||[])if(!q.tags.includes(t))choices.change(t,false,true);
  // Restoring a filter must not convert unreviewed details into confirmed ones.
  choices.restoreDraft(q.tags.filter(t=>q.confirmed&&!q.confirmed.includes(t)));
  showWindow();describeScope();tags();run();
  if(!current)throw Error("Invalid stored filters");
  return dropped;
}
function clear(removeSaved=true,focus=true){
  if(removeSaved)forget();
  example=false;$("fictionWarning").hidden=true;invalidate();
  for(const id of ["force","start","end","story","street"])$(id).value="";
  $("category").value="burglary";$("days").value="90";$("margin").value="1";
  $("strict").checked=false;$("preferPlace").checked=true;
  showWindow();for(const id of ["catalogue","scope","monthly","differences","timing"])$(id).open=false;
  choices.reset();cache.clear();tags();setForce();intro();if(focus)$("force").focus();
}
function dateBack(days){
  return new Date(Date.parse(today())-86400000*days).toISOString().slice(0,10);
}
function fiction(){
  function make(id,ago,tags,summary){
    return {id,force:"dorset",place:"Example town",category:"burglary",tags,summary,
      start:dateBack(ago),end:dateBack(ago),published:dateBack(ago-1),checked:today(),expires:today(),
      refType:"Fictional reference",ref:"DEMO-"+id,url:"https://example.police.uk/news/demo-"+id};
  }
  return {items:[
    make("A",35,["window damage","pressure washer","garage"],"A pressure washer was taken from a garage after a window was broken."),
    make("B",22,["window damage","cash"],"A window was broken and cash taken from a workshop."),
    make("C",15,["pressure washer","tools"],"Tools including a pressure washer were taken from a shed.")
  ]};
}
function demo(){
  example=true;$("fictionWarning").hidden=false;
  restore({force:"dorset",category:"burglary",days:90,start:dateBack(14),end:dateBack(14),
    margin:1,preferPlace:true,tags:["window damage","pressure washer"]});
}
function forceOptions(){
  return Object.entries(providers).map(([k,v])=>[k,v.name]).sort((a,b)=>a[1].localeCompare(b[1]));
}
async function refresh(quiet=false){
  if(refreshing||example)return;
  refreshing=true;
  try{
    const fresh=await getIndex();
    if(example)return;
    const kept=$("place").value;
    if(offline){
      offline=false;index=fresh;$("start").max=$("end").max=today();
      invalidate();setPlace(kept);intro();
      if(kept&&!$("place").value)$("message").textContent="The live appeal index is available again, but your place is no longer listed. Check the place and compare again.";
      else if(!quiet)$("message").textContent="The live appeal index is available again. Compare again to include appeals.";
    }else if(!same(index,fresh)||today()!==loadedDay){
      $("start").max=$("end").max=today();
      index=fresh;invalidate();setPlace();intro();
      $("message").textContent="New index or date. Check the place and compare again.";
    }
    loadedDay=today();loadedAt=Date.now();
  }catch(_){
    if(example)return;
    const kept=$("place").value;
    $("start").max=$("end").max=today();loadedDay=today();
    if(offline)return;
    // Never keep comparing against an index that could not be rechecked.
    goOffline();invalidate();setPlace(kept);intro();
    if(!quiet)$("message").textContent="Index check failed. Select Compare reports to try again.";
  }finally{refreshing=false}
}
async function boot(){
  [manifest,index,borders,directory]=await Promise.all([readJson("/data/context/index.json"),getIndex().catch(()=>null),
    readJson("/data/find-borders.json").catch(()=>({})),
    readJson("/data/appeal-sources.json").then(reg=>Object.fromEntries(reg.forces
      .filter(x=>/^https:\/\/(?:[a-z0-9.-]+\.police\.uk|www\.gov\.uk)\//i.test(x.listing))
      .map(x=>[x.slug,x.listing]))).catch(()=>({}))]);
  if(!index)goOffline();
  loadedDay=today();loadedAt=Date.now();
  providers={...manifest.providers,scotland:{name:"Police Scotland",coverage:{}},
    cnc:{name:"Civil Nuclear Constabulary",coverage:{}},mdp:{name:"Ministry of Defence Police",coverage:{}}};
  classes=Object.fromEntries(Object.entries(manifest.categories).map(([name,k])=>[k,name]));
  options("force",[["","Choose a force"],...forceOptions()]);
  options("category",Object.entries(classes));
  $("start").max=$("end").max=today();$("start").min=$("end").min="2000-01-01";
  if(navigator.connection?.saveData)$("autoLoad").checked=false;
  $("inputs").addEventListener("input",ev=>{
    const t=ev.target;
    if(t.id==="autoLoad"){
      if(!example)planLoad();
      return;
    }
    if(example){
      // Never carry a fictional detail, date or force into a real search.
      const id=t.id,value=t.value,checked=t.checked;
      clear(false);
      if(!id||!["story","force","category","start","end","days","margin","strict"].includes(id))return;
      if(t.type==="checkbox")t.checked=checked;else t.value=value;
      t.focus();
    }
    if(["days","margin"].includes(t.id))showWindow();
    invalidate();
    if(t.id==="force")setForce();
    if(t.id==="category")setPlace();
    if(t.id==="story"){choices.clearDraft();tags()}
    if(t.id==="district")$("secondDistrict").disabled=!t.value;
    if(t.id==="place")$("preferPlace").disabled=!t.value;
    if(["neighbours","place","secondForce","preferPlace"].includes(t.id))describeScope();
    if(t.name==="yes"||t.name==="no")editTag(t);
    if(["force","start","end","days","category"].includes(t.id))planLoad();
  });
  $("suggestions").onclick=ev=>{
    const tag=ev.target.dataset.confirm;
    if(!tag||!confirmed.has(tag))return;
    invalidate();choices.change(tag,true,true);tags();
    Array.from(document.getElementsByName("yes")).find(x=>x.value===tag)?.focus({preventScroll:true});
  };
  $("confirmTags").onclick=()=>{
    invalidate();
    for(const t of confirmed)choices.change(t,true,true);
    tags();$("story").focus({preventScroll:true});
  };
  $("clear").onclick=()=>clear();$("exitDemo").onclick=()=>clear(false);$("load").onclick=()=>load(false);

  $("search").onclick=async()=>{
    if(!example&&(offline||loadedDay!==today()||Date.now()-loadedAt>300000)){
      const old=index,day=loadedDay,was=offline,kept=$("place").value;
      await refresh(true);
      if(refreshing||example)return;
      if(was){if(kept&&!$("place").value)return}
      else if(!offline&&(old!==index||day!==loadedDay))return;
    }
    run();
  };
  $("example").onclick=demo;
  $("results").onchange=select;
  $("results").addEventListener("click",ev=>{
    const key=ev.target.dataset.extend;
    if(!current||example||!["days","history","neighbours","strict"].includes(key))return;
    if(key==="history"||key==="days")$("days").value=key==="days"?"180":"400";
    else $(key).checked=key==="neighbours";
    showWindow();describeScope();planLoad();$("search").click();
  });
  for(const id of ["save","copy","print"])$(id).onclick=()=>exportNote(id);
  $("note").addEventListener("copy",ev=>{ev.preventDefault();exportNote("copy")});
  $("calendar").onclick=reminder;$("remember").onclick=remember;$("forget").onclick=forget;
  showWindow();setForce();tags();intro();$("boot").hidden=true;$("grid").hidden=false;
  let stored=null;
  try{stored=localStorage.getItem(storage)}catch(_){/* Storage is blocked, so nothing was saved. */}
  try{
    const saved=JSON.parse(stored);
    if(saved&&saved.until>Date.now()){
      if(saved.autoLoad===false)$("autoLoad").checked=false;
      const dropped=restore(saved.q);
      const before=new Set(saved.ids),after=new Set(current.list.map(x=>x.id));
      const changes=offline?"Appeals could not be checked because the live index is unavailable.":
        `${[...after].filter(x=>!before.has(x)).length} new groups, ${[...before].filter(x=>!after.has(x)).length} no longer shown.`;
      const note=dropped?`Your preferred place, ${dropped}, has no current entries and was left out. `:"";
      $("returning").textContent=`Saved appeal filters reapplied locally. ${note}${changes} Monthly archive ${saved.month===manifest.archive.month?"unchanged":"updated"}. Reload any area file separately.`;
      $("forget").hidden=false;
    }else if(saved)forget();
  }catch(_){forget();clear(false,false);$("message").textContent="Saved filters could not be restored and have been cleared. Choose your selections again."}
  // A dossier link may suggest a force in the fragment, which never reaches the server.
  const linked=new URLSearchParams(location.hash.slice(1)).get("force");
  if(linked){
    history.replaceState(null,"",location.pathname);
    if(!force()&&Object.hasOwn(providers,linked)){$("force").value=linked;setForce();planLoad()}
  }
  window.addEventListener("pageshow",event=>{if(event.persisted)location.reload()});
  document.addEventListener("visibilitychange",()=>{
    if(document.visibilityState==="visible"&&(offline||loadedDay!==today()||Date.now()-loadedAt>300000))refresh();
  });
  setInterval(()=>{
    if(!document.hidden&&(offline||loadedDay!==today()||(current&&Date.now()-loadedAt>300000)))refresh();
  },60000);
}
async function readJson(url){return (await read(url)).json()}
boot().catch(()=>{$("boot").hidden=false;$("boot").textContent="The public index could not be opened. Reload this page or check official police sources."});
})();
