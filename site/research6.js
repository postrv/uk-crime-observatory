/* All inputs are aggregate local release data. No user or location input. */
(() => {
  "use strict";
  const root = document.getElementById("research6");
  if (!root) return;
  const $ = id => root.querySelector("#r6-" + id);
  const pick = id => $(id).value;
  const num = (x, places = 0) => x == null ? "—" : Number(x).toLocaleString("en-GB", {
    minimumFractionDigits: places, maximumFractionDigits: places
  });
  const pct = (x, places = 1) => x == null ? "—" : num(x, places) + "%";
  const pctOf = (x, n) => pct(100 * x / n);
  const esc = x => String(x).replace(/[&<>"']/g, m => ({
    "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"
  })[m]);
  const label = s => s.replaceAll("-", " ").replace(/^./, x => x.toUpperCase());
  const select = (id, title, list, val) => `<label>${esc(title)}
    <select id="r6-${id}">${list.map(([v,t]) =>
      `<option value="${esc(v)}"${String(val)===String(v)?" selected":""}>${esc(t)}</option>`).join("")}
    </select></label>`;
  const table = (title, head, rows) => `<div class="r6-scroll" tabindex="0" role="region" aria-label="${esc(title)}">
    <table><caption>${esc(title)}</caption><thead><tr>${head.map(h=>`<th scope="col">${esc(h)}</th>`).join("")}</tr></thead>
    <tbody>${rows.map(row=>`<tr><th scope="row">${esc(row[0])}</th>${row.slice(1).map(v=>`<td>${esc(v)}</td>`).join("")}</tr>`).join("")}</tbody></table>
    </div>`;
  const metric = (tag, number, message, caveat) => `<aside class="r6-hero">
    <span>${esc(tag)}</span><strong>${esc(number)}</strong><p>${esc(message)}</p><small>${esc(caveat)}</small></aside>`;
  const bars = rows => `<div class="r6-bars">${rows.map(([name,value,tone]) =>
    `<div><span>${esc(name)}</span><span class="r6-track" aria-hidden="true"><i class="r6-${tone || 'teal'}"
    style="width:${Math.max(0,Math.min(100,Number(value)))}%"></i></span><b>${pct(value,2)}</b></div>`).join("")}</div>`;
  const card = (title, content) => `<article><h3>${esc(title)}</h3>${content}</article>`;
  const pair = (a,b) => `<div class="r6-pair">${a}${b}</div>`;
  const hint = content => `<p class="r6-hint">${esc(content)}</p>`;
  const detail = (title,body) => `<details><summary>${esc(title)}</summary>${body}</details>`;
  const words = {seasonal:"Seasonal",pooled:"Partially pooled",adaptive:"Recent level + dispersion"};
  const rules = {chronological:"Recent month first", distance:"Distance then month",
    frequency:"Rarer point breaks ties",displaced:"Query moved one point",restricted:"Restricted shortlist"};
  const ruleKeys = Object.keys(rules);
  const lagLabel = ["Incident month released","One month behind","Two months behind"];
  let data;

  function searchView() {
    const d = data.query[pick("visibility")], size = pick("size"), lag = pick("lag"), k = pick("budget");
    const rows = d.immediate[size], r = rows[lag], n = r.attempts;
    const b = r.by_budget[k], rates = b.pct, control = d.immediate["1"][lag];
    const individual = size==="1";
    const intro = individual
      ? "A single incident has no other planted report to find. How often might the system still suggest something?"
      : "How many searches found another planted report?";
    const text = individual
      ? `Even when there was no companion report, the restricted rule suggested something in ${num(r.restricted_issued)} of ${num(n)} searches.`
      : `Only ${num(r.visible)} of ${num(n)} searches had another planted report in the published window. The other ${num(n-r.visible)} could never find one.`;
    const hero = individual ? metric("Singleton test",pctOf(r.restricted_issued,n),text,
            "Real background reports have unknown relationships. A suggestion alone is weak evidence.")
        : metric("Within reach",pctOf(r.visible,n),text,
            "These planted series are clustered by design. Real detection rates remain unknown.");
    const fig = individual
      ? bars([["Any public candidate",100*r.any_candidates/n,"grey"],["Restricted suggestions",100*r.restricted_issued/n]])
      : bars(ruleKeys.map(id=>[rules[id],rates[id],id==="chronological"?"grey":id==="restricted"?"ochre":"teal"]));
    const narrative = individual
      ? "The restriction keeps only reports within 150 m at a point seen no more than twice during the preceding 18 months."
      : `Distance ranking recovered a companion in ${pct(rates.distance)} of all attempts. A stricter rule opened ${num(b.restricted_opened)} reports instead of ${num(b.opened)} and recovered one in ${pct(rates.restricted)} of attempts.`;
    const limit = `In the matching single-incident test, the restricted rule still suggested something ${pctOf(control.restricted_issued,n)} of the time. A visitor could be looking at an unrelated report.`;
    const panel = pair(card(intro,`<p>${esc(narrative)}</p>${fig}${hint(individual?"All reported percentages describe the simulation.":limit)}`),hero);
    const columns = ["Latest release", "Companion available", "Distance recovery", "Restricted recovery", "No suggestion under restriction"];
    const timing = [2,1,0].map(i => {
      const x = rows[i], y = x.by_budget[k].pct;
      return [lagLabel[i],pctOf(x.visible,x.attempts),pct(y.distance),pct(y.restricted),pctOf(x.attempts-x.restricted_issued,x.attempts)];
    });
    const retrospective = d.retrospective;
    const extra = size==="8" ? detail("Location differences and a retrospective comparison",`
      <p>These checks use a fixed limit of three openings. Excluding each area in turn, distance recovery ranged from ${r.leave_one_area_out.map(x=>pct(x)).join(" to ")}.</p>
      ${table("Three reports opened per query at most",["Area","Queries","Available","Distance recovery"],
        Object.entries(r.by_area).map(([name,x])=>[name,num(x.attempts),pctOf(x.visible,x.attempts),pct(x.by_budget["3"].pct.distance)]))}
      <p>Choosing the last visible member after the series has finished makes the task easier. That retrospective experiment recovered another report within three openings in ${pct(retrospective.by_budget["3"].methods.distance.pct_of_all)} of ${num(retrospective.planned)} planned series. ${num(retrospective.zero_retained)} had no query and ${num(retrospective.one_retained)} had a query with no companion. Both count as misses.</p>`) : "";
    return panel + card("Why it can help to check again",`
      <p>Each row changes the latest available month. The three-month search window ends there. Reports from the incident month can include events later that same month.</p>
      ${table("All simulated searches at the selected review limit",columns,timing)}
      ${extra}${detail("What was tested?",`<p>The visitor supplies one incident, whether or not it is public yet. We exclude that incident and search the same category in six selected areas, using burglary and vehicle crime. A rival series competes for attention. The test averages every possible ordering of equal scores.</p>
      <p>Public reports remain unlabelled. Only other planted members count as hits. The restriction requires a point within 150 m with at most two historical reports over the preceding 18 months. The shifted query moves to the nearest other historical point within 450 m. The assumed publication delays are illustrative.</p>`)}
    `);
  }

  function forecastView() {
    const d = data.rolling, year = pick("year"), group = pick("group"), scenario = pick("change"), model = pick("model");
    const period = year==="all"?d.overall:d.years[year];
    const sample = group==="all"?period:(period.volumes[group] || period.categories[group]);
    const selected = sample.methods[model];
    const increase = scenario==="rise", direction = increase?"increase":"decrease";
    const right = selected[scenario+"_correct_pct"], opposite = selected[scenario+"_opposite_pct"];
    const extra = selected[scenario+"_additional_pct"], release = selected.delay_extra_pct;
    const coverage = sample.candidates ?
      `${num(sample.evaluated)} of ${num(sample.candidates)} possible district–offence years were complete. ${num(sample.eligible-sample.evaluated)} passed training checks but lacked complete follow-up.` :
      `${num(sample.evaluated)} of ${num(period.evaluated)} complete district–offence years fell in this volume group.`;
    const headline = metric("First alert in the right direction",pct(right),
      `Of every 100 simulated 30% ${direction}s, about ${num(right)} triggered a first alert in the right direction and ${num(100-right-opposite)} went unflagged.`,
      `Only ${pct(extra)} of all trials had a correct direction that was absent from the unchanged run.`);
    const chart = card("Would a sustained change be visible?",`
      <p>${esc(coverage)} ${num(sample.districts)} districts in ${num(sample.forces)} primary forces contributed.</p>
      ${bars([["Right direction",right],["Opposite direction",opposite,"ochre"],["No alert",100-right-opposite,"grey"]])}
      ${hint(`A one-month reporting delay alone introduced alerts in ${pct(release)} of comparisons in a separate test. Check recording changes before interpreting an alert.`)}`);
    const rows = Object.entries(words).map(([id, name])=>{
      const m = sample.methods[id];
      return [name,num(m.mae,2),pct(m.coverage_pct),num(m.width,1),num(m.interval_score,2),pct(m.flags_pct),pct(m[scenario+"_correct_pct"])];
    });
    const error = selected.coverage_pct-90;
    const coverageText = `The ${words[model].toLowerCase()} forecast’s nominal 90% range covered ${pct(selected.coverage_pct,2)} of actual monthly counts, ${Math.abs(error)<.005?"on target":num(Math.abs(error),2)+" percentage points "+(error>0?"above":"below")+" target"}. Historic flags include real changes.`;
    return pair(chart,headline) + card("Are more alerts a fair trade?",`
      <p>${esc(coverageText)} The interval score rewards narrow ranges and penalises misses. Lower scores and smaller errors are better.</p>
      ${table("Same complete district–offence years",["Forecast","Mean absolute error","90% coverage","Mean width","Interval score","Historic flags","Correct "+direction],rows)}
      ${detail("How the test works",`<p>Forecasts use 30 months of history and a previous calendar of held-out observations for calibration. Assessment forces are excluded from choosing peers and fitting alert thresholds for their own assessment. A distinct forecast is fitted at each annual origin.</p>
      <p>The simulated change begins in month four and lasts nine months. The first alert uses a rolling three-month total. A district is in the low-volume group when it averaged fewer than 20 reports per month during training. Missing district cells cannot be distinguished from unreported zeroes.</p>`)}
      ${detail("Equal review workload and uncertainty across all years",workloadView(d))}
    `);
  }

  function workloadView(d) {
    const w=d.fixed_workload, interval=d.paired.comparisons.adaptive_minus_pooled.mae;
    return `<p>This separate test always covers all categories and years. Each of ${w.draws} repetitions gives each method ${num(w.reviews_per_draw)} reviews, about 10% of available rows. We plant ${w.additions_per_direction_per_draw} increases and as many decreases. Rows left unchanged may have genuine historical changes.</p>
      ${table("How each method spent its review budget", ["Forecast","Correct direction","Wrong direction","Unchanged rows","Increases found","Decreases found"],
        Object.entries(words).map(([id,name])=>{
          const x=w.methods[id]; return [name,...[x.correct_pct,x.wrong_pct,x.unchanged_pct,x.rise_recall_pct,x.fall_recall_pct].map(a=>pct(a))];
        }))}
      <p>Across the full panel, the new forecast changed mean absolute error by ${num(interval.average,2)} reports a month compared with pooling. The middle 95% of ${num(d.paired.draws)} resamples of entire primary forces ranged from ${num(interval.low,2)} to ${num(interval.high,2)}. Shared events and overlapping training data limit the inference.</p>`;
  }


  function scanView() {
    const y=pick("scanYear"), d=data.rolling.years[y], sim=d.simultaneous[pick("block")];
    const test=data.sensitivity.cases;
    return pair(card("How many districts would we flag?",`
      <p>In the year ending October ${y}, reviewing every eligible offence separately flagged ${num(d.any_flags)} of ${num(d.district_years)} districts at least once. Accounting for the number of opportunities to see an unusual value flagged ${num(d.any_scan_flags)}.</p>
      ${bars([["Across offences",d.any_flags_pct,"grey"],["Adjusted scan",d.any_scan_flags_pct]])}
      ${hint("Both figures use actual historical records. We cannot tell from these results which changes merited investigation.")}`),
      metric("Shared timing simulation",pct(sim.any.pct),
        `of simulated districts triggered at least one alert when all eligible offences were checked separately. The adjusted scan flagged ${pct(sim.scan.pct)}.`,
        sim.enumerated ? `All ${sim.draws} possible block paths are included. The available historical paths are limited.` :
          `${num(sim.draws)} draws. Monte Carlo standard error for at least one alert was ${num(sim.any.mc_se_pp,2)} percentage points.`)) +
      card("When neighbouring months move together",`
       <p>We replay months from the same season across districts and offences together, holding forecasts fixed. Longer blocks preserve more short-term dependence. No step change was added.</p>
       ${table("Simultaneous replay for the selected year",["Months together","Paths","One offence-year","Any offence in district","Adjusted district scan"],
         ["1","3","6"].map(k=>{const r=d.simultaneous[k];return [k,num(r.draws),pct(r.single.pct,2),pct(r.any.pct,2),pct(r.scan.pct,2)];}))}
       ${detail("How this differs from the original release",`<p>The earlier two-period benchmark fitted each simulated history again, independently sampling dates for each district and offence. With eight draws per row, keeping six months together instead of one changed alerts per 100 district–offence years from ${num(test.original.all.null_per_100,2)} to ${num(test.aligned_six.all.null_per_100,2)}. These are different simulations and neither measures the real false alarm rate.</p>
       <p>Swapping which forces were tested in each period moved historical flags from ${num(test.original.all.historical_per_100,2)} to ${num(test.reversed_primary_force_assignment.all.historical_per_100,2)} per 100. The new test assesses both sets of forces each year and calibrates a district maximum over eligible offences using the other forces’ earlier observations.</p>`)}
      `);
  }

  function recordView() {
    const d=data.fields, f=d.by_category[pick("offence")], shared=f.sharing_fields_with_distinct_id;
    const r=data.query.revisit, t=r.totals;
    return pair(card("Can we distinguish these records?",`
      <p>${num(shared)} of ${num(f.both)} mapped records shared a provider, month, category, published coordinates and location text with a different public ID. Another ${num(f.total-f.both)} records lacked coordinates.</p>
      ${bars([["Shared details",100*shared/f.both,"ochre"],["No other ID",100*(1-shared/f.both),"grey"]])}
      ${hint("A shared map point can represent different days and different places. A different public ID does not establish that two events are related.")}`),
      metric("Identical public details",pctOf(shared,f.both),
        `Among all ${num(f.total)} records in this selection, ${num(f.nonempty_context)} included description text in the public Context field.`,
        `October 2026 archive · ${d.providers} reporting providers. Anti-social behaviour is excluded. Four feeds were absent.`))+
      card("What changes when we look again?",`
        <p>In a separate six-area study, ${num(t.new_at_place)} of ${num(t.places)} previous place–month observations had another report at the same public point under the same category in the next release. Only burglary and vehicle crime are covered here. Each point can count again in later months.</p>
        ${detail("See the successive archive checks",table("Public points in the earlier month",["From","To","Earlier points","Seen again","Earlier count revised","Withheld panels"],
           r.by_release.map(x=>[x.from_month,x.to_month,num(x.places),num(x.new_at_place),num(x.prior_revised),x.withheld])))}
        ${detail("Source quality",`<p>Across the entire archive month, ${num(d.repeated_ids)} IDs occurred more than once. For ${num(d.multiple_patterns)}, the category or published location differed. The comparison above counts rows sharing details with a different ID. These are counts of published rows. No internal case numbers are supplied.</p>
        <p>Source · <a href="https://data.police.uk/data/archive/">Police.uk archive</a>, October 2026. The revisit check uses twelve archive snapshots from November 2025 to October 2026.</p>`)}
      `);
  }

  const years = () => Object.keys(data.rolling.years).sort().reverse().map(y=>[y,"Year ending Oct "+y]);
  const views = {
    query:{
      label:"Finding reports",
      description:"Try a fictional search against historic public backgrounds. Change what gets published and how many reports someone can read.",
      controls:()=>select("size","Incidents in series",[[1,"One isolated incident"],[2,"Two incidents"],[4,"Four incidents"],[8,"Eight incidents"]],8)+
        select("visibility","Planted reports visible",[["primary","80% chance each"],["thin","20% chance each"]],"primary")+
        select("lag","Latest release",lagLabel.map((t,i)=>[i,t]),2)+
        select("budget","Review limit",[[1,"One report"],[3,"Three reports"],[5,"Five reports"]],3),
      draw:searchView
    },
    forecast:{
      label:"Trend detection",
      description:"Compare a seasonal forecast, a model borrowing information from similar districts and an experimental update for recent levels and variable counts.",
      controls:()=>select("year","Assessment period",[["all","Five years combined"],...years()],"all")+
        select("group","Volume or recorded offence",[["all","All eligible rows"],["sparse","Under 20 per month"],["regular","20 or more per month"],
          ...Object.keys(data.rolling.overall.categories).map(k=>[k,label(k)])],"all")+
        select("change","Nine-month change",[["rise","30% increase"],["fall","30% decrease"]],"fall")+
        select("model","Forecast",Object.entries(words),"pooled"),
      draw:forecastView
    },
    scan:{
      label:"Multiple alerts",
      description:"Exploratory only. Even after adjustment, 266 of 1,360 historical district-years were flagged. The frequency includes genuine changes and cannot measure false alarms.",
      controls:()=>select("scanYear","Assessment period",years(),"2026")+
        select("block","Months kept together",[[1,"One month"],[3,"Three months"],[6,"Six months"]],6),
      draw:scanView
    },
    records:{
      label:"Identical records",
      description:"See how often the public fields used to compare reports repeat across different record IDs.",
      controls:()=>select("offence","Recorded offence",Object.entries(data.fields.by_category).filter(([k,r])=>k!=="All rows"&&r.both)
        .map(([k])=>[k,k==="Excluding ASB"?"All except anti-social behaviour":k]),"Shoplifting"),
      draw:recordView
    }
  };

  let current="query", started=null, notify=()=>{};
  function render(page) {
    current=page;
    const view=views[page];
    for(const b of root.querySelectorAll("[data-r6-view]")) b.setAttribute("aria-pressed",String(b.dataset.r6View===page));
    $("intro").textContent=view.description;
    $("controls").innerHTML=view.controls();
    const redraw=()=>{ $("output").innerHTML=view.draw(); };
    $("controls").onchange=redraw;
    redraw();
  }

  async function load(){
    root.innerHTML='<p role="status">Loading the research results…</p>';
    try {
      const response=await fetch("./data/research6.json");
      if (!response.ok) throw Error("Unavailable");
      data=await response.json();
      if(data.schema!=="research-6.0") throw Error("Unexpected version");
      root.innerHTML=`<div class="r6-top"><div><span class="r6-tag">Research · public evidence</span>
        <h2>How reliable are these signals?</h2></div>
        <div class="r6-links"><a href="/accommodation/">Accommodation study</a><a href="/evidence/">Matching tests</a><a href="/sources/">Appeals index</a><a href="https://github.com/postrv/uk-crime-observatory/blob/main/docs/RESEARCH6.md">Methods</a>
        <a href="./data/research6.json" download>Results JSON ↓</a></div></div>
        <div class="r6-nav" role="group" aria-label="Choose a research question">${Object.entries(views).map(([key,view])=>
          `<button data-r6-view="${key}" type="button">${view.label}</button>`).join("")}</div>
        <p id="r6-intro"></p><div id="r6-controls"></div>
        <div id="r6-output" aria-live="polite" aria-atomic="true"></div>
        <p class="r6-foot">Source · Police.uk aggregate data under the Open Government Licence v3.0. These tests cannot identify an offender or establish a connection between real cases.</p>`;
      for (const b of root.querySelectorAll("[data-r6-view]")) b.onclick=()=>{render(b.dataset.r6View);notify();};
      render(Object.hasOwn(views,current)?current:"query");
    } catch {
      root.innerHTML='<p role="alert">Research results are unavailable. <button type="button" id="r6-retry">Try again</button></p>';
      data=null;started=null;
      $("retry").onclick=()=>{started=load();};
    }
  }
  window.ObservatoryResearch={
    open({view,onChange}={}){
      if(onChange)notify=onChange;
      if(!started){if(view)current=view;started=load();return started;}
      return started.then(()=>{if(data&&view&&Object.hasOwn(views,view)&&view!==current)render(view);});
    },
    params:()=>started?{view:current}:null
  };
})();
