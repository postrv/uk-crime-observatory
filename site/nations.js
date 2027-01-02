/* UK source explorer. One view always represents one source, definition and geography. */
(() => {
  "use strict";
  const root = document.getElementById("nations-root");
  if (!root) return;
  const $ = id => document.getElementById("nat-" + id);
  const esc = v => String(v).replace(/[&<>"']/g,m=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[m]));
  const num = n => n == null ? "—" : n.toLocaleString("en-GB",{maximumFractionDigits:2});
  const period = d => d.includes("/") ? d.slice(0,5)+d.slice(-2) :
    new Date(d+"-01T00:00:00Z").toLocaleDateString("en-GB",{month:"short",year:"numeric",timeZone:"UTC"});
  const labels = {"violent-crime":"Violence and sexual offences","criminal-damage-arson":"Criminal damage and arson",
    "anti-social-behaviour":"Anti-social behaviour"};
  const catName = (p,k) => p.quality ? labels[k] || k.charAt(0).toUpperCase()+k.slice(1).replaceAll("-"," ") : k;
  const statusNames = {available:"Available",archive:"Archive only",available_with_caveat:"Provider caveat",backfilled_late:"Backfilled",
    partial:"Partial upload",missing:"Missing provider",conflict:"Sources disagree",absent:"No published cell",present:"Published",rate:"Rate caveat",reconcile:"Total caveat"};
  const files = new Map();
  let sequence=0, index, active, pinned=null, wanted="gmp", wantedArea=null, started=null, notify=()=>{};
  async function request(name) {
    if(files.has(name)) return files.get(name);
    const response = await fetch('/data/nations'+(name?'-'+name:'')+'.json');
    if(!response.ok) throw Error("Source unavailable");
    const data=await response.json();
    if(name && (data.id!==name || data.vintage!==index.vintage)) throw Error("Snapshot mismatch");
    files.set(name,data);
    return data;
  }
  const choices = (values,selected,format=String) => values.map((v,i)=>
    `<option value="${esc(v)}"${v===selected?" selected":""}>${esc(format(v,i))}</option>`).join("");
  const filter = (id,label,values) => `<label>${esc(label)}<select id="nat-${id}">${values}</select></label>`;

  function current(p){
    const area=$("area").value, offence=$("offence").value, metric=$("measure").value;
    const c=p.categories.indexOf(offence), m=p.metrics.indexOf(metric);
    const raw=p.values[area][c+"."+m] || [];
    const owner=p.owners?.[area] || area;
    const rows=p.dates.map((date,i)=>{
      const cell=raw[i]??null;
      let status = p.quality?.[owner]?.[i] || "present";
      if (p.id==="psni" && c===0 && m===2 && p.rateCaveats.some(([a,d])=>a===area&&d===date)) status="rate";
      if (p.id==="annual" && p.caveats.some(([k,d])=>k===offence && d===date)) status="reconcile";
      if(cell==null && !["missing","conflict","partial"].includes(status)) status="absent";
      const value=["missing","conflict","partial"].includes(status)?null:cell;
      return {date,status,value};
    });
    return {area,owner,category:catName(p,offence),metric,c,m,rows,i:p.dates.indexOf($("date").value)};
  }

  function describe(p,s){
    const {rows,i,category,metric,area,m,c}=s;
    const annual=p.id==="annual", now=rows[i], before=rows[i-(annual?1:12)];
    const pct=p.id==="psni"&&m===2;
    const display=n=>n==null?"Withheld":num(n)+(pct?"%":"");
    const caveat=["rate","reconcile","available_with_caveat"];
    let explanation;
    if(now.value==null){
      explanation=({
        conflict:"The street archive and the availability check disagree. We have withheld this month from comparisons. An available API feed cannot establish what the archive contained.",
        missing:"The provider file is missing. We cannot tell how many offences were recorded here.",
        partial:"A very small provider upload suggests missing records. We have withheld this month.",
      })[now.status] || (pct ? "No rate was published for this selection. A zero denominator does not give a zero rate." :
        "There is no published value for this selection. We cannot distinguish zero from missing data here.");
    }else if(!before || before.value==null || [now.status,before.status].some(v=>caveat.includes(v))){
      explanation="A year-on-year comparison is withheld because one value is unavailable or has a source caveat.";
    }else{
      const change=now.value-before.value;
      const delta=change===0?"unchanged":(num(Math.abs(+change.toFixed(3)))+(pct?" percentage points":"")+(change>0?" higher":" lower"));
      const rel=!pct&&before.value>0&&change!==0?" ("+(change>0?"+":"−")+num(Math.abs(100*change/before.value))+"%)":"";
      explanation=`The figure was ${delta}${rel} compared with ${display(before.value)} in ${period(before.date)}. Two observations alone cannot establish a trend or a cause.`;
    }
    let note="", rolling="";
    if(!annual && !pct && i>=23){
      const window=rows.slice(i-23,i+1);
      if(window.every(r=>r.value!=null && !caveat.includes(r.status))){
        const total=a=>a.reduce((n,r)=>n+r.value,0);
        const recent=total(window.slice(12)), prior=total(window.slice(0,12));
        rolling=`Across the 12 months ending ${period(now.date)}, there were ${num(recent)} in total, compared with ${num(prior)} in the preceding 12 months.`;
      }else{
        rolling="A comparison of two complete 12-month periods is unavailable because a value is missing or flagged.";
      }
    }
    if(now.status==="conflict"){
      const matched=index.conflicts.find(x=>x.area===s.owner && x.month===now.date);
      if(matched) note=matched.archive==null?`The ${s.owner} file is absent from this archive. The later check lists it as available.`:`The ${s.owner} file contains ${num(matched.archive)} rows across all categories, but the later check lists the month as missing.`;
    }
    if(now.status==="rate") note="The published rate differs from dividing the two displayed totals. Recent classifications remain incomplete.";
    if(now.status==="reconcile") note="A Clackmannanshire value is absent and the sum of other councils differs from Scotland’s published total.";
    if(now.status==="available_with_caveat") note=s.owner==="Avon and Somerset" ? "The provider reports missing location data." : "The provider reports unreliable outcomes.";
    if(p.id==="psni"&&area==="Northern Ireland"&&c===0&&m===0&&p.unallocated[now.date]){
      note=`The national total exceeds the district sum by ${num(p.unallocated[now.date])}. PSNI warns that recent records may still be awaiting allocation.`;
    }
    if(annual&&c>=1&&c<=8&&m===0&&p.reconciliation[area]){
      const pair=p.reconciliation[area][now.date+"."+c];
      if(pair)note=`For this council and group, the provisional ward sum is ${num(pair[1])} and the official annual count is ${num(pair[0])}. The series use different quality checks. Keep them separate.`;
    }
    return {display, explanation,note,rolling,headline:`${category} · ${area}`, metric, date:period(now.date), value:display(now.value),status:statusNames[now.status],source:p.title};
  }

  function plot(p,s,caption){
    const start=Math.max(0,s.i-23), rows=s.rows.slice(start,s.i+1), peak=Math.max(1,...rows.map(r=>r.value||0));
    const maximum=Math.max(...rows.map(r=>r.value??-1));
    const label=rows.map((r,j)=>`<button type="button" data-i="${start+j}" aria-pressed="${j===rows.length-1}" class="${r.value==null?'nat-gap':''}" title="${period(r.date)} · ${caption.display(r.value)} · ${statusNames[r.status]}" aria-label="${period(r.date)} · ${caption.display(r.value)} · ${statusNames[r.status]}">
      <span style="height:${r.value==null?100:100*r.value/peak}%"></span></button>`).join("");
    return `<div class="nat-plot"><div class="nat-inline"><b>${esc(caption.metric)}</b><span>Peak ${maximum<0?'—':caption.display(maximum)}</span></div>
      <div class="nat-bars" role="group" aria-label="Select a period">${label}</div>
      <div class="nat-inline"><span>${period(rows[0].date)}</span><span>${rows.length>1?caption.date:""}</span></div>
      <small>Choose a bar to end the chart there. Hatched bars mark gaps. Use the period menu to move forward.</small></div>`;
  }

  function paint(){
    const p=active,s=current(p),a=describe(p,s), rows=s.rows.slice(0,s.i+1);
    const show=x=>`<article class="nat-card"><div class="nat-eyebrow">${esc(x.source)} · ${x.date}</div>
      <h3>${esc(x.headline)}</h3><div class="nat-value">${x.value}</div><b>${esc(x.metric)}</b>
      <p>${esc(x.explanation)}</p>${x.rolling?`<p>${esc(x.rolling)}</p>`:""}${x.note?`<p class="nat-notice">${esc(x.note)}</p>`:""}<small>${x.status}</small></article>`;
    const available=rows.filter(r=>r.value!=null).length;
    $("result").innerHTML=`<div class="nat-columns">${show(a)}${pinned?show(pinned):plot(p,s,a)}</div>
      ${pinned?'<p class="nat-notice">These views use their own sources and definitions. Compare movements within each view. Cross-jurisdiction rankings are unavailable.</p>':""}
      <div class="nat-inline nat-actions"><button id="nat-pin" type="button">${pinned?"Remove saved view":"Keep this view to compare"}</button>
      <button type="button" id="nat-export">Download selected series ↓</button><a href="${esc(p.source)}" target="_blank" rel="noopener noreferrer">Open publisher ↗</a></div>
      <p class="nat-source"><strong>${available} of ${rows.length} ${p.id==="annual"?"years":"months"} shown</strong> through ${a.date}. ${esc(p.note)}${p.owners?" Primary force for this district is "+esc(s.owner)+".":""}</p>
      <details><summary>All periods, quality flags and provenance</summary>
      <p>Data vintage ${esc(index.vintage)}. ${p.quality?"Availability checked "+esc(p.apiAsOf.slice(0,10))+". ":""}A dash marks an unavailable figure.</p>
      <div class="nat-scroll"><table><thead><tr><th>Period</th><th>Figure</th><th>Source check</th></tr></thead><tbody>
      ${rows.slice().reverse().map(r=>`<tr><td>${period(r.date)}</td><td>${r.value==null?"—":a.display(r.value)}</td><td>${statusNames[r.status]}</td></tr>`).join("")}</tbody></table></div>
      <p><a href="/data/nations-${p.id}.json" download>Full panel JSON</a> · <a href="/data/nations.json" download>Source and checksum register</a></p></details>`;
    $("pin").onclick=()=>{pinned=pinned?null:a;paint();$("pin").focus()};
    $("export").onclick=()=>{
      const csv=[["Source","Vintage","Area","Category","Measure","Period","Value","Status","Publisher"],
        ...rows.map(r=>[p.title,p.vintage,s.area,s.category,s.metric,r.date,r.value??"",statusNames[r.status],p.source])];
      const text=csv.map(row=>row.map(x=>'"'+String(x).replaceAll('"','""')+'"').join(",")).join("\r\n");
      const link=document.createElement("a");
      link.href=URL.createObjectURL(new Blob([text],{type:"text/csv;charset=utf-8"}));
      link.download=`observatory-${p.id}-${p.dates[s.i].replace("/","-")}.csv`;
      link.click();setTimeout(()=>URL.revokeObjectURL(link.href),3000);
    };
    $("result").querySelectorAll("[data-i]").forEach(b=>b.onclick=()=>{
      $("date").value=p.dates[Number(b.dataset.i)];paint();$("date").focus();
    });
  }

  async function select(name,area){
    const token=++sequence;
    wanted=name;wantedArea=area||null;
    $("controls").replaceChildren();$("result").textContent="Loading public figures…";
    root.querySelectorAll("[data-source]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.source===name)));
    try{
      const p=await request(name);
      if(token!==sequence)return;
      active=p;
      $("controls").innerHTML=filter("area",p.geography,choices(p.areas,p.areas.includes(area)?area:p.first))+
        filter("offence","Offence definition",choices(p.categories,p.quality?"burglary":p.categories[0],k=>catName(p,k)))+
        filter("measure","Measure",choices(p.metrics,p.metrics[0]))+
        filter("date",p.id==="annual"?"Financial year":"Period ending",choices([...p.dates].reverse(),p.dates.at(-1),period));
      $("measure").disabled=p.metrics.length===1;
      $("controls").querySelectorAll("select").forEach(el=>el.onchange=paint);
      $("area").addEventListener("change",()=>{wantedArea=$("area").value;notify();});
      paint();
    }catch{
      if(token===sequence)$("result").textContent="The selected release is unavailable. Select a source to try again.";
    }
  }
  async function init(){
    root.innerHTML='<p role="status">Loading coverage register…</p>';
    try{
      index=await request("");
      root.innerHTML=`<div class="nat-eyebrow">UK source register · ${index.vintage.slice(0,10)}</div>
      <h2>How is crime changing locally?</h2>
      <p>Choose a source to explore its published figures. Each keeps its own definitions, dates and recording rules.</p>
      <div class="nat-sources" role="group" aria-label="Statistical source">${index.panels.map(m=>`<button type="button" data-source="${m.id}"><strong>${esc(m.title)}</strong><span>${period(m.start)} – ${period(m.end)}</span></button>`).join("")}</div>
      <div class="nat-filters" id="nat-controls"></div><div id="nat-result" aria-live="polite"></div>
      <details class="nat-matrix"><summary>Which UK series can I compare?</summary>
      <p><b>Within a series</b> use the same offence, source, measure and area, checking the definitions for breaks. <b>Approximate only</b> for corresponding offences between providers. <b>Unavailable</b> for a pooled UK crime or detection rate. Local totals cannot supply individual case references.</p>
      <div class="nat-scroll"><table><thead><tr><th>Source</th><th>Scope</th><th>Area labels¹</th><th>Categories</th><th>Values</th></tr></thead><tbody>${index.panels.map(m=>`<tr><td>${esc(m.title)}</td><td>${m.status}</td><td>${m.areas}</td><td>${m.categories}</td><td>${num(m.cells)}</td></tr>`).join("")}</tbody></table></div>
      <small>¹ Includes any aggregate and unknown labels. Categories can overlap. The Scotland ward files cover 357 named council and ward combinations over time, 32 unassigned groups and 32 council aggregates. Values count populated source cells before quality flags.</small>
      <p>The October 2026 archive lacks the South Wales file, although the availability check marked it available. Four other provider months in the 24-month overlap also disagree. Those cells are withheld. The Greater Manchester workbook supplies separate district totals.</p>
      <div class="nat-scroll"><table><thead><tr><th>Provider</th><th>Month</th><th>Archive rows</th><th>Availability check</th></tr></thead><tbody>${index.conflicts.map(c=>`<tr><td>${esc(c.area)}</td><td>${period(c.month)}</td><td>${c.archive==null?"File missing":num(c.archive)}</td><td>${statusNames[c.api]}</td></tr>`).join("")}</tbody></table></div></details>`;
      root.querySelectorAll("[data-source]").forEach(b=>b.onclick=()=>{select(b.dataset.source);notify();});
      await select(index.panels.some(m=>m.id===wanted)?wanted:"gmp",wantedArea);
    }catch{
      root.innerHTML='<p>Coverage register unavailable. <button type="button" id="nat-retry">Try again</button></p>';
      started=null;
      $("retry").onclick=()=>{started=init();};
    }
  }
  window.ObservatoryNations={
    open({source,area,onChange}={}){
      if(onChange)notify=onChange;
      if(!started){if(source){wanted=source;wantedArea=area||null;}started=init();return started;}
      return started.then(()=>{
        if(source&&index?.panels.some(m=>m.id===source)&&(source!==wanted||(area&&area!==wantedArea)))return select(source,area);
      });
    },
    params(){
      if(!started)return null;
      const out={source:wanted};
      if(wantedArea&&wantedArea!==active?.first)out.area=wantedArea;
      return out;
    }
  };
})();
