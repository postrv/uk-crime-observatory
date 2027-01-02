/* Force 360° Accountability Dossier Controller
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

  const QUADRANTS = {
    "High-Volume / High-Harm": ["Both rates above median", "pill-emerald"],
    "High-Volume / Low-Harm": ["Only unweighted rate above median", "pill-amber"],
    "Low-Volume / High-Harm": ["Only weighted rate above median", "pill-navy"],
    "Low-Volume / Low-Harm": ["Both rates below median", "pill-crimson"],
  };
  const quadPill = (q) => {
    if (!q) return "";
    const [label, cls] = QUADRANTS[q] || [String(q).startsWith("Non-Territorial") ? "Outside the 42-force comparison" : q, "pill-slate"];
    return `<span class="pill ${cls}">${esc(label)}</span>`;
  };
  const ALIASES = {
    metropolitan: "met london", "city-of-london": "city of london", "greater-manchester": "gmp",
    "northern-ireland": "psni belfast", scotland: "scottish", btp: "rail",
    "west-midlands": "birmingham", "west-yorkshire": "leeds", merseyside: "liverpool",
    "avon-and-somerset": "bristol", northumbria: "newcastle", "south-wales": "cardiff",
  };
  const TRENDS = { scotland: ["annual", ""], "northern-ireland": ["psni", ""], "greater-manchester": ["gmp", ""], btp: ["providers", "British Transport Police"] };
  const trendLink = (slug, name) => {
    const [source, area] = TRENDS[slug] || ["providers", name];
    return "/?" + new URLSearchParams(area ? { source, area } : { source }) + "#nations";
  };
  const shorten = (text, max) => {
    if (text.length <= max) return text;
    const cut = text.slice(0, max);
    return cut.slice(0, cut.lastIndexOf(" ") > 0 ? cut.lastIndexOf(" ") : max).replace(/[,;:.\s]+$/, "") + "…";
  };

  async function fetchJson(url, live = false) {
    const res = await fetch(url, { cache: live ? "no-store" : "no-cache", signal: AbortSignal.timeout?.(live ? 8000 : 20000) });
    if (!res.ok) throw new Error(`HTTP ${res.status} loading ${url}`);
    return res.json();
  }

  async function loadAppeals() {
    try {
      const data = await fetchJson("/v1/appeals", true);
      if (data?.lineage?.object_key === "d1/appeals_public" && Array.isArray(data.items)) {
        return { source: "Live reviewed register", items: data.items, live: true };
      }
    } catch { /* The other sections remain usable when the live register is offline. */ }
    return { source: "Unavailable", items: [], live: false };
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
    if (!historical) return `<p class="muted">The long-run series could not be loaded. Reload the page to try again.</p>`;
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
      <p class="muted" style="margin-top:6px"><strong>${esc(key)}</strong> (${quarters.length} quarters): YE Jun 2013 <strong>${fmtInt(first4)}</strong> → YE Jun 2026 <strong>${fmtInt(last4)}</strong> (${pctChange != null ? `${pctChange > 0 ? "+" : ""}${pctChange.toFixed(1)}%` : "—"}). Home Office recording-rule changes affect long-run counts. <span class="no-print"><a href="/downloads/pfa_quarterly_2012_2026.csv">CSV ↓</a> · <a href="/downloads/pfa_quarterly_2012_2026.parquet">Parquet ↓</a></span></p>`;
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

  function matches(d, f) {
    if (f.nation === "ew" && d.jurisdiction !== "England & Wales") return false;
    if (f.nation === "devolved" && d.jurisdiction === "England & Wales") return false;
    if (f.grade === "DF" ? !["D", "F"].includes(d.transparency_grade) : f.grade !== "all" && d.transparency_grade !== f.grade) return false;
    if (f.quadrant !== "all" && d.quadrant !== f.quadrant) return false;
    const hay = [d.force_name, d.slug, d.jurisdiction, d.wdtk_slug, ALIASES[d.slug], "police constabulary service"].join(" ").toLowerCase().replace(/&/g, "and");
    return f.q.toLowerCase().replace(/&/g, "and").split(/[\s,]+/).filter(Boolean).every((t) => hay.includes(t));
  }

  function drawDirectoryResults() {
    const dir = APP.dossiersBundle?.directory || [];
    const filtered = dir.filter((d) => matches(d, APP.dirFilter));
    $("#dir-count").innerHTML = `Showing <strong>${filtered.length}</strong> of <strong>${dir.length}</strong> UK police forces.`;
    $("#dir-grid").innerHTML = filtered.map((d) => {
      const n = (d.recommended_foi_campaigns || []).length;
      const href = `/dossier/?force=${encodeURIComponent(d.slug)}`;
      return `
            <article class="dir-card">
              <div class="dir-card-top">
                <div>
                  <h2>${esc(d.force_name)}</h2>
                  <span class="muted" style="font-size:12px">${esc(d.jurisdiction)}</span>
                </div>
                <span class="grade-badge ${gradeCls(d.transparency_grade)}" title="Data coverage grade">${d.transparency_grade ? `Grade ${esc(d.transparency_grade)}` : "Separate"}</span>
              </div>
              ${d.quadrant ? `<div>${quadPill(d.quadrant)}</div>` : ""}
              ${d.volume_charge_pct != null ? `<div class="dir-stats">
                <div><span>Charged</span><strong>${fmtPct(d.volume_charge_pct, 1)}</strong></div>
                <div><span>Weighted</span><strong>${fmtPct(d.harm_weighted_charge_pct, 1)}</strong></div>
                <div><span>ONS severity</span><strong>${fmtNum(d.css_fy2024_25, 1)}</strong></div>
              </div>` : `<p class="muted dir-note">Separate statistics. Open the dossier for this force’s own series.</p>`}
              <div class="dir-card-foot">
                <span class="muted" style="font-size:12px">${n} FOI ${n === 1 ? "topic" : "topics"}</span>
                <a class="btn btn-primary" href="${href}" aria-label="Open ${esc(d.force_name)} dossier">Open dossier →</a>
              </div>
            </article>`;
    }).join("") || '<p class="dir-empty">No force matches these filters. <button type="button" class="btn btn-outline" id="dir-reset">Clear filters</button></p>';
    $("#dir-reset")?.addEventListener("click", () => {
      APP.dirFilter = { q: "", nation: "all", grade: "all", quadrant: "all" };
      renderDirectory();
      $("#dir-search").focus();
    });
  }

  function renderDirectory() {
    const root = $("#dossier-root");
    const f = APP.dirFilter;
    const opt = (key, value, label) => `<option value="${esc(value)}" ${f[key] === value ? "selected" : ""}>${esc(label)}</option>`;
    root.innerHTML = `
      <div class="dir-intro">
        <div>
          <span class="kicker">46 UK police forces</span>
          <h1>Force dossiers</h1>
          <p class="muted">Printable briefs for the 43 territorial forces in England and Wales, British Transport Police, Police Scotland and the Police Service of Northern Ireland. Each brings together the charge rates, court statistics, public appeals and information requests available for that force. Grades describe data availability using the Observatory’s own criteria.</p>
        </div>
      </div>

      <div class="charter-box">
        <strong>Reading the figures</strong> · <em>Charged</em> is the share of recorded offences with a charge or summons. <em>Weighted</em> gives more weight to more severe offences. Police count offences, the CPS counts decisions and prosecutions, and courts count cases, so the figures cannot track a case from report to conviction. <a href="/about/#justice">Methods and sources</a>
      </div>

      <section class="paper">
        <div class="dir-controls">
          <label>Search force or nation
            <input type="search" id="dir-search" value="${esc(f.q)}" placeholder="e.g. Dorset, Merseyside, Scotland…" autocomplete="off">
          </label>
          <label>Jurisdiction
            <select id="dir-nation" data-filter="nation">
              ${opt("nation", "all", "All 46 UK forces")}${opt("nation", "ew", "England & Wales territorial (43)")}${opt("nation", "devolved", "Devolved and specialist (3)")}
            </select>
          </label>
          <label>Data coverage grade
            <select id="dir-grade" data-filter="grade">
              ${opt("grade", "all", "All grades")}${opt("grade", "A", "Grade A (90–100)")}${opt("grade", "B", "Grade B (80–89)")}${opt("grade", "C", "Grade C (70–79)")}${opt("grade", "DF", "Grade D–F (below 70)")}
            </select>
          </label>
          <label>Charge rates against the median
            <select id="dir-quadrant" data-filter="quadrant">
              ${opt("quadrant", "all", "All groups")}${Object.entries(QUADRANTS).map(([q, [label]]) => opt("quadrant", q, label)).join("")}
            </select>
          </label>
        </div>
        <p class="muted" id="dir-count" role="status" style="margin-bottom:14px"></p>
        <div class="dir-grid" id="dir-grid"></div>
      </section>
    `;
    drawDirectoryResults();
    $("#dir-search").addEventListener("input", (e) => { APP.dirFilter.q = e.target.value; drawDirectoryResults(); });
    root.querySelectorAll("[data-filter]").forEach((el) => el.addEventListener("change", () => {
      APP.dirFilter[el.dataset.filter] = el.value;
      drawDirectoryResults();
    }));
  }

  function renderSingleForce(slug) {
    const root = $("#dossier-root");
    const db = APP.dossiersBundle;
    const dos = Object.hasOwn(db.dossiers, slug) ? db.dossiers[slug] : null;
    if (!dos) {
      document.title = "Force not found · UK Crime Observatory";
      root.innerHTML = `<h1>Force not found</h1><div class="warning">There is no dossier for <code>${esc(slug)}</code>. <a href="/dossier/">Browse all 46 forces →</a></div>`;
      return;
    }

    document.title = `${dos.force_name} force dossier · UK Crime Observatory`;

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
    const live = Boolean(APP.appeals?.live);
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

    const campById = new Map((APP.foi?.campaigns || []).map((c) => [c.id, c]));
    const regime = APP.foi?.regimes?.[dos.wdtk_slug];
    const foiLink = (cid) => "/?" + esc(new URLSearchParams(cid ? { campaign: cid, authority: dos.wdtk_slug } : { authority: dos.wdtk_slug }).toString()) + "#foi";
    const outcomesLink = (id) => "/?" + esc(new URLSearchParams({ force: dos.force_name, offence: id }).toString()) + "#outcomes";
    const offenceRows = (rows) => rows.map((x) => `<tr><td><a href="${outcomesLink(x.id)}">${esc(x.name)}</a></td><td class="num">${fmtInt(x.recorded)}</td><td class="num"><strong>${fmtPct(x.charge_pct, 1)}</strong></td><td class="num muted">${x.bench_pct != null ? fmtPct(x.bench_pct, 1) : "—"}</td></tr>`).join("");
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
          <span class="kicker"><a href="/dossier/" class="no-print">← All 46 forces</a><span class="no-print"> · </span>Force dossier</span>
          <h1>${esc(dos.force_name)}</h1>
          <p class="muted">
            ${esc(dos.jurisdiction)}
            ${dos.pfa_code ? ` · ONS code <code>${esc(dos.pfa_code)}</code>` : ""}
            ${dos.population_mid2025 ? ` · Mid-2025 population <strong>${fmtInt(dos.population_mid2025)}</strong>${dos.suppress_per_capita_default ? " (rates per resident withheld)" : ""}` : ""}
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

      ${caveats.length ? `<div class="warning"><strong>Before you compare:</strong><ul style="margin:6px 0 0;padding-left:18px">${caveats.map((c) => `<li>${esc(c)}</li>`).join("")}</ul></div>` : ""}

      <!-- STAGE 1: CRIME & HARM OUTCOMES -->
      <section class="paper">
        <div class="paper-head">
          <div>
            <span class="kicker">1 · Recorded crime and severity</span>
            <h2>Charge or summons rates by count and severity</h2>
            <span class="unit-tag">Unit: ${esc(po.unit || "Police-recorded offences")}</span>
          </div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            ${quadPill(po.quadrant)}
            <span class="grade-badge ${gradeCls(tr?.grade)}">${tr ? `Coverage ${esc(tr.grade)} · ${fmtNum(tr.score_0_100, 1)}/100` : "Separate system"}</span>
          </div>
        </div>

        <div class="kpi-grid-4">
          <div class="kpi-box">
            <span class="lbl">Recorded offences (${esc(po.period || "YE Jun 2026")})</span>
            <span class="val">${fmtInt(po.recorded)}</span>
            <span class="det">${po.qa_status ? "Data check · " + esc(po.qa_status) : "Outside this series"}${po.mean_severity_per_offence != null ? ` · Mean severity ${fmtNum(po.mean_severity_per_offence, 1)}` : ""}</span>
          </div>
          <div class="kpi-box">
            <span class="lbl">Unweighted → weighted</span>
            <span class="val">${po.volume_charge_pct != null ? `${fmtPct(po.volume_charge_pct, 2)} → ${fmtPct(po.harm_weighted_charge_pct, 2)}` : "Separate series"}</span>
            <span class="det">${po.volume_minus_harm_gap_pp != null ? `Gap ${fmtSignedPP(po.volume_minus_harm_gap_pp)} · Weighted rate 95% CI [${fmtNum(po.harm_charge_ci95?.[0], 2)}, ${fmtNum(po.harm_charge_ci95?.[1], 2)}%]` : "Counted under separate rules"}</span>
          </div>
          <div class="kpi-box">
            <span class="lbl">Weighted outcomes</span>
            <span class="val">${po.harm_weighted_victim_attrition_pct != null ? `${fmtPct(po.harm_weighted_victim_attrition_pct, 1)} without victim support` : "—"}</span>
            <span class="det">${po.harm_weighted_no_suspect_pct != null ? `No suspect ${fmtPct(po.harm_weighted_no_suspect_pct, 1)}` : "See this nation’s own series"}</span>
          </div>
          <div class="kpi-box">
            <span class="lbl">ONS crime severity (2024–25)</span>
            <span class="val">${css?.css_fy2024_25 != null ? fmtNum(css.css_fy2024_25, 2) : "—"}</span>
            <span class="det">${css?.css_national_rank != null ? `Rank ${fmtInt(css.css_national_rank)} of 43 · ${css.css_5yr_change_pct > 0 ? "+" : ""}${fmtNum(css.css_5yr_change_pct, 1)}% over five years` : "Not published for this force"}</span>
          </div>
        </div>

        ${extremes ? `
          <p class="muted">The tables use estimates adjusted for small counts. Force % is the modelled local rate and Bench % is the expected rate for the local offence mix.</p>
          <div class="grid-2" style="margin-top:16px">
            <div>
              <h3>Highest charge rates (30+ offences)</h3>
              <div class="table-scroll"><table class="data-table"><thead><tr><th>Offence group</th><th class="num">Recorded</th><th class="num">Force %</th><th class="num">Bench %</th></tr></thead>
              <tbody>${offenceRows(extremes.top)}</tbody></table></div>
            </div>
            <div>
              <h3>Lowest charge rates (30+ offences)</h3>
              <div class="table-scroll"><table class="data-table"><thead><tr><th>Offence group</th><th class="num">Recorded</th><th class="num">Force %</th><th class="num">Bench %</th></tr></thead>
              <tbody>${offenceRows(extremes.bottom)}</tbody></table></div>
            </div>
          </div>` : isEW && !APP.allCrime ? `<p class="muted" style="margin-top:14px">Offence breakdowns could not be loaded. Reload the page to try again.</p>` : ""}

        <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:14px" class="no-print">
          ${isEW ? `<a class="btn btn-outline" href="/?force=${encodeURIComponent(dos.force_name)}#map">Show on map</a>
          <a class="btn btn-outline" href="/?force=${encodeURIComponent(dos.force_name)}#outcomes">Compare 28 offence groups</a>
          <a class="btn btn-outline" href="/?force=${encodeURIComponent(slug)}#justice">Compare severity and justice</a>
          <a class="btn btn-outline" href="${esc(trendLink(slug, dos.force_name))}">Monthly trend</a>`
          : `<a class="btn btn-primary" href="${esc(trendLink(slug, dos.force_name))}">Explore this series in UK trends →</a>
          ${slug === "btp" ? '<a class="btn btn-outline" href="/downloads/btp_outcomes.csv">Download BTP outcomes</a>' : `<a class="btn btn-outline" href="/?force=${encodeURIComponent(dos.force_name)}#map">Show on map</a>`}`}
        </div>
      </section>

      <!-- STAGE 2: DOWNSTREAM JUSTICE PIPELINE (STRICTLY UNIT-SEPARATED) -->
      <section class="paper">
        <div class="paper-head">
          <div>
            <span class="kicker">2 · Separate agency statistics</span>
            <h2>Prosecutions, Crown Court cases and asset recovery</h2>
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
            <span class="kicker">3 · Long-run context and transparency</span>
            <h2>Recorded crime since 2012 and data coverage</h2>
          </div>
        </div>
        <div class="grid-2">
          <div>
            <h3>Recorded crime by quarter</h3>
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
            <span class="kicker">4 · Public appeals and property recovery</span>
            <h2>Active public appeals (${live ? forceAppeals.length : "unavailable"})</h2>
            <p class="muted">${esc(APP.appeals?.source || "Unavailable")} · Reviewed property appeals only. A gap here says nothing about total crime.</p>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap" class="no-print">
            <a class="btn btn-primary" href="/find/#force=${encodeURIComponent(slug)}">Find similar reports →</a>
            <a class="btn btn-outline" href="/recover/">Recovery kit</a>
            <a class="btn btn-outline" href="/sources/#${encodeURIComponent(slug)}">Appeal sources</a>
          </div>
        </div>
        ${corridorHtml}
        ${forceAppeals.length ? `
          <div class="table-scroll">
            <table class="data-table appeals-table">
              <thead><tr><th>Reference</th><th>Place</th><th>Category</th><th>Dates</th><th>Summary and source</th></tr></thead>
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
          </div>` : `<p class="muted">${live ? "No reviewed property appeals are listed for this force." : "The live appeal register could not be reached."} Check <a href="/sources/#${encodeURIComponent(slug)}">where this force publishes appeals</a> or use the <a href="/recover/">recovery kit</a>.</p>`}
      </section>

      <!-- STAGE 5: FORCE-TAILORED CITIZEN FOI QUEUE -->
      <section class="paper">
        <div class="paper-head">
          <div>
            <span class="kicker">5 · Freedom of information</span>
            <h2>Draft requests for this force (${recCamps.length})</h2>
            <p class="muted">Each draft opens in FOI requests, where you can check earlier disclosures and reserve the topic to avoid duplicates.</p>
          </div>
          ${recCamps.length ? `<a class="btn btn-outline no-print" href="${foiLink("")}">Open FOI requests →</a>` : ""}
        </div>
        <div class="foi-grid">
          ${recCamps.map((cid) => {
            const c = campById.get(cid);
            return `
              <article class="foi-tile">
                <div><span class="pill pill-navy">${esc(cid)}</span> ${regime ? `<span class="pill pill-slate">${esc(regime)}</span>` : ""}</div>
                <h3>${esc(c?.title || "FOI topic " + cid)}</h3>
                ${c ? `<p class="muted" style="font-size:12.5px">${esc(shorten(c.why_it_matters || "", 175))}</p>` : ""}
                <div class="no-print foi-tile-action"><a class="btn btn-outline" href="${foiLink(cid)}">Review draft →</a></div>
              </article>`;
          }).join("") || '<p class="muted">No draft topics cover this force.</p>'}
        </div>
      </section>
    `;

    $("#dos-force-switch")?.addEventListener("change", (e) => {
      const next = e.target.value;
      const u = new URL(window.location.href);
      u.searchParams.set("force", next);
      history.pushState(null, "", u.toString());
      renderSingleForce(next);
      $("#dos-force-switch")?.focus({ preventScroll: true });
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

  // The directory needs one file. A single dossier adds its context on demand.
  let contextLoading = null;
  function loadContext() {
    return contextLoading ??= Promise.all([
      fetchJson("/data/dossier_context.json").catch(() => null),
      fetchJson("/data/uk_town_centroids.json").catch(() => null),
      loadAppeals(),
    ]).then(([context, centroids, appeals]) => {
      APP.historical = context?.history || null;
      APP.allCrime = context?.outcomes || null;
      APP.foi = context?.foi || null;
      APP.centroids = centroids;
      APP.appeals = appeals;
      if (!context) contextLoading = null;
    });
  }

  let routeSeq = 0;
  async function route() {
    const seq = ++routeSeq;
    const status = $("#dossier-status");
    const rawForce = new URLSearchParams(window.location.search).get("force");
    if (!rawForce) {
      status.hidden = true;
      document.title = "Force dossiers · UK Crime Observatory";
      renderDirectory();
      return;
    }
    const slug = resolveForceSlug(rawForce, APP.dossiersBundle);
    if (slug) {
      status.hidden = false;
      status.className = "status-note";
      status.textContent = "Loading force dossier…";
      await loadContext();
      if (seq !== routeSeq) return;
    }
    status.hidden = true;
    renderSingleForce(slug || rawForce);
  }

  async function init() {
    const status = $("#dossier-status");
    status.hidden = false;
    status.className = "status-note";
    if (new URLSearchParams(window.location.search).get("force")) loadContext();
    try {
      APP.dossiersBundle = await fetchJson("/data/dossiers_bundle.json");
    } catch (err) {
      console.warn(err);
      status.className = "warning";
      status.innerHTML = 'Force dossiers could not be loaded. <button type="button" class="btn btn-outline">Try again</button>';
      status.querySelector("button").onclick = init;
      return;
    }
    route();
    window.addEventListener("popstate", route);
    window.CommandPalette?.init({
      onNavigate(href) {
        const url = new URL(href, location.href);
        if (url.pathname !== "/dossier/") return false;
        history.pushState(null, "", url.pathname + url.search);
        route();
        window.scrollTo(0, 0);
        return true;
      },
    });
  }

  init();
})();
