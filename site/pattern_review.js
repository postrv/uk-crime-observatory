// Local public-data review. Pure calculations and exports use no browser storage.
(function (root) {
  "use strict";
  const fmt = n => Number.isFinite(n) ? n.toLocaleString("en-GB", {maximumFractionDigits: 2}) : "—";
  const mult = n => Number.isFinite(n) ? n.toFixed(2) + "×" : "—";
  const prob = n => Number.isFinite(n) ? n.toFixed(3) : "—";
  const range = a => a ? a.map(mult).join(" to ") : "withheld";
  const date = m => new Date(m+"-01T00:00Z").toLocaleDateString("en-GB", {timeZone:"UTC", month:"short", year:"numeric"});
  const formatForce = id => id.split("-").map(s=>s[0].toUpperCase()+s.slice(1)).join(" ");
  const label = key => key === "same" ? "Same month" : "Adjacent months";
  const escape = s => String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
  const checks = [
    "Confirm completeness, duplicates and changes in recording or patrol activity before reviewing incidents.",
    "Use authorised records to compare occurrence windows, locations, entry methods, targets and distinctive property. Keep confirmed links separate from hypotheses.",
    "Check how common each feature is among comparable reports. Record contradictions and seek independent corroboration before linking cases.",
    "For an event, verify its effective date independently. Check earlier trends, changes in footfall, enforcement, reporting and displacement into the comparison area."
  ];
  const limit = "Counts describe reports in an area. They cannot establish a common offender, the involvement of residents or who caused a change.";
  const flagContext = "In four city centres, 43 of 48 six-month samples and all 24 annual samples passed the 5% screen. These reports lack verified links. A small p-value alone cannot identify a series or set a review priority.";
  const period = w => w.from === w.to ? w.from : w.from + " / " + w.to;
  const contrasts = {seasonal:"Same months a year earlier", pretrend:"Earlier trend check", immediate:"Months either side"};
  const centre = (q) => Math.round(q.radius_km * 500);
  const valid = x => (typeof x === "number" || (typeof x === "string" && x.trim() !== "")) && Number.isFinite(+x);

  // Reuse only the reviewed intersection of territorial uploads and successful API months.
  function prepare({query, incidents, coverage, succeeded, source, audit, captured, engine, recurrence}) {
    const {months, category, lat, lng, radius_km} = query;
    const usable = new Set(coverage.included.filter(m => succeeded.includes(m)));
    const warnings = [...coverage.warnings];
    let transport = 0, unknown = 0;
    const included = incidents.filter(i => {
      if (!usable.has(i.month) || (category !== "all-crime" && category !== i.category)) return false;
      const type = String(i.location_type || "").toLowerCase();
      if (type === "btp") { transport++; return false; }
      if (type !== "force") unknown++;
      return true;
    });
    const rows = new Map(months.map(m => {
      const count = usable.has(m) ? 0 : null;
      return [m, {month:m, focus:count, comparison:count, unlocated:0}];
    }));
    for (const i of included) {
      const row = rows.get(i.month);
      const y = i.lat ?? i.location?.latitude, x = i.lng ?? i.location?.longitude;
      if (!valid(y) || !valid(x) || +y < 49 || +y > 62 || +x < -10 || +x > 3) {
        row.unlocated++;
        continue;
      }
      const distance = engine.haversineKm(lat, lng, +y, +x);
      if (!Number.isFinite(distance) || distance > radius_km + 0.01) row.unlocated++;
      else row[distance * 1000 <= centre(query) ? "focus" : "comparison"]++;
    }
    // An unknown location could have moved the contrast in either direction.
    const series = [...rows.values()];
    for (const row of series) if (row.unlocated) row.focus = row.comparison = null;
    if (series.some(r => r.unlocated)) warnings.push("Months with invalid or out-of-area coordinates are omitted from the area comparison.");
    if (unknown) warnings.push("Some records lack a provider label. Transport police coverage may vary.");
    if (category === "all-crime") warnings.push("The mix of categories, including anti-social behaviour, can change. Repeat with one category.");
    const missing = months.filter(m => !usable.has(m));
    const results = recurrence.review({incidents:included, months:months.filter(m=>usable.has(m))});
    if (!usable.size) results.reason="No usable months after the coverage checks.";
    return {source, captured, audit, category, radius:radius_km, focusMetres:centre(query), forces:coverage.forces,
      missing, transport, warnings, series, recurrence:results, study:null};
  }

  function brief(r) {
    const a = r.recurrence;
    const out = [
      "# Local pattern review", "",
      "Exploratory analysis of public Police.uk reports. " + limit, "",
      `- ${r.category} · ${r.forces.join(", ")} · ${r.series[0].month} to ${r.series.at(-1).month}`,
      `- ${r.source} · data snapshot ${r.captured} · upload audit ${r.audit || "unavailable"}`,
      `- Search radius ${r.radius} km (${r.radius === 1.609 ? "one-mile query" : "inscribed octagon"}). Inner circle ${r.focusMetres} m. Comparison covers the remainder. Centre omitted from this brief.`,
      `- Missing months for repeat analysis — ${r.missing.join(", ") || "none"}. Labelled transport police reports excluded — ${r.transport}.`,
      ...r.warnings.map(w => "- "+w), "", "## Repeated reports", "",
      `Reports used — ${a.used}. Other reports omitted by the test — ${a.excluded}.`,
    ];
    if (a.ok) {
      out.push(`Within each category, ${a.permutations} shuffles preserve monthly totals and totals at each anonymised street point. A report can belong to several pairs. One-sided Holm adjustment covers two tests within this search only.`, "", flagContext, "");
      for (const t of a.tests) out.push(`- ${label(t.key)} — ${fmt(t.observed)} pairs, ${fmt(t.expected)} expected, ${mult(t.ratio)}, p ${prob(t.p)}, adjusted p ${prob(t.adjusted)}. Omit-one point range ${range(t.leaveOneOut)}.`);
      if (a.windows.length) out.push("", "Largest positive contributions, selected after inspection. Individual windows are untested.", "",
        ...a.windows.map(w => `- ${w.category} · ${period(w)} · ${w.reports} contributing reports across ${w.sites} points · ${w.pairs} pairs vs ${fmt(w.expected)} expected.`));
    } else out.push(a.reason);
    if (r.study) {
      const s = r.study;
      out.push("", "## Event comparison", "", `Event month ${s.eventMonth} excluded. Ratios use month-stratified Mantel–Haenszel pooling. 1 means no differential change. Approximate 95% intervals assume independent counts and a common ratio. They can be too narrow.`);
      for (const [k,name] of Object.entries(contrasts)) {
        const v = s[k];
        out.push("", "### "+name, "",
          `- ${v.informative} informative of ${v.n} complete pairs. Matched ratio ${mult(v.ratio)}. Interval ${range(v.interval)}. Omit-one range ${range(v.leaveOneOut)}.`,
          `- Inner count ${fmt(v.focus.before)} → ${fmt(v.focus.after)} (${mult(v.focus.rateRatio)} per-day ratio). Outer count ${fmt(v.comparison.before)} → ${fmt(v.comparison.after)} (${mult(v.comparison.rateRatio)} per-day ratio).`,
          ...(v.informative ? ["- "+directionNote(v)] : []),
          "- Matched months — "+(v.pairs.map(p => p.before+" → "+p.after).join(", ")||"none"));
      }
      out.push("", ...s.warnings.map(w => "- "+w));
    }
    out.push("", "## Monthly reports", "", "| Month | Inner | Outer |", "|---|---:|---:|",
      ...r.series.map(m => `| ${m.month} | ${m.focus ?? "gap"} | ${m.comparison ?? "gap"} |`),
      "", "## Checks for the reviewing analyst", "", ...checks.map(c=>"- "+c), "",
      "Source — https://data.police.uk/about/ · Contains public sector information licensed under the Open Government Licence v3.0.");
    return out.join("\n") + "\n";
  }
  const csv = r => ["month,inner_reports,outer_reports,event_month",
    ...r.series.map(m => [m.month,m.focus,m.comparison,r.study ? Number(m.month===r.study.eventMonth) : ""].join(","))].join("\r\n")+"\r\n";


  function chart(r) {
    const selected = r.study?.eventMonth;
    const data = r.series.map(row => {
      const days = new Date(Date.UTC(+row.month.slice(0,4),+row.month.slice(-2),0)).getUTCDate();
      return {month:row.month, focus:row.focus==null?null:row.focus/days, comparison:row.comparison==null?null:row.comparison/days};
    });
    const top = Math.max(.1,Math.ceil(10*Math.max(...data.flatMap(m=>[m.focus,m.comparison])))/10);
    const step = 500/(data.length-1), x = i=>52+i*step, y = v=>162-136*v/top;
    const paths = ["focus","comparison"].map((k,j) => {
      const points = data.map((m,i) => m[k]==null ? "" : `<circle cx="${x(i)}" cy="${y(m[k])}" r="3.5"><title>${m.month} · ${j?"Outer":"Inner"} · ${fmt(m[k])} per day</title></circle>`);
      const line = data.map((m,i) => m[k]==null ? "" : (data[i-1]?.[k]==null ? "M" : "L")+x(i)+","+y(m[k])).join(" ");
      return `<g fill="${j?"#3f5ba1":"#007865"}"><path d="${line}" stroke="${j?"#3f5ba1":"#007865"}" stroke-width="2.5" ${j?'stroke-dasharray="6 4"':""} fill="none"/>${points.join("")}</g>`;
    });
    const ticks = new Set([0,Math.floor(data.length/3),Math.floor(data.length*2/3),data.length-1]);
    return `<svg class="pr-chart" viewBox="0 0 588 198" role="img" aria-label="Reports per day by month for inner and outer areas. Counts in the table below.">
      ${[0,top/2,top].map(v=>`<line x1="44" x2="561" y1="${y(v)}" y2="${y(v)}" stroke="#d5e2e5"/><text x="39" y="${y(v)+5}" text-anchor="end">${fmt(v)}</text>`).join("")}
      ${data.map((m,i) => `${m.focus==null ? `<rect x="${x(i)-8}" width="16" y="20" height="144" fill="#dce3e9"/><title>${m.month} unavailable</title>` : ""}
        ${m.month === selected ? `<path d="M${x(i)},18v149" stroke="#af5703" stroke-width="2" stroke-dasharray="3 3"/><text fill="#934608" x="${x(i)}" y="13" text-anchor="middle">Event</text>` : ""}
        ${ticks.has(i)?`<text x="${x(i)}" y="188" text-anchor="middle">${date(m.month).replace(" 20"," ’")}</text>`:""}`).join("")}
      ${paths.join("")}</svg>`;
  }

  function repeated(a) {
    if (!a.ok) return `<p class="pr-note">${escape(a.reason)}</p>`;
    return `<p>${fmt(a.used)} reports compared. How many pairs share a published street point and category after allowing for busy locations and busy months?</p>
    <table><thead><tr><th>Timing</th><th>Pairs</th><th>Expected</th><th>Adj. p</th></tr></thead><tbody>
    ${a.tests.map(t=>`<tr><th scope="row">${label(t.key)}</th><td>${fmt(t.observed)}</td><td>${fmt(t.expected)}</td><td>${prob(t.adjusted)}</td></tr>`).join("")}</tbody></table>
    <p class="pr-note">${flagContext}</p>
    <details><summary>Does one location drive the result?</summary>
    <p>Observed versus expected after removing each street point in turn. ${a.tests.map(t=>label(t.key)+" · "+range(t.leaveOneOut)).join(". ")}. These ranges describe sensitivity, not confidence intervals.</p></details>
    ${a.windows.length ? `<details class="pr-windows"><summary>Largest contributions by month</summary>
      <p>Largest excesses across at least three locations. These periods were selected after inspection and have no separate test.</p>
      <table><thead><tr><th>Month and points</th><th>Reports</th><th>Pairs</th><th>Expected</th></tr></thead><tbody>
      ${a.windows.map(w=>`<tr><th scope="row">${date(w.from)}${w.from===w.to?"":" – "+date(w.to)}<small>${w.sites} points · ${escape(w.category.replaceAll("-"," "))}</small></th>
        <td>${fmt(w.reports)}</td><td>${fmt(w.pairs)}</td><td>${fmt(w.expected)}</td></tr>`).join("")}</tbody></table></details>`:""}
      <p class="pr-fine">A report can form several pairs. ${a.permutations} shuffles preserve monthly and street totals within each category. The adjusted p-values account for two tests here. A small p-value indicates a departure from shuffled timing. Repeated searches can produce chance findings. ${a.excluded?fmt(a.excluded)+" reports omitted.":""}</p>`;
  }

  function directionNote(v) {
    const {higher, lower, equal} = v.directions;
    return `Relative change was higher in ${higher} month pairs, lower in ${lower} and equal in ${equal}.`;
  }

  function comparison(s) {
    if (!s) return "";
    const a=s.seasonal;
    const usable = a.ratio != null && !a.sparse;
    const interpret = usable ? `<b>${mult(a.ratio)} relative change</b> · approximate 95% interval ${range(a.interval)}.
      ${directionNote(a)} ${a.leaveOneOut?"Dropping one month pair at a time gives "+range(a.leaveOneOut)+".":"A single omission can make the comparison unavailable."}` :
      "There is too little information for a reliable year-on-year interval. Read the counts as descriptive.";
    const earlier = s.pretrend;
    const caution = earlier.interval && (earlier.interval[0]>1 || earlier.interval[1]<1);
    return `<p class="pr-note">${interpret} ${caution?"The earlier comparison also suggests a difference between areas.":""}</p>
      ${a.n ? `<div class="pr-counts">
        ${[["Inner",a.focus],["Outer",a.comparison]].map(([name,m])=>`<div>${name} · year on year
          <strong>${fmt(m.before)} → ${fmt(m.after)}</strong>${mult(m.rateRatio)} daily ratio</div>`).join("")}
      </div>` : ""}
      <table><thead><tr><th>Comparison</th><th>Pairs used</th><th>Relative change</th></tr></thead><tbody>
      ${Object.entries(contrasts).map(([k,name])=>`<tr><th scope="row">${name}</th><td>${s[k].informative} / ${s[k].n+s[k].omitted.length}</td><td>${mult(s[k].ratio)}${s[k].sparse && s[k].ratio!=null?"*":""}</td></tr>`).join("")}</tbody></table>
      <p>1× means equal proportional change. Above 1× means the inner area increased relative to the outer area. The event month is excluded. Repeated reports can make intervals too narrow. ${Object.keys(contrasts).some(k=>s[k].sparse && s[k].ratio!=null)?"* Sparse, descriptive only.":""}</p>
      <details><summary>Counts, matched months and uncertainty</summary>
        ${Object.entries(contrasts).map(([k,name])=>{
          const v=s[k];
          return `<p><b>${name}</b><br>${v.pairs.map(p=>p.before+" → "+p.after).join(" · ")||"No complete months"}</p>${v.n ? `<p>Inner ${fmt(v.focus.before)} → ${fmt(v.focus.after)} (${mult(v.focus.rateRatio)} daily). Outer ${fmt(v.comparison.before)} → ${fmt(v.comparison.after)} (${mult(v.comparison.rateRatio)} daily). Approximate 95% interval for relative change ${range(v.interval)}.</p>` : ""}`;
        }).join("")}
        <p>${s.warnings.map(escape).join(" ")}</p>
        <p>Matched estimates use Mantel–Haenszel weighting. The interval assumes independent counts and one common relative change. Repeated reports or correlated months can make it too narrow.</p>
      </details>`;
  }

  function trends(r) {
    const rows=r.series;
    return `<div class="pr-legend"><b>Reports per day</b><span>Inner · ${r.focusMetres} m</span><span>Outer · remainder</span></div>
      ${chart(r)}
      <details class="pr-data"><summary>Monthly counts · ${rows.filter(m=>m.focus!=null).length} of ${rows.length} available</summary>
        <table><thead><tr><th>Month</th><th>Inner</th><th>Outer</th></tr></thead><tbody>
          ${rows.map(m=>`<tr><th scope="row">${m.month}${m.month===r.study?.eventMonth?" · event":""}</th><td>${fmt(m.focus)}</td><td>${fmt(m.comparison)}</td></tr>`).join("")}</tbody></table>
      </details>
      <div class="pr-select"><label for="review-date">Event month</label><select id="review-date">
      <option value="">Choose a known date</option>
      ${rows.slice(1,-1).map(m=>`<option value="${m.month}" ${r.study?.eventMonth===m.month?"selected":""}>${date(m.month)}</option>`).join("")}</select></div>
      ${r.study ? comparison(r.study) : `<p>Use an independently verified month, such as the start of a patrol change or a closure. Avoid choosing a date to fit a spike. ${rows.length<18&&r.category!=="all-crime"?"Load two years for seasonal comparisons.":""}</p>`}
      <p class="pr-fine">The areas differ in size. Compare how each changes over time. Footfall, reporting, patrols and displacement can affect both areas. Counts do not measure risk per resident.</p>`;
  }


  function buildExtendedHealth(health, historical, engine) {
    const h = health?.police_uk;
    const pm = historical?.police_uk_monthly;
    if (!h || !Array.isArray(h.months) || !Array.isArray(h.force_rows) || !pm || !Array.isArray(pm.months) || !pm.forces_all_crime) {
      return health;
    }
    const existingSet = new Set(h.months);
    // Preserve partial uploads in the archive for inspection. They can look
    // like a large decrease, so exclude them from extended local comparisons.
    const partial = new Set((pm.coverage?.partial_upload_warnings || [])
      .map(w => w.force_id + "/" + w.month));
    const mergedMonths = [...new Set([...pm.months.filter(m => m <= h.latest_month), ...h.months])].sort();
    const monthIndex = new Map(pm.months.map((m, idx) => [m, idx]));
    const forceRows = h.force_rows.map(row => {
      const byMonth = { ...(row.by_month || {}) };
      const norm = engine.normalizeForceRecord ? engine.normalizeForceRecord(row.id) : null;
      const hoName = norm?.home_office_name || row.name;
      const series = pm.forces_all_crime[hoName] || pm.forces_all_crime[row.name] || null;
      for (const m of mergedMonths) {
        if (existingSet.has(m)) continue;
        if (partial.has(row.id + "/" + m)) {
          byMonth[m] = { s: "partial", d: null };
          continue;
        }
        const idx = monthIndex.get(m);
        if (series && idx != null) {
          const v = series[idx];
          byMonth[m] = { s: (typeof v === "number" && Number.isFinite(v) && v > 0) ? "available" : "missing", d: null };
        }
      }
      return { ...row, by_month: byMonth };
    });
    return {
      ...health,
      police_uk: {
        ...h,
        months: mergedMonths,
        months_audited: mergedMonths.length,
        force_rows: forceRows,
      },
    };
  }

  // The longer sample is a separate live query. Never splice new reports into
  // a frozen example or substitute a different category where a request failed.
  function create({dossier, incidents, snapshot, health, historical, getHistorical, boundaries, download, onUpdate}) {
    const engine=root.UKCrimeInterrogator;
    const q=dossier.query;
    const area = (query,h) => root.AreaCoverage.check({query,health:h,engine,boundaries,
      neighbourhood:dossier.neighbourhood,forceId:dossier.data_health_gate.force_id});
    const base = prepare({query:q, incidents, coverage:dossier.coverage.area || area(q,health),
      succeeded:dossier.coverage.included_months, source:snapshot?"Saved example":"Police.uk search",
      audit:dossier.coverage.audited_at,captured:dossier.generated_at_utc,engine,recurrence:root.Recurrence});
    let host, request=null, requestTarget=null, selected="", message="", longer=null, longer36=null, histData=historical||null, current=base;
    const find = id=>host.querySelector("#"+id);
    function repaint() {
      const r=current;
      r.study = selected && r.series.some(m=>m.month===selected)
        ? root.EventStudy.analyse({series:r.series,eventMonth:selected}) : null;
      onUpdate(r);
      const long = r===longer;
      const long36 = r===longer36;
      const isExtended = long || long36;
      const open = new Set([...host.querySelectorAll("details[open]")].map(d=>d.querySelector("summary").textContent));
      const preserve = host.dataset.period===String(r.series.length);
      host.dataset.period=String(r.series.length);
      host.innerHTML = `<div class="pr-header"><div><p class="section-kicker">${escape(q.category_label)} · ${escape(r.source)}</p>
        <h3>Local pattern review</h3><p>${date(r.series[0].month)} – ${date(r.series.at(-1).month)} · ${escape(r.forces.map(formatForce).join(", "))} · ${r.radius===1.609?"1 mile":fmt(r.radius*1000)+" m"}</p></div>
        <div class="pr-actions">
        ${q.category!=="all-crime"?`<button class="btn btn-primary" id="review-extend" type="button" ${request&&requestTarget!==24?"disabled":""}>${request&&requestTarget===24?"Cancel load":long?"Back to original period":longer?"Show 24 months":"Load 24 months"}</button>
        <button class="btn btn-outline" id="review-extend-36" type="button" ${request&&requestTarget!==36?"disabled":""}>${request&&requestTarget===36?"Cancel load":long36?"Back to original period":longer36?"Show 36 months":"Load 36 months"}</button>`:""}
        <button class="btn btn-outline" id="review-brief" type="button">Download review brief</button>
        <button class="btn btn-outline" id="review-csv" type="button">Monthly CSV</button></div></div>
        <p class="pr-meta">${isExtended?"This separate Police.uk query changes only this review. The map and other panels retain the original period.":
          q.category==="all-crime"?"Choose one street category to load a 24- or 36-month series.":
          "Loading 24 or 36 months sends the search area and selected category to Police.uk. Only this panel changes."}
          The brief omits the centre and record identifiers.</p>
        <p id="review-progress" role="status" ${!message?"hidden":""}>${escape(message)}</p>
        ${r.warnings.length||r.missing.length||r.transport?`<p class="pr-message">${r.warnings.map(escape).join(" ")} ${r.transport?fmt(r.transport)+" transport police reports excluded.":""} ${r.missing.length?"Excluded months · "+r.missing.join(", "):""}</p>`:""}
        <div class="pr-columns">
          <section><h4>Do reports repeat unusually often?</h4>${repeated(r.recurrence)}</section>
          <section><h4>What changed around an event?</h4><div id="review-trend">${trends(r)}</div></section>
        </div>
        <footer><p>${limit}</p><details><summary>How to review possible links</summary>
        <ol>${checks.map(c=>" <li>"+c+"</li>").join("")}</ol><a href="/about/#patterns">Methods and assumptions ↗</a></details></footer>`;
      if (preserve) for (const el of host.querySelectorAll("details")) el.open=open.has(el.querySelector("summary").textContent);
      find("review-date").onchange = e => {
        selected=e.target.value;
        repaint();
        find("review-date").focus({preventScroll:true});
      };
      async function handleExtend(spanMonths) {
        if (request) { cancel(); return; }
        const cached = spanMonths === 36 ? longer36 : longer;
        const isCurrent = spanMonths === 36 ? long36 : long;
        if (cached) {
          current = isCurrent ? base : cached;
          message = "";
          if (!current.series.slice(1, -1).some(m => m.month === selected)) selected = "";
          repaint();
          return;
        }
        let auditHealth = health;
        if (spanMonths > 24) {
          if (!histData && typeof getHistorical === "function") {
            try { histData = await getHistorical(); } catch (_e) { histData = null; }
          }
          auditHealth = buildExtendedHealth(health, histData, engine);
        }
        const query = { ...q, months: engine.generateMonthRange(q.target_month, spanMonths) };
        const coverage = area(query, auditHealth);
        if (!coverage.included.length) {
          message = "No verified months for this area. " + coverage.warnings.join(" ");
          repaint();
          return;
        }
        const controller = request = new AbortController();
        requestTarget = spanMonths;
        message = `Loading a fresh ${spanMonths}-month Police.uk series…`;
        repaint();
        try {
          const result = await engine.fetchLocalCrimeWindow({
            lat: q.lat, lng: q.lng, category: q.category, months: coverage.included,
            radiusKm: q.radius_km === 1.609 ? null : q.radius_km, includeAllCrime: false, includeNeighbourhood: false,
            maxConcurrent: 2, spacingMs: spanMonths > 24 ? 240 : 300,
            signal: controller.signal, onProgress: ({ completed, total }) => {
              if (controller.signal.aborted) return;
              message = `Checking ${completed} of ${total} audited months…`;
              const prog = find("review-progress");
              if (prog) prog.textContent = message;
            }
          });
          if (controller.signal.aborted) return;
          if (!result.succeeded_months.length) throw Error("No usable responses. Try a smaller search area or retry later.");
          const built = prepare({
            query, coverage, incidents: result.target_incidents, succeeded: result.succeeded_months,
            source: spanMonths > 24 ? "Police.uk 36m history" : "Police.uk history",
            captured: result.fetched_at_utc, audit: auditHealth.police_uk.checked_at, engine, recurrence: root.Recurrence
          });
          if (spanMonths === 36) longer36 = built;
          else longer = built;
          current = built;
          message = "";
        } catch (error) {
          if (!controller.signal.aborted) message = "History could not be loaded. " + error.message;
        } finally {
          if (request === controller) { request = null; requestTarget = null; repaint(); }
        }
      }
      const button = find("review-extend");
      if (button) button.onclick = () => handleExtend(24);
      const button36 = find("review-extend-36");
      if (button36) button36.onclick = () => handleExtend(36);
      const stem = "pattern-review-"+q.category+"-"+r.series.length+"m-"+q.target_month;
      find("review-brief").onclick=()=>download(brief(r),stem+".md","text/markdown");
      find("review-csv").onclick=()=>download(csv(r),stem+".csv","text/csv");
    }
    function cancel() {
      if(!request)return;
      request.abort();
      request=null;
      requestTarget=null;
      message="Load cancelled. Previous results retained.";
      if(host?.isConnected)repaint();
    }
    return {cancel,mount(element){host=element;repaint();}};
  }
  const api = {prepare, brief, csv, create, buildExtendedHealth};
  root.PatternReview = api;
  if (typeof module === "object" && module.exports) module.exports = api;
})(globalThis);
