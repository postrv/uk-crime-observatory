(()=>{
"use strict";
const $=id=>document.getElementById(id), e=x=>String(x??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const today=()=>new Date().toISOString().slice(0,10);
const date=d=>new Date(d).toLocaleDateString("en-GB",{day:"numeric",month:"short",year:"numeric",timeZone:"UTC"});
const month=d=>new Date(d+"-01").toLocaleDateString("en-GB",{month:"short",year:"numeric",timeZone:"UTC"});
const range=x=>date(x.start)+(x.start===x.end?"":" – "+date(x.end));
const n=x=>x.toLocaleString("en-GB"), storage="observatory.public-filter.v6";
let manifest,index,providers,classes,regional=null,request=0,current=null,example=false;
let borders={},loadedDay="",loadedAt=0,refreshing=false;
const confirmed=new Set(),negative=new Set();
function options(id,values){$(id).replaceChildren(...values.map(([x,label])=>new Option(label,x)))}
async function read(url){
  const r=await fetch(url,{cache:"no-store",credentials:"omit",redirect:"error",signal:AbortSignal.timeout(15000)});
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
function intro(){
  const data=active();
  $("results").innerHTML=`<section class="paper prompt"><span class="k">Private comparison</span>
    <h2>Start with an appeal you can check.</h2>
    <p>Confirm the items or methods you recognise. We group updates together and set dates close to your own aside. You choose what goes into a note.</p>
    <button type="button" class="secondary" id="demo">Try a fictional example →</button></section>
  <section class="paper"><div class="line"><span class="k">Reviewed sources</span><a href="/sources/">Check every force ↗</a></div>
  <div class="counts">${metrics([[data.length,"Entries"],[new Set(data.map(x=>x.url)).size,"Pages"],[new Set(data.map(x=>x.force)).size,"Forces"]])}</div>
  <p>${data.length?"Latest review "+date(index.checked)+". This selected collection does not cover every appeal.":"No current appeal entries. You can still try the example or use monthly context."}</p>
  <details><summary>See forces and counts</summary>${Object.keys(providers).filter(k=>data.some(x=>x.force===k)).map(k=>`<p>${e(name(k))} · ${data.filter(x=>x.force===k).length}</p>`).join("")||"No current coverage."}</details>
  <hr><h3>Monthly context</h3>
  <p>Six months of property records through ${month(manifest.archive.month)}. These approximate locations have no description or exact day to compare. Coverage varies.</p>
  <hr><h3>Keep control of your information</h3><p class="muted">The full appeal index loads on this page. Monthly records are optional. Loading them requests the whole force file, so the server sees the force and ordinary connection details. Street, dates, search words and selections stay on your device. Following a source link opens the force’s website.</p></section>`;
  $("demo").onclick=demo;
}
function invalidate(){
  if(current)intro();
  current=null;$("handoff").hidden=true;$("note").value="";$("printed").textContent="";$("saved").textContent="";$("message").textContent="";
}
function setPlace(){
  const places=Array.from(new Set(active().filter(x=>x.force===force()&&x.category===category()).map(x=>x.place))).sort();
  options("place",[["",places.length?"Anywhere in this force":"No indexed places for this selection"],...places.map(x=>[x,x])]);
  $("preferPlace").disabled=true;
  describeScope();
}
function describeScope(){
  const areas=[force(),...extras()],rows=active().filter(r=>areas.includes(r.force)&&r.category===category());
  $("localCoverage").textContent=force()?`${rows.length} current ${rows.length===1?"entry":"entries"} before place and date filters.${rows.length?"":" A related crime is still possible."}`:"";
  $("scopeCount").textContent=areas.length>1?`· ${areas.length} forces`:$("place").value?"· place selected":"";
}
function tags(){
  const hints=Appeals.suggest($("story").value);
  const offered=new Set([...confirmed,...hints]);
  const render=(a,set,block)=>a.map(x=>`<label><input type="checkbox" name="${set===confirmed?"yes":"no"}" value="${e(x)}" ${set.has(x)?"checked":""} ${block.has(x)?"disabled":""}>${e(x)}</label>`).join("");
  $("suggestions").innerHTML=render([...offered],confirmed,negative);
  $("more").innerHTML=render(Appeals.tags.filter(x=>!offered.has(x)),confirmed,negative);
  $("absent").innerHTML=render(Appeals.tags,negative,confirmed);
}
function extras(){
  return [...new Set([...($("neighbours").checked?borders[force()]||[]:[]),$("secondForce").value].filter(k=>k&&k!==force()))];
}
function setForce(){
  request++;regional=null;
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
    options("secondDistrict",[["","None"],...areas.map(d=>[d,d])]);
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
    days:Number($("days").value),place:$("place").value,tags:[...confirmed],absent:[...negative],
    strict:$("strict").checked,margin:Number($("margin").value),preferPlace:$("preferPlace").checked,
    neighbours:$("neighbours").checked,secondForce:$("secondForce").value,forces:extras()};
}
function context(q){
  const main=$("district").value,other=$("secondDistrict").value;
  return districtContext(q,main)+(main&&other&&other!==main?districtContext(q,other):"");
}
function districtContext(q,dist){
  const p=provider(),street=$("street").value.trim();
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

function metrics(a){
  return a.map(([count,label])=>`<span><b>${n(count)}</b>${label}</span>`).join("");
}
function explain(r,q){
  if(!r.covered)return "No current coverage here. This cannot rule out a related incident. Check the force directory or change the area.";
  if(!r.inWindow)return "No entries fall in your date window. You could check a longer period.";
  if(!r.eligible)return "No independent comparison was available. Every entry in this window was set aside because of the dates or a shared source.";
  if(!q.tags.length)return "Confirm at least one item or method to compare appeals. Tick the terms or choose from the full list.";
  if(!r.matches.length)return q.strict?"No eligible entry shares two kinds of detail. You can turn off that requirement.":"No eligible entry shares a confirmed item or method. A setting alone cannot qualify.";
  return "Even unrelated reports can share details. Check differences first. A common overlap alone offers little evidence of a connection.";
}
const flags=x=>x.conflicts.length?"Details differ":x.weak?"Common overlap":x.dimensions===1?"One kind of detail":x.dimensions+" kinds of detail";
function eventDetails(x,index,held){
  const select=held?"":`<label class="check"><input type="checkbox" data-index="${index}">${example?"Preview a fictional note":"Include this entry in my note"}</label>`;
  return `<div class="line"><span class="k">${e(name(x.force))} · ${e(x.place)}</span>
    <span class="badge ${x.weak||x.conflicts.length?"caution":""}">${flags(x)}</span></div>
    <h3>${range(x)}</h3><p>${e(x.summary)}</p>
    <p><b>In common</b> · ${e(x.shared.join(", "))}</p>
    ${x.conflicts.length?`<p class="warning"><b>In the appeal, ruled out in your report</b> · ${e(x.conflicts.join(", "))}</p>`:""}
    ${x.missing.length?`<p>Unconfirmed in this appeal · ${e(x.missing.join(", "))}</p>`:""}
    ${x.extra.length?`<p>Also in the appeal · ${e(x.extra.join(", "))}</p>`:""}
    <p><strong>${e(x.refType)} · ${e(x.ref)}</strong></p>
    ${/^shared|operation/i.test(x.refType)?'<p class="muted">A shared reference can cover several incidents. Group details may not apply to each event.</p>':""}
    ${example?"":`<p class="muted">${x.published?"Published "+date(x.published):"Publication date unknown"} · Checked ${date(x.checked)} · <a href="${e(x.url)}" target="_blank" rel="noreferrer">Read police source ↗</a></p>`}
    ${select}`;
}
function run(){
  invalidate();const q=query();
  if(!q.force||!provider()||!q.category||!q.start||q.end<q.start||q.end>today()||q.start<"2000-01-01"||
    !$("start").validity.valid||!$("end").validity.valid){
    $("message").textContent="Choose a force, offence and a valid incident date or range from 2000 to today.";return;
  }
  const r=Appeals.search(example?fiction():index,q);
  const list=r.matches,rows=list.flatMap(x=>[x,...x.others]);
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
  $("results").innerHTML=`<section class="paper">
    <div class="line"><span class="k">Police appeals · ${e(provider().name)}</span>${example?'<span class="badge caution">Fictional example</span>':""}</div>
    <h2>${list.length?list.length+" appeal "+(list.length===1?"group":"groups")+" to check":"No appeal suggested"}</h2>
    <p>${e(classes[q.category])} · ${range(q)} · ${q.days} days either side${q.place?" · "+e(q.place)+(q.preferPlace?" preferred":" only"):""}</p>
    ${q.forces.length?`<p>Other forces · ${e(q.forces.map(name).join(", "))}</p>`:""}
    <div class="counts">${metrics([[r.covered,"Indexed"],[r.inWindow,"In range"],[r.held,"Set aside"],[r.eligible,"Eligible"]])}</div>
    <p class="muted">Counts are entries before detail checks. One group can cover several entries. ${example?"These examples are invented.":"<a href='/sources/'>Check coverage ↗</a>"}</p>
    <p class="${list.length?"info":"warning"}">${explain(r,q)}</p>
    ${block(list.filter(x=>!x.outside),q.forces.length?"In your selected force":"")}
    ${block(list.filter(x=>x.outside),"In other forces")}
    ${r.near.length?`<details class="aside"><summary>Check dates first · ${r.near.length} possible own-report ${r.near.length===1?"group":"groups"}</summary>
    <p>The dates overlap, fall within ${q.margin} ${q.margin===1?"day":"days"}, or share a source or reference with such an entry. These are excluded from your note.</p>
    ${r.near.map(x=>card(x,true)).join("")}</details>`:""}
    <details><summary>How did you compare these?</summary><p>We group repeated references and bulletins. Explicit differences and common overlaps come last. For each kind of detail, only its strongest contribution counts. Rarer details in this collection get more weight. A preferred place, the selected force and then closer dates break ties. Results in additional forces are shown separately. <a href="/evidence/">See the tests.</a></p></details>
  </section>`+(example?"":context(q));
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
  if(example||!state||!content||refreshing)return;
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
  for(const key of ["start","end","days","place","secondForce","margin"])$(key).value=q[key]??(key==="margin"?1:"");
  $("strict").checked=!!q.strict;
  $("preferPlace").checked=!!q.preferPlace;$("preferPlace").disabled=!q.place;
  $("neighbours").checked=!!q.neighbours&&!$("neighbours").disabled;
  if((q.place&&$("place").value!==q.place)||!$("days").value||!$("margin").value||
      JSON.stringify([...(q.forces||[])].sort())!==JSON.stringify(extras().sort()))throw Error("Selection unavailable");
  $("story").value="";confirmed.clear();negative.clear();
  for(const t of q.tags)if(Appeals.tags.includes(t))confirmed.add(t);
  for(const t of q.absent||[])if(Appeals.tags.includes(t)&&!confirmed.has(t))negative.add(t);
  describeScope();tags();run();
  if(!current)throw Error("Invalid stored filters");
}
function clear(){
  forget();example=false;invalidate();
  for(const id of ["force","start","end","story","street"])$(id).value="";
  $("category").value="burglary";$("days").value="90";$("margin").value="1";
  $("strict").checked=false;$("preferPlace").checked=true;
  for(const id of ["catalogue","scope","monthly","differences"])$(id).open=false;
  confirmed.clear();negative.clear();tags();setForce();intro();$("force").focus();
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
  example=true;
  restore({force:"dorset",category:"burglary",days:90,start:dateBack(14),end:dateBack(14),
    margin:1,preferPlace:true,tags:["window damage","pressure washer"]});
}
function forceOptions(){
  return Object.entries(providers).map(([k,v])=>[k,v.name]).sort((a,b)=>a[1].localeCompare(b[1]));
}
async function refresh(){
  if(refreshing||example)return;
  refreshing=true;
  try{
    const fresh=await getIndex();
    if(example)return;
    if(!same(index,fresh)||today()!==loadedDay){
      $("start").max=$("end").max=today();
      index=fresh;invalidate();setPlace();intro();
      $("message").textContent="New index or date. Check the place and compare again.";
    }
    loadedDay=today();loadedAt=Date.now();
    $("search").disabled=false;$("remember").disabled=false;
  }catch(_){
    invalidate();
    $("message").textContent="Index check failed. Reload to refresh before comparing.";
    $("search").disabled=true;$("remember").disabled=true;
  }finally{refreshing=false}
}
async function boot(){
  [manifest,index,borders]=await Promise.all([readJson("/data/context/index.json"),getIndex(),
    readJson("/data/uk_pfa_boundaries.geojson").then(MonthlyContext.borders).catch(()=>({}))]);
  loadedDay=today();loadedAt=Date.now();
  providers={...manifest.providers,scotland:{name:"Police Scotland",coverage:{}},
    cnc:{name:"Civil Nuclear Constabulary",coverage:{}},mdp:{name:"Ministry of Defence Police",coverage:{}}};
  classes=Object.fromEntries(Object.entries(manifest.categories).map(([name,k])=>[k,name]));
  options("force",[["","Choose a force"],...forceOptions()]);
  options("category",Object.entries(classes));
  $("start").max=$("end").max=today();$("start").min=$("end").min="2000-01-01";
  $("inputs").addEventListener("input",ev=>{
    example=false;invalidate();const t=ev.target;
    if(t.id==="force")setForce();
    if(t.id==="category"){setPlace();confirmed.clear();negative.clear();tags()}
    if(t.id==="story"){confirmed.clear();negative.clear();tags()}
    if(t.id==="place")$("preferPlace").disabled=!t.value;
    if(["neighbours","place","secondForce"].includes(t.id))describeScope();
    if(t.name==="yes"||t.name==="no"){
      const set=t.name==="yes"?confirmed:negative;
      if(t.checked)set.add(t.value);else set.delete(t.value);
      const opposite=t.name==="yes"?"no":"yes";
      for(const el of $("inputs").querySelectorAll(`input[name="${opposite}"]`)){
        if(el.value===t.value)el.disabled=t.checked;
      }
    }
  });
  $("clear").onclick=clear;$("load").onclick=load;
  $("search").onclick=async()=>{
    if(!example&&(loadedDay!==today()||Date.now()-loadedAt>300000)){
      const old=index,day=loadedDay;
      await refresh();
      if(old!==index||day!==loadedDay||$("search").disabled||refreshing)return;
    }
    run();
  };
  $("example").onclick=demo;
  $("results").onchange=select;
  for(const id of ["save","copy","print"])$(id).onclick=()=>exportNote(id);
  $("note").addEventListener("copy",ev=>{ev.preventDefault();exportNote("copy")});
  $("calendar").onclick=reminder;$("remember").onclick=remember;$("forget").onclick=forget;
  setForce();tags();intro();$("boot").hidden=true;$("grid").hidden=false;
  try{
    const saved=JSON.parse(localStorage.getItem(storage));
    if(saved&&saved.until>Date.now()){
      restore(saved.q);
      const before=new Set(saved.ids),after=new Set(current.list.map(x=>x.id));
      $("returning").textContent=`Saved appeal filters reapplied locally. ${[...after].filter(x=>!before.has(x)).length} new groups, ${[...before].filter(x=>!after.has(x)).length} no longer shown. Monthly archive ${saved.month===manifest.archive.month?"unchanged":"updated"}. Reload any area file separately.`;
      $("forget").hidden=false;
    }else if(saved)forget();
  }catch(_){forget();$("message").textContent="Saved filters could not be restored. Check your selections before searching again."}
  window.addEventListener("pageshow",event=>{if(event.persisted)location.reload()});
  document.addEventListener("visibilitychange",()=>{
    if(document.visibilityState==="visible"&&(loadedDay!==today()||Date.now()-loadedAt>300000))refresh();
  });
  setInterval(()=>{
    if(!document.hidden&&(loadedDay!==today()||(current&&Date.now()-loadedAt>300000)))refresh();
  },60000);
}
async function readJson(url){return (await read(url)).json()}
boot().catch(()=>{$("boot").hidden=false;$("boot").textContent="The public index could not be opened. Reload this page or check official police sources."});
})();
