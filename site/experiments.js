/* Public aggregate observations and simulations only. Works in the offline kit. */
(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const esc = value => String(value).replace(/[&<>"']/g, c => ({
    "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"
  })[c]);
  const num = (n, k=0) => n == null ? "—" : n.toLocaleString("en-GB",{maximumFractionDigits:k,minimumFractionDigits:k});
  const rate = (n,k=1) => n==null ? "—" : num(n,k)+"%";
  const gap = n => (n>0?"+":"")+num(n,2)+" pp";
  const word = s => s.replaceAll("-"," ").replace(/^./,x=>x.toUpperCase());
  const pages = {monthly:"Monthly replay",spatial:"Search radius",temporal:"Trend alerts",vintages:"Data revisions",capacity:"Review workload"};
  const valid = k=>Object.hasOwn(pages,k);
  const names={point:"Single point",m150:"150 metres",m400:"400 metres",multi:"All radii",count:"Two-month count",recurrence:"Pair excess",current_count:"Current count",seasonal:"Seasonal",recent_tie:"Count, recent first",raw_pairs:"Raw pairs"};
  const palette=["#426388","#007969","#a85723","#71549a"];
  const repo="https://github.com/postrv/uk-crime-observatory/blob/main/";
  const local=Boolean($("experiment-offline"));
  let page, loading, data;
  const param=k=>new URL(location.href).searchParams.get(k);
  const selected=k=>$("xp-"+k).value;
  const keys=o=>Object.keys(o);
  function choose(id,label,options,initial){
    return `<label><span>${esc(label)}</span><select id="xp-${id}">${Object.entries(options).map(([v,t])=>
      `<option value="${esc(v)}"${String(initial)===v?" selected":""}>${esc(t)}</option>`).join("")}</select></label>`;
  }
  const table=(headers,rows)=>`<div class="xp-scroll" tabindex="0" role="region" aria-label="Results table"><table><thead><tr>${headers.map(h=>`<th scope="col">${esc(h)}</th>`).join("")}</tr></thead><tbody>${rows.map(r=>`<tr><th scope="row">${esc(r[0])}</th>${r.slice(1).map(v=>`<td>${esc(v)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
  const note=t=>`<p class="xp-note">${t}</p>`;
  const sheet=(label,body)=>`<article><h4>${label}</h4>${body}</article>`;
  const callout=(heading,stat,text,foot="")=>`<aside class="xp-stat"><span>${heading}</span><strong>${stat}</strong><p>${text}</p>${foot?`<small>${foot}</small>`:""}</aside>`;
  const pair=(a,b)=>`<div class="xp-pair">${a}${b}</div>`;
  const bars=rows=>`<div class="xp-bars">${rows.map(([name,p,i])=>`<div><span>${esc(name)}</span><span class="xp-track"><i style="width:${Math.min(100,Math.max(0,p))}%;background:${palette[i]}"></i></span><b>${rate(p)}</b></div>`).join("")}</div>`;
  function curve(lines,n){
    const x=[65,293,521], y=a=>230-198*a/n;
    return `<svg class="xp-curve" role="img" viewBox="0 0 580 265" aria-label="Cumulative recovery. Values appear in the table below.">
      ${[0,25,50,75,100].map(t=>`<text x="41" y="${y(t*n/100)+5}" text-anchor="end">${t}%</text><path d="M50 ${y(t*n/100)}h500" stroke="#dae5e7"/>`).join("")}
      ${lines.map(([name,values],i)=>`<polyline points="${values.map((v,j)=>x[j]+","+y(v)).join(" ")}" fill="none" stroke="${palette[i]}" stroke-width="3" stroke-dasharray="${['none','9 3','3 4','14 5 3 5'][i]}"/>${values.map((v,j)=>`<circle cx="${x[j]}" cy="${y(v)}" r="4" fill="white" stroke="${palette[i]}" stroke-width="2.7"><title>${esc(name)} · ${rate(v/n*100)}</title></circle>`).join("")}`).join("")}
      ${x.map((a,i)=>`<text x="${a}" y="254" text-anchor="middle">Month ${i+1}</text>`).join("")}</svg>
      <div class="xp-key">${lines.map(([name],i)=>`<span><i style="background:${palette[i]}"></i>${esc(name)}</span>`).join("")}</div>`;
  }
  function view(title,description,controls,draw){
    $("xp-page").innerHTML=`<h3>${title}</h3><p>${description}</p>
      <div class="xp-controls">${controls}</div><div id="xp-result" aria-live="polite"></div>`;
    const update=()=>{$("xp-result").innerHTML=draw();};
    $("xp-page").querySelectorAll("select").forEach(s=>s.onchange=update);
    update();
  }
  function monthly(){
    const m=data.monthly,t=data.ties;
    const places={leicester:"Leicester",portsmouth:"Portsmouth",guildford:"Merrow, Guildford",great_baddow:"Great Baddow",skipton:"Skipton",ross:"Ross-on-Wye"};
    view("Which patterns surface first?",
      "Six English areas, 11,343 public reports and 1,920 simulated series. Each month, each method selects up to three active points per area and offence. A hit requires two related planted reports at one point across two months, including one in the current month.",
      choose("sample","Area or sample",{all:"All six areas",burglary:"Burglary","vehicle-crime":"Vehicle crime",warm:"Previously observed points",cold:"Invented new points",...places})+
      choose("ties","Tied scores",{fixed:"Fixed order",mean:"Average over all orders"})+
      choose("release","Compare by",{1:"First month",2:"Second month",3:"Third month"},3),()=>{
        const s=selected("sample"), avg=selected("ties")==="mean", j=+selected("release")-1;
        const g=m.by_area[s]||m.by_category[s]||m.by_placement[s]||m.planted;
        const h=t.area[s]||t.category[s]||t.placement[s]||t.overall;
        const n=g.series;
        const ids=avg?["count","pair_excess","recent_tie","raw_pairs"]:["count","recurrence","seasonal","current_count"];
        const lines=ids.map(k=>[names[k]||names.recurrence,avg?h.by_release[k]:g.methods[k].cumulative_detections]);
        const ref=lines[avg?2:0],a=lines[1][1][j],b=ref[1][j];
        const d=100*(a-b)/n;
        return pair(sheet("Cumulative share of planted series found",curve(lines,n)),
          callout("Pair excess vs "+ref[0].toLowerCase(),gap(d),`By month ${j+1}, pair excess found <b>${num(a,avg?1:0)}</b> of ${num(n)} series. The comparison found ${num(b,avg?1:0)}.`,
          avg?"Fractional values average over independent tie orders in each month.":"Pair excess gives less weight to locations where pairs are already common. Differences are in percentage points."))+
          sheet("Series recovered out of "+num(n),table(["Ranking","Month 1","By month 2","By month 3","End share"],lines.map(([name,v])=>[name,...v.map(x=>num(x,avg?1:0)),rate(100*v[2]/n)]))+
          note("This simulation keeps each series at one point. The early and final leaders can differ. These are monthly steps through one archive, with no verified real case links."))+
          sheet("How concentrated was the difference?",table(["Area","Count","Pair excess","Net change"],keys(places).map(k=>{
            const r=avg?t.area[k].by_release:m.by_area[k].methods;
            const left=avg?r.count[j]:r.count.cumulative_detections[j],right=avg?r.pair_excess[j]:r.recurrence.cumulative_detections[j];
            return [places[k],num(left,avg?1:0),num(right,avg?1:0),num(right-left,avg?1:0)];
          }))+note("All areas shown for the selected time and tie rule. Each has 320 planted series across both categories. In the fixed third-month comparison, Leicester and Portsmouth supplied 52 of the 56 net gains. Shared backgrounds make these repeated trials dependent."));
      });
  }
  function spatial(){
    const a=data.spatial;
    view("Does a wider search earn its cost?",
      "A separate test uses 8,855 public reports in six new areas across England and Wales. Two simulated series compete for limited review time. A wider radius can reveal dispersed reports, but every report opened uses part of the budget.",
      choose("budget","Maximum new reports per month",{8:"8 openings",16:"16 openings",32:"32 openings"},16)+
      choose("spread","Placement of each series",{both:"Both placements",1:"Single point",4:"Four nearby points"},"both")+
      choose("radius","Compare against one point",{multi:"All radii together",m150:"150 metres",m400:"400 metres"}),()=>{
        const b=selected("budget"),k=selected("spread"),r=selected("radius");
        const g=k==="both"?a.by_budget[b]:a.by_dispersion_and_budget[k][b];
        const n=g.series,v=g.methods[r],labels=["point","m150","m400","multi"];
        const lines=labels.map(id=>[names[id],g.methods[id].cumulative]);
        return pair(sheet("Cumulative recovery across "+num(n)+" series",curve(lines,n)),
          callout(names[r]+" vs single point",gap(v.delta_pp),
          `By month three, ${num(v.gains_vs_point)} series were gained and ${num(v.losses_vs_point)} were lost. ${num(v.recovered)} of ${num(n)} series were recovered.`,
          "Each month has a separate limit per area and category. Overlapping reports are charged once in a month. Rereading in a later month costs another opening."))+
          sheet("Report openings and recovery",table(["Radius","Month 1","By month 2","By month 3","Opened","Hits per 100 opened"],labels.map(id=>{
            const z=g.methods[id];return [names[id],...z.cumulative.map(x=>num(x)),num(z.opened),num(z.per_100_reports,2)];
          }))+note("Totals cover repeated simulated trials. Each series has eight planned reports with an 80% retention probability. The ranking uses excess pairs per report. Oversized groups are skipped."))+
          sheet("Which places could support this test?",bars(["city","suburban","rural"].map((s,i)=>[word(s),100*a.support_by_setting[s].share,i]))+
          note("Share of historical points eligible as simulation anchors. Each needs three distinct neighbours within 450 metres and a separate competing group. Lower rural coverage limits generalisation."))+
          sheet("What if the review stays at one point?",table(["Planned points","Four reports","Eight reports","Possible hits, both sizes"],[1,2,4].map(i=>{
            const x=data.dispersion;return [i,...[4,8].map(n=>rate(x.by_nominal_size[n][i].methods.count.direct_rate*100)),num(x.pooled[i].structurally_possible)+" / 960"];
          }))+note("Separate sensitivity check on the original six monthly areas. Count gets three point reviews each month. With four reports divided evenly between four points, a within-point pair is impossible."));
      });
  }

  function temporal(){
    const t=data.temporal;
    const choices=Object.fromEntries(keys(t.by_category).map(k=>[k,word(k)]));
    view("Would an alert mean crime had changed?",
      "Compare a seasonal forecast with one that borrows seasonal information from similar districts. The simulations change recorded counts from month four. An alert cannot tell us what caused the change.",
      choose("population","District–offence sample",{all:"All complete years",sparse:"Below 20 per month",regular:"20 or more per month",early:"Earlier test group",late:"Later test group",...choices})+
      choose("shock","Test scenario",{persistent_up:"+30% for nine months",persistent_down:"−30% for nine months",short_up:"+30% for three months",short_down:"−30% for three months",reporting_delay:"Half a month reported late"})+
      choose("forecast","Inspect forecast",{pooled:"Partially pooled",seasonal:"Seasonal"}),()=>{
        const p=selected("population"),k=selected("shock"),f=selected("forecast");
        const g=t.by_category[p]||t.by_volume[p]||t.by_block[p]||t.overall;
        const delay=k==="reporting_delay",m=g.methods[f],s=m.scenarios[k];
        const stats=delay?[["Unchanged history",s.baseline_pct,0],["With delay",s.alert_pct,1],["New flags only",s.new_alert_pct,2]]:
          [["Right direction",s.correct_pct,1],["Wrong direction",s.wrong_pct,2],["No alert",100-s.alert_pct,0]];
        const models=Object.entries(g.methods).map(([k,v])=>[k==="pooled"?"Partially pooled":"Seasonal",v]);
        return pair(sheet(delay?"Same yearly count, different reporting month":"Direction of the first alert",bars(stats)+
          note(`${num(g.evaluated)} complete district–offence years across ${num(g.districts)} districts. ${num(g.eligible-g.evaluated)} other eligible years lacked complete follow-up.`)),
          callout(delay?"New alerts from delay":"Correct first direction",rate(delay?s.new_alert_pct:s.correct_pct,2),
            delay?"Half the fourth month was moved to the fifth. A new alert is one absent in that same unaltered history.":`${num(s.correct)} correct, ${num(s.wrong)} wrong and ${num(s.missed)} without an alert. Median delay when correct was ${num(s.median_delay_months,1)} months.`,
            "Historical flags may include real changes. Only simulated no-shift runs have a known null."))+
          sheet("Forecast checks",table(["Method","Mean error¹","90% coverage","Historical flags²","No-shift flags²"],models.map(([label,z])=>
          [label,num(z.mae,2),rate(z.coverage_pct,2),num(z.false_alerts_per_100,2),num(z.null_alerts_per_100,2)]))+
          note("¹ Mean absolute error in reports per month. ² Annual flags per 100 district–offence years. Testing many categories raises the chance of at least one flag."))+
          sheet("Scenario comparison",table(["Method","Any alert","New alert","Right sign","Wrong sign","Delay¹"],models.map(([label,z])=>{
            const r=z.scenarios[k];return [label,rate(r.alert_pct),rate(r.new_alert_pct),rate(r.correct_pct),rate(r.wrong_pct),num(r.median_delay_months,1)];
          }))+note("¹ Median months until a correct first alert. A reporting delay has no expected direction. The sample is retrospective. Missing and zero cells cannot always be distinguished. This test leaves the registered 2027 comparisons unchanged."))+
          note(`Removing one comparator changed ${num(g.methods.pooled.comparator_flips)} pooled decisions in this sample. ${rate(m.any_offence_per_100_districts)} of represented districts had a historical flag in at least one included category.`);
      });
  }
  function vintages(){
    const v=data.vintages;
    view("Would later revisions change the review list?",
      "Rebuild each decision from the archive carrying that month’s label, then compare it with the October 2026 snapshot. Treat absent files as gaps. Storage modification dates do not establish the first public release time.",
      choose("archive","Compare archive",{all:"All matched months",...Object.fromEntries(v.releases.map(r=>[r.month,r.month]))})+
      choose("queue","Ranking",{recurrence:"Pair excess",count:"Two-month count",current_count:"Current count",seasonal:"Seasonal"}),()=>{
        const n=selected("queue"),r=v.releases.find(x=>x.month===selected("archive"))||v;
        if(!r.methods)return note("No archived comparison is available for this month.");
        const q=r.methods[n];
        return pair(sheet("Matched reports in the six study areas",table(["Archive","Reports","Selected slots"],[["Earlier",num(r.original_reports),num(q.slots_original)],["October 2026",num(r.revised_reports),num(q.slots_revised)]])+
          note(`${num(r.provider_months_revised)} of ${num(r.provider_months_compared)} matched provider totals changed. ${num(r.panels_withheld)} area–offence comparisons withheld.${r.object_modified_utc?" Earlier object last modified "+esc(r.object_modified_utc.slice(0,10))+".":""}`)),
          callout("Review lists changed",`${num(q.queues_changed)} / ${num(r.panels_compared)}`,`${num(q.removed)} earlier selections were removed and ${num(q.added)} were added.`,"A revision can change the underlying counts even when the selected points stay the same."))+
          sheet("Archive history",table(["Month","Earlier reports","Revised reports","Withheld","Lists changed"],v.releases.map(z=>[z.month,num(z.original_reports),num(z.revised_reports),num(z.panels_withheld),z.methods?num(z.methods[n].queues_changed)+" / "+num(z.panels_compared):"Unavailable"]))+
          note("North Yorkshire’s July 2026 file appears in the later archive. Both July comparisons for that provider were withheld. Totals here exclude unmatched observations. The monthly monitor preserves new snapshots separately from these frozen results."));
      });
  }
  function capacity(){
    const c=data.capacity;
    view("Can quieter areas support the same workload?",
      "Reserve two reviews per method and two additional random checks. Eight candidate points guarantee room even when three methods choose different points. We compare calendar months with longer periods chosen using only the preceding two years.",
      choose("volume","Candidate threshold",{1:"One report per point",2:"Two reports per point"},2)+
      choose("context","Setting",{all:"All settings",city:"City",suburban:"Suburban",rural:"Rural",burglary:"Burglary","vehicle-crime":"Vehicle crime"})+
      choose("sim","Fictional workload",{equal:"Equal underlying yield",higher_yield:"Higher recurrence yield",recording_gap:"Unequal evidence quality",long_reviews:"Longer reviews"})+
      choose("missing","Missing reviews",{complete:"All returned",independent:"Independent gaps",clustered:"Whole groups missing"}),()=>{
        const key=selected("context"),u=c.pooling[selected("volume")];
        const x=u.fixed[key],y=u.adaptive[key],s=c.simulations[selected("sim")][selected("missing")];
        const q=data.workload.views[selected("volume")==="1"?"all_active":"two_reports"][key==="all"?"overall":key];
        return pair(sheet("Calendar months in eligible periods",bars([["One month",100*x.eligible_months/x.months,0],["Adaptive periods",100*y.eligible_months/y.months,1]])+
          note(`${x.eligible_months} vs ${y.eligible_months} of ${x.months} months. Periods span one, two, three, six or twelve months. Waiting longer reduces how often a team can act.`)),
          callout("Eligible adaptive periods",`${y.eligible_periods} / ${y.periods}`,`${num(y.reports_in_eligible_periods)} of ${num(y.reports)} reports fall in periods with enough candidates.`,"A whole year can contribute 12 months of coverage from a single decision."))+
          sheet("How much work is shared?",`<p>In a separate replay using overlapping two-month windows, ${q.at_least_eight} of ${q.steps} lists reached eight active points. ${q.at_least_eight?`Counting and recurrence selected the same two points in ${q.identical_primary} of those lists. Including two random checks, the three queues required ${num(q.mean_with_audit,2)} distinct reviews on average.`:"There was no eligible comparison."}</p>`)+
          sheet("Two or three methods at the same review depth",table(["Simulation","Reviews","Complete runs","Median hours","Disagreements¹","Positive flags²"],["2","3"].map(z=>{
            const h=s[z];return [z+" methods",num(h.packets),num(h.complete)+" / "+num(h.draws),num(h.median_hours,1),num(h.median_discordances,1),num(h.positive_flags)];
          }))+note("Fictional studies with 40 groups per run. Hours are total staff time in complete runs. Both designs share their primary comparison. Independent and clustered gaps each have 0.5% marginal risk. A missing return withholds the run.")+
          note("¹ Median groups with one confirmed signal among the two exclusive choices. ² Complete runs favouring recurrence on a two-sided exact sign test at 5%. This compares confirmations, not efficiency. Unequal corroboration can bias the apparent winner."))+
          note("These exercises describe sampling and workload. They cannot establish investigative benefit or staffing requirements.");
      });
  }
  function select(k,save){
    page=valid(k)?k:"monthly";
    for(const id of keys(pages))$("xp-btn-"+id).setAttribute("aria-pressed",String(page===id));
    if(save && !local){
      const u=new URL(location.href);
      u.search=""; u.searchParams.set("study",page);u.hash="experiments";
      history.replaceState(null,"",u);
    }
    ({monthly,spatial,temporal,vintages,capacity})[page]();
    $("xp-title").textContent=pages[page];
  }
  function mount(){
    $("panel-experiments").innerHTML=`<div class="xp-head"><div><span class="xp-kicker">Research methods · simulations</span><h2>Experiments</h2></div>
      <button type="button" id="xp-print">Print current view</button></div>
      <div class="xp-nav" role="group" aria-label="Experiment">${keys(pages).map(id=>`<button aria-controls="xp-page" id="xp-btn-${id}" type="button">${pages[id]}</button>`).join("")}</div>
      <div class="xp-warning">Public data and simulated patterns. Results do not measure crimes solved or identify suspects.</div>
      <h3 id="xp-title"></h3><div id="xp-page"></div>
      <div class="xp-links">${local?'<a href="data/experiments.json">Results JSON</a><a href="data/experiment_metrics.csv">Metrics CSV</a>':'<a href="/downloads/experiments.json">Results JSON</a><a href="/downloads/experiment_metrics.csv">Metrics CSV</a><a href="/v1/experiments">API</a>'}
      <a href="${repo}docs/EXPERIMENTS.md">Methods and sources ↗</a></div>`;
    for(const k of keys(pages))$("xp-btn-"+k).onclick=()=>select(k,true);
    $("xp-print").onclick=()=>window.print();
    select(wanted||param("study"),false);
  }
  let wanted=null;
  async function render(study){
    wanted=valid(study)?study:valid(param("study"))?param("study"):null;
    if(data){if(wanted&&wanted!==page)select(wanted,false);return;}
    if(loading)return loading;
    loading=(async()=>{
      try{
        let bundle;
        if(local)bundle=JSON.parse($("experiment-offline").textContent);
        else{
          $("panel-experiments").innerHTML='<p class="panel-status muted-note" role="status">Loading experiments…</p>';
          const response=await fetch("/data/experiments.json");
          if(!response.ok)throw Error("Unavailable");
          bundle=await response.json();
        }
        if(bundle.schema_version!=="0.5.0")throw Error("Incompatible study");
        data=bundle.experiments;mount();
      }catch(e){
        data=null;
        $("panel-experiments").innerHTML='<p role="alert">Experiment data unavailable. <button id="xp-retry">Retry</button></p>';
        $("xp-retry").onclick=()=>{loading=null;render();};
      }
    })();
    return loading;
  }
  window.ObservatoryExperiments={render,valid,params:()=>data?{study:page}:null};
})();
