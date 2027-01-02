/* UK Crime & Justice Open Observatory — Justice & Harm Workspace
 * Renders Tab #panel-justice ("Justice & harm") with 4 interactive sub-views:
 *   1. Harm vs. Volume (43-force interactive SVG quadrant scatter + inspector + sortable table)
 *   2. Courts & Prisons (Crown Court backlog/timeliness/offence-share + Remand/93w HMPPS + TEST-01/02/03)
 *   3. Economic Crime (POCA 6-yr non-additive grouped SVG bar + ARIS top/bottom + TEST-04)
 *   4. Immigration (FNO 67-quarter structural audit + Ret_02d composition + Missing Denominator + CAMP-05/06)
 * Strictly enforces unit-separation charter; zero PII; zero external network requests.
 */
(function (root) {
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

  function fmtPct(v, digits = 2) {
    if (v === null || v === undefined || !Number.isFinite(Number(v))) return "—";
    return `${Number(v).toFixed(digits)}%`;
  }

  function fmtSignedPP(v, digits = 2) {
    if (v === null || v === undefined || !Number.isFinite(Number(v))) return "—";
    const n = Number(v);
    return `${n > 0 ? "+" : ""}${n.toFixed(digits)} pp`;
  }

  function fmtP(p) {
    if (p === null || p === undefined || !Number.isFinite(Number(p))) return "—";
    const n = Number(p);
    if (n < 0.0005) return "<0.001";
    return n.toFixed(4);
  }

  function parseCsv(text) {
    const rows = [];
    let row = [];
    let cell = "";
    let inQuotes = false;
    for (let i = 0; i < text.length; i++) {
      const ch = text[i];
      if (inQuotes) {
        if (ch === '"' && text[i + 1] === '"') {
          cell += '"';
          i++;
        } else if (ch === '"') {
          inQuotes = false;
        } else {
          cell += ch;
        }
      } else if (ch === '"') {
        inQuotes = true;
      } else if (ch === ",") {
        row.push(cell);
        cell = "";
      } else if (ch === "\n" || ch === "\r") {
        if (ch === "\r" && text[i + 1] === "\n") i++;
        row.push(cell);
        cell = "";
        if (row.length > 1 || row[0] !== "") rows.push(row);
        row = [];
      } else {
        cell += ch;
      }
    }
    if (cell !== "" || row.length) {
      row.push(cell);
      rows.push(row);
    }
    if (!rows.length) return [];
    const header = rows[0];
    return rows.slice(1).map((r) => {
      const obj = {};
      for (let j = 0; j < header.length; j++) obj[header[j]] = r[j] ?? "";
      return obj;
    });
  }

  function quadrantColor(q, isQaFlagged) {
    if (isQaFlagged) return "#d97706";
    switch (q) {
      case "High-Volume / High-Harm": return "#047857";
      case "High-Volume / Low-Harm": return "#d97706";
      case "Low-Volume / High-Harm": return "#1d4ed8";
      default: return "#b91c1c";
    }
  }

  // Quadrants compare each force's two charge rates with the force medians.
  const QUADRANTS = {
    "High-Volume / High-Harm": "Both rates above median",
    "High-Volume / Low-Harm": "Only unweighted rate above median",
    "Low-Volume / High-Harm": "Only weighted rate above median",
    "Low-Volume / Low-Harm": "Both rates below median",
  };
  const quadrantLabel = (q) => QUADRANTS[q] || q || "";
  const VIEWS = ["harm", "courts", "poca", "fno"];
  // Round an axis maximum up so no value is clipped.
  function niceMax(values, floor, step) {
    const top = Math.max(0, ...values.filter(Number.isFinite));
    return top <= floor ? floor : Math.ceil(top / step) * step;
  }

  function quadrantBadgeCls(q) {
    switch (q) {
      case "High-Volume / High-Harm": return "pill-emerald";
      case "High-Volume / Low-Harm": return "pill-amber";
      case "Low-Volume / High-Harm": return "pill-navy";
      case "Low-Volume / Low-Harm": return "pill-crimson";
      default: return "pill-slate";
    }
  }

  function gradeCls(g) {
    if (g === "A") return "grade-a";
    if (g === "B") return "grade-b";
    if (g === "C") return "grade-c";
    return "grade-df";
  }

  const STATE = {
    loaded: false,
    loading: null,
    bundle: null,
    fnoRows67: null,
    hmppsWeekly: null,
    view: "harm",
    selectedForceSlug: "dorset",
    quadrantFilter: "all",
    search: "",
    sortKey: "harm_weighted_charge_pct",
    sortDir: "desc",
    onJumpFoi: null,
    onChange: null,
    bound: false,
  };

  async function fetchJson(path) {
    const res = await fetch(path, { cache: "no-cache" });
    if (!res.ok) throw new Error(`HTTP ${res.status} loading ${path}`);
    return res.json();
  }

  async function ensureLoaded() {
    if (STATE.loaded) return STATE.bundle;
    if (STATE.loading) return STATE.loading;
    STATE.loading = (async () => {
      STATE.bundle = await fetchJson("./data/justice_bundle.json");
      STATE.loaded = true;
      return STATE.bundle;
    })();
    try {
      return await STATE.loading;
    } finally {
      STATE.loading = null;
    }
  }

  async function ensureFno67Loaded() {
    if (STATE.fnoRows67) return STATE.fnoRows67;
    try {
      const res = await fetch("./downloads/fno_returns_quarterly.csv", { cache: "no-cache" });
      if (!res.ok) return null;
      const rows = parseCsv(await res.text())
        .filter((r) => r.table_section === "quarterly_aggregate" && r.period && r.fno_returns_count !== "")
        .map((r) => ({
          period: r.period,
          year: Number(r.year),
          fno: Number(r.fno_returns_count),
          enforced: r.uk_all_enforced_returns !== "" ? Number(r.uk_all_enforced_returns) : null,
          voluntary: r.uk_all_voluntary_returns !== "" ? Number(r.uk_all_voluntary_returns) : null,
        }));
      if (rows.length >= 60) STATE.fnoRows67 = rows;
      return STATE.fnoRows67;
    } catch (_e) {
      return null;
    }
  }

  async function ensureHmppsWeeklyLoaded() {
    if (STATE.hmppsWeekly) return STATE.hmppsWeekly;
    try {
      const res = await fetch("./downloads/hmpps_prison_capacity.csv", { cache: "no-cache" });
      if (!res.ok) return null;
      const rows = parseCsv(await res.text())
        .filter((r) => r.series_granularity === "weekly_hmpps_estate" && r.snapshot_date && r.headroom_places !== "")
        .map((r) => ({
          date: r.snapshot_date,
          pop: Number(r.total_population),
          cap: Number(r.usable_operational_capacity),
          headroom: Number(r.headroom_places),
          occ: Number(r.occupancy_pct),
        }))
        .sort((a, b) => a.date.localeCompare(b.date));
      if (rows.length >= 20) STATE.hmppsWeekly = rows;
      return STATE.hmppsWeekly;
    } catch (_e) {
      return null;
    }
  }

  /* ===================================================================== */
  /* SUB-VIEW 1: HARM vs. VOLUME (43-FORCE QUADRANT + INSPECTOR + TABLE)   */
  /* ===================================================================== */
  function renderHarmScatterSvg(scorecards, bench) {
    const W = 680, H = 415;
    const pad = { l: 54, r: 28, t: 30, b: 44 };
    const pw = W - pad.l - pad.r;
    const ph = H - pad.t - pad.b;

    const valid = scorecards.filter((r) => r.volume_charge_pct != null && r.harm_weighted_charge_pct != null);
    const xs = valid.map((r) => r.volume_charge_pct), ys = valid.map((r) => r.harm_weighted_charge_pct);
    const xMin = Math.min(4.5, Math.floor(Math.min(...xs) - 0.5)), xMax = Math.max(15.0, Math.ceil(Math.max(...xs) + 0.5));
    const yMin = Math.min(3.5, Math.floor(Math.min(...ys) - 0.5)), yMax = Math.max(13.0, Math.ceil(Math.max(...ys) + 0.5));
    const ticks = (lo, hi) => { const out = []; for (let v = Math.ceil(lo / 2) * 2; v <= hi; v += 2) out.push(v); return out; };
    const xOf = (v) => pad.l + ((Math.max(xMin, Math.min(xMax, v)) - xMin) / (xMax - xMin)) * pw;
    const yOf = (v) => pad.t + ph - ((Math.max(yMin, Math.min(yMax, v)) - yMin) / (yMax - yMin)) * ph;

    const medVol = bench?.median_volume_charge_pct ?? 9.26;
    const medHarm = bench?.median_harm_weighted_charge_pct ?? 7.57;

    // Parity line y = x clipped to plot box
    const pLo = Math.max(xMin, yMin);
    const pHi = Math.min(xMax, yMax);

    const gridX = ticks(xMin, xMax).map((v) => {
      const x = xOf(v);
      return `<line x1="${x.toFixed(1)}" y1="${pad.t}" x2="${x.toFixed(1)}" y2="${pad.t + ph}" stroke="#e2e8f0"/>
              <text x="${x.toFixed(1)}" y="${H - 22}" text-anchor="middle" font-size="10.5" fill="#475569">${v}%</text>`;
    }).join("");

    const gridY = ticks(yMin, yMax).map((v) => {
      const y = yOf(v);
      return `<line x1="${pad.l}" y1="${y.toFixed(1)}" x2="${W - pad.r}" y2="${y.toFixed(1)}" stroke="#e2e8f0"/>
              <text x="${pad.l - 8}" y="${(y + 3.5).toFixed(1)}" text-anchor="end" font-size="10.5" fill="#475569">${v}%</text>`;
    }).join("");

    const labelledSlugs = new Set([
      "merseyside", "cheshire", "metropolitan", "gloucestershire", "wiltshire",
      "northamptonshire", "lincolnshire", "west-mercia", "dorset", "greater-manchester",
      "humberside", "bedfordshire", "south-wales", "city-of-london",
    ]);

    const labelOffsets = {
      "merseyside": [9, -6, "start"],
      "cheshire": [9, 12, "start"],
      "south-wales": [-9, -6, "end"],
      "metropolitan": [-8, -8, "end"],
      "gloucestershire": [8, 4, "start"],
      "wiltshire": [8, 12, "start"],
      "northamptonshire": [8, 12, "start"],
      "lincolnshire": [8, 4, "start"],
      "west-mercia": [8, -6, "start"],
      "dorset": [-8, 13, "end"],
      "greater-manchester": [8, -7, "start"],
      "humberside": [9, -6, "start"],
      "bedfordshire": [-8, -7, "end"],
      "city-of-london": [-9, 4, "end"],
    };

    const labelLayer = [];
    const points = valid.map((r) => {
      const cx = xOf(r.volume_charge_pct);
      const cy = yOf(r.harm_weighted_charge_pct);
      const isSel = r.slug === STATE.selectedForceSlug;
      const isQa = r.is_qa_clean === 0;
      const isCol = r.suppress_per_capita_default === 1;
      const css = Number(r.css_fy2024_25 || 15);
      const rad = Math.max(5.2, Math.min(11.5, 4.2 + Math.sqrt(Math.max(4, css)) * 1.35));
      const fill = quadrantColor(r.quadrant, isQa);
      const title = `${r.force}: unweighted ${fmtPct(r.volume_charge_pct, 2)} · weighted ${fmtPct(r.harm_weighted_charge_pct, 2)} (${fmtSignedPP(r.volume_minus_harm_gap_pp)})${r.css_fy2024_25 != null ? ` · ONS severity ${fmtNum(r.css_fy2024_25, 1)}` : ""}`;

      let shape = "";
      if (isQa) {
        const s = rad + 1.5;
        shape = `<polygon points="${cx.toFixed(1)},${(cy - s).toFixed(1)} ${(cx - s).toFixed(1)},${(cy + s).toFixed(1)} ${(cx + s).toFixed(1)},${(cy + s).toFixed(1)}" fill="${fill}" fill-opacity="0.88" stroke="${isSel ? "#0f172a" : "#ffffff"}" stroke-width="${isSel ? 2.4 : 1.2}"/>`;
      } else if (isCol) {
        const s = rad + 1;
        shape = `<polygon points="${cx.toFixed(1)},${(cy - s).toFixed(1)} ${(cx + s).toFixed(1)},${cy.toFixed(1)} ${cx.toFixed(1)},${(cy + s).toFixed(1)} ${(cx - s).toFixed(1)},${cy.toFixed(1)}" fill="#0f4c81" fill-opacity="0.9" stroke="${isSel ? "#0f172a" : "#ffffff"}" stroke-width="${isSel ? 2.4 : 1.2}"/>`;
      } else {
        shape = `<circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${rad.toFixed(1)}" fill="${fill}" fill-opacity="${isSel ? 0.98 : 0.78}" stroke="${isSel ? "#0f172a" : "#ffffff"}" stroke-width="${isSel ? 2.5 : 1.1}"/>`;
      }
      const halo = isSel
        ? `<circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${(rad + 4.5).toFixed(1)}" fill="none" stroke="#0f172a" stroke-width="1.6" stroke-dasharray="3 2"/>`
        : "";

      if (labelledSlugs.has(r.slug) || isSel) {
        const off = labelOffsets[r.slug] || [8, -6, "start"];
        const shortName = r.force
          .replace("Metropolitan Police", "Met Police")
          .replace("Greater Manchester", "GMP")
          .replace("London, City of", "City of London")
          .replace("Northamptonshire", "Northants")
          .replace("Gloucestershire", "Gloucs");
        labelLayer.push(`<text x="${(cx + off[0]).toFixed(1)}" y="${(cy + off[1]).toFixed(1)}" text-anchor="${off[2]}" font-size="${isSel ? "10.5" : "9.5"}" font-weight="${isSel ? "750" : "600"}" fill="#0f172a">${esc(shortName)}</text>`);
      }

      return `<g class="jh-pt" data-force-slug="${esc(r.slug)}" tabindex="0" role="button" aria-label="${esc(title)}" style="cursor:pointer">
        <title>${esc(title)}</title>
        ${halo}${shape}
      </g>`;
    }).join("");

    const mx = xOf(medVol);
    const my = yOf(medHarm);

    const count = (q) => scorecards.filter((r) => r.quadrant === q).length;
    const swatch = ["emerald", "amber", "blue", "crimson"];
    return `
      <div class="causal-legend" style="margin-bottom:8px">
        ${Object.entries(QUADRANTS).map(([q, label], i) => `<span><i class="lg-bar-${swatch[i]}"></i> ${label} (${count(q)})</span>`).join("")}
        <span><i class="lg-dash-slate"></i> Equal rates</span>
        <span class="muted-note" style="display:inline">Bubble size reflects ONS severity FY24–25 · ▲ QA-flagged · ◆ City of London</span>
      </div>
      <svg viewBox="0 0 ${W} ${H}" role="group" aria-label="Unweighted and severity-weighted charge rates for 43 forces" id="jh-scatter-svg">
        <rect x="${pad.l}" y="${pad.t}" width="${pw}" height="${ph}" fill="#fbfcfd" stroke="#cbd5e1" pointer-events="none"/>
        <g pointer-events="none">
          ${gridX}
          ${gridY}
          <line x1="${xOf(pLo).toFixed(1)}" y1="${yOf(pLo).toFixed(1)}" x2="${xOf(pHi).toFixed(1)}" y2="${yOf(pHi).toFixed(1)}" stroke="#64748b" stroke-width="1.3" stroke-dasharray="5 4"/>
          <text x="${(xOf(pHi) - 6).toFixed(1)}" y="${(yOf(pHi) + 14).toFixed(1)}" text-anchor="end" font-size="9.5" fill="#475569">Equal rates</text>
          <line x1="${mx.toFixed(1)}" y1="${pad.t}" x2="${mx.toFixed(1)}" y2="${pad.t + ph}" stroke="#0f766e" stroke-width="1.2" stroke-dasharray="3 3" opacity="0.75"/>
          <line x1="${pad.l}" y1="${my.toFixed(1)}" x2="${W - pad.r}" y2="${my.toFixed(1)}" stroke="#0f766e" stroke-width="1.2" stroke-dasharray="3 3" opacity="0.75"/>
          <text x="${(W - pad.r - 6).toFixed(1)}" y="${pad.t + 14}" text-anchor="end" font-size="9.5" font-weight="700" fill="#047857">Both above</text>
          <text x="${(pad.l + 6).toFixed(1)}" y="${pad.t + 14}" font-size="9.5" font-weight="700" fill="#1d4ed8">Weighted only</text>
          <text x="${(W - pad.r - 6).toFixed(1)}" y="${pad.t + ph - 8}" text-anchor="end" font-size="9.5" font-weight="700" fill="#b45309">Unweighted only</text>
          <text x="${(pad.l + 6).toFixed(1)}" y="${pad.t + ph - 8}" font-size="9.5" font-weight="700" fill="#b91c1c">Both below</text>
        </g>
        ${points}
        <g pointer-events="none">${labelLayer.join("")}</g>
        <text x="${pad.l + pw / 2}" y="${H - 4}" text-anchor="middle" font-size="11" font-weight="600" fill="#1e293b">Unweighted charge rate (year to June 2026) · Median ${medVol.toFixed(2)}%</text>
        <text transform="translate(15,${(pad.t + ph / 2).toFixed(1)}) rotate(-90)" text-anchor="middle" font-size="11" font-weight="600" fill="#1e293b">Severity-weighted charge rate</text>
      </svg>`;
  }

  function renderHarmInspector(row) {
    if (!row) return `<p class="muted-note">Select a police force on the chart or table to inspect its multi-agency metrics.</p>`;
    const qaWarn = row.is_qa_clean === 0
      ? `<div class="banner-warning" style="margin:8px 0;padding:8px 10px;font-size:12px"><strong>QA Flagged:</strong> ${esc(row.qa_status)} (${fmtInt(row.neg_pending_codes_excluded)} negative-pending codes excluded).</div>`
      : "";
    const colWarn = row.suppress_per_capita_default === 1
      ? `<div class="guardrail-strip" style="margin:8px 0"><strong>Denominator Note:</strong> City of London has about ${fmtInt(row.population_mid2025 || 15600)} residents and far more daytime visitors, so rates per resident are unsuitable. Counts are retained.</div>`
      : "";

    return `
      <div class="jh-inspector-head">
        <div>
          <p class="section-kicker">Selected police force</p>
          <h3>${esc(row.force)}</h3>
        </div>
        <span class="grade-pill ${gradeCls(row.transparency_grade)}" title="Observatory data coverage score">Coverage ${esc(row.transparency_grade)} · ${fmtNum(row.transparency_score, 0)}/100</span>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin:6px 0 10px">
        <span class="pill ${quadrantBadgeCls(row.quadrant)}">${esc(quadrantLabel(row.quadrant))}</span>
        <span class="pill pill-slate">${row.css_fy2024_25 != null ? `ONS severity ${fmtNum(row.css_fy2024_25, 1)} · rank ${fmtInt(row.css_national_rank)} of 43` : "ONS severity not published"}</span>
      </div>
      ${qaWarn}${colWarn}
      <div class="causal-kpi-grid">
        <div class="mini-kpi">
          <span class="lbl">Unweighted → weighted</span>
          <span class="val">${fmtPct(row.volume_charge_pct, 2)} → ${fmtPct(row.harm_weighted_charge_pct, 2)}</span>
          <span class="det">Gap: ${fmtSignedPP(row.volume_minus_harm_gap_pp)} · Weighted rate 95% CI [${fmtNum(row.harm_charge_ci95_lo, 2)}, ${fmtNum(row.harm_charge_ci95_hi, 2)}%]</span>
        </div>
        <div class="mini-kpi">
          <span class="lbl">Weighted outcomes</span>
          <span class="val">${fmtPct(row.harm_weighted_victim_attrition_pct, 1)} without victim support</span>
          <span class="det">No suspect ${fmtPct(row.harm_weighted_no_suspect_pct, 1)} · Pending: ${fmtPct(row.harm_weighted_pending_pct, 1)}</span>
        </div>
        <div class="mini-kpi">
          <span class="lbl">CPS by referring force · ${esc(row.cps_area || "—")} area</span>
          <span class="val">Charge ${fmtPct(row.cps_pfa_charge_rate_pct, 1)}</span>
          <span class="det">Conviction ${fmtPct(row.cps_pfa_conviction_rate_pct, 1)} · ${fmtNum(row.cps_pfa_avg_days_ref_to_charge, 0)}d ref→charge <br><em>Legal decisions and completed prosecutions · year to June 2026</em></span>
        </div>
        <div class="mini-kpi">
          <span class="lbl">Crown Court (${esc(row.lcjb_area || "—")})</span>
          <span class="val">${fmtInt(row.lcjb_open_cases_2026q3)} open</span>
          <span class="det">${row.lcjb_open_cases_per_100k != null ? `${fmtNum(row.lcjb_open_cases_per_100k, 1)}/100k · ` : ""}POCA ARIS £${fmtNum(row.poca_aris_fy2025_26_gbp_m, 2)}m<br><em>Unit: MoJ Crown cases / ARIS £m</em></span>
        </div>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px">
        <a class="btn btn-primary" href="/dossier/?force=${encodeURIComponent(row.slug)}">Open force dossier →</a>
        <a class="btn btn-outline" href="/?force=${encodeURIComponent(row.force)}#outcomes">Compare outcomes</a>
      </div>
    `;
  }

  function renderHarmView(bundle) {
    const hv = bundle.harm_vs_volume || {};
    const scorecards = hv.force_scorecards || [];
    const bench = hv.national_ew_benchmark_clean42 || {};
    const corr = hv.correlation_volume_vs_harm_clean42 || {};

    const selRow = scorecards.find((r) => r.slug === STATE.selectedForceSlug) || scorecards[0];
    if (selRow) STATE.selectedForceSlug = selRow.slug;

    // Filter + sort table rows
    const qLower = STATE.search.trim().toLowerCase();
    let rows = scorecards.filter((r) => {
      if (STATE.quadrantFilter === "qa_flagged" && r.is_qa_clean !== 0) return false;
      if (STATE.quadrantFilter !== "all" && STATE.quadrantFilter !== "qa_flagged" && r.quadrant !== STATE.quadrantFilter) return false;
      if (qLower && !r.force.toLowerCase().includes(qLower) && !(r.cps_area || "").toLowerCase().includes(qLower)) return false;
      return true;
    });
    const k = STATE.sortKey;
    const dir = STATE.sortDir === "asc" ? 1 : -1;
    rows = [...rows].sort((a, b) => {
      const av = a[k], bv = b[k];
      if (av == null || bv == null) return Number(av == null) - Number(bv == null);
      if (typeof av === "string" || typeof bv === "string") return dir * String(av).localeCompare(String(bv));
      return dir * (Number(av) - Number(bv));
    });

    const thBtn = (key, label, num = true) => {
      const active = STATE.sortKey === key;
      const arrow = active ? `<span aria-hidden="true">${STATE.sortDir === "asc" ? " ▲" : " ▼"}</span>` : "";
      const sort = active ? (STATE.sortDir === "asc" ? "ascending" : "descending") : "none";
      return `<th class="${num ? "num" : ""}" aria-sort="${sort}"><button type="button" class="jh-sort-btn${active ? " is-active" : ""}" data-sort-key="${esc(key)}">${esc(label)}${arrow}</button></th>`;
    };

    return `
      <div class="causal-stage-grid">
        <article class="card">
          <div class="card-head">
            <div>
              <p class="section-kicker">43 Territorial Forces · ${fmtInt(hv.active_offence_codes_matched)}/129 Active Codes (${fmtNum(hv.code_weight_coverage_pct, 1)}% ONS CSS Coverage)</p>
              <h3>How does weighting by severity change the charge rate?</h3>
              <p class="card-sub">For the year to June 2026, ${fmtPct(bench.volume_charge_pct, 2)} of ${fmtInt(bench.recorded_modelled)} offences led to a charge or summons across 42 forces. Giving more weight to offences with higher ONS severity scores puts the rate at ${fmtPct(bench.harm_weighted_charge_pct, 2)}. Humberside is excluded from both figures because of inconsistent source counts.</p>
              <p class="card-sub">The dashed guides show the force medians. High and low refer to charge rates. The model intervals hold offence counts fixed and exclude recording error and pending outcomes. Pearson r = ${fmtNum(corr.pearson_r, 3)} · Spearman ρ = ${fmtNum(corr.spearman_rho, 3)}.</p>
            </div>
          </div>
          <div class="svg-wrap" id="jh-scatter-wrap">${renderHarmScatterSvg(scorecards, bench)}</div>
        </article>

        <article class="card" id="jh-force-inspector">
          ${renderHarmInspector(selRow)}
        </article>
      </div>

      <article class="card">
        <div class="card-head">
          <div>
            <p class="section-kicker">43 forces · each source counts a different population</p>
            <h3>Charge rates, crime severity, prosecutions and open court cases</h3>
          </div>
          <div class="jh-table-filters">
            <input type="search" id="jh-force-search" value="${esc(STATE.search)}" placeholder="Filter force or CPS area…" aria-label="Filter force or CPS area">
            <select id="jh-quadrant-filter" aria-label="Filter by charge rate group">
              <option value="all" ${STATE.quadrantFilter === "all" ? "selected" : ""}>All 43 forces</option>
              ${Object.entries(QUADRANTS).map(([q, label]) => `<option value="${esc(q)}" ${STATE.quadrantFilter === q ? "selected" : ""}>${esc(label)}</option>`).join("")}
              <option value="qa_flagged" ${STATE.quadrantFilter === "qa_flagged" ? "selected" : ""}>Data quality flag</option>
            </select>
          </div>
        </div>
        <div class="table-scroll" tabindex="0">
          <table class="data-table jh-table">
            <thead>
              <tr>
                ${thBtn("force", "Police force", false)}
                ${thBtn("volume_charge_pct", "Unweighted")}
                ${thBtn("harm_weighted_charge_pct", "Weighted")}
                ${thBtn("volume_minus_harm_gap_pp", "Difference")}
                ${thBtn("harm_weighted_victim_attrition_pct", "No victim support")}
                ${thBtn("css_fy2024_25", "ONS severity")}
                ${thBtn("cps_pfa_charge_rate_pct", "CPS charged")}
                ${thBtn("lcjb_open_cases_2026q3", "Crown Court open")}
                ${thBtn("transparency_score", "Coverage")}
                <th>Dossier</th>
              </tr>
            </thead>
            <tbody>
              ${rows.map((r) => `
                <tr class="${r.slug === STATE.selectedForceSlug ? "is-selected-row" : ""}" data-row-slug="${esc(r.slug)}">
                  <td><button type="button" class="link-btn jh-row-pick" data-force-slug="${esc(r.slug)}"><strong>${esc(r.force)}</strong></button>${r.is_qa_clean === 0 ? ` <span class="pill pill-amber">QA</span>` : ""}</td>
                  <td class="num">${fmtPct(r.volume_charge_pct, 2)}</td>
                  <td class="num"><strong>${fmtPct(r.harm_weighted_charge_pct, 2)}</strong></td>
                  <td class="num" style="color:${Number(r.volume_minus_harm_gap_pp) > 1.5 ? "#b91c1c" : Number(r.volume_minus_harm_gap_pp) < 0 ? "#047857" : "inherit"}">${fmtSignedPP(r.volume_minus_harm_gap_pp)}</td>
                  <td class="num">${fmtPct(r.harm_weighted_victim_attrition_pct, 1)}</td>
                  <td class="num">${fmtNum(r.css_fy2024_25, 1)}</td>
                  <td class="num">${fmtPct(r.cps_pfa_charge_rate_pct, 1)}</td>
                  <td class="num">${fmtInt(r.lcjb_open_cases_2026q3)}</td>
                  <td class="num"><span class="grade-pill ${gradeCls(r.transparency_grade)}">${esc(r.transparency_grade)} · ${fmtNum(r.transparency_score, 0)}</span></td>
                  <td><a class="jh-dossier-link" href="/dossier/?force=${encodeURIComponent(r.slug)}" aria-label="${esc(r.force)} dossier">Open →</a></td>
                </tr>`).join("") || '<tr><td colspan="10">No force matches this filter.</td></tr>'}
            </tbody>
          </table>
        </div>
      </article>
    `;
  }

  /* ===================================================================== */
  /* SUB-VIEW 2: COURTS & PRISONS (BACKLOG, REMAND, 93W HEADROOM, HAC)     */
  /* ===================================================================== */
  function renderCrownBacklogSvg(records) {
    const valid = (records || []).filter((r) => r.moj_cc_open_cases != null);
    if (!valid.length) return `<p class="muted-note">No Crown Court series available.</p>`;

    const W = 640, H = 268, pad = { l: 56, r: 52, t: 24, b: 36 };
    const pw = W - pad.l - pad.r, ph = H - pad.t - pad.b;
    const n = valid.length;
    const xOf = (i) => pad.l + (n > 1 ? (i / (n - 1)) * pw : pw / 2);

    const caseVals = valid.map((r) => r.moj_cc_open_cases);
    const maxCases = niceMax(caseVals, 90000, 15000);
    const minCases = Math.min(30000, Math.floor(Math.min(...caseVals) / 15000) * 15000);
    const caseTicks = Array.from({ length: 5 }, (_, i) => minCases + ((maxCases - minCases) * i) / 4);
    const yCases = (v) => pad.t + ph - ((v - minCases) / (maxCases - minCases)) * ph;

    const dayVals = valid.map((r) => r.moj_cc_median_days_offence_to_completion).filter(Number.isFinite);
    const maxDays = niceMax(dayVals, 420, 60);
    const minDays = Math.min(180, Math.floor(Math.min(...dayVals, 180) / 60) * 60);
    const yDays = (v) => pad.t + ph - ((v - minDays) / (maxDays - minDays)) * ph;

    const covidStart = valid.findIndex((r) => r.period >= "2020-Q2");
    const covidEnd = valid.findIndex((r) => r.period >= "2021-Q3");

    const pathCases = valid.map((r, i) => `${i === 0 ? "M" : "L"}${xOf(i).toFixed(1)},${yCases(r.moj_cc_open_cases).toFixed(1)}`).join(" ");
    const areaCases = `${pathCases} L${xOf(n - 1).toFixed(1)},${(pad.t + ph).toFixed(1)} L${xOf(0).toFixed(1)},${(pad.t + ph).toFixed(1)} Z`;

    let pathDays = "";
    valid.forEach((r, i) => {
      if (r.moj_cc_median_days_offence_to_completion == null) return;
      const prev = i > 0 && valid[i - 1].moj_cc_median_days_offence_to_completion != null;
      pathDays += `${prev ? "L" : "M"}${xOf(i).toFixed(1)},${yDays(r.moj_cc_median_days_offence_to_completion).toFixed(1)} `;
    });

    const yGridL = caseTicks.map((v) => {
      const y = yCases(v);
      return `<line x1="${pad.l}" x2="${W - pad.r}" y1="${y.toFixed(1)}" y2="${y.toFixed(1)}" stroke="#e2e8f0"/>
              <text x="${pad.l - 7}" y="${(y + 3.5).toFixed(1)}" text-anchor="end" font-size="10" fill="#0f4c81">${(v / 1000).toFixed(0)}k</text>`;
    }).join("");

    const yGridR = [200, 260, 320, 380].map((v) => {
      const y = yDays(v);
      return `<text x="${W - pad.r + 7}" y="${(y + 3.5).toFixed(1)}" font-size="10" fill="#b45309">${v}d</text>`;
    }).join("");

    const xTicks = [0, 8, 16, 24, 32, n - 1]
      .filter((i, idx, a) => i >= 0 && i < n && a.indexOf(i) === idx)
      .map((i) => `<text x="${xOf(i).toFixed(1)}" y="${H - 12}" text-anchor="middle" font-size="10" fill="#475569">${esc(valid[i].period)}</text>`)
      .join("");

    const last = valid[n - 1];
    return `
      <div class="causal-legend" style="margin-bottom:6px">
        <span><i class="lg-solid-navy"></i> Open Crown Court Backlog (left axis)</span>
        <span><i class="lg-dash-amber"></i> Median Offence→Completion Days (right axis)</span>
      </div>
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Crown Court open backlog and median offence to completion timeliness 2016 to 2026">
        <rect x="${pad.l}" y="${pad.t}" width="${pw}" height="${ph}" fill="#fbfcfd" stroke="#cbd5e1"/>
        ${covidStart >= 0 && covidEnd > covidStart ? `<rect x="${xOf(covidStart).toFixed(1)}" y="${pad.t}" width="${(xOf(covidEnd) - xOf(covidStart)).toFixed(1)}" height="${ph}" fill="#94a3b8" opacity="0.18"/><text x="${((xOf(covidStart) + xOf(covidEnd)) / 2).toFixed(1)}" y="${pad.t + 13}" text-anchor="middle" font-size="9.5" fill="#475569">COVID-19</text>` : ""}
        ${yGridL}
        ${yGridR}
        <path d="${areaCases}" fill="#0f4c81" opacity="0.10"/>
        <path d="${pathCases}" fill="none" stroke="#0f4c81" stroke-width="2.6"/>
        <path d="${pathDays.trim()}" fill="none" stroke="#b45309" stroke-width="2.1" stroke-dasharray="5 3"/>
        <circle cx="${xOf(n - 1).toFixed(1)}" cy="${yCases(last.moj_cc_open_cases).toFixed(1)}" r="4.5" fill="#0f4c81" stroke="#fff" stroke-width="1.4"/>
        <text x="${(xOf(n - 1) - 8).toFixed(1)}" y="${(yCases(last.moj_cc_open_cases) - 8).toFixed(1)}" text-anchor="end" font-size="10.5" font-weight="750" fill="#0f4c81">${fmtInt(last.moj_cc_open_cases)}</text>
        ${xTicks}
      </svg>`;
  }

  function renderRemandAndHeadroomSvg(records, weeklyRows, t1 = {}) {
    const valid = (records || []).filter((r) => r.omsq_remand_pop_stock != null);
    const rem = t1.remand_surge_summary || {}, wk = t1.weekly_hmpps_estate_2025_2026 || {};
    const remMax = niceMax(valid.map((r) => r.omsq_remand_pop_stock), 18000, 3000);
    const W = 640, H = 268, pad = { l: 56, r: 52, t: 24, b: 36 };
    const pw = W - pad.l - pad.r, ph = H - pad.t - pad.b;

    if (weeklyRows && weeklyRows.length >= 20) {
      // Split chart: top = OMSQ remand surge 2016–2026; bottom = 93-week HMPPS headroom 2025–2026
      const topH = 104, botY0 = pad.t + topH + 34, botH = 82;
      const n1 = valid.length;
      const x1 = (i) => pad.l + (n1 > 1 ? (i / (n1 - 1)) * pw : pw / 2);
      const y1 = (v) => pad.t + topH - ((v - 8000) / (remMax - 8000)) * topH;
      const pRem = valid.map((r, i) => `${i === 0 ? "M" : "L"}${x1(i).toFixed(1)},${y1(r.omsq_remand_pop_stock).toFixed(1)}`).join(" ");

      const n2 = weeklyRows.length;
      const days = weeklyRows.map(r => Date.parse(r.date) / 86400000);
      const x2 = i => pad.l + pw * (days[i] - days[0]) / (days.at(-1) - days[0]);
      const headMax = niceMax(weeklyRows.map((r) => r.headroom), 4500, 1500);
      const y2 = (v) => botY0 + botH - (Math.max(0, Math.min(headMax, v)) / headMax) * botH;
      const pHead = weeklyRows.map((r, i) => `${i === 0 || days[i] - days[i-1] > 7 ? "M" : "L"}${x2(i).toFixed(1)},${y2(r.headroom).toFixed(1)}`).join(" ");
      const minW = weeklyRows.reduce((a, b) => (b.headroom < a.headroom ? b : a), weeklyRows[0]);
      const minIdx = weeklyRows.indexOf(minW);
      const lastW = weeklyRows[n2 - 1];

      return `
        <div class="causal-legend" style="margin-bottom:6px">
          <span><i class="lg-bar-crimson"></i> People on remand (+${fmtNum(rem.remand_growth_pct, 1)}% since December 2019)</span>
          <span><i class="lg-bar-teal"></i> HMPPS spare places · ${fmtInt(wk.n_weeks)} of ${fmtInt(wk.calendar_weeks_inclusive)} weeks observed, gaps left blank</span>
        </div>
        <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Prison remand surge and weekly HMPPS usable capacity headroom">
          <text x="${pad.l}" y="15" font-size="10" font-weight="700" fill="#991b1b">Remand population, ${esc(valid[0]?.period)} → ${esc(valid[n1 - 1]?.period)} (${fmtInt(rem.remand_dec2019)} in Dec 2019 → ${fmtInt(rem.remand_sep2026)} in Sep 2026)</text>
          <rect x="${pad.l}" y="${pad.t}" width="${pw}" height="${topH}" fill="#fbfcfd" stroke="#cbd5e1"/>
          ${[9000, 12000, 15000, 18000].map((v) => `<line x1="${pad.l}" x2="${W - pad.r}" y1="${y1(v).toFixed(1)}" y2="${y1(v).toFixed(1)}" stroke="#e2e8f0"/><text x="${pad.l - 6}" y="${(y1(v) + 3.5).toFixed(1)}" text-anchor="end" font-size="9.5" fill="#475569">${(v / 1000).toFixed(0)}k</text>`).join("")}
          <path d="${pRem}" fill="none" stroke="#b91c1c" stroke-width="2.4"/>
          <circle cx="${x1(n1 - 1).toFixed(1)}" cy="${y1(valid[n1 - 1].omsq_remand_pop_stock).toFixed(1)}" r="4" fill="#b91c1c" stroke="#fff" stroke-width="1.2"/>
          <text x="${(x1(n1 - 1) - 6).toFixed(1)}" y="${(y1(valid[n1 - 1].omsq_remand_pop_stock) - 6).toFixed(1)}" text-anchor="end" font-size="9.5" font-weight="700" fill="#991b1b">${fmtInt(valid[n1 - 1].omsq_remand_pop_stock)} (${fmtNum(valid[n1 - 1].omsq_remand_share_pct, 1)}%)</text>

          <text x="${pad.l}" y="${botY0 - 8}" font-size="10" font-weight="700" fill="#0f766e">HMPPS Weekly Usable Headroom (${esc(weeklyRows[0].date)} → ${esc(lastW.date)} · Latest ${fmtInt(lastW.headroom)} places / ${fmtNum(lastW.occ, 2)}% full)</text>
          <rect x="${pad.l}" y="${botY0}" width="${pw}" height="${botH}" fill="#fbfcfd" stroke="#cbd5e1"/>
          <rect x="${pad.l}" y="${y2(1500).toFixed(1)}" width="${pw}" height="${(botY0 + botH - y2(1500)).toFixed(1)}" fill="#fee2e2" opacity="0.5"/>
          ${[0, 1, 2, 3].map((i) => (headMax * i) / 3).map((v) => `<line x1="${pad.l}" x2="${W - pad.r}" y1="${y2(v).toFixed(1)}" y2="${y2(v).toFixed(1)}" stroke="#e2e8f0"/><text x="${pad.l - 6}" y="${(y2(v) + 3.5).toFixed(1)}" text-anchor="end" font-size="9.5" fill="#475569">${fmtInt(v)}</text>`).join("")}
          <path d="${pHead}" fill="none" stroke="#0f766e" stroke-width="2.2"/>
          <circle cx="${x2(minIdx).toFixed(1)}" cy="${y2(minW.headroom).toFixed(1)}" r="4" fill="#b91c1c" stroke="#fff" stroke-width="1.2"/>
          <text x="${(x2(minIdx) + 6).toFixed(1)}" y="${(y2(minW.headroom) + 3).toFixed(1)}" font-size="9.5" font-weight="700" fill="#991b1b">Min ${fmtInt(minW.headroom)} (${esc(minW.date)})</text>
          <circle cx="${x2(n2 - 1).toFixed(1)}" cy="${y2(lastW.headroom).toFixed(1)}" r="4" fill="#0f766e" stroke="#fff" stroke-width="1.2"/>
          <text x="${pad.l}" y="${H - 6}" font-size="9.5" fill="#475569">${esc(weeklyRows[0].date)}</text>
          <text x="${W - pad.r}" y="${H - 6}" text-anchor="end" font-size="9.5" fill="#475569">${esc(lastW.date)}</text>
        </svg>`;
    }

    // Fallback using quarterly system preview alone
    const n = valid.length;
    const xOf = (i) => pad.l + (n > 1 ? (i / (n - 1)) * pw : pw / 2);
    const yOf = (v) => pad.t + ph - ((v - 8000) / (remMax - 8000)) * ph;
    const path = valid.map((r, i) => `${i === 0 ? "M" : "L"}${xOf(i).toFixed(1)},${yOf(r.omsq_remand_pop_stock).toFixed(1)}`).join(" ");
    return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="OMSQ prison remand population 2016 to 2026">
      <rect x="${pad.l}" y="${pad.t}" width="${pw}" height="${ph}" fill="#fbfcfd" stroke="#cbd5e1"/>
      <path d="${path}" fill="none" stroke="#b91c1c" stroke-width="2.5"/>
    </svg>`;
  }

  function renderHorizontalBarsSvg(items, { valueKey, labelKey, maxVal, color, unit = "%", extraFmt }) {
    if (!items || !items.length) return "";
    const W = 540, rowH = 26, pad = { l: 190, r: 92, t: 8, b: 10 };
    const H = pad.t + pad.b + items.length * rowH;
    const pw = W - pad.l - pad.r;
    const peak = Math.max(0, ...items.map((x) => Number(x[valueKey] || 0)));
    const mx = maxVal && peak <= maxVal ? maxVal : (peak || 1) * 1.1;

    const bars = items.map((item, i) => {
      const y = pad.t + i * rowH;
      const val = Number(item[valueKey] || 0);
      const bw = Math.max(2, (val / mx) * pw);
      const rawLabel = String(item[labelKey] || "").replace(/^\d+:\s*/, "");
      const trunc = rawLabel.length > 30 ? rawLabel.slice(0, 29) + "…" : rawLabel;
      const txt = extraFmt ? extraFmt(item) : `${val.toFixed(1)}${unit}`;
      return `<g><title>${esc(rawLabel)}: ${esc(txt)}</title>
        <text x="${pad.l - 8}" y="${(y + rowH * 0.66).toFixed(1)}" text-anchor="end" font-size="10.5" fill="#1e293b">${esc(trunc)}</text>
        <rect x="${pad.l}" y="${(y + 5).toFixed(1)}" width="${bw.toFixed(1)}" height="${(rowH - 10).toFixed(1)}" rx="3" fill="${color}" opacity="0.86"/>
        <text x="${(pad.l + bw + 6).toFixed(1)}" y="${(y + rowH * 0.66).toFixed(1)}" font-size="10" font-weight="700" fill="#0f172a">${esc(txt)}</text></g>
      `;
    }).join("");
    return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Horizontal comparison bar chart">${bars}</svg>`;
  }

  // Show the largest groups and keep the rest one click away, on the same scale.
  function renderRankedBars(items, shown, options) {
    const rows = [...(items || [])].sort((a, b) => Number(b[options.valueKey] || 0) - Number(a[options.valueKey] || 0));
    const peak = Math.max(0, ...rows.map((x) => Number(x[options.valueKey] || 0)));
    const shared = { ...options, maxVal: peak <= options.maxVal ? options.maxVal : peak * 1.1 };
    const chart = (part) => `<div class="svg-wrap">${renderHorizontalBarsSvg(part, shared)}</div>`;
    if (rows.length <= shown) return chart(rows);
    return chart(rows.slice(0, shown)) +
      `<details class="jh-more"><summary>The other ${rows.length - shown} of ${rows.length} groups</summary>${chart(rows.slice(shown))}</details>`;
  }

  function renderCourtsPrisonsView(bundle) {
    const be = bundle.bottleneck_econometrics || {};
    const t1 = be.test_1_prison_remand_and_backlog || {};
    const t2 = be.test_2_crown_court_backlog_and_timeliness || {};
    const t3 = be.test_3_cross_force_variance_decomposition || {};
    const recs = bundle.system_timeseries_preview?.records || [];

    const cc = t2.backlog_milestones || {}, rem = t1.remand_surge_summary || {}, wk = t1.weekly_hmpps_estate_2025_2026 || {};
    const dispRows = t3.ranked_by_relative_dispersion_cv || [];
    const t1Coef = t1.contemporaneous_first_diff_models?.full_2016q2_2026q3?.coefficients?.d_remand || {};
    const t1R2 = t1.contemporaneous_first_diff_models?.full_2016q2_2026q3?.r_squared;

    return `
      <div class="viz-grid-2">
        <article class="card">
          <div class="card-head">
            <div>
              <p class="section-kicker">MoJ CCSQ (Q3 2026) · Unit: Crown Court Cases</p>
              <h3>Crown Court backlog (+${fmtNum(cc.backlog_growth_2019q4_to_2026q3_pct, 1)}%) and waiting times</h3>
              <p class="card-sub">${fmtInt(cc.open_cases_2019_q4)} (2019-Q4) → <strong>${fmtInt(cc.open_cases_2026_q3)}</strong> (2026-Q3). Effective trials fell to <strong>44.66%</strong>. The median age of open cases rose from ${fmtInt(cc.open_caseload_median_age_2019q4_days)} to ${fmtInt(cc.open_caseload_median_age_2026q3_days)} days.</p>
            </div>
            <span class="pill pill-crimson">TEST-02 · ${esc(t2.verdict || "Exploratory")}</span>
          </div>
          <div class="svg-wrap">${renderCrownBacklogSvg(recs)}</div>
        </article>

        <article class="card">
          <div class="card-head">
            <div>
              <p class="section-kicker">MoJ OMSQ &amp; HMPPS Weekly · Unit: Point-in-Time Prison Stock</p>
              <h3>Remand (+${fmtNum(rem.remand_growth_pct, 1)}%) and spare prison places</h3>
              <p class="card-sub">Remand: ${fmtInt(rem.remand_dec2019)} → <strong>${fmtInt(rem.remand_sep2026)}</strong> (${fmtNum(rem.remand_share_sep2026_pct, 1)}% of prisoners). Prisons were <strong>${fmtNum(wk.latest_occupancy_pct, 2)}%</strong> full with ${fmtInt(wk.latest_headroom_places)} spare places on ${esc(wk.end_date)}.</p>
            </div>
            <span class="pill pill-crimson">TEST-01 · ${esc(t1.verdict || "Exploratory")}</span>
          </div>
          <div class="svg-wrap">${renderRemandAndHeadroomSvg(recs, STATE.hmppsWeekly, t1)}</div>
        </article>
      </div>

      <div class="viz-grid-2">
        <article class="card">
          <div class="card-head">
            <div>
              <p class="section-kicker">2026-Q3 Crown Court Backlog Concentration</p>
              <h3>Violence (29.6%) + Sexual (20.5%) = 50.1% of Open Cases</h3>
              <p class="card-sub">Adult Rape (5,677) + Child Rape (2,208) account for 9.5% of the entire open Crown Court backlog; Sexual offences added +865 net cases in 2026-Q3 alone.</p>
            </div>
          </div>
          ${renderRankedBars(t2.offence_group_concentration_2026q3, 7, {
              valueKey: "share_of_total_pct",
              labelKey: "offence_group",
              maxVal: 35,
              color: "#0f4c81",
              extraFmt: (x) => `${Number(x.share_of_total_pct).toFixed(1)}% (${fmtInt(x.open_cases)})`,
            })}
        </article>

        <article class="card">
          <div class="card-head">
            <div>
              <p class="section-kicker">TEST-03 · Cross-Stage Postcode Dispersion (CV)</p>
              <h3>Where Geographic Variation Is Largest Across Justice</h3>
              <p class="card-sub">Dispersion is widest at HMCTS Crown Backlog/100k (CV 0.372) and Police O18/O1 (0.20–0.27), tightening sharply at CPS Charging (0.060) &amp; Conviction (0.035).</p>
            </div>
            <span class="pill pill-navy">${esc(t3.verdict || "Exploratory")}</span>
          </div>
          <div class="svg-wrap">
            ${renderHorizontalBarsSvg(dispRows, {
              valueKey: "cv",
              labelKey: "metric",
              maxVal: 0.42,
              color: "#0f766e",
              extraFmt: (x) => `CV ${Number(x.cv).toFixed(3)} (${Number(x.p90_p10_ratio).toFixed(2)}×)`,
            })}
          </div>
        </article>
      </div>

      <article class="card">
        <div class="card-head">
          <div>
            <p class="section-kicker">Newey–West HAC Econometric Scorecards (maxlags = 4 · Seasonal + COVID Controls)</p>
            <h3>Formal Hypothesis Tests &amp; Symmetric Alternative Explanations</h3>
          </div>
        </div>
        <div class="jh-econ-grid">
          <div class="jh-econ-card">
            <div class="jh-econ-top"><strong>TEST-01 · Prison Remand ↔ Crown Backlog</strong><span class="pill pill-navy">${esc(t1.verdict)}</span></div>
            <p class="jh-econ-stat">ΔBacklog<sub>t</sub> ~ ΔRemand<sub>t</sub>: <strong>β = +${fmtNum(t1Coef.coef, 2)}</strong> cases/remand (HAC SE ${fmtNum(t1Coef.hac_se, 2)}, p = ${fmtP(t1Coef.p_value)}, R² = ${fmtNum(t1R2, 3)}). After Holm adjustment across seven exploratory comparisons, p = ${fmtP(be.econometric_protocol.quarterly_contrasts.remand_backlog.holm_p_value)}. The two measures moved together within quarters. These data cannot establish direction or cause.</p>
            <ul class="hyp-list">${(t1.symmetric_alternative_explanations || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
          </div>
          <div class="jh-econ-card">
            <div class="jh-econ-top"><strong>TEST-02 · Changes in the Crown Court backlog</strong><span class="pill pill-navy">${esc(t2.verdict)}</span></div>
            <p class="jh-econ-stat">${esc(t2.headline_finding || "")}</p>
            <ul class="hyp-list">${(t2.symmetric_alternative_explanations || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
          </div>
          <div class="jh-econ-card">
            <div class="jh-econ-top"><strong>TEST-03 · Variation across areas</strong><span class="pill pill-navy">${esc(t3.verdict)}</span></div>
            <p class="jh-econ-stat">${esc(t3.headline_finding || "")}</p>
            <ul class="hyp-list">${(t3.symmetric_alternative_explanations || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
          </div>
        </div>
      </article>
    `;
  }

  /* ===================================================================== */
  /* SUB-VIEW 3: ECONOMIC CRIME (POCA 6-YR NON-ADDITIVE FUNNEL + ARIS)     */
  /* ===================================================================== */
  function renderPocaGroupedSvg(pipeline) {
    if (!pipeline || !pipeline.length) return `<p class="muted-note">No POCA data available.</p>`;
    const W = 680, H = 290, pad = { l: 58, r: 22, t: 22, b: 40 };
    const pw = W - pad.l - pad.r, ph = H - pad.t - pad.b;

    const series = [
      { key: "assets_denied_frozen_gbp_m", label: "Denied / Frozen", color: "#64748b" },
      { key: "confiscation_orders_imposed_gbp_m", label: "Confiscation Imposed", color: "#1d4ed8" },
      { key: "cash_recovered_nominal_gbp_m", label: "Total Cash Collected", color: "#047857" },
      { key: "bank_afo_receipts_gbp_m", label: "Bank AFO Cash (subset)", color: "#0f766e" },
      { key: "victim_compensation_paid_gbp_m", label: "Victim Comp (subset)", color: "#d97706" },
    ];

    const maxV = niceMax(pipeline.flatMap((yr) => series.map((s) => Number(yr[s.key] || 0))), 1200, 400);
    const yOf = (v) => pad.t + ph - (Math.max(0, v) / maxV) * ph;
    const yGrid = [0, 1, 2, 3, 4].map((i) => (maxV * i) / 4).map((v) => {
      const y = yOf(v);
      return `<line x1="${pad.l}" x2="${W - pad.r}" y1="${y.toFixed(1)}" y2="${y.toFixed(1)}" stroke="#e2e8f0"/>
              <text x="${pad.l - 7}" y="${(y + 3.5).toFixed(1)}" text-anchor="end" font-size="10" fill="#475569">£${fmtInt(v)}m</text>`;
    }).join("");

    const groupW = pw / pipeline.length;
    const barW = Math.max(10, (groupW - 18) / series.length);

    const groups = pipeline.map((yr, gi) => {
      const gx = pad.l + gi * groupW + 9;
      const bars = series.map((s, si) => {
        const val = Number(yr[s.key] || 0);
        const x = gx + si * barW;
        const y = yOf(val);
        const h = Math.max(2, pad.t + ph - y);
        return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${(barW - 2).toFixed(1)}" height="${h.toFixed(1)}" rx="2" fill="${s.color}" opacity="0.9">
          <title>FY ${esc(yr.financial_year)} · ${esc(s.label)}: £${val.toFixed(2)}m</title>
        </rect>`;
      }).join("");
      return `${bars}<text x="${(gx + (series.length * barW) / 2).toFixed(1)}" y="${H - 14}" text-anchor="middle" font-size="10.5" font-weight="600" fill="#1e293b">${esc(yr.financial_year)}</text>`;
    }).join("");

    return `
      <div class="causal-legend" style="margin-bottom:8px">
        ${series.map((s) => `<span><i style="height:10px;width:12px;background:${s.color};border-radius:2px"></i> ${esc(s.label)}</span>`).join("")}
      </div>
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="POCA 6-year sequential non-additive asset recovery pipeline FY 2020-21 to FY 2025-26">
        <rect x="${pad.l}" y="${pad.t}" width="${pw}" height="${ph}" fill="#fbfcfd" stroke="#cbd5e1"/>
        ${yGrid}
        ${groups}
      </svg>`;
  }

  function renderPocaView(bundle) {
    const t4 = bundle.bottleneck_econometrics?.test_4_poca_economic_crime_funnel || {};
    const pipe = t4.six_year_pipeline || [];
    const latest = pipe[pipe.length - 1] || {};

    return `
      <div class="banner-warning">
        <strong>Non-Additive Sequential Pipeline Warning:</strong> ${esc(t4.non_additive_warning || "POCA stages (assets denied/frozen, confiscation orders imposed, cash actually recovered, victim compensation, and ARIS redistributions) are separate sequential stages and overlapping subsets. NEVER sum them into a combined total.")}
      </div>

      <div class="causal-stage-grid">
        <article class="card">
          <div class="card-head">
            <div>
              <p class="section-kicker">Home Office Asset Recovery Statistics (FY 2020/21 – FY 2025/26) · Unit: £ Millions</p>
              <h3>6-Year Sequential POCA Pipeline (Non-Additive Stages)</h3>
              <p class="card-sub">FY 2025–26: <strong>£${fmtNum(latest.assets_denied_frozen_gbp_m, 2)}m</strong> frozen/denied · <strong>£${fmtNum(latest.confiscation_orders_imposed_gbp_m, 2)}m</strong> imposed · <strong>£${fmtNum(latest.cash_recovered_nominal_gbp_m, 2)}m</strong> cash collected · <strong>£${fmtNum(latest.bank_afo_receipts_gbp_m, 2)}m</strong> Bank AFOs · <strong>£${fmtNum(latest.victim_compensation_paid_gbp_m, 2)}m</strong> victim comp.</p>
            </div>
            <span class="pill pill-navy">TEST-04 · ${esc(t4.verdict || "Exploratory")}</span>
          </div>
          <div class="svg-wrap">${renderPocaGroupedSvg(pipe)}</div>
        </article>

        <article class="card">
          <div class="card-head">
            <div>
              <p class="section-kicker">Key Ratios &amp; Structural Shift (FY 2025–26)</p>
              <h3>Cash receipts and bank account forfeiture</h3>
            </div>
          </div>
          <div class="causal-kpi-grid">
            <div class="mini-kpi">
              <span class="lbl">Confiscation receipts / orders</span>
              <span class="val">${fmtNum(latest.confiscation_collection_ratio_pct, 1)}%</span>
              <span class="det">£${fmtNum(latest.confiscation_receipts_gbp_m, 1)}m collected vs £${fmtNum(latest.confiscation_orders_imposed_gbp_m, 1)}m imposed. Receipts can relate to earlier orders.</span>
            </div>
            <div class="mini-kpi">
              <span class="lbl">Bank AFO Share of Cash</span>
              <span class="val">${fmtNum(latest.bank_afo_share_of_total_cash_pct, 1)}%</span>
              <span class="det">Up from £${fmtNum(pipe[0]?.bank_afo_receipts_gbp_m, 1)}m to £${fmtNum(latest.bank_afo_receipts_gbp_m, 1)}m (${fmtNum(latest.bank_afo_share_of_forfeiture_pct, 1)}% of forfeiture)</span>
            </div>
            <div class="mini-kpi">
              <span class="lbl">Victim Comp Share</span>
              <span class="val">${fmtNum(latest.victim_comp_share_of_cash_pct, 1)}%</span>
              <span class="det">£${fmtNum(latest.victim_compensation_paid_gbp_m, 2)}m paid to victims in FY 2025–26</span>
            </div>
            <div class="mini-kpi">
              <span class="lbl">Total ARIS Redistributed</span>
              <span class="val">£${fmtNum(latest.aris_allocations_total_gbp_m, 2)}m</span>
              <span class="det">Statutory agency/force incentive allocations</span>
            </div>
          </div>
          <ul class="hyp-list" style="margin-top:12px">
            ${(t4.symmetric_alternative_explanations || []).map((x) => `<li>${esc(x)}</li>`).join("")}
          </ul>
        </article>
      </div>

      <div class="viz-grid-2">
        <article class="card">
          <div class="card-head"><div><p class="section-kicker">FY 2025–26 Force ARIS Allocations</p><h3>Highest ARIS Receipts per 100k Residents</h3></div></div>
          <div class="table-scroll"><table class="data-table">
            <thead><tr><th>Force</th><th class="num">ARIS (£m)</th><th class="num">£ / 100k</th><th>Dossier</th></tr></thead>
            <tbody>${(t4.top_5_aris_forces_per_100k || []).map((f) => `<tr><td><strong>${esc(f.force)}</strong></td><td class="num">£${fmtNum(f.aris_fy2526_gbp_m, 2)}m</td><td class="num">£${fmtInt(f.aris_gbp_per_100k)}</td><td><a href="/dossier/?force=${encodeURIComponent(f.slug)}" aria-label="${esc(f.force)} dossier">Open →</a></td></tr>`).join("")}</tbody>
          </table></div>
        </article>
        <article class="card">
          <div class="card-head"><div><p class="section-kicker">FY 2025–26 Force ARIS Allocations</p><h3>Lowest ARIS Receipts per 100k Residents</h3></div></div>
          <div class="table-scroll"><table class="data-table">
            <thead><tr><th>Force</th><th class="num">ARIS (£m)</th><th class="num">£ / 100k</th><th>Dossier</th></tr></thead>
            <tbody>${(t4.bottom_5_aris_forces_per_100k || []).map((f) => `<tr><td><strong>${esc(f.force)}</strong></td><td class="num">£${fmtNum(f.aris_fy2526_gbp_m, 2)}m</td><td class="num">£${fmtInt(f.aris_gbp_per_100k)}</td><td><a href="/dossier/?force=${encodeURIComponent(f.slug)}" aria-label="${esc(f.force)} dossier">Open →</a></td></tr>`).join("")}</tbody>
          </table></div>
          <p class="card-sub" style="margin-top:8px">${esc(t4.city_of_london_aris_note || "")}</p>
        </article>
      </div>
    `;
  }

  /* ===================================================================== */
  /* SUB-VIEW 4: IMMIGRATION (FNO 67-QUARTER AUDIT + MISSING DENOMINATOR)  */
  /* ===================================================================== */
  function renderFno67Svg(rows, era = {}) {
    if (!rows || !rows.length) return `<p class="muted-note">No FNO quarterly series available.</p>`;
    const W = 680, H = 265, pad = { l: 54, r: 22, t: 24, b: 36 };
    const pw = W - pad.l - pad.r, ph = H - pad.t - pad.b;
    const n = rows.length;
    const xOf = (i) => pad.l + (n > 1 ? (i / (n - 1)) * pw : pw / 2);
    const maxV = niceMax(rows.map((r) => r.fno), 2000, 500);
    const yOf = (v) => pad.t + ph - (Math.min(maxV, v) / maxV) * ph;

    const troughStart = rows.findIndex((r) => r.period >= "2020-Q1");
    const recovStart = rows.findIndex((r) => r.period >= "2023-Q1");

    const yGrid = [0, 1, 2, 3, 4].map((i) => (maxV * i) / 4).map((v) => {
      const y = yOf(v);
      return `<line x1="${pad.l}" x2="${W - pad.r}" y1="${y.toFixed(1)}" y2="${y.toFixed(1)}" stroke="#e2e8f0"/>
              <text x="${pad.l - 7}" y="${(y + 3.5).toFixed(1)}" text-anchor="end" font-size="10" fill="#475569">${fmtInt(v)}</text>`;
    }).join("");

    const path = rows.map((r, i) => `${i === 0 ? "M" : "L"}${xOf(i).toFixed(1)},${yOf(r.fno).toFixed(1)}`).join(" ");
    const step = Math.max(1, Math.floor(n / 7));
    const xTicks = rows
      .map((r, i) => (i === 0 || i === n - 1 || (i % step === 0 && n - 1 - i >= step / 2) ? `<text x="${xOf(i).toFixed(1)}" y="${H - 12}" text-anchor="middle" font-size="10" fill="#475569">${esc(r.period)}</text>` : ""))
      .join("");

    const preLineY = yOf(era.pre_2020_mean_per_q ?? 1370.9);

    return `
      <div class="causal-legend" style="margin-bottom:6px">
        <span><i class="lg-solid-navy"></i> Quarterly Completed FNO Returns (${n} quarters · Unit: completed return events)</span>
        <span><i class="lg-dash-teal"></i> Pre-2020 quarterly mean (${fmtNum(era.pre_2020_mean_per_q, 0)}/q)</span>
      </div>
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Quarterly Foreign National Offender returns from 2010 to 2026">
        <rect x="${pad.l}" y="${pad.t}" width="${pw}" height="${ph}" fill="#fbfcfd" stroke="#cbd5e1"/>
        ${troughStart >= 0 && recovStart > troughStart ? `<rect x="${xOf(troughStart).toFixed(1)}" y="${pad.t}" width="${(xOf(recovStart) - xOf(troughStart)).toFixed(1)}" height="${ph}" fill="#f59e0b" opacity="0.13"/><text x="${((xOf(troughStart) + xOf(recovStart)) / 2).toFixed(1)}" y="${pad.t + 13}" text-anchor="middle" font-size="9.5" fill="#92400e">2020–22 low (${fmtNum(era.trough_2020_2022_mean_per_q, 0)}/q)</text>` : ""}
        ${recovStart >= 0 ? `<rect x="${xOf(recovStart).toFixed(1)}" y="${pad.t}" width="${(W - pad.r - xOf(recovStart)).toFixed(1)}" height="${ph}" fill="#0f766e" opacity="0.08"/><text x="${((xOf(recovStart) + W - pad.r) / 2).toFixed(1)}" y="${pad.t + 13}" text-anchor="middle" font-size="9.5" fill="#0f766e">2023–26 Recovery (+41/q)</text>` : ""}
        ${yGrid}
        <line x1="${pad.l}" x2="${W - pad.r}" y1="${preLineY.toFixed(1)}" y2="${preLineY.toFixed(1)}" stroke="#0f766e" stroke-width="1.4" stroke-dasharray="5 4"/>
        <path d="${path}" fill="none" stroke="#0f4c81" stroke-width="2.4"/>
        ${xTicks}
      </svg>`;
  }

  function renderFnoView(bundle) {
    const t5 = bundle.bottleneck_econometrics?.test_5_fno_returns_structural_audit || {};
    const era = t5.era_summary || {};
    const comp = t5.ret_02d_ye_jun2026_composition || {};
    const gap = t5.missing_denominator_and_foi_gap || {};

    const series67 = STATE.fnoRows67 || (bundle.system_timeseries_preview?.records || [])
      .filter((r) => r.fno_returns_uk_events != null)
      .map((r) => ({ period: r.period, fno: r.fno_returns_uk_events }));

    return `
      <div class="banner-warning jh-fno-banner">
        <div>
          <strong>Missing Statutory Denominator Audit (Strictly Aggregate · Zero Nationality Profiling):</strong>
          ${esc(gap.missing_denominator_note || "")}
        </div>
        <div class="jh-fno-foi-actions">
          <button type="button" class="btn btn-primary jh-foi-jump" data-camp="CAMP-05">Draft a related FOI request →</button>

        </div>
      </div>

      <article class="card">
        <div class="card-head">
          <div>
            <p class="section-kicker">Home Office Immigration Returns (Ret_D03 + Ret_D01) · ${series67.length} Quarters (${esc(series67[0]?.period || "2010-Q1")} – ${esc(series67[series67.length - 1]?.period || "2026-Q3")})</p>
            <h3>Foreign national offender returns by quarter (YE Sep 2026: ${fmtInt(era.ye_sep2026_fno_returns)})</h3>
            <p class="card-sub">Pre-2020 mean: <strong>${fmtNum(era.pre_2020_mean_per_q, 0)}/q</strong> → 2020–22 trough: <strong>${fmtNum(era.trough_2020_2022_mean_per_q, 0)}/q</strong>. The estimated trend from 2023 was +41.1 per quarter. The difference between 2023–26 and 2010–19 averages remains uncertain (−93 per quarter, 95% CI −314 to +128). UK context YE Sep 2026: ${fmtInt(era.ye_sep2026_uk_all_enforced_returns)} enforced, ${fmtInt(era.ye_sep2026_uk_all_voluntary_returns)} voluntary, ${fmtInt(era.ye_sep2026_uk_all_port_returns)} port.</p>
          </div>
          <span class="pill pill-navy">TEST-05 · ${esc(t5.verdict || "Exploratory")}</span>
        </div>
        <div class="svg-wrap">${renderFno67Svg(series67, era)}</div>
      </article>

      <div class="viz-grid-2">
        <article class="card">
          <div class="card-head">
            <div>
              <p class="section-kicker">Ret_02d Aggregate Offence Composition (YE Jun 2026 · n = ${fmtInt(comp.total_fno_returns_n)})</p>
              <h3>FNO Returns by Aggregate Offence Group</h3>
            </div>
          </div>
          ${renderRankedBars(comp.by_offence_group, 8, {
              valueKey: "share_pct",
              labelKey: "offence_group",
              maxVal: 42,
              color: "#16465b",
              extraFmt: (x) => `${Number(x.share_pct).toFixed(1)}% (${fmtInt(x.count)})`,
            })}
        </article>

        <article class="card">
          <div class="card-head">
            <div>
              <p class="section-kicker">Ret_02d Custodial Sentence Length (YE Jun 2026 · n = ${fmtInt(comp.total_fno_returns_n)})</p>
              <h3>FNO Returns by Sentence-Length Band</h3>
            </div>
          </div>
          <div class="svg-wrap">
            ${renderHorizontalBarsSvg(comp.by_sentence_length_band || [], {
              valueKey: "share_pct",
              labelKey: "sentence_length_band",
              maxVal: 30,
              color: "#0f766e",
              extraFmt: (x) => `${Number(x.share_pct).toFixed(1)}% (${fmtInt(x.count)})`,
            })}
          </div>
        </article>
      </div>

      <article class="card">
        <div class="card-head"><div><p class="section-kicker">Symmetric Interpretation</p><h3>Alternative Structural Explanations</h3></div></div>
        <ul class="hyp-list">${(t5.symmetric_alternative_explanations || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
      </article>
    `;
  }

  /* ===================================================================== */
  /* MAIN RENDER & INTERACTION BINDING                                     */
  /* ===================================================================== */
  function renderViewStage() {
    const el = document.activeElement;
    let keep = null;
    if (el?.closest?.("#justice-view-stage")) {
      if (el.dataset.sortKey) keep = `[data-sort-key="${CSS.escape(el.dataset.sortKey)}"]`;
      else if (el.dataset.forceSlug) keep = `${el.classList.contains("jh-pt") ? ".jh-pt" : ".jh-row-pick"}[data-force-slug="${CSS.escape(el.dataset.forceSlug)}"]`;
      else if (el.id === "jh-quadrant-filter") keep = "#jh-quadrant-filter";
    }
    drawViewStage();
    if (keep) document.querySelector(keep)?.focus({ preventScroll: true });
  }

  function drawViewStage() {
    const stage = $("#justice-view-stage");
    if (!stage || !STATE.bundle) return;
    stage.setAttribute("role", "tabpanel");
    stage.setAttribute("aria-labelledby", "jh-subtab-" + STATE.view);

    document.querySelectorAll("#justice-subtabs .jh-subtab").forEach((btn) => {
      const active = btn.dataset.jview === STATE.view;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-selected", String(active));
      btn.setAttribute("aria-controls", "justice-view-stage");
      btn.tabIndex = active ? 0 : -1;
    });

    if (STATE.view === "harm") {
      stage.innerHTML = renderHarmView(STATE.bundle);
      bindHarmInteractions();
    } else if (STATE.view === "courts") {
      stage.innerHTML = renderCourtsPrisonsView(STATE.bundle);
      if (!STATE.hmppsWeekly) {
        ensureHmppsWeeklyLoaded().then((rows) => {
          if (rows && STATE.view === "courts") {
            stage.innerHTML = renderCourtsPrisonsView(STATE.bundle);
          }
        });
      }
    } else if (STATE.view === "poca") {
      stage.innerHTML = renderPocaView(STATE.bundle);
    } else if (STATE.view === "fno") {
      stage.innerHTML = renderFnoView(STATE.bundle);
      bindFnoInteractions();
      if (!STATE.fnoRows67) {
        ensureFno67Loaded().then((rows) => {
          if (rows && STATE.view === "fno") {
            stage.innerHTML = renderFnoView(STATE.bundle);
            bindFnoInteractions();
          }
        });
      }
    }
  }

  function bindHarmInteractions() {
    const selectForce = (slug) => {
      if (!slug) return;
      STATE.selectedForceSlug = slug;
      renderViewStage();
      STATE.onChange?.();
    };
    document.querySelectorAll("#jh-scatter-svg .jh-pt").forEach((g) => {
      g.addEventListener("click", () => selectForce(g.dataset.forceSlug));
      g.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          selectForce(g.dataset.forceSlug);
        }
      });
    });
    document.querySelectorAll(".jh-row-pick").forEach((btn) => {
      btn.addEventListener("click", () => {
        selectForce(btn.dataset.forceSlug);
        $("#jh-force-inspector")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
      });
    });
    document.querySelectorAll(".jh-sort-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.dataset.sortKey;
        if (STATE.sortKey === key) STATE.sortDir = STATE.sortDir === "desc" ? "asc" : "desc";
        else { STATE.sortKey = key; STATE.sortDir = key === "force" ? "asc" : "desc"; }
        renderViewStage();
      });
    });
    const searchEl = $("#jh-force-search");
    if (searchEl) {
      searchEl.addEventListener("input", (e) => {
        STATE.search = e.target.value;
        const pos = e.target.selectionStart;
        renderViewStage();
        const next = $("#jh-force-search");
        if (next) { next.focus(); if (pos != null) next.setSelectionRange(pos, pos); }
      });
    }
    $("#jh-quadrant-filter")?.addEventListener("change", (e) => {
      STATE.quadrantFilter = e.target.value;
      renderViewStage();
    });
  }

  function bindFnoInteractions() {
    document.querySelectorAll(".jh-foi-jump").forEach((btn) => {
      btn.addEventListener("click", () => {
        const camp = btn.dataset.camp || "CAMP-05";
        if (typeof STATE.onJumpFoi === "function") STATE.onJumpFoi(camp);
        else window.location.hash = "#foi";
      });
    });
  }

  function bindSubtabsOnce() {
    if (STATE.bound) return;
    STATE.bound = true;
    const tabs = [...document.querySelectorAll("#justice-subtabs .jh-subtab")];
    tabs.forEach((btn, i) => {
      btn.addEventListener("click", () => {
        STATE.view = btn.dataset.jview || "harm";
        renderViewStage();
        STATE.onChange?.();
      });
      btn.addEventListener("keydown", (e) => {
        const next = { ArrowLeft: (i + tabs.length - 1) % tabs.length, ArrowRight: (i + 1) % tabs.length, Home: 0, End: tabs.length - 1 }[e.key];
        if (next == null) return;
        e.preventDefault();
        tabs[next].focus();
        tabs[next].click();
      });
    });
  }

  function renderCharterAndKpis(bundle) {
    const charterEl = $("#justice-charter-text");
    if (charterEl) {
      charterEl.textContent = "Police count offences, the CPS counts decisions and prosecutions, and courts count cases. The figures cannot track a single case from report to conviction. Each panel shows its own population and dates.";
    }
    const bench = bundle.harm_vs_volume?.national_ew_benchmark_clean42 || {};
    const t1 = bundle.bottleneck_econometrics?.test_1_prison_remand_and_backlog || {};
    const t2 = bundle.bottleneck_econometrics?.test_2_crown_court_backlog_and_timeliness || {};
    const t4 = bundle.bottleneck_econometrics?.test_4_poca_economic_crime_funnel || {};
    const t5 = bundle.bottleneck_econometrics?.test_5_fno_returns_structural_audit || {};
    const pipe = t4.six_year_pipeline || [];
    const latestPoca = pipe[pipe.length - 1] || {};
    const hmpps = t1.weekly_hmpps_estate_2025_2026 || {};
    const rem = t1.remand_surge_summary || {};
    const cc = t2.backlog_milestones || {};

    const strip = $("#justice-kpi-strip");
    if (strip) {
      strip.innerHTML = `
        <div class="summary-tile">
          <span class="lbl">Charge rate · count vs severity</span>
          <strong>${fmtNum(bench.volume_charge_pct, 2)}% → ${fmtNum(bench.harm_weighted_charge_pct, 2)}%</strong>
          <small>+${fmtNum(bench.volume_minus_harm_gap_pp, 2)} pp difference · 42 forces · year to June 2026</small>
        </div>
        <div class="summary-tile">
          <span class="lbl">Crown Court Open Backlog</span>
          <strong>${fmtInt(cc.open_cases_2026_q3)}</strong>
          <small>+${fmtNum(cc.backlog_growth_2019q4_to_2026q3_pct, 1)}% vs 2019-Q4 · Q3 2026</small>
        </div>
        <div class="summary-tile">
          <span class="lbl">Prison Estate &amp; Remand</span>
          <strong>${fmtNum(hmpps.latest_occupancy_pct, 1)}% full</strong>
          <small>${fmtInt(hmpps.latest_headroom_places)} headroom · Remand +${fmtNum(rem.remand_growth_pct, 0)}% (${fmtInt(rem.remand_sep2026)})</small>
        </div>
        <div class="summary-tile">
          <span class="lbl">POCA Cash Collected (FY25–26)</span>
          <strong>£${fmtNum(latestPoca.cash_recovered_nominal_gbp_m, 1)}m</strong>
          <small>Includes £${fmtNum(latestPoca.bank_afo_receipts_gbp_m, 1)}m from bank account forfeitures</small>
        </div>
        <div class="summary-tile">
          <span class="lbl">FNO returns · year to Sep 2026</span>
          <strong>${fmtInt(t5.era_summary?.ye_sep2026_fno_returns)}</strong>
          <small>Eligible population unknown · count only</small>
        </div>
      `;
    }
  }

  async function render({ onJumpFoi, onChange, view, force } = {}) {
    if (typeof onJumpFoi === "function") STATE.onJumpFoi = onJumpFoi;
    if (typeof onChange === "function") STATE.onChange = onChange;
    if (VIEWS.includes(view)) STATE.view = view;
    else if (force) STATE.view = "harm";
    const status = $("#justice-load-status");
    const stage = $("#justice-view-stage");
    try {
      if (!STATE.loaded && stage) stage.innerHTML = '<p class="muted-note" role="status">Loading justice and harm data…</p>';
      if (status) status.hidden = true;
      const bundle = await ensureLoaded();
      if (force) {
        const want = String(force).toLowerCase();
        const hit = (bundle.harm_vs_volume?.force_scorecards || []).find((r) => r.slug === want || r.force.toLowerCase() === want);
        if (hit) STATE.selectedForceSlug = hit.slug;
      }
      bindSubtabsOnce();
      renderCharterAndKpis(bundle);
      renderViewStage();
    } catch (err) {
      console.warn(err);
      if (stage && !STATE.loaded) stage.replaceChildren();
      const charter = $("#justice-charter-text");
      if (charter && !STATE.loaded) charter.textContent = "Each source counts a different population.";
      if (status) {
        status.hidden = false;
        status.innerHTML = 'The justice and harm data could not be loaded. <button type="button" class="btn btn-outline">Try again</button>';
        status.querySelector("button").onclick = () => render({ view, force }).then(() => STATE.onChange?.());
      }
    }
  }

  function setView(viewName) {
    if (VIEWS.includes(viewName)) {
      STATE.view = viewName;
      if (STATE.loaded) renderViewStage();
    }
  }

  function params() {
    if (!STATE.loaded) return null;
    return STATE.view === "harm" ? { view: "harm", force: STATE.selectedForceSlug } : { view: STATE.view };
  }

  root.JusticeUI = { render, setView, ensureLoaded, params };
})(globalThis);
