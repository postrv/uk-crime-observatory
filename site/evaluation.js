/* Aggregate evaluation. No case intake, operational data or third-party requests. */
(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const html = value => String(value ?? "").replace(/[&<>"']/g, c => ({
    "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"
  })[c]);
  const num = n => n.toLocaleString("en-GB");
  const pct = n => n == null ? "—" : (100*n).toFixed(1)+"%";
  const pp = n => n == null ? "—" : (n > 0 ? "+" : "")+(100*n).toFixed(2)+" pp";
  const words = s => s.replace(/[-_]/g, " ").replace(/^./, c => c.toUpperCase());
  const repo = "https://github.com/postrv/uk-crime-observatory";
  const docs = repo+"/blob/main/docs/";
  const methods = {
    count: ["Window count","Most reports in the candidate period. This is the reference method."],
    recurrence: ["Recurrence","More pairs than expected after allowing for busy locations and busy months."],
    seasonal: ["Seasonal forecast","Compares each point with the same calendar months in two training years, allowing for the local seasonal pattern."],
    flat_rate: ["Flat forecast","Uses the point’s average historical rate throughout the year."],
    busy: ["Busiest locations","Highest total over the full evaluation year, then the count in the candidate period."]
  };
  const groups = {
    benchmark:"Review benchmark", future:"Future tests", pilot:"Police pilot", sources:"Data checks"
  };
  let data, loading, current="benchmark", notify=()=>{};
  function label(text, target) {
    return `<label for="${target}">${text}</label>`;
  }
  function option(value, title) {
    return `<option value="${html(value)}">${html(title)}</option>`;
  }
  function box(title, value, detail) {
    return `<div class="ev-indicator"><span>${html(title)}</span><b>${html(value)}</b><small>${html(detail)}</small></div>`;
  }
  const guide = (title, description) => `<div class="ev-guide"><h4>${html(title)}</h4><p>${description}</p></div>`;
  const intro = (kicker, title, description) => `<div class="ev-intro"><span class="section-kicker">${kicker}</span><h3>${title}</h3><p>${description}</p></div>`;
  const link = (url, title) => `<a href="${html(url)}">${html(title)} <span aria-hidden="true">↗</span></a>`;
  function switchView(key) {
    current=key;
    for (const k of Object.keys(groups)) {
      $("ev-page-"+k).hidden = key !== k;
      $("ev-btn-"+k).setAttribute("aria-pressed",String(key === k));
    }
    $("ev-print-title").textContent=groups[key];
  }
  function mount() {
    const host=$("panel-evaluation");
    host.innerHTML=`
      <div class="ev-head">
        <div><p class="section-kicker">Evaluation · analyst workspace</p>
        <h2>Evaluating case review</h2></div>
        <button type="button" class="btn btn-outline" id="ev-print"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 8V3h12v5M6 17H3V8h18v9h-3M6 13h12v8H6zM17 10h1"/></svg>Print brief</button>
      </div>
      <div class="ev-menu" role="group" aria-label="Evaluation sections">${Object.entries(groups).map(([k,v])=>
        `<button id="ev-btn-${k}" type="button" aria-controls="ev-page-${k}">${v}</button>`).join("")}</div>
      <h3 id="ev-print-title" class="ev-print-only"></h3>
      ${Object.keys(groups).map(k=>`<div hidden id="ev-page-${k}"></div>`).join("")}
      <p class="ev-print-only">UK Crime Observatory · Evaluation · Aggregate public data and simulated series · github.com/postrv/uk-crime-observatory</p>`;
    for(const key of Object.keys(groups)) $("ev-btn-"+key).onclick=()=>{switchView(key);notify();};
    $("ev-print").onclick=()=>window.print();
    benchmark(data[0]);
    prospective(data[1]);
    pilot();
    coverage(data[2]);
    switchView(Object.hasOwn(groups,current)?current:"benchmark");
  }
  function benchmark(d) {
    const labels = {
      original:"Four original city centres", held_out:"Six new areas", all:"All ten areas",
      repeated:"Six new areas · allow repeat points", dense:"Six new areas · 50+ training reports per panel"
    };
    const summaries = {
      held_out:d.by_split.held_out, original:d.by_split.original, all:d.overall,
      repeated:d.held_out.repeated_windows, dense:d.held_out.at_least_50_train_reports
    };
    const subgroups = [
      ["by_setting","Setting"], ["by_scenario","Series pattern"], ["by_category","Offence"],
      ["by_size","Injected series size"], ["by_decile","Training volume decile"], ["by_area","Individual area"]
    ];
    const opts=Object.keys(summaries).map(k=>option(k,labels[k])).join("")+
      subgroups.map(([field,title])=>`<optgroup label="${title} · all areas">${Object.keys(d[field]).map(k=>{
        const id = field+"/"+k;
        const name = field==="by_decile"?"Decile "+k:field==="by_size"?k+" reports":words(k);
        labels[id]=title+" · "+name;
        summaries[id]=d[field][k];
        return option(id,name);
      }).join("")}</optgroup>`).join("");
    $("ev-page-benchmark").innerHTML=`
      ${intro("Simulation · England and Wales","Which method finds more simulated series?",
        `We added one simulated series per trial to ${num(d.design.n_reports)} public reports. Each method chose the same number of windows to review. A hit requires two injected reports at the same published point in one selected window.`)}
      <div class="ev-controls">
        <div>${label("Comparison group","ev-group")}<select id="ev-group">${opts}</select></div>
        <div>${label("Reviews per trial","ev-budget")}<select id="ev-budget">${[1,3,5].map(n=>option(n,n+" review"+(n===1?"":"s"))).join("")}</select></div>
        <div>${label("Compare with window count","ev-method")}<select id="ev-method">${["recurrence","seasonal","flat_rate","busy"].map(k=>option(k,methods[k][0])).join("")}</select></div>
      </div>
      <div id="ev-summary" aria-live="polite"></div>
      <div class="ev-guides">
        ${guide("Training period","November 2023 to October 2025. Forecasts use the first 24 months. The six new areas were outside the earlier four-city study.")}
        ${guide("Test period","November 2025 to October 2026. Windows span one or two months. Each review uses a different mapped point unless repeat points are selected.")}
        ${guide("What remains unknown","Actual case links, investigator hours saved and real false alarms need independent police review. A public map point can cover multiple premises.")}
      </div>
      <details class="ev-more"><summary>Method definitions and uncertainty</summary>
      ${Object.values(methods).map(([title,desc])=>`<p><strong>${html(title)}</strong> ${html(desc)}</p>`).join("")}
      <p>The bars show the share of injected series found. The whiskers span the central 95% of 2,000 resamples of whole areas. The difference uses the same sampled areas for both methods. One area cannot supply an area interval. Estimates based on a few areas are unstable.</p>
      <p>Decile 1 contains the least busy training points, decile 10 the busiest. The compact and dispersed scenarios use different reporting assumptions. A high recovery rate in sparse areas can reflect an easier simulation. It cannot be used to rank police forces.</p></details>
      <div class="ev-links">${link("/downloads/review_benchmark.csv","All results CSV")}${link(docs+"SEASONAL_BENCHMARK.md","Study design")}${link("/v1/evaluation","Evaluation API")}</div>`;
    $("ev-budget").value="3";
    const update=()=>{
      const id=$("ev-group").value, selected=$("ev-method").value, budget=$("ev-budget").value;
      const s=summaries[id], met=k=>s.methods[k]["top_"+budget], m=met(selected);
      const pair=m.delta_vs_count_ci95;
      const interval = pair ? pair.map(pp).join(" to ") : "One area · interval unavailable";
      const verdict = !pair ? "Descriptive comparison only" :
        pair[0] <= 0 && pair[1] >= 0 ? "No clear difference" :
        pair[0] > 0 ? "Higher recovery in this simulation" : "Lower recovery in this simulation";
      const row=k=>{
        const r=met(k), ci=r.ci95, title=methods[k][0];
        const description=ci ? ci.map(pct).join(" to ") : "unavailable";
        return `<div class="ev-row ${k===selected?"ev-focus":k==="count"?"ev-ref":""}">
          <div class="ev-name">${title}<small>${num(r.recovered)} of ${num(s.n_trials)}</small></div>
          <div class="ev-rail" role="img" aria-label="${title}, ${pct(r.recall)}, 95% area interval ${description}">
            <div class="ev-bar" style="width:${r.recall*100}%"></div>
            ${ci?`<div class="ev-whisker" style="left:${ci[0]*100}%;width:${(ci[1]-ci[0])*100}%"></div>`:""}
          </div>
          <div class="ev-value">${pct(r.recall)}<small>${ci?ci.map(pct).join("–"):"No interval"}</small></div></div>`;
      };
      $("ev-summary").innerHTML=`<div class="ev-grid">
        <article class="ev-sheet"><div class="ev-chart-heading"><div><span class="section-kicker">Series recovered</span><h4>${html(labels[id])}</h4></div>
        <span>${num(s.n_trials)} trials · ${s.n_areas} area${s.n_areas===1?"":"s"} · ${budget} review${budget==="1"?"":"s"}</span></div>
        <div class="ev-row ev-ticks" aria-hidden="true"><span></span><div>${[0,25,50,75,100].map(n=>`<span>${n}%</span>`).join("")}</div><span></span></div>
        ${["count","recurrence","seasonal","flat_rate","busy"].map(row).join("")}
        <div class="ev-key"><span>Recovery rate</span> <span>95% area interval</span></div></article>
        <aside class="ev-take"><span class="section-kicker">${methods[selected][0]} vs window count</span>
        <strong>${pp(m.delta_vs_count)}</strong><p>${html(verdict)}</p>
        <div class="ev-ci">${html(interval)}<small>95% paired interval · percentage points</small></div>
        <p>${num(m.recovered)} simulated series found with ${num(m.n_reviews)} reviews. Window count found ${num(met("count").recovered)}.</p>
        <p class="ev-muted">${html(methods[selected][1])}</p></aside></div>`;
    };
    for(const id of ["ev-budget","ev-group","ev-method"]) $(id).onchange=update;
    update();
  }
  function pilot() {
    $("ev-page-pilot").innerHTML=`
      ${intro("Offline only · awaiting a partner","Measure useful discoveries per 100 investigator hours",
      "The pilot compares three methods at a fixed review budget. Its rehearsal uses fictional records. No operational trial has taken place.")}
      <div class="ev-guides">
        ${guide("01 · Lock the design","Choose the primary ranking, review budget, minimum worthwhile gain and sampling plan. Keep the allocation file separate from the reviewers.")}
        ${guide("02 · Review blind","Merge overlaps and include a random sample outside all queues. Reviewers see masked packets. Record time spent, confirmed series, rejections and unresolved cases.")}
        ${guide("03 · Check the gain","Count each newly corroborated series once per method. Compare the rate per 100 hours with window counting. Check uncertainty and how unresolved reviews could change the result.")}
      </div>
      <article class="ev-sheet ev-pilot">
      <span class="section-kicker">Fictional rehearsal</span><h4>Why a result can be withheld</h4>
      <p>The example has 24 reviews. After combining linked groups, only three independent blocks remain. That is insufficient for a decision. Reviewers need an approved environment and independent adjudication before using real records.</p>
      <div class="ev-links">${link(repo+"/releases/latest/download/observatory-analyst-kit.zip","Download analyst kit")}${link(docs+"BLIND_PILOT.md","Pilot protocol")}</div>
      <p>Keep operational records and all identifying information inside the partner’s approved system. This site has no case upload.</p></article>`;
  }
  function coverage(d) {
    $("ev-page-sources").innerHTML=`
      ${intro("Public source audit","When the figures disagree","The frozen street archive, provider availability feed and quarterly tables measure different things. Check these exceptions before comparing periods.")}
      <div class="ev-guides">
        ${box("Unavailable",d.unavailable+" of "+num(d.provider_months),"Includes one quarantined Greater Manchester stub.")}
        ${box("Partial uploads",d.partial.length,"Dyfed-Powys, February to April 2024. Excluded from local trend extensions.")}
        ${box("District mismatches",d.exceptions.length+" of "+num(d.quarters_checked),"Difference between summed districts and the force return.")}
      </div>
      <div class="ev-split">
        <article class="ev-sheet"><h4>Quarterly discrepancies</h4>
        <p>Districts minus force totals for all recorded crime excluding fraud.</p>
        <table><thead><tr><th>Quarter end</th><th>Force</th><th>Difference</th></tr></thead><tbody>${d.exceptions.map(x=>`<tr><td>${html(x.quarter_end)}</td><td>${html(x.force)}</td><td>${x.difference>0?"+":""}${num(x.difference)}</td></tr>`).join("")}</tbody></table>
        ${link("/downloads/district_reconciliation.csv","Reconciliation CSV")}</article>
        <article class="ev-sheet"><h4>Archive and feed</h4><p>${d.differences.length} of ${num(d.overlapping_provider_months)} shared months differ. A missing upload cannot be counted as zero.</p>
        <table><thead><tr><th>Provider</th><th>Month</th><th>Archive</th><th>Feed</th></tr></thead><tbody>${d.differences.map(x=>`<tr><td>${html(x.force_id)}</td><td>${html(x.month)}</td><td>${html(x.archive_status)}</td><td>${html(x.feed_status)}</td></tr>`).join("")}</tbody></table>
        ${link("/downloads/provider_coverage.csv","All provider months CSV")}</article></div>`;
  }
  function prospective(d) {
    const b = d.historical_backtest;
    const signed = n => (n>0?"+":"")+n.toFixed(1)+"%";
    const v = d.v3_sensitivity;
    $("ev-page-future").innerHTML=`
      ${intro("Registered follow-up · "+html(d.registered_on),"Will district trends diverge in 2027?",
      "Three district comparisons were fixed before the follow-up period. Earlier events give context. District data cannot identify who committed an offence or establish that an event caused a change.")}
      <div class="ev-guides ev-timeline">
      ${box("Baseline through","October 2026","Historical data fixed before testing.")}
      ${box("Test window","January–December 2027","November and December 2026 are set aside.")}
      ${box("Outcome",d.status==="pending"?"Awaiting data":"Scored","One test family across three districts.")}
      </div>
      <div class="ev-split">
        <article class="ev-sheet"><div class="ev-select">${label("Registered comparison","ev-study")}
          <select id="ev-study">${d.studies.map((s,i)=>option(i,s.geography+" · "+words(s.outcome))).join("")}</select></div>
          <div id="ev-study-details" aria-live="polite"></div>
        </article>
        <article class="ev-sheet"><span class="section-kicker">Historical replay · 2022–25</span><h4>Observed and expected reports</h4>
          <p>Expected counts use comparison districts in that year. These are retrospective estimates. The two forecast errors below use earlier data alone.</p>
          <table><thead><tr><th>Year</th><th>Observed</th><th>Expected</th><th>Gap</th></tr></thead><tbody id="ev-years"></tbody></table>
          <p>Across ${b.evaluated} scored replays, ${b.flagged} passed every check. The median absolute gap was ${b.median_abs_gap_pct?.toFixed(1)}%.</p>
          <p>Median absolute forecast error across replays, in reports</p>
          <div class="ev-metrics">${box("Prior year",b.median_abs_persistence_error_count?.toFixed(1),"Daily rate held flat")}${box("Trend",b.median_abs_trend_error_count?.toFixed(1),"Historical trend")}</div>
        </article>
      </div>
      <details class="ev-more"><summary>Why earlier findings deserve caution</summary>
        <p>Three old comparisons passed individual checks. None of those three cleared a 5% Holm correction across ${v.family_size} published diagnostics. This sensitivity check covers a selection of tests.</p>
        <table><thead><tr><th>Recorded outcome</th><th>Raw p</th><th>Holm p</th></tr></thead><tbody>${v.tests.map(t=>`<tr><td>${html(t.outcome)}</td><td>${t.p_raw.toFixed(5)}</td><td>${t.p_holm.toFixed(5)}</td></tr>`).join("")}</tbody></table>
      </details>
      <div class="ev-links">${link("/downloads/prospective_register.json","Frozen register")}${link(docs+"PROSPECTIVE_EVENTS.md","Decision rules")}${link("/v1/prospective","Research API")}</div>
      <p class="ev-hash">Register SHA-256 · <code>${html(d.register_sha256)}</code></p>`;
    const update=()=>{
      const s=d.studies[Number($("ev-study").value)];
      $("ev-study-details").innerHTML=`<h4>${html(s.title)}</h4>
        <p>${html(s.hypothesis)}</p>
        <div class="ev-metrics">${box("Baseline reports",num(s.baseline_yearly_count),"12 months to October 2026")}
        ${box("Prior trend gap",signed(s.pretrend_pct),s.pretrend_pass?"Within the 10% limit":"Outside limit · cannot flag")}</div>
        <p><strong>Neighbouring districts</strong><br>${s.ring_areas.map(html).join(", ")}</p>
        <p><strong>Control offence</strong><br>${html(words(s.negative_control))}</p>
        <p>${s.comparison_areas.length} comparison districts were fixed. At least ${d.rules.minimum_reporting_donors} must report. The gap must reach ${d.rules.min_gap_pct}% and pass the remaining checks.</p>
        <details><summary>Earlier placebo dates and comparison areas</summary>
        <p>${s.placebos.map(t=>html(t.date)+" · "+(t.gap_pct==null?"withheld":signed(t.gap_pct))).join(" / ")}</p>
        <p>${s.comparison_areas.map(html).join(", ")}</p></details>
        ${link(s.source_url,"Event source · "+s.event_date)}`;
      $("ev-years").innerHTML=b.windows.filter(w=>w.id===s.id).map(w=>
        `<tr><td>${w.year}</td>${w.status==="scored"?`<td>${num(w.observed_count)}</td><td>${num(Math.round(w.expected_count))}</td><td>${signed(w.gap_pct)}</td>`:'<td colspan="3">Withheld</td>'}</tr>`).join("");
    };
    $("ev-study").onchange=update;
    update();
  }
  function render({view,onChange}={}){
    if(onChange)notify=onChange;
    if(view&&Object.hasOwn(groups,view)){
      if(data&&!loading)switchView(view);else current=view;
    }
    if(data&&!loading)return Promise.resolve();
    return loading??=(async()=>{
      $("panel-evaluation").innerHTML='<p role="status">Loading evaluation results…</p>';
      try{
        data=await Promise.all(["seasonal_benchmark","prospective_events_v4","coverage_audit"].map(async name=>{
          const r=await fetch("./data/"+name+".json",{cache:"no-cache"});
          if (!r.ok) throw new Error("Data unavailable");
          return r.json();
        }));
        mount();
      }catch(error){
        data=null;
        $("panel-evaluation").innerHTML='<div role="alert">Unable to load the evaluation. <button class="btn btn-outline" id="ev-retry">Try again</button></div>';
        $("ev-retry").onclick=()=>render();
        console.warn(error);
      }finally{loading=null;}
    })();
  }
  window.ObservatoryEvaluation={render,params:()=>data||loading?{view:current}:null};
})();
