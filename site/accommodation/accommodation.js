/* Pooled results of the accommodation study. The data hold no individual areas. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const esc = (v) => String(v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const int = (n) => Number(n).toLocaleString("en-GB");
  // Round halves away from zero without binary artefacts.
  const abs = (v, d) => (Math.round(Math.abs(v) * 10 ** d + 1e-9) / 10 ** d).toFixed(d);
  const num = (v, d = 1) => (v < 0 && Number(abs(v, d)) ? "−" : "") + abs(v, d);
  const pct = (v, d = 1) => (v > 0 && Number(abs(v, d)) ? "+" : "") + num(v, d) + "%";
  const range = (e) => `${num(e.low)} to ${num(e.high)}`;
  const p = (v) => (v < 0.001 ? "<0.001" : v.toFixed(3));
  const month = (q) => new Date(q + "-01T00:00Z").toLocaleDateString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" });
  const NAMES = { hotel: "Hotels", dispersal: "Dispersal housing" };
  const READING = { none: "No clear association", consistent: "Consistent association", fragile: "Fragile association" };
  const WORDS = ["None", "One", "Two", "Three", "Four", "Five", "Six"];

  function scale(effects) {
    const lo = Math.min(0, ...effects.map((e) => e.low)), hi = Math.max(0, ...effects.map((e) => e.high));
    const step = [1, 2, 5, 10, 20, 50].find((s) => (hi - lo) / s <= 7) || 100;
    const min = Math.floor(lo / step) * step, max = Math.ceil(hi / step) * step;
    const ticks = [];
    for (let t = min; t <= max; t += step) ticks.push(t);
    return { ticks, at: (v) => (100 * (v - min)) / (max - min) };
  }

  // rows: [{label, series:[{name, cls, e}]}]
  function forest(host, rows) {
    const { ticks, at } = scale(rows.flatMap((r) => r.series.map((s) => s.e)));
    const grid = ticks.map((t) => `<span class="${t ? "tick" : "zero"}" data-x="${at(t)}"></span>`).join("");
    host.innerHTML = rows.map((r) => `<div class="row"><div class="label">${esc(r.label)}</div>
      <div class="track" aria-hidden="true">${grid}${r.series.map((s, i) =>
        `<div class="est ${s.cls}" data-y="${(100 * (i + 0.5)) / r.series.length}"><i data-x="${at(s.e.low)}" data-w="${at(s.e.high) - at(s.e.low)}"></i><b data-x="${at(s.e.estimate)}"></b></div>`).join("")}</div>
      <div class="vals">${r.series.map((s) => `<div class="${s.cls}"><span class="sr">${esc(s.name)}: </span><strong>${pct(s.e.estimate)}</strong> <span class="sr">95% interval </span>${range(s.e)}</div>`).join("")}</div></div>`).join("") +
      `<div class="row scale" aria-hidden="true"><div></div><div class="track">${ticks.map((t) => `<span data-x="${at(t)}">${t ? pct(t, 0) : "0"}</span>`).join("")}</div><div></div></div>`;
    for (const el of host.querySelectorAll("[data-x]")) el.style.left = el.dataset.x + "%";
    for (const el of host.querySelectorAll("[data-w]")) el.style.width = el.dataset.w + "%";
    for (const el of host.querySelectorAll("[data-y]")) el.style.top = `calc(${el.dataset.y}% - 10px)`;
  }

  const cell = (e) => `<td>${pct(e.estimate)} <small>(${range(e)})</small></td>`;
  const table = (host, head, body) => {
    host.innerHTML = `<thead><tr>${head.map((h) => `<th scope="col">${h}</th>`).join("")}</tr></thead><tbody>${body
      .map(([first, rest]) => `<tr><th scope="row">${esc(first)}</th>${rest}</tr>`).join("")}</tbody>`;
  };
  const tds = (...v) => v.map((x) => `<td>${x}</td>`).join("");

  function trend(points) {
    const W = 440, H = 250, L = 44, R = 12, T = 12, B = 28;
    const top = Math.ceil(Math.max(...points.flatMap((r) => r.slice(1))) / 20000) * 20000;
    const x = (i) => L + (i * (W - L - R)) / (points.length - 1), y = (v) => T + (1 - v / top) * (H - T - B);
    let svg = "";
    for (let v = 0; v <= top; v += 20000) svg += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="#e3ebef"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${v / 1000}k</text>`;
    points.forEach(([q], i) => { if (q.endsWith("-03")) svg += `<text x="${x(i)}" y="${H - 8}" text-anchor="middle">${q.slice(0, 4)}</text>`; });
    ["#1f4e79", "#0f7f74", "#b7791f"].forEach((c, k) => {
      svg += `<polyline fill="none" stroke="${c}" stroke-width="2.5" stroke-linejoin="round" points="${points.map((r, i) => `${x(i).toFixed(1)},${y(r[k + 1]).toFixed(1)}`).join(" ")}"/>`;
    });
    const a = points[0], z = points[points.length - 1];
    $("trend").innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Line chart. From ${month(a[0])} to ${month(z[0])}, people in hotels went from ${int(a[1])} to ${int(z[1])} and people in dispersal housing from ${int(a[2])} to ${int(z[2])}.">${svg}</svg>`;
    const peak = points.reduce((m, r) => (r[1] > m[1] ? r : m));
    $("trend-note").textContent = `At the end of ${month(z[0])}, ${int(z[1])} people were in hotels and ${int(z[2])} in dispersal housing. The highest hotel figure in this period was ${int(peak[1])} in ${month(peak[0])}.`;
  }

  function render(d) {
    const keys = Object.keys(d.outcomes), name = (k) => d.outcomes[k];
    const find = (list, e, k) => list.find((r) => r.exposure === e && r.outcome === k);

    // Within areas
    const clear = d.within.filter((r) => r.reading !== "none");
    const main = find(d.within, "hotel", "all"), disp = find(d.within, "dispersal", "all");
    $("asylum-finding").textContent = clear.length
      ? `${clear.length} of ${d.within.length} comparisons show an association after allowing for the number of tests.`
      : `None of the ${d.within.length} comparisons shows a clear association. When the number of people accommodated in an area rose or fell, recorded crime there did not clearly change.`;
    $("asylum-intro").textContent = `Across ${main.areas} areas, one more person in hotel accommodation per 1,000 residents went with a ${pct(main.estimate)} difference in all recorded crime (95% interval ${range(main)}). For dispersal housing, the longer-term homes provided by the Home Office, the figure was ${pct(disp.estimate)} (${range(disp)}).` +
      (clear.length ? "" : " Small changes in either direction remain possible.");
    forest($("within-chart"), keys.map((k) => ({ label: name(k), series: [
      { name: NAMES.hotel, cls: "k1", e: find(d.within, "hotel", k) },
      { name: NAMES.dispersal, cls: "k2", e: find(d.within, "dispersal", k) }] })));
    const t = d.coverage.typical_change;
    $("asylum-scale").textContent = `One person per 1,000 is a large change. Within an area, numbers typically moved by about ${t.hotel} per 1,000 for hotels and ${t.dispersal} for dispersal housing. Adding one resident per 1,000 grows the population by 0.1%.`;
    table($("within-table"), ["Outcome and accommodation", "Main estimate", "p after correction", "Reading", "Lead check", "Equal weights", "Annual changes", "Leaving out one force"],
      d.within.map((r) => [`${name(r.outcome)} · ${NAMES[r.exposure]}`, cell(r) + tds(p(r.p_holm), READING[r.reading]) +
        cell(r.checks.lead) + cell(r.checks.equal_weights) + cell(r.checks.annual_change) + tds(range(r.checks.leave_one_force_out))]));

    // Between areas
    const raw = d.between.filter((r) => r.unadjusted.low > 0).length, adj = d.between.filter((r) => r.adjusted.low > 0).length;
    const b = find(d.between, "dispersal", "all");
    $("between-finding").textContent = `Without adjustment, ${raw} of ${d.between.length} comparisons between areas show higher crime where more people are accommodated. After adjustment, ${adj ? `${adj} ${adj === 1 ? "does" : "do"}` : "none do"}. For dispersal housing and all recorded crime, the estimate moves from ${pct(b.unadjusted.estimate)} to ${pct(b.adjusted.estimate)}.`;
    const pair = (r) => [{ name: "Unadjusted", cls: "k0", e: r.unadjusted }, { name: "Adjusted", cls: "k1", e: r.adjusted }];
    const showBetween = (e) => {
      for (const btn of document.querySelectorAll("[data-exposure]")) btn.setAttribute("aria-pressed", String(btn.dataset.exposure === e));
      forest($("between-chart"), keys.map((k) => ({ label: name(k), series: pair(find(d.between, e, k)) })));
    };
    for (const btn of document.querySelectorAll("[data-exposure]")) btn.onclick = () => showBetween(btn.dataset.exposure);
    showBetween("dispersal");

    // HMOs
    const h = d.hmo[0], linked = d.hmo.filter((r) => r.reading !== "none").length;
    $("hmo-finding").textContent = `Across ${h.areas} areas, having twice as many HMOs per resident went with a ${pct(h.unadjusted.estimate)} difference in recorded crime before adjustment and ${pct(h.adjusted.estimate)} after it (95% interval ${range(h.adjusted)}). ` +
      `${WORDS[linked]} of the six adjusted comparisons ${linked === 1 ? "shows" : "show"} an association.`;
    forest($("hmo-chart"), d.hmo.map((r) => ({ label: name(r.outcome), series: pair(r) })));
    $("hmo-axis").textContent = `Difference in recorded offences per resident where there are twice as many estimated HMOs per resident, for example ${d.hmo_median_per_1000} against ${(2 * d.hmo_median_per_1000).toFixed(1)} per 1,000. Lines show 95% intervals.`;
    table($("hmo-table"), ["Outcome", "Unadjusted", "Adjusted", "p after correction", "Reading", "Equal weights", "Licensed HMOs only", "Leaving out one force"],
      d.hmo.map((r) => [name(r.outcome), cell(r.unadjusted) + cell(r.adjusted) + tds(p(r.p_holm), READING[r.reading]) +
        cell(r.checks.equal_weights) + cell(r.checks.licensed) + tds(range(r.checks.leave_one_force_out))]));

    // Context
    const c = d.context;
    trend(c.asylum_trend);
    $("region-title").textContent = `Asylum accommodation by region, ${month(c.asylum_regions.quarter)}`;
    table($("region-table"), ["Region", "Hotels", "Dispersal", "Per 1,000 residents"],
      c.asylum_regions.rows.map((r) => [r.place, tds(int(r.hotel), int(r.dispersal), r.per_1000.toFixed(2))]));
    $("hmo-region-title").textContent = `HMOs by region, March 20${c.hmo_regions.year.slice(-2)}`;
    const last = c.hmo_trend[c.hmo_trend.length - 1];
    table($("hmo-region-table"), ["Region", "Estimated HMOs", "With a mandatory licence", "Estimated per 1,000 residents"],
      [...c.hmo_regions.rows.map((r) => [r.place, tds(int(r.estimated), int(r.licensed), r.per_1000.toFixed(1))]),
        ["England", tds(`<b>${int(last[1])}</b>`, `<b>${int(last[2])}</b>`, "")]]);

    $("coverage").textContent = "We left out figures for any police force and quarter in which more than 10% of offences had no area attached: " +
      d.coverage.dropped.map((x) => `${x.force} (${x.quarters} ${x.quarters === 1 ? "quarter" : "quarters"})`).join(", ") + ".";
  }

  async function load() {
    const status = $("status");
    status.textContent = "Loading results…";
    try {
      const res = await fetch("/data/accommodation.json", { cache: "no-cache" });
      if (!res.ok) throw new Error(res.status);
      const data = await res.json();
      if (data.schema !== "accommodation-1") throw new Error("schema");
      render(data);
      status.textContent = "";
      $("results").hidden = false;
      if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
    } catch (err) {
      console.warn(err);
      status.innerHTML = 'The results could not be loaded. <button type="button">Try again</button>';
      status.querySelector("button").onclick = load;
    }
  }
  load();
})();
