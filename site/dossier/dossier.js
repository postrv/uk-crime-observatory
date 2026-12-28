/* Force 360° Accountability Dossier Controller (v0.9.0)
 * Renders /dossier/ (46-force searchable directory) and /dossier/?force=<slug> (printable 360° brief).
 * Strictly enforces unit-separation across Home Office, ONS CSS, CPS, HMCTS, POCA ARIS & active appeals.
 */
(() => {
  "use strict";

  const $ = (sel) => document.querySelector(sel);

  function esc(val) {
    if (val === null || val === undefined) return "";
    return String(val)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function fmtInt(n) {
    if (n === null || n === undefined || !Number.isFinite(Number(n))) return "—";
    return Math.round(Number(n)).toLocaleString("en-GB");
  }

  function fmtNum(v, digits = 1) {
    if (v === null || v === undefined || !Number.isFinite(Number(v))) return "—";
    return Number(v).toLocaleString("en-GB", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  }

  function fmtPct(v, digits = 1) {
    if (v === null || v === undefined || !Number.isFinite(Number(v))) return "—";
    return `${Number(v).toFixed(digits)}%`;
  }

  function fmtSignedPP(v, digits = 2) {
    if (v === null || v === undefined || !Number.isFinite(Number(v))) return "—";
    const n = Number(v);
    return `${n > 0 ? "+" : ""}${n.toFixed(digits)} pp`;
  }

  function gradeCls(g) {
    if (g === "A") return "grade-a";
    if (g === "B") return "grade-b";
    if (g === "C") return "grade-c";
    if (g === "D" || g === "F") return "grade-df";
    return "grade-na";
  }

  function quadCls(q) {
    if (q === "High-Volume / High-Harm") return "pill-emerald";
    if (q === "High-Volume / Low-Harm") return "pill-amber";
    if (q === "Low-Volume / High-Harm") return "pill-navy";
    return "pill-crimson";
  }

  async function fetchJson(url) {
    const res = await fetch(url, { cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status} loading ${url}`);
    return res.json();
  }

  async function loadAppeals() {
    try {
      const data = await fetchJson("/v1/appeals");
      if (data?.lineage?.object_key === "d1/appeals_public" && Array.isArray(data.items)) {
        return { source: "live /v1/appeals", items: data.items };
      }
    } catch { /* The other sections remain usable when the live register is offline. */ }
    return { source: "unavailable", items: [] };
  }

  const APP = {
    dossiersBundle: null,
    historical: null,
    centroids: null,
    allCrime: null,
    foi: null,
    appeals: null,
    dirFilter: { q: "", nation: "all", grade: "all", quadrant: "all" },
  };

  function resolveForceSlug(raw, bundle) {
    if (!raw || !bundle?.dossiers) return null;
    const cleaned = String(raw).trim().toLowerCase().replace(/\s+/g, "-");
    if (Object.hasOwn(bundle.dossiers, cleaned)) return cleaned;
    const hit = (bundle.directory || []).find(
      (d) =>
        d.slug.toLowerCase() === cleaned ||
        d.force_name.toLowerCase() === String(raw).trim().toLowerCase() ||
        (d.wdtk_slug && d.wdtk_slug.toLowerCase() === cleaned)
    );
    return hit ? hit.slug : null;
  }

  function render14YrSparkline(forceName, historical) {
    const pq = historical?.pfa_quarterly;
    const seriesMap = pq?.forces?.[forceName];
    if (!pq || !seriesMap) return `<p class="muted">14-year Home Office PFA quarterly series covers the 43 England &amp; Wales territorial forces only.</p>`;
    const key = "All recorded crime (excl. fraud)";
    const vals = seriesMap[key] || [];
    const quarters = pq.quarters || [];
    const valid = vals.filter((v) => v != null && Number.isFinite(v));
    if (valid.length < 4) return `<p class="muted">Insufficient quarterly observations.</p>`;

    // The first four rows end in March 2013. Compare like-for-like June years
    // only when all four required quarters in each window are observed.
    const yearToJune = year => {
      const dates = [`${year - 1}-09`, `${year - 1}-12`, `${year}-03`, `${year}-06`];
      const counts = dates.map(date => vals[quarters.indexOf(date)]);
      return counts.every(Number.isFinite) ? counts.reduce((a, b) => a + b, 0) : null;
    };
    const first4 = yearToJune(2013);
    const last4 = yearToJune(2026);
    const pctChange = first4 > 0 && last4 != null ? ((last4 - first4) / first4) * 100 : null;

    const W = 520, H = 132, pad = { l: 50, r: 16, t: 14, b: 26 };
    const pw = W - pad.l - pad.r, ph = H - pad.t - pad.b;
    const minV = Math.min(...valid) * 0.92;
    const maxV = Math.max(...valid) * 1.06;
    const span = Math.max(1, maxV - minV);
    const xOf = (i) => pad.l + (vals.length > 1 ? (i / (vals.length - 1)) * pw : pw / 2);
    const yOf = (v) => pad.t + ph - ((v - minV) / span) * ph;

    const path = vals
      .map((v, i) => (v == null ? "" : `${i === 0 || vals[i - 1] == null ? "M" : "L"}${xOf(i).toFixed(1)},${yOf(v).toFixed(1)}`))
      .filter(Boolean)
      .join(" ");

    const cStart = quarters.findIndex((q) => q >= "2020-03");
    const cEnd = quarters.findIndex((q) => q >= "2021-07");
    const fmtK = (v) => (v >= 1000 ? `${(v / 1000).toFixed(1)}k` : Math.round(v).toString());

    return `
      <div class="svg-wrap">
        <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="14-year quarterly recorded crime trend for ${esc(forceName)}">
          <rect x="${pad.l}" y="${pad.t}" width="${pw}" height="${ph}" fill="#fbfcfd" stroke="#cbd5e1"/>
          ${cStart >= 0 && cEnd > cStart ? `<rect x="${xOf(cStart).toFixed(1)}" y="${pad.t}" width="${(xOf(cEnd) - xOf(cStart)).toFixed(1)}" height="${ph}" fill="#94a3b8" opacity="0.2"/><text x="${((xOf(cStart) + xOf(cEnd)) / 2).toFixed(1)}" y="${pad.t + 12}" text-anchor="middle" font-size="9" fill="#475569">COVID</text>` : ""}
          <rect x="${xOf(Math.max(0, vals.length - 4)).toFixed(1)}" y="${pad.t}" width="${(xOf(vals.length - 1) - xOf(Math.max(0, vals.length - 4))).toFixed(1)}" height="${ph}" fill="#0f766e" opacity="0.16"/>
          ${[minV, (minV + maxV) / 2, maxV].map((v) => `<line x1="${pad.l}" x2="${W - pad.r}" y1="${yOf(v).toFixed(1)}" y2="${yOf(v).toFixed(1)}" stroke="#e2e8f0"/><text x="${pad.l - 6}" y="${(yOf(v) + 3.5).toFixed(1)}" text-anchor="end" font-size="9.5" fill="#475569">${fmtK(v)}</text>`).join("")}
          <path d="${path}" fill="none" stroke="#0f4c81" stroke-width="2.2"/>
          <text x="${pad.l}" y="${H - 7}" font-size="9.5" fill="#475569">${esc(quarters[0])}</text>
          <text x="${(pad.l + pw / 2).toFixed(1)}" y="${H - 7}" text-anchor="middle" font-size="9.5" fill="#475569">${esc(quarters[Math.floor(quarters.length / 2)])}</text>
          <text x="${W - pad.r}" y="${H - 7}" text-anchor="end" font-size="9.5" fill="#0f766e">${esc(quarters[quarters.length - 1])}</text>
        </svg>
      </div>
      <p class="muted" style="margin-top:6px"><strong>${esc(key)}</strong> (${quarters.length} quarters): YE Jun 2013 <strong>${fmtInt(first4)}</strong> → YE Jun 2026 <strong>${fmtInt(last4)}</strong> (${pctChange != null ? `${pctChange > 0 ? "+" : ""}${pctChange.toFixed(1)}%` : "—"}). Home Office recording-rule changes affect long-run counts. <a href="/downloads/pfa_quarterly_2012_2026.parquet">Parquet ↓</a></p>`;
  }

  function extractForceOffenceExtremes(forceName, allCrime) {
    if (!allCrime?.forces || !allCrime?.periods?.["June 2026"]) return null;
    const fIdx = allCrime.forces.indexOf(forceName);
    if (fIdx < 0) return null;
    const p26 = allCrime.periods["June 2026"];
    const items = [];
    for (const tax of allCrime.taxonomy || []) {
      if (tax.is_composite) continue;
      const blk = p26[tax.id];
      if (!blk) continue;
      const rec = blk.b?.[fIdx]?.[0] ?? 0;
      const cell = blk.charge?.[fIdx];
      // site/build_site_data.py schema: [shrunk_pct, ci_lo, ci_hi, exp_pct, msf_exp_pct, ...]
      const chg = Array.isArray(cell) ? cell[0] : null;
      const bench = Array.isArray(cell) ? cell[3] : null;
      if (rec >= 30 && chg != null && Number.isFinite(chg)) {
        items.push({
          id: tax.id,
          name: tax.name,
          recorded: rec,
          charge_pct: Number(chg),
          bench_pct: bench != null && Number.isFinite(bench) ? Number(bench) : null,
        });
      }
    }
    if (!items.length) return null;
    items.sort((a, b) => b.charge_pct - a.charge_pct);
    return {
      top: items.slice(0, 4),
      bottom: items.slice(-4).reverse(),
    };
  }

  function renderDirectory() {
    const root = $("#dossier-root");
    const db = APP.dossiersBundle;
    const dir = db?.directory || [];
    const f = APP.dirFilter;
    const qLower = f.q.trim().toLowerCase();

    const filtered = dir.filter((d) => {
      if (f.nation === "ew" && d.jurisdiction !== "England & Wales") return false;
      if (f.nation === "devolved" && d.jurisdiction === "England & Wales") return false;
      if (f.grade === "A" && d.transparency_grade !== "A") return false;
      if (f.grade === "B" && d.transparency_grade !== "B") return false;
      if (f.grade === "C" && d.transparency_grade !== "C") return false;
      if (f.grade === "DF" && !["D", "F"].includes(d.transparency_grade)) return false;
      if (f.quadrant !== "all" && d.quadrant !== f.quadrant) return false;
      if (qLower && !d.force_name.toLowerCase().includes(qLower) && !d.slug.toLowerCase().includes(qLower) && !d.jurisdiction.toLowerCase().includes(qLower)) return false;
      return true;
    });

    root.innerHTML = `
      <div class="dir-intro">
        <div>
          <span class="kicker">Multi-Agency Force Accountability · v0.9.0 · 46 UK Forces</span>
          <h1>Force 360° Accountability Dossiers</h1>
          <p class="muted">Select any of the 43 England &amp; Wales territorial forces, British Transport Police, Police Scotland, or PSNI for a printable multi-agency brief uniting available charge rates, court statistics, public appeals and information requests. England and Wales measures have separate coverage. Grades describe data availability using the Observatory’s own criteria.</p>
        </div>
      </div>

      <div class="charter-box">
        <strong>Reading the figures</strong> · Police count offences, the CPS counts decisions and prosecutions, and courts count cases. The figures cannot track a case from report to conviction. <a href="/about/#justice">Methods and sources</a>
      </div>

      <section class="paper">
        <div class="dir-controls">
          <label>Search force or nation
            <input type="search" id="dir-search" value="${esc(f.q)}" placeholder="e.g. Dorset, Merseyside, Scotland…">
          </label>
          <label>Jurisdiction
            <select id="dir-nation">
              <option value="all" ${f.nation === "all" ? "selected" : ""}>All 46 UK forces</option>
              <option value="ew" ${f.nation === "ew" ? "selected" : ""}>England &amp; Wales territorial (43)</option>
              <option value="devolved" ${f.nation === "devolved" ? "selected" : ""}>Devolved &amp; Specialist (3)</option>
            </select>
          </label>
          <label>Data coverage grade
            <select id="dir-grade">
              <option value="all" ${f.grade === "all" ? "selected" : ""}>All grades</option>
              <option value="A" ${f.grade === "A" ? "selected" : ""}>Grade A (90–100)</option>
              <option value="B" ${f.grade === "B" ? "selected" : ""}>Grade B (80–89)</option>
              <option value="C" ${f.grade === "C" ? "selected" : ""}>Grade C (70–79)</option>
              <option value="DF" ${f.grade === "DF" ? "selected" : ""}>Grade D–F (&lt;70)</option>
            </select>
          </label>
          <label>Harm vs. Volume Quadrant
            <select id="dir-quadrant">
              <option value="all" ${f.quadrant === "all" ? "selected" : ""}>All quadrants</option>
              <option value="High-Volume / High-Harm" ${f.quadrant === "High-Volume / High-Harm" ? "selected" : ""}>High-Volume / High-Harm</option>
              <option value="High-Volume / Low-Harm" ${f.quadrant === "High-Volume / Low-Harm" ? "selected" : ""}>High-Volume / Low-Harm</option>
              <option value="Low-Volume / High-Harm" ${f.quadrant === "Low-Volume / High-Harm" ? "selected" : ""}>Low-Volume / High-Harm</option>
              <option value="Low-Volume / Low-Harm" ${f.quadrant === "Low-Volume / Low-Harm" ? "selected" : ""}>Low-Volume / Low-Harm</option>
            </select>
          </label>
        </div>
        <p class="muted" style="margin-bottom:14px">Showing <strong>${filtered.length}</strong> of <strong>${dir.length}</strong> UK police forces.</p>
        <div class="dir-grid">
          ${filtered.map((d) => `
            <article class="dir-card">
              <div class="dir-card-top">
                <div>
                  <h3>${esc(d.force_name)}</h3>
                  <span class="muted" style="font-size:12px">${esc(d.jurisdiction)}</span>
                </div>
                <span class="grade-badge ${gradeCls(d.transparency_grade)}">${d.transparency_grade ? `Grade ${esc(d.transparency_grade)}` : "Separate"}</span>
              </div>
              ${d.quadrant ? `<div><span class="pill ${quadCls(d.quadrant)}">${esc(d.quadrant)}</span></div>` : ""}
              <div class="dir-stats">
                <div><span>Vol Chg</span><strong>${d.volume_charge_pct != null ? fmtPct(d.volume_charge_pct, 1) : "—"}</strong></div>
                <div><span>Harm Chg</span><strong>${d.harm_weighted_charge_pct != null ? fmtPct(d.harm_weighted_charge_pct, 1) : "—"}</strong></div>
                <div><span>ONS CSS</span><strong>${d.css_fy2024_25 != null ? fmtNum(d.css_fy2024_25, 1) : "—"}</strong></div>
              </div>
              <div class="dir-card-foot">
                <span class="muted" style="font-size:12px">${(d.recommended_foi_campaigns || []).length} FOI routes</span>
                <a class="btn btn-primary" href="/dossier/?force=${encodeURIComponent(d.slug)}">Open 360° Dossier →</a>
              </div>
            </article>`).join("")}
        </div>
      </section>
    `;

    const sEl = $("#dir-search");
    sEl?.addEventListener("input", (e) => {
      APP.dirFilter.q = e.target.value;
      const pos = e.target.selectionStart;
      renderDirectory();
      const n = $("#dir-search");
      if (n) { n.focus(); if (pos != null) n.setSelectionRange(pos, pos); }
    });
    $("#dir-nation")?.addEventListener("change", (e) => { APP.dirFilter.nation = e.target.value; renderDirectory(); });
    $("#dir-grade")?.addEventListener("change", (e) => { APP.dirFilter.grade = e.target.value; renderDirectory(); });
    $("#dir-quadrant")?.addEventListener("change", (e) => { APP.dirFilter.quadrant = e.target.value; renderDirectory(); });
  }

  function renderSingleForce(slug) {
    const root = $("#dossier-root");
    const db = APP.dossiersBundle;
    const dos = Object.hasOwn(db.dossiers, slug) ? db.dossiers[slug] : null;
    if (!dos) {
      root.innerHTML = `<div class="warning">Force <code>${esc(slug)}</code> was not found in the 46-force register. <a href="/dossier/">Browse all 46 forces →</a></div>`;
      return;
    }

    document.title = `${dos.force_name} · Force 360° Accountability Dossier · UK Crime Observatory`;

    const po = dos.police_outcomes_ye_jun2026 || {};
    const css = dos.ons_crime_severity;
    const cps = dos.cps_prosecution;
    const cc = dos.crown_court_2026q3;
    const poca = dos.poca_aris_fy2025_26;
    const tr = dos.transparency;
    const caveats = dos.caveats || [];
    const isEW = dos.jurisdiction === "England & Wales";

    // Stage 1 offence extremes from all_crime_bundle.json
    const extremes = isEW ? extractForceOffenceExtremes(dos.force_name, APP.allCrime) : null;

    // Stage 4 active appeals + CorridorEngine
    const live = APP.appeals?.source === "live /v1/appeals";
    const day = new Date().toISOString().slice(0, 10);
    const allAppeals = (APP.appeals?.items || []).filter(a => a.checked <= day && day <= a.expires);
    const forceAppeals = allAppeals.filter((a) => String(a.force || "").toLowerCase() === slug);
    let corridorHtml = "";
    if (forceAppeals.length && window.CorridorEngine && APP.centroids) {
      const idx = window.CorridorEngine.buildCentroidIndex(APP.centroids);
      const span = window.CorridorEngine.analyzeMultiIncidentSpan(forceAppeals, idx);
      if (span?.ok) {
        const corrList = (span.shared_corridors || [])
          .slice(0, 3)
          .map((c) => `<strong>${esc(c.code)}</strong> (${c.matched_places_count}/${span.unique_places_count} towns)`)
          .join(" · ");
        corridorHtml = `
          <div class="corridor-banner">
            <strong>Approximate spread of published towns · ${span.n_resolved} of ${span.n_total} entries located</strong>
            ${span.unique_places_count >= 2 ? `Bounding diameter <strong>${fmtNum(span.bounding_diameter_km, 1)} km</strong> (${fmtNum(span.bounding_diameter_miles, 1)} mi) · Mean nearest-neighbour <strong>${fmtNum(span.unique_place_nn_mean_km, 1)} km</strong>` : `Single published coarse town (${esc(span.unique_places?.[0]?.place || "")})`}
            ${corrList ? `<br>Nearby schematic road lines · ${corrList}` : ""}
            <div class="muted" style="margin-top:5px;font-size:12px">${esc(span.caveat)}</div>
          </div>`;
      }
    }

    // Stage 5 FOI queue enriched from foi_bundle.json
    const campById = new Map((APP.foi?.campaigns || []).map((c) => [c.id, c]));
    const linksByCampAndAuth = new Map();
    for (const ln of APP.foi?.links || []) {
      linksByCampAndAuth.set(`${ln.campaign_id}::${ln.authority_slug}`, ln);
    }
    const recCamps = dos.recommended_foi_campaigns || [];

    const switcherOpts = (db.directory || [])
      .map((d) => `<option value="${esc(d.slug)}" ${d.slug === slug ? "selected" : ""}>${esc(d.force_name)}${d.transparency_grade ? ` (Grade ${d.transparency_grade})` : ""}</option>`)
      .join("");

    const transBarsHtml = tr?.sub_components
      ? [
          ["Police.uk street (9 yr)", tr.sub_components.street_9yr_30, 30],
          ["Stop & Search (24 m)", tr.sub_components.stop_search_24m_20, 20],
          ["Home Office QA", tr.sub_components.ho_outcomes_qa_20, 20],
          ["CSP assignment", tr.sub_components.csp_assignment_20, 20],
          ["Public appeals route", tr.sub_components.appeal_discoverability_10, 10],
        ]
          .map(
            ([label, val, max]) => `
            <div class="trans-bar-row">
              <span>${esc(label)}</span>
              <div class="trans-track"><div class="trans-fill" style="width:${Math.min(100, (Number(val || 0) / max) * 100).toFixed(1)}%"></div></div>
              <strong>${fmtNum(val, 1)}/${max}</strong>
            </div>`
          )
          .join("")
      : `<p class="muted">Composite E&amp;W transparency score applies to the 43 England &amp; Wales territorial forces.</p>`;

    root.innerHTML = `
      <div class="exec-bar">
        <div>
          <span class="kicker"><a href="/dossier/" class="no-print">← All 46 Forces</a> · Force 360° Accountability Dossier · v0.9.0</span>
          <h1>${esc(dos.force_name)}</h1>
          <p class="muted">
            ${esc(dos.jurisdiction)}
            ${dos.pfa_code ? ` · ONS Code <code>${esc(dos.pfa_code)}</code>` : ""}
            ${dos.population_mid2025 ? ` · Mid-2025 pop. <strong>${fmtInt(dos.population_mid2025)}</strong>${dos.suppress_per_capita_default ? " (resident per-capita suppressed)" : ""}` : ""}
          </p>
        </div>
        <div class="exec-actions no-print">
          <select id="dos-force-switch" class="force-switcher" aria-label="Switch police force">${switcherOpts}</select>
          <button type="button" class="btn btn-primary" id="btn-dos-print">Print / Save PDF</button>
          <button type="button" class="btn btn-outline" id="btn-dos-export-json">Download JSON</button>
        </div>
      </div>

      <div class="charter-box">
        <strong>Reading the figures</strong> · Police count offences, the CPS counts decisions and prosecutions, and courts count cases. The figures cannot track a case from report to conviction. <a href="/about/#justice">Methods and sources</a>
      </div>

      ${caveats.length ? `<div class="warning"><strong>Statutory &amp; Data Quality Caveats:</strong><ul style="margin:6px 0 0;padding-left:18px">${caveats.map((c) => `<li>${esc(c)}</li>`).join("")}</ul></div>` : ""}

      <!-- STAGE 1: CRIME & HARM OUTCOMES -->
      <section class="paper">
        <div class="paper-head">
          <div>
            <span class="kicker">Stage 1 · Recorded Crime &amp; ONS Crime Severity Harm Outcomes</span>
            <h2>Charge or summons rates by count and severity</h2>
            <span class="unit-tag">Unit: ${esc(po.unit || "Police-recorded offences")}</span>
          </div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            ${po.quadrant ? `<span class="pill ${quadCls(po.quadrant)}">${esc(po.quadrant)}</span>` : ""}
            <span class="grade-badge ${gradeCls(tr?.grade)}">${tr ? `Coverage ${esc(tr.grade)} · ${fmtNum(tr.score_0_100, 1)}/100` : "Separate Statutory System"}</span>
          </div>
        </div>

        <div class="kpi-grid-4">
          <div class="kpi-box">
            <span class="lbl">Recorded Offences (${esc(po.period || "YE Jun 2026")})</span>
            <span class="val">${fmtInt(po.recorded)}</span>
            <span class="det">${po.qa_status ? "Data check · " + esc(po.qa_status) : "Outside this series"}${po.mean_severity_per_offence != null ? ` · Mean CSS wt ${fmtNum(po.mean_severity_per_offence, 1)}` : ""}</span>
          </div>
          <div class="kpi-box">
            <span class="lbl">Volume vs ONS Harm Charge</span>
            <span class="val">${po.volume_charge_pct != null ? `${fmtPct(po.volume_charge_pct, 2)} → ${fmtPct(po.harm_weighted_charge_pct, 2)}` : "Separate series"}</span>
            <span class="det">${po.volume_minus_harm_gap_pp != null ? `Gap ${fmtSignedPP(po.volume_minus_harm_gap_pp)} · Weighted rate 95% CI [${fmtNum(po.harm_charge_ci95?.[0], 2)}, ${fmtNum(po.harm_charge_ci95?.[1], 2)}%]` : "Do not pool across statutory systems"}</span>
          </div>
          <div class="kpi-box">
            <span class="lbl">Weighted outcomes</span>
            <span class="val">${po.harm_weighted_victim_attrition_pct != null ? `${fmtPct(po.harm_weighted_victim_attrition_pct, 1)} without victim support` : "—"}</span>
            <span class="det">${po.harm_weighted_no_suspect_pct != null ? `No suspect ${fmtPct(po.harm_weighted_no_suspect_pct, 1)}` : "See devolved statutory release"}</span>
          </div>
          <div class="kpi-box">
            <span class="lbl">ONS Crime Severity (FY 24–25)</span>
            <span class="val">${css?.css_fy2024_25 != null ? fmtNum(css.css_fy2024_25, 2) : "—"}</span>
            <span class="det">${css?.css_national_rank != null ? `Rank #${fmtInt(css.css_national_rank)}/43 · 5-yr Δ ${css.css_5yr_change_pct > 0 ? "+" : ""}${fmtNum(css.css_5yr_change_pct, 1)}%` : "Suppressed or outside this series"}</span>
          </div>
        </div>

        ${extremes ? `
          <p class="muted">High and low refer to charge rates relative to force medians. The tables use estimates adjusted for small counts. Force % is the modelled local rate and Bench % is the expected rate for the local offence mix.</p>
          <div class="grid-2" style="margin-top:16px">
            <div>
              <h3>Highest Charge-Rate Offence Groups (n ≥ 30)</h3>
              <div class="table-scroll"><table class="data-table"><thead><tr><th>Offence Group</th><th class="num">Recorded</th><th class="num">Force %</th><th class="num">Bench %</th></tr></thead>
              <tbody>${extremes.top.map((x) => `<tr><td>${esc(x.name)}</td><td class="num">${fmtInt(x.recorded)}</td><td class="num"><strong>${fmtPct(x.charge_pct, 1)}</strong></td><td class="num muted">${x.bench_pct != null ? fmtPct(x.bench_pct, 1) : "—"}</td></tr>`).join("")}</tbody></table></div>
            </div>
            <div>
              <h3>Lowest Charge-Rate Offence Groups (n ≥ 30)</h3>
              <div class="table-scroll"><table class="data-table"><thead><tr><th>Offence Group</th><th class="num">Recorded</th><th class="num">Force %</th><th class="num">Bench %</th></tr></thead>
              <tbody>${extremes.bottom.map((x) => `<tr><td>${esc(x.name)}</td><td class="num">${fmtInt(x.recorded)}</td><td class="num"><strong>${fmtPct(x.charge_pct, 1)}</strong></td><td class="num muted">${x.bench_pct != null ? fmtPct(x.bench_pct, 1) : "—"}</td></tr>`).join("")}</tbody></table></div>
            </div>
          </div>` : ""}

        <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:14px" class="no-print">
          ${isEW ? `<a class="btn btn-outline" href="/?force=${encodeURIComponent(dos.force_name)}#map">Inspect on National Map →</a>
          <a class="btn btn-outline" href="/?force=${encodeURIComponent(dos.force_name)}#outcomes">Compare 28 Offences →</a>` : ""}
          <a class="btn btn-outline" href="/#justice">National Justice &amp; Harm Lab →</a>
        </div>
      </section>

      <!-- STAGE 2: DOWNSTREAM JUSTICE PIPELINE (STRICTLY UNIT-SEPARATED) -->
      <section class="paper">
        <div class="paper-head">
          <div>
            <span class="kicker">Stage 2 · Separate agency statistics</span>
            <h2>CPS Prosecution, HMCTS Crown Court &amp; POCA Asset Recovery</h2>
          </div>
        </div>
        <div class="grid-3">
          <div class="stage-card">
            <h3>CPS by referring force · ${esc(cps?.cps_area || "Not applicable")}</h3>
            <span class="unit-tag">${esc(cps?.unit || "Separate jurisdiction")}</span>
            ${cps ? `<ul class="stage-list">
              <li><span>Referrals · year to June 2026</span><strong>${fmtInt(cps.referrals)}</strong></li>
              <li><span>Charged among legal decisions</span><strong>${cps.legal_decisions != null ? `${fmtInt(cps.charged)} / ${fmtInt(cps.legal_decisions)} · ` : ""}${fmtPct(cps.charge_rate_pct, 1)}</strong></li>
              <li><span>Convictions among completed prosecutions</span><strong>${cps.total_prosecutions != null ? `${fmtInt(cps.convictions)} / ${fmtInt(cps.total_prosecutions)} · ` : ""}${fmtPct(cps.conviction_rate_pct, 1)}</strong></li>
              <li><span>Avg days referral → charge</span><strong>${fmtNum(cps.avg_days_referral_to_charge, 1)} d</strong></li>
              <li><span>Avg days charge → finalisation</span><strong>${fmtNum(cps.avg_days_charge_to_finalisation, 1)} d</strong></li>
              <li><span>Wider CPS area live Crown caseload</span><strong>${fmtInt(cps.area_live_crown_caseload)}</strong></li>
            </ul>` : `<p class="muted">Prosecutions are handled by a separate statutory service (${dos.slug === "scotland" ? "COPFS" : "PPSNI"}).</p>`}
          </div>

          <div class="stage-card">
            <h3>HMCTS Crown Court (${esc(cc?.lcjb_area || "Not applicable")})</h3>
            <span class="unit-tag">${esc(cc?.unit || "Separate court system")}</span>
            ${cc ? `<ul class="stage-list">
              <li><span>2026-Q3 open backlog</span><strong>${fmtInt(cc.open_cases)}</strong></li>
              <li><span>2026-Q3 receipts</span><strong>${fmtInt(cc.receipts)}</strong></li>
              <li><span>2026-Q3 disposals</span><strong>${fmtInt(cc.disposals)}</strong></li>
              <li><span>Open cases per 100k</span><strong>${cc.open_cases_per_100k != null ? fmtNum(cc.open_cases_per_100k, 1) : "Suppressed"}</strong></li>
              <li><span>LCJB geography mapping</span><strong>${esc((cc.mapping_type || "").replace(/_/g, " "))}</strong></li>
            </ul>` : `<p class="muted">HMCTS Crown Court statistics cover England &amp; Wales territorial court centres only.</p>`}
          </div>

          <div class="stage-card">
            <h3>Economic Crime · POCA ARIS</h3>
            <span class="unit-tag">${esc(poca?.unit || "Separate POCA allocation")}</span>
            ${poca ? `<ul class="stage-list">
              <li><span>FY 2025–26 ARIS allocation</span><strong>£${fmtNum(poca.aris_gbp_m, 3)}m</strong></li>
              <li><span>ARIS per 100k residents</span><strong>${poca.aris_gbp_per_100k != null ? `£${fmtInt(poca.aris_gbp_per_100k)}` : "Suppressed / N/A"}</strong></li>
            </ul>
            <p class="muted" style="margin-top:8px;font-size:12px">ARIS is a statutory redistribution of recovered criminal cash — never sum with national asset freezes or confiscation orders imposed.</p>` : `<p class="muted">Home Office England &amp; Wales / NI ARIS force tables do not cover this jurisdiction.</p>`}
          </div>
        </div>
      </section>

      <!-- STAGE 3: 14-YEAR TREND & DATA INTEGRITY AUDIT -->
      <section class="paper">
        <div class="paper-head">
          <div>
            <span class="kicker">Stage 3 · Long-Run Context &amp; Transparency Audit</span>
            <h2>Recorded crime since 2012 and data coverage</h2>
          </div>
        </div>
        <div class="grid-2">
          <div>
            <h3>Quarterly Recorded Crime Trajectory</h3>
            ${render14YrSparkline(dos.force_name, APP.historical)}
          </div>
          <div>
            <h3>How we score data coverage</h3>
            ${transBarsHtml}
            ${tr ? `<p class="muted" style="margin-top:8px;font-size:12.5px">
              Police.uk street uploads: <strong>${fmtInt(tr.police_uk_present_months_108)}/108</strong> months ·
              Stop &amp; Search: <strong>${fmtInt(tr.stop_search_present_months_24)}/24</strong> months ·
              Unassigned CSP share FY25–26: <strong>${fmtNum(tr.csp_unassigned_fy2526_pct, 2)}%</strong> ·
              Appeals tier: <code>${esc(tr.appeal_discoverability_tier || "—")}</code>
            </p>` : ""}
          </div>
        </div>
      </section>

      <!-- STAGE 4: ACTIVE PUBLIC APPEALS, COARSE SPATIAL CORRIDORS & RECOVERY -->
      <section class="paper">
        <div class="paper-head">
          <div>
            <span class="kicker">Stage 4 · Reviewed Public Appeals, Coarse Town Corridors &amp; Property Watch</span>
            <h2>Active Public Appeals (${live ? forceAppeals.length : "unavailable"}) &amp; Recovery Tools</h2>
            <p class="muted">Register source: ${esc(APP.appeals?.source || "static")} · Reviewed property appeals only; a gap here says nothing about total crime.</p>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap" class="no-print">
            <a class="btn btn-primary" href="/find/">Compare Appeals (/find/) →</a>
            <a class="btn btn-outline" href="/recover/">Stolen Property Watch Kit →</a>
            <a class="btn btn-outline" href="/sources/">All 48 Force Routes →</a>
          </div>
        </div>
        ${corridorHtml}
        ${forceAppeals.length ? `
          <div class="table-scroll">
            <table class="data-table">
              <thead><tr><th>Ref / ID</th><th>Published Place</th><th>Category</th><th>Dates</th><th>Summary &amp; Source</th></tr></thead>
              <tbody>
                ${forceAppeals.map((a) => `<tr>
                  <td><strong>${esc(a.ref || a.id)}</strong></td>
                  <td>${esc(a.place || "—")}</td>
                  <td>${esc(a.category || "—")}</td>
                  <td>${esc(a.start || "")}${a.end && a.end !== a.start ? ` – ${esc(a.end)}` : ""}</td>
                  <td>${esc(a.summary || "")} ${a.url && /^https?:\/\//.test(a.url) ? `<a href="${esc(a.url)}" target="_blank" rel="noopener noreferrer">Official appeal ↗</a>` : ""}</td>
                </tr>`).join("")}
              </tbody>
            </table>
          </div>` : `<p class="muted">${live ? "No reviewed property appeals are listed for this force." : "The live appeal register could not be reached."} Check <a href="/sources/">force appeal routes</a> or use the local <a href="/recover/">Stolen Property Watch Kit</a>.</p>`}
      </section>

      <!-- STAGE 5: FORCE-TAILORED CITIZEN FOI QUEUE -->
      <section class="paper">
        <div class="paper-head">
          <div>
            <span class="kicker">Stage 5 · Freedom of information requests</span>
            <h2>Force-Tailored Citizen FOI Queue (${recCamps.length} Campaigns)</h2>
            <p class="muted">Authority slug: <code>${esc(dos.wdtk_slug || "—")}</code> · Check existing disclosures on WhatDoTheyKnow before filing; reserve a slot in the <a href="/#foi">FOI tab</a> to avoid duplicate requests.</p>
          </div>
          <a class="btn btn-outline no-print" href="/#foi">Open Full FOI Launcher →</a>
        </div>
        <div class="foi-grid">
          ${recCamps.map((cid) => {
            const c = campById.get(cid);
            const ln = linksByCampAndAuth.get(`${cid}::${dos.wdtk_slug}`);
            return `
              <article class="foi-tile">
                <div><span class="pill pill-navy">${esc(cid)}</span> ${ln?.statutory_regime ? `<span class="pill pill-slate">${esc(ln.statutory_regime)}</span>` : ""}</div>
                <h4>${esc(c?.title || cid)}</h4>
                <p class="muted" style="font-size:12.5px">${esc((c?.why_it_matters || "").slice(0, 175))}${(c?.why_it_matters || "").length > 175 ? "…" : ""}</p>
                <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:auto;padding-top:4px" class="no-print">
                  ${ln?.wdtk_url ? `<a class="btn btn-primary" href="${esc(ln.wdtk_url)}" target="_blank" rel="noopener noreferrer">Draft on WhatDoTheyKnow ↗</a>` : ""}
                  ${ln?.precheck_url ? `<a class="btn btn-outline" href="${esc(ln.precheck_url)}" target="_blank" rel="noopener noreferrer">Pre-check existing ↗</a>` : ""}
                </div>
              </article>`;
          }).join("")}
        </div>
      </section>
    `;

    $("#dos-force-switch")?.addEventListener("change", (e) => {
      const next = e.target.value;
      const u = new URL(window.location.href);
      u.searchParams.set("force", next);
      history.pushState(null, "", u.toString());
      renderSingleForce(next);
      window.scrollTo(0, 0);
    });
    $("#btn-dos-print")?.addEventListener("click", () => window.print());
    $("#btn-dos-export-json")?.addEventListener("click", () => {
      const blob = new Blob([JSON.stringify(dos, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `uk-crime-observatory-dossier-${slug}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    });
  }

  async function init() {
    const status = $("#dossier-status");
    try {
      const [dossiersBundle, historical, centroids, allCrime, foi, appeals] = await Promise.all([
        fetchJson("/data/dossiers_bundle.json"),
        fetchJson("/data/historical_summary.json").catch(() => null),
        fetchJson("/data/uk_town_centroids.json").catch(() => null),
        fetchJson("/data/all_crime_bundle.json").catch(() => null),
        fetchJson("/data/foi_bundle.json").catch(() => null),
        loadAppeals(),
      ]);
      APP.dossiersBundle = dossiersBundle;
      APP.historical = historical;
      APP.centroids = centroids;
      APP.allCrime = allCrime;
      APP.foi = foi;
      APP.appeals = appeals;

      if (status) status.hidden = true;

      const route = () => {
        const q = new URLSearchParams(window.location.search);
        const rawForce = q.get("force");
        if (rawForce) {
          const slug = resolveForceSlug(rawForce, dossiersBundle);
          renderSingleForce(slug || rawForce);
        } else {
          document.title = "Force 360° Accountability Dossiers · UK Crime & Justice Open Observatory";
          renderDirectory();
        }
      };
      route();
      window.addEventListener("popstate", route);
    } catch (err) {
      if (status) {
        status.hidden = false;
        status.className = "warning";
        status.textContent = `Could not load Force 360° Dossier data: ${err.message}`;
      }
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
