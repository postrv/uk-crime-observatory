/* UK Crime & Justice Open Observatory · static releases plus optional shared API */
(() => {
  "use strict";

  const STATE = {
    activeTab: "outcomes",
    offence: "Burglary of an unconnected building",
    metric: "no_suspect",
    view: "raw",
    period: "June 2026",
    forceSearch: "",
    selectedForce: "Dorset",
    sortKey: "raw_pct",
    sortDir: "desc",
    gapsOnly: false,
    sourceModule: "all",
    selectedCampaignId: "CAMP-01",
    selectedAuthSlug: "",
    authSearch: "",
    authJurisdiction: "all",
    selectedTierId: "",
    localClaims: {},
    claims: null,
    pendingAction: false,
    claimError: null,
    data: {
      outcomes: null,
      health: null,
      foi: null,
      accountability: null,
      cost: null,
    },
  };

  const OFFENCE_CAVEATS = {
    "All burglary": "Includes homes, unconnected buildings, business and community premises and older burglary codes. A force’s mix of offences can change its overall rate.",
    "Home burglary": "Codes 28I–28L and 29B cover homes and include attempts. Unconnected residential buildings are counted separately.",
    "Burglary of an unconnected building": "Codes 28M–28P and 29C include attempts and cover detached garages, sheds and other unconnected residential buildings.",
    "Business and community burglary": "Codes 30C, 30D and 31A include attempts. Differences in reporting practice can affect comparisons.",
    "Shoplifting": "Code 46 covers recorded offences. These figures omit thefts that stores never report. Compare the pending shares before drawing conclusions.",
    "Theft from the person": "Code 39 covers bags, wallets, phones and other items. It excludes phones stolen in robberies and burglaries.",
    "Robbery of personal property": "Code 34B excludes business property. Smaller forces may have few cases and more uncertainty around rates."
  };

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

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
    if (n === null || n === undefined || Number.isNaN(Number(n))) return "—";
    return Number(n).toLocaleString("en-GB");
  }

  function fmtPct(v, digits = 1) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
    return `${Number(v).toFixed(digits)}%`;
  }

  function fmtSignedPP(v, digits = 1) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
    const num = Number(v);
    const sign = num > 0 ? "+" : "";
    return `${sign}${num.toFixed(digits)} pp`;
  }

  function loadLocalClaims() {
    try {
      const raw = window.localStorage.getItem("uk_obs_foi_claims_v2");
      STATE.localClaims = {};
      for (const [key, c] of Object.entries(JSON.parse(raw || "{}"))) {
        if (c?.token && c?.id && Date.parse(c.expires_at) > Date.now()) STATE.localClaims[key] = c;
      }
      saveLocalClaims();
    } catch (_e) {
      STATE.localClaims = {};
    }
  }

  function saveLocalClaims() {
    try {
      window.localStorage.setItem("uk_obs_foi_claims_v2", JSON.stringify(STATE.localClaims));
    } catch (_e) {
      // Ignore storage quota / private mode
    }
  }

  async function fetchJson(path) {
    const res = await fetch(path, { cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status} loading ${path}`);
    return res.json();
  }

  function setActiveTab(tabId, updateHash = true) {
    const valid = ["outcomes", "health", "foi", "accountability", "architecture"];
    const target = valid.includes(tabId) ? tabId : "outcomes";
    STATE.activeTab = target;
    $$(".nav-tab").forEach((btn) => {
      const active = btn.dataset.tab === target;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-controls", "panel-" + btn.dataset.tab);
      btn.tabIndex = active ? 0 : -1;
      btn.setAttribute("aria-selected", active ? "true" : "false");
    });
    $$(".tab-panel").forEach((panel) => {
      panel.classList.toggle("is-active", panel.id === `panel-${target}`);
    });
    if (target === "outcomes" && STATE.data.outcomes) renderOutcomesTab();
    if (target === "foi" && STATE.data.foi) refreshClaims();
    if (target === "health" && STATE.data.health) refreshHealth();
    if (updateHash && window.location.hash !== `#${target}`) {
      try {
        history.replaceState(null, "", `#${target}`);
      } catch (_e) {
        window.location.hash = target;
      }
    }
  }

  /* ===================================================================== */
  /* TAB 1: 43-FORCE OUTCOMES EXPLORER                                     */
  /* ===================================================================== */
  function getMetricRow(row) {
    const isCharge = STATE.metric === "charge";
    return {
      force: row.force,
      qa: row.qa || "OK",
      recorded: row.recorded,
      pending: row.pending,
      pending_pct: row.pending_pct,
      count: isCharge ? row.charge : row.no_suspect,
      raw_pct: isCharge ? row.charge_raw_pct : row.no_suspect_raw_pct,
      assigned_pct: isCharge ? row.charge_assigned_pct : row.no_suspect_assigned_pct,
      closed_pct: isCharge ? row.charge_closed_pct : row.no_suspect_closed_pct,
      closures: row.closures,
      shrunken_pct: isCharge ? row.charge_shrunken_pct : row.no_suspect_shrunken_pct,
      cri_low: isCharge ? row.charge_cri_low : row.no_suspect_cri_low,
      cri_high: isCharge ? row.charge_cri_high : row.no_suspect_cri_high,
      expected_pct: isCharge ? row.charge_expected_pct : row.no_suspect_expected_pct,
      gap_pp: isCharge ? row.charge_gap_pp : row.no_suspect_gap_pp,
      z_score: isCharge ? row.charge_z : row.no_suspect_z,
      q_value: isCharge ? row.charge_q : row.no_suspect_q,
      msf_expected_pct: isCharge ? row.charge_msf_expected_pct : row.no_suspect_msf_expected_pct,
      msf_gap_pp: isCharge ? row.charge_msf_gap_pp : row.no_suspect_msf_gap_pp,
      msf_min_pp: isCharge ? row.charge_msf_min_pp : row.no_suspect_msf_min_pp,
      msf_max_pp: isCharge ? row.charge_msf_max_pp : row.no_suspect_msf_max_pp,
      pending_min_pp: isCharge ? row.charge_pending_min_pp : row.no_suspect_pending_min_pp,
      pending_max_pp: isCharge ? row.charge_pending_max_pp : row.no_suspect_pending_max_pp,
      persistent_2yr: isCharge ? row.charge_persistent_2yr : row.no_suspect_persistent_2yr,
      prev_yr_gap_pp: isCharge ? row.charge_prev_yr_gap_pp : row.no_suspect_prev_yr_gap_pp,
      direction: isCharge ? row.charge_outlier_class : row.no_suspect_outlier_class,
      same_mix_pct: isCharge ? row.charge_same_mix_pct : row.no_suspect_same_mix_pct,
      pooled_mix_pct: isCharge ? row.charge_pooled_mix_pct : row.no_suspect_pooled_mix_pct,
      n_peers: row.n_peers,
      msf_peers:
        row.msf_peers ||
        (STATE.data.outcomes && STATE.data.outcomes.msf_peers && STATE.data.outcomes.msf_peers[row.force]) ||
        [],
    };
  }

  function classifyGapColor(r) {
    if (r.qa !== "OK") return "qa";
    if (r.force === STATE.selectedForce) return "selected";
    if (r.direction === "worst") return "worst";
    if (r.direction === "best") return "best";
    return "normal";
  }

  function getActiveRows() {
    const bundle = STATE.data.outcomes;
    if (!bundle || !bundle.periods) return [];
    const periodBlock = bundle.periods[STATE.period];
    if (!periodBlock) return [];
    const rawRows = periodBlock[STATE.offence] || [];
    return rawRows.map(getMetricRow);
  }

  function renderOutcomesTab() {
    const rows = getActiveRows();
    const caveat = OFFENCE_CAVEATS[STATE.offence] || "";
    $("#offence-caveat-strip").textContent = caveat;

    if (!rows.length) {
      $("#funnel-svg-wrap").innerHTML = `<p class="muted-note">No rows loaded for this selection.</p>`;
      $("#bar-svg-wrap").innerHTML = "";
      $("#outcomes-tbody").innerHTML = "";
      return;
    }

    if (!rows.some((r) => r.force === STATE.selectedForce)) {
      STATE.selectedForce = rows[0].force;
    }

    $("#sel-force").value = STATE.selectedForce;
    if (STATE.activeTab==="outcomes" && STATE.initialized) {
      const q = new URLSearchParams({force:STATE.selectedForce,offence:STATE.offence,metric:STATE.metric,year:STATE.period,view:STATE.view});
      history.replaceState(null,"","?"+q.toString()+location.hash);
    }
    renderFunnelPlot(rows);
    renderAnomalyBarChart(rows);
    renderForceInspector(rows);
    renderOutcomesTable(rows);
  }

  function renderFunnelPlot(rows) {
    const clean = rows.filter((r) => r.qa === "OK" && r.recorded > 0 && r.raw_pct !== null);
    if (!clean.length) return;

    const useShrunken = STATE.view === "shrunken";
    const yKey = useShrunken ? "shrunken_pct" : "raw_pct";
    const vals = clean.map((r) => (r[yKey] !== null ? r[yKey] : r.raw_pct));
    const totalN = clean.reduce((a, r) => a + r.recorded, 0);
    const totalC = clean.reduce((a, r) => a + r.count, 0);
    const pBar = totalN > 0 ? totalC / totalN : 0.5;
    const pBarPct = pBar * 100;

    const minY = Math.max(0, Math.floor((Math.min(...vals, pBarPct) - 7) / 5) * 5);
    const maxY = Math.min(100, Math.ceil((Math.max(...vals, pBarPct) + 7) / 5) * 5);
    const maxN = Math.max(...clean.map((r) => r.recorded), 100);
    const minN = Math.max(10, Math.min(...clean.map((r) => r.recorded)));

    const W = Math.max(290, Math.min(670, Math.round($("#funnel-svg-wrap").clientWidth || 620)));
    const H = W < 400 ? 254 : 310;
    const pad = { l: 48, r: 22, t: 18, b: 38 };
    const pw = W - pad.l - pad.r;
    const ph = H - pad.t - pad.b;

    const logMin = Math.log10(minN);
    const logMax = Math.log10(maxN * 1.15);
    const xScale = (n) => pad.l + ((Math.log10(Math.max(n, minN)) - logMin) / Math.max(0.01, logMax - logMin)) * pw;
    const yScale = (pct) => pad.t + (1 - (pct - minY) / Math.max(1, maxY - minY)) * ph;

    // Build 95% (z=1.96) & 99.8% (z=3.09) Binomial funnel curves
    const steps = 60;
    const c95Hi = [];
    const c95Lo = [];
    const c99Hi = [];
    const c99Lo = [];
    for (let i = 0; i <= steps; i++) {
      const n = Math.pow(10, logMin + (i / steps) * (logMax - logMin));
      const se = Math.sqrt((pBar * (1 - pBar)) / n) * 100;
      const x = xScale(n);
      c95Hi.push(`${x.toFixed(1)},${yScale(Math.min(maxY, pBarPct + 1.96 * se)).toFixed(1)}`);
      c95Lo.push(`${x.toFixed(1)},${yScale(Math.max(minY, pBarPct - 1.96 * se)).toFixed(1)}`);
      c99Hi.push(`${x.toFixed(1)},${yScale(Math.min(maxY, pBarPct + 3.09 * se)).toFixed(1)}`);
      c99Lo.push(`${x.toFixed(1)},${yScale(Math.max(minY, pBarPct - 3.09 * se)).toFixed(1)}`);
    }

    const yTicks = [];
    const yStep = maxY - minY <= 30 ? 5 : maxY - minY > 70 ? 20 : 10;
    for (let v = minY; v <= maxY; v += yStep) yTicks.push(v);

    const xTicks = [20, 50, 100, 250, 500, 1000, 2500, 5000, 10000, 25000, 50000, 100000].filter(
      (v) => v >= minN && v <= maxN * 1.15
    );

    if (W < 450 && xTicks.length > 4) {
      for (let i = xTicks.length - 1; i >= 0; i--) if (i % 2) xTicks.splice(i, 1);
    }

    const dots = [...clean].sort((a,b)=>Number(a.force===STATE.selectedForce)-Number(b.force===STATE.selectedForce))
      .map((r) => {
        const yv = r[yKey] !== null ? r[yKey] : r.raw_pct;
        const cx = xScale(r.recorded);
        const cy = yScale(yv);
        const cls = classifyGapColor(r);
        const fill =
          cls === "selected" ? "#1d4ed8" : cls === "worst" ? "#b91c1c" : cls === "best" ? "#047857" : "#64748b";
        const rad = cls === "selected" ? 6.5 : cls === "worst" || cls === "best" ? 5 : 3.8;
        const stroke = cls === "selected" ? "#0f172a" : "#ffffff";
        return `<g class="funnel-dot" data-force="${esc(r.force)}" style="cursor:pointer">
          <circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${rad}" fill="${fill}" stroke="${stroke}" stroke-width="${cls === "selected" ? 2 : 1}">
            <title>${esc(r.force)}: ${fmtPct(yv)} (n=${fmtInt(r.recorded)}, exp=${fmtPct(r.expected_pct)})</title>
          </circle>
        </g>`;
      })
      .join("");

    // Label selected force + top 2 outliers cleanly without vertical overlap
    const toLabel = [];
    const sel = clean.find((r) => r.force === STATE.selectedForce);
    if (sel) toLabel.push({ row: sel, priority: 0 });
    const worstOne = clean
      .filter((r) => r.direction === "worst" && r.force !== STATE.selectedForce)
      .sort((a, b) => (b[yKey] || 0) - (a[yKey] || 0))[0];
    if (worstOne && W > 535) toLabel.push({ row: worstOne, priority: 1 });
    const bestOne = clean
      .filter((r) => r.direction === "best" && r.force !== STATE.selectedForce)
      .sort((a, b) => (a[yKey] || 0) - (b[yKey] || 0))[0];
    if (bestOne && W > 535) toLabel.push({ row: bestOne, priority: 2 });

    const placed = [];
    const labels = toLabel
      .map(({ row: r }) => {
        const yv = r[yKey] !== null ? r[yKey] : r.raw_pct;
        const cx = xScale(r.recorded);
        let cy = yScale(yv) + 3.5;
        let anchor = cx > (W + pad.l - pad.r) / 2 ? "end" : "start";
        // Avoid colliding with previously placed label boxes
        for (const p of placed) {
          if (Math.abs(cx - p.x) < 145 && Math.abs(cy - p.y) < 14) {
            if (anchor === "start" && cx > pad.l + 150) {
              anchor = "end";
            } else {
              cy = cy <= p.y ? p.y - 14 : p.y + 14;
            }
          }
        }
        cy = Math.max(pad.t + 12, Math.min(H - pad.b - 6, cy));
        placed.push({ x: cx, y: cy });
        const dx = anchor === "end" ? -9 : 9;
        return `<text x="${(cx + dx).toFixed(1)}" y="${cy.toFixed(1)}" text-anchor="${anchor}" font-size="11.5" font-weight="700" fill="#0f172a" stroke="#fff" stroke-width="3" paint-order="stroke" pointer-events="none">${W < 430 ? fmtPct(yv) : esc(r.force) + " · " + fmtPct(yv)}</text>`;
      })
      .join("");

    $("#funnel-title").textContent = useShrunken ? "Smoothed rates by volume" : "Recorded rates by volume";
    $("#funnel-sub").textContent = `${clean.length} forces · Pooled rate ${pBarPct.toFixed(1)}% · ${useShrunken ? "Select a point to see its interval" : "95% and 99.8% reference limits"}`;

    $("#funnel-svg-wrap").innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Funnel plot of ${esc(STATE.offence)} outcomes across 42 forces">
        <rect x="${pad.l}" y="${pad.t}" width="${pw}" height="${ph}" fill="#fbfcfd" stroke="#e2e8f0"/>
        ${yTicks
          .map(
            (t) => `<line x1="${pad.l}" y1="${yScale(t).toFixed(1)}" x2="${W - pad.r}" y2="${yScale(t).toFixed(1)}" stroke="#e2e8f0" stroke-width="1"/>
            <text x="${pad.l - 7}" y="${(yScale(t) + 3.5).toFixed(1)}" text-anchor="end" font-size="10.5" fill="#64748b">${t}%</text>`
          )
          .join("")}
        ${xTicks
          .map(
            (t) => `<line x1="${xScale(t).toFixed(1)}" y1="${pad.t}" x2="${xScale(t).toFixed(1)}" y2="${H - pad.b}" stroke="#f1f5f9" stroke-width="1"/>
            <text x="${xScale(t).toFixed(1)}" y="${H - pad.b + 14}" text-anchor="middle" font-size="10" fill="#64748b">${t >= 1000 ? `${t / 1000}k` : t}</text>`
          )
          .join("")}
        <line x1="${pad.l}" y1="${yScale(pBarPct).toFixed(1)}" x2="${W - pad.r}" y2="${yScale(pBarPct).toFixed(1)}" stroke="#16324f" stroke-width="1.5" stroke-dasharray="5,3"/>
        ${useShrunken ? "" : `<polyline points="${c95Hi.join(" ")}" fill="none" stroke="#94a3b8" stroke-width="1.2" stroke-dasharray="4,3"/>
        <polyline points="${c95Lo.join(" ")}" fill="none" stroke="#94a3b8" stroke-width="1.2" stroke-dasharray="4,3"/>
        <polyline points="${c99Hi.join(" ")}" fill="none" stroke="#cbd5e1" stroke-width="1.1" stroke-dasharray="2,3"/>
        <polyline points="${c99Lo.join(" ")}" fill="none" stroke="#cbd5e1" stroke-width="1.1" stroke-dasharray="2,3"/>`}
        ${dots}
        ${labels}
        <text x="${pad.l + pw / 2}" y="${H - 6}" text-anchor="middle" font-size="11" font-weight="600" fill="#475569">Recorded Offences in Period (log scale)</text>
      </svg>
    `;

    $$("#funnel-svg-wrap .funnel-dot").forEach((el) => {
      el.addEventListener("click", () => {
        STATE.selectedForce = el.dataset.force;
        renderOutcomesTab();
      });
    });
  }

  function renderAnomalyBarChart(rows) {
    const clean = rows.filter((r) => r.qa === "OK" && r.gap_pp !== null);
    if (!clean.length) {
      $("#bar-svg-wrap").innerHTML = `<p class="muted-note">No comparative benchmark available for this selection.</p>`;
      return;
    }

    const useMsf = STATE.view === "msf";
    const displayRates = ["raw", "shrunken"].includes(STATE.view);
    if (displayRates) {
      const field = STATE.view === "raw" ? "raw_pct" : "shrunken_pct";
      const local = clean.find(r => r.force === STATE.selectedForce);
      const comp = clean.filter(r => r.force !== STATE.selectedForce && local?.msf_peers.includes(r.force));
      const fallback = !comp.length;
      const sorted = (fallback ? clean.slice().sort((a,b) => b[field]-a[field]).slice(0,7) : [...comp,local]).sort((a,b) => b[field]-a[field]);
      $("#bar-title").textContent = fallback ? "Highest rates in this group" : "Comparison with similar forces";
      $("#bar-sub").textContent = (field==="raw_pct" ? "Recorded rates" : "Smoothed rates") + (fallback ? " · No comparable peer group for this force" : " · Home Office peer group");
      const max = Math.min(100,Math.max(1,Math.ceil(Math.max(...sorted.map(r=>r[field])) / 5)*5));
      $("#bar-svg-wrap").innerHTML = sorted.map(r => `<button type="button" class="rate-row" data-force="${esc(r.force)}" aria-pressed="${r.force===STATE.selectedForce}">
        <span>${esc(r.force)}</span><span class="track"><i style="width:${r[field]/max*100}%"></i></span><strong>${fmtPct(r[field])}</strong></button>`).join("") + `<p class="scale">Scale 0–${max}% · Select a force to inspect it</p>`;
      $$(".rate-row").forEach(b=>b.addEventListener("click",()=>{STATE.selectedForce=b.dataset.force;renderOutcomesTab();$("#sel-force").focus({preventScroll:true});}));
      return;
    }
    const usePending = STATE.view === "pending";
    const gapField = useMsf ? "msf_gap_pp" : "gap_pp";
    const valid = clean.filter((r) => r[gapField] !== null && r[gapField] !== undefined);
    if (!valid.length) {
      $("#bar-svg-wrap").innerHTML = `<p class="muted-note">MSF peer benchmarks are available for Year Ending June 2026 burglary, shoplifting, theft, and robbery strata with ≥1 peer.</p>`;
      return;
    }

    const sorted = [...valid].sort((a, b) => b[gapField] - a[gapField]);
    const top6 = sorted.slice(0, 6);
    const bot5 = sorted.slice(-5);
    const pick = [];
    const seen = new Set();
    [...top6, ...bot5].forEach((r) => {
      if (!seen.has(r.force)) {
        seen.add(r.force);
        pick.push(r);
      }
    });
    const sel = valid.find((r) => r.force === STATE.selectedForce);
    if (sel && !seen.has(sel.force)) pick.splice(6, 0, sel);

    const allVals = [];
    pick.forEach((r) => {
      allVals.push(r[gapField]);
      if (usePending && r.pending_min_pp !== null && r.pending_max_pp !== null) {
        allVals.push(r.pending_min_pp, r.pending_max_pp);
      } else if (useMsf && r.msf_min_pp !== null && r.msf_max_pp !== null) {
        allVals.push(r.msf_min_pp, r.msf_max_pp);
      }
    });
    const maxAbs = Math.max(8, ...allVals.map((v) => Math.abs(v))) * 1.12;

    const W = Math.max(290, Math.min(670, Math.round($("#funnel-svg-wrap").clientWidth || 620)));
    const rowH = 25;
    const pad = { l: W < 475 ? 118 : 160, r: 59, t: 16, b: 34 };
    const H = pad.t + pad.b + pick.length * rowH;
    const pw = W - pad.l - pad.r;
    const xScale = (v) => pad.l + ((v + maxAbs) / (2 * maxAbs)) * pw;
    const x0 = xScale(0);

    const isCharge = STATE.metric === "charge";
    $("#bar-title").textContent = useMsf ? "Gaps from similar forces" : "Gaps adjusted for case mix";
    $("#bar-sub").textContent = `Largest differences in percentage points · Positive values indicate more ${isCharge ? "charges or summonses" : "cases without an identified suspect"} than expected.`;

    const bars = pick
      .map((r, i) => {
        const y = pad.t + i * rowH;
        const v = r[gapField];
        const bx = v >= 0 ? x0 : xScale(v);
        const bw = Math.max(1.5, Math.abs(xScale(v) - x0));
        const isWorse = isCharge ? v < 0 : v > 0;
        const fill = r.force === STATE.selectedForce ? "#1d4ed8" : isWorse ? "#b91c1c" : "#047857";

        let whisker = "";
        const lo = useMsf ? r.msf_min_pp : r.pending_min_pp;
        const hi = useMsf ? r.msf_max_pp : r.pending_max_pp;
        if ((usePending || useMsf) && lo !== null && hi !== null) {
          whisker = `<line x1="${xScale(lo).toFixed(1)}" y1="${(y + 10).toFixed(1)}" x2="${xScale(hi).toFixed(1)}" y2="${(y + 10).toFixed(1)}" stroke="#0f172a" stroke-width="1.8"/>
            <line x1="${xScale(lo).toFixed(1)}" y1="${(y + 6).toFixed(1)}" x2="${xScale(lo).toFixed(1)}" y2="${(y + 14).toFixed(1)}" stroke="#0f172a" stroke-width="1.5"/>
            <line x1="${xScale(hi).toFixed(1)}" y1="${(y + 6).toFixed(1)}" x2="${xScale(hi).toFixed(1)}" y2="${(y + 14).toFixed(1)}" stroke="#0f172a" stroke-width="1.5"/>`;
        }

        const labelX = W - 2;
        const anchor = "end";
        return `<g class="bar-row" data-force="${esc(r.force)}" style="cursor:pointer">
          <text x="${pad.l - 8}" y="${(y + 14).toFixed(1)}" text-anchor="end" font-size="11" font-weight="${r.force === STATE.selectedForce ? 800 : 600}" fill="${r.force === STATE.selectedForce ? "#1d4ed8" : "#1e293b"}">${esc(W<475 ? r.force.replace("Metropolitan Police", "Metropolitan").replace("and", "&").replace("Greater Manchester","Gt Manchester") : r.force)}</text>
          <rect x="${bx.toFixed(1)}" y="${(y + 4).toFixed(1)}" width="${bw.toFixed(1)}" height="12" rx="2" fill="${fill}" opacity="0.86"/>
          ${whisker}
          <text x="${labelX.toFixed(1)}" y="${(y + 13.5).toFixed(1)}" text-anchor="${anchor}" font-size="10.5" font-weight="700" fill="#334155">${fmtSignedPP(v, 1)}</text>
        </g>`;
      })
      .join("");

    const ticks = [-Math.round(maxAbs * 0.7), 0, Math.round(maxAbs * 0.7)];
    $("#bar-svg-wrap").innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Diverging bar chart of force gaps">
        ${ticks
          .map(
            (t) => `<line x1="${xScale(t).toFixed(1)}" y1="${pad.t}" x2="${xScale(t).toFixed(1)}" y2="${H - pad.b}" stroke="${t === 0 ? "#0f172a" : "#e2e8f0"}" stroke-width="${t === 0 ? 1.5 : 1}"/>
            <text x="${xScale(t).toFixed(1)}" y="${H - pad.b + 14}" text-anchor="middle" font-size="10.5" fill="#64748b">${t > 0 ? `+${t}` : t} pp</text>`
          )
          .join("")}
        ${bars}
        <text x="${pad.l + pw / 2}" y="${H - 5}" text-anchor="middle" font-size="10.5" font-weight="600" fill="#475569">${useMsf || usePending ? "Whiskers show pending bounds" : "Gap in percentage points"}</text>
      </svg>
    `;

    $$("#bar-svg-wrap .bar-row").forEach((el) => {
      el.addEventListener("click", () => {
        STATE.selectedForce = el.dataset.force;
        renderOutcomesTab();
      });
    });
  }

  function renderForceInspector(rows) {
    const r = rows.find((x) => x.force === STATE.selectedForce) || rows[0];
    const isCharge = STATE.metric === "charge";
    const metric = isCharge ? "Charge or summons" : "No suspect identified";
    if (r.qa !== "OK") {
      $("#force-inspector").innerHTML = `<h3>${esc(r.force)} · comparison withheld</h3>
        <p>Negative pending counts in source code 28K affect this force’s burglary data. We exclude it from model comparisons across offence groups. The closure-based rate for this selection is ${fmtPct(r.closed_pct)} across ${fmtInt(r.closures)} closures.</p>`;
      return;
    }
    const peer = r.msf_gap_pp != null;
    const stats = [
      [metric, fmtPct(r.raw_pct), `${fmtInt(r.count)} of ${fmtInt(r.recorded)} recorded`, `Assigned only ${fmtPct(r.assigned_pct)} · Closed ${fmtPct(r.closed_pct)}`],
      ["Awaiting outcome", fmtPct(r.pending_pct), `${fmtInt(r.pending)} pending`, `${fmtInt(r.closures)} closures in year`],
      ["Case-mix gap", fmtSignedPP(r.gap_pp), `Expected ${fmtPct(r.expected_pct)} · 41 forces`, `Bounds ${fmtSignedPP(r.pending_min_pp)} to ${fmtSignedPP(r.pending_max_pp)}`],
      ["Similar-force gap", fmtSignedPP(r.msf_gap_pp), peer ? `Expected ${fmtPct(r.msf_expected_pct)} · ${r.n_peers} peers` : "No matched group", peer ? `Bounds ${fmtSignedPP(r.msf_min_pp)} to ${fmtSignedPP(r.msf_max_pp)}` : ""],
      ["Smoothed estimate", fmtPct(r.shrunken_pct), `95% interval ${fmtPct(r.cri_low)}–${fmtPct(r.cri_high)}`, `FDR q-value ${r.q_value == null ? "—" : r.q_value < 0.001 ? "<0.001" : r.q_value.toFixed(3)}`]
    ];
    $("#force-inspector").innerHTML = `
      <div class="card-head">
        <h3>${esc(r.force)} <span>· ${esc(STATE.offence)} · Year to ${esc(STATE.period)}</span></h3>
        ${r.persistent_2yr ? '<span class="pill pill-navy">Flagged in both years to June</span>' : ""}
      </div>
      <div class="inspector-grid">
        ${stats.map(([label,value,detail,sub])=>`<div class="ins-stat"><span class="lbl">${esc(label)}</span><span class="val">${esc(value)}</span><span class="det">${esc(detail)}<br>${esc(sub)}</span></div>`).join("")}
      </div>
      ${STATE.offence==="All burglary" && r.same_mix_pct != null ? `<p class="adjusted">At the pooled mix of three burglary types, ${esc(r.force)}’s rate would be ${fmtPct(r.same_mix_pct)} against a pooled ${fmtPct(r.pooled_mix_pct)}.</p>` : ""}
      ${r.prev_yr_gap_pp != null ? `<p class="adjusted">The case-mix gap was ${fmtSignedPP(r.prev_yr_gap_pp)} in the year to June 2025.</p>` : ""}
      ${r.pending_pct > 20 ? '<p class="adjusted">More than one in five offences are still pending. This ranking could change substantially.</p>' : ""}
    `;
  }

  function renderOutcomesTable(rows) {
    const q = STATE.forceSearch.trim().toLowerCase();
    const filtered = rows.filter((r) => !q || r.force.toLowerCase().includes(q));

    const key = STATE.sortKey;
    const dir = STATE.sortDir === "asc" ? 1 : -1;
    filtered.sort((a, b) => {
      if (key === "force") return dir * a.force.localeCompare(b.force);
      if (key !== "status" && a.qa !== b.qa) return a.qa === "OK" ? -1 : 1;
      if (key === "status") {
        const sa = `${a.qa === "OK" ? "0" : "1"}-${a.persistent_2yr ? "0" : "1"}`;
        const sb = `${b.qa === "OK" ? "0" : "1"}-${b.persistent_2yr ? "0" : "1"}`;
        return dir * sa.localeCompare(sb);
      }
      const va = a[key] === null || a[key] === undefined ? -999999 : Number(a[key]);
      const vb = b[key] === null || b[key] === undefined ? -999999 : Number(b[key]);
      return dir * (va - vb);
    });

    $("#table-summary-meta").textContent = `Showing ${filtered.length} of ${rows.length} forces`;

    const isCharge = STATE.metric === "charge";
    const html = filtered
      .map((r) => {
        const rowCls = [
          "clickable",
          r.force === STATE.selectedForce ? "is-selected" : "",
          r.qa !== "OK" ? "is-qa" : "",
        ]
          .filter(Boolean)
          .join(" ");

        const msfCls =
          r.msf_gap_pp === null
            ? ""
            : (isCharge ? r.msf_gap_pp > 0 : r.msf_gap_pp < 0)
            ? "num-pos"
            : "num-neg";

        let badge = `<span class="pill pill-slate" style="background:#f1f5f9;color:#475569">OK</span>`;
        if (r.qa !== "OK") {
          badge = `<span class="pill pill-amber">Withheld · code 28K</span>`;
        } else if (r.persistent_2yr && r.direction === "worst") {
          badge = `<span class="pill pill-crimson">Persistent outlier</span>`;
        } else if (r.persistent_2yr && r.direction === "best") {
          badge = `<span class="pill pill-emerald">Persistent positive</span>`;
        } else if (r.direction === "worst") {
          badge = `<span class="pill pill-amber">Adverse flag</span>`;
        } else if (r.direction === "best") {
          badge = `<span class="pill pill-emerald">Favourable flag</span>`;
        }

        const boundsText =
          r.pending_min_pp !== null && r.pending_max_pp !== null
            ? `[${fmtSignedPP(r.pending_min_pp, 1)}, ${fmtSignedPP(r.pending_max_pp, 1)}]`
            : "—";

        const shrunkText =
          r.shrunken_pct !== null
            ? `${fmtPct(r.shrunken_pct)} <span class="muted-note">(${r.cri_low.toFixed(1)}–${r.cri_high.toFixed(1)})</span>`
            : "—";

        return `<tr class="${rowCls}" data-force="${esc(r.force)}">
          <td><button type="button" class="row-button">${esc(r.force)}</button></td>
          <td class="num">${fmtInt(r.recorded)}</td>
          <td class="num">${r.qa==="OK" ? fmtPct(r.pending_pct) : "—"}</td>
          <td class="num"><strong>${r.qa==="OK" ? fmtPct(r.raw_pct) : "—"}</strong></td>
          <td class="num">${shrunkText}</td>
          <td class="num">${fmtPct(r.expected_pct)}</td>
          <td class="num ${msfCls}">${fmtSignedPP(r.msf_gap_pp)}</td>
          <td class="num mono">${boundsText}</td>
          <td>${badge}</td>
        </tr>`;
      })
      .join("");

    $$("#outcomes-table th[data-sort]").forEach(th=>th.setAttribute("aria-sort",th.dataset.sort===key ? (dir===1?"ascending":"descending") : "none"));
    $("#outcomes-tbody").innerHTML = html || '<tr><td colspan="9">No force matches this search.</td></tr>';
    $$("#outcomes-tbody tr[data-force]").forEach((tr) => {
      tr.addEventListener("click", () => {
        STATE.selectedForce = tr.dataset.force;
        renderOutcomesTab();
        $("#sel-force").focus();
      });
    });
  }

  /* ===================================================================== */
  /* TAB 2: DATA HEALTH & MISSING-UPLOADS MONITOR                          */
  /* ===================================================================== */
  async function refreshHealth() {
    const el = $("#service-health");
    if (!STATE.daily && !STATE.dailyLoading) loadDaily();
    try {
      const h = await fetchJson("/v1/health");
      const police = h.sources?.find(s => s.source_id === "police_uk_street_dates");
      const feeds = h.sources?.filter(s => s.source_id.startsWith("wdtk")) || [];
      const daily = h.daily_summary;
      const info = [];
      if (h.last_probe_at) info.push("Last automated feed check " + h.last_probe_at + ".");
      if (police) info.push(`Police.uk · ${police.state}${police.latest_period ? " · " + police.latest_period : ""}${police.missing_force_count != null ? " · " + police.missing_force_count + " missing uploads" : ""}.`);
      if (feeds.length) info.push("WhatDoTheyKnow · " + feeds.map(s=>s.state).join(", ") + ".");
      if (daily?.wdtk?.status === "ok") info.push(`${daily.wdtk.responses} responses in the latest daily feed check.`);
      if (daily?.home_office?.status === "ok" && daily.home_office.review_required) info.push("A newer Home Office release needs review. The outcomes page still uses the dated release shown there.");
      el.textContent = (info.join(" ") || "Awaiting the first automated feed check.");
    } catch {
      el.textContent = "Automated feed status unavailable. The dated snapshot below is still available.";
    }
  }

  async function loadDaily() {
    const note = $("#daily-note"), toggle = $("#use-daily");
    STATE.dailyLoading = true;
    try {
      const base = "https://raw.githubusercontent.com/postrv/uk-crime-observatory/public-data/";
      const [summary,matrix] = await Promise.all(["latest.json","police_uk_matrix.json"].map(name=>fetchJson(base+name)));
      const x = summary.police_uk, orig = STATE.data.health.police_uk;
      const date = Date.parse(matrix.checked_at);
      if (summary.checked_at!==matrix.checked_at || !Number.isFinite(date) ||
          Date.now()-date>48*3600000 || date<Date.parse(orig.checked_at) ||
          date>Date.now()+600000 || x?.status!=="ok" || matrix.months?.length!==24 ||
          matrix.months[23]!==x.latest_month || x.providers!==orig.force_rows.length ||
          !matrix.months.every(m=>/^20[0-9]{2}-(0[1-9]|1[0-2])$/.test(m))) throw Error("stale");
      const labels = {A:"available",B:"backfilled_late",C:"available_with_caveat",M:"missing"};
      let missing = 0, late = 0;
      const rows = orig.force_rows.map(row=>{
        const seq = matrix.by_provider[row.id];
        if (typeof seq!=="string" || !/^[ABCM]{24}$/.test(seq)) throw Error("invalid");
        const missed = seq.split("M").length-1, backfilled = seq.split("B").length-1;
        missing+=missed; late+=backfilled;
        return {...row, missing_count:missed, backfilled_count:backfilled, initial_gap_count:missed+backfilled,
          has_caveat:seq.includes("C"), by_month:Object.fromEntries(matrix.months.map((m,i)=>[m,{s:labels[seq[i]]}]))};
      });
      if(x.missing_provider_months!==missing || x.backfilled_provider_months!==late) throw Error("totals");
      STATE.daily = {...orig, checked_at:matrix.checked_at, latest_month:x.latest_month, reporting_lag_days:x.lag_days,
        total_initial_gaps:missing+late,total_missing_force_months:missing,total_backfilled_late:late,
        completeness_pct:100*(1-missing/(24*rows.length)),force_rows:rows,months:matrix.months};
      toggle.disabled=false; toggle.checked=true;
      note.textContent="Daily check "+matrix.checked_at+" · FOI feeds "+(summary.wdtk?.status || "unknown")+
        (summary.home_office?.review_required ? " · Home Office update awaiting review" : "");
      renderHealthTab();
    } catch {
      note.textContent="Daily matrix unavailable, stale or updating. Showing the reviewed release.";
    } finally { STATE.dailyLoading=false; }
  }

  function renderHealthTab() {
    const h = STATE.data.health;
    if (!h) return;

    const p = ($("#use-daily").checked && STATE.daily) || h.police_uk || {};
    $("#health-kpis").innerHTML = `
      <article class="kpi-card">
        <span class="kpi-label">Latest Police.uk Month</span>
        <strong class="kpi-val">${esc(p.latest_month || "—")}</strong>
        <span class="kpi-sub">Reporting lag: ${esc(p.reporting_lag_days !== undefined ? `${p.reporting_lag_days} days` : "—")}</span>
      </article>
      <article class="kpi-card">
        <span class="kpi-label">Street-Crime Gaps (24m)</span>
        <strong class="kpi-val" style="color:var(--crimson)">${fmtInt(p.total_initial_gaps)} initial</strong>
        <span class="kpi-sub">${fmtInt(p.total_missing_force_months)} still missing · ${fmtInt(p.total_backfilled_late)} backfilled late</span>
      </article>
      <article class="kpi-card">
        <span class="kpi-label">Stop &amp; Search Gaps (E&amp;W)</span>
        <strong class="kpi-val" style="color:var(--amber)">${fmtInt(p.stop_search_missing)} / 1,032</strong>
        <span class="kpi-sub">${fmtInt(p.stop_search_latest_missing)} / 43 missing in ${esc(h.police_uk.latest_month)} (reviewed)</span>
      </article>
      <article class="kpi-card">
        <span class="kpi-label">Overall Street Completeness</span>
        <strong class="kpi-val">${fmtPct(p.completeness_pct, 2)}</strong>
        <span class="kpi-sub">45 providers · Street crime only</span>
      </article>
    `;

    $("#matrix-audit-stamp").textContent = p.checked_at ? `Snapshot taken ${p.checked_at}` : "";

    const months = p.months || [];
    const matrixRows = (p.force_rows || []).filter(
      (r) => !STATE.gapsOnly || r.initial_gap_count > 0 || r.has_caveat
    );
    const thead = `<tr><th class="force-col">Police Provider (${matrixRows.length})</th>${months
      .map((m) => `<th>${esc(m.slice(2))}</th>`)
      .join("")}<th>Miss</th><th>Late</th></tr>`;
    const tbody = matrixRows
      .map((r) => {
        const cells = months
          .map((m) => {
            const cell = (r.by_month && r.by_month[m]) || { s: "missing" };
            const st = typeof cell === "object" ? cell.s : cell ? "available" : "missing";
            if (st === "available") {
              return `<td class="cell-ok" title="${esc(r.name)} ${esc(m)}: Uploaded">✓</td>`;
            }
            if (st === "available_with_caveat") {
              return `<td class="cell-caveat" title="${esc(r.name)} ${esc(m)}: Uploaded with Police.uk Known Issue caveat">!</td>`;
            }
            if (st === "backfilled_late") {
              const d = cell.d ? ` (+${cell.d}m late)` : " (late)";
              return `<td class="cell-late" title="${esc(r.name)} ${esc(m)}: Backfilled late${d}">◷</td>`;
            }
            return `<td class="cell-miss" title="${esc(r.name)} ${esc(m)}: STILL MISSING">✕</td>`;
          })
          .join("");
        const missCls = r.missing_count > 0 ? "num-neg" : "num-pos";
        const lateCls = r.backfilled_count > 0 ? "num-neu" : "muted-note";
        return `<tr><td class="force-col">${esc(r.name)}</td>${cells}<td class="${missCls}">${r.missing_count}</td><td class="${lateCls}">${r.backfilled_count}</td></tr>`;
      })
      .join("");

    $("#police-matrix-wrap").innerHTML = `<table class="gap-matrix"><thead>${thead}</thead><tbody>${tbody}</tbody></table>`;

    const qaFlags = h.home_office_qa || [];
    $("#ho-qa-list").innerHTML = qaFlags
      .map(
        (q) => `<div class="qa-item">
          <h4>${esc(q.title)} <span class="pill pill-amber">${esc(q.tag)}</span></h4>
          <p>${esc(q.detail)}</p>
        </div>`
      )
      .join("");

    const nations = h.four_nations || [];
    $("#nations-comparability").innerHTML = nations
      .map((n) => {
        const pCls =
          n.comparability === "exact"
            ? "pill-emerald"
            : n.comparability === "partial"
            ? "pill-amber"
            : "pill-crimson";
        return `<div class="nation-card">
          <div class="nation-top">
            <strong>${esc(n.jurisdiction)}</strong>
            <span class="pill ${pCls}">${esc(n.comparability)}</span>
          </div>
          <p>${esc(n.summary)}</p>
        </div>`;
      })
      .join("");

    const sources = h.sources || [];
    $("#sources-count").textContent = String(sources.length);
    const modSel = $("#sel-source-module");
    if (modSel && modSel.options.length <= 1) {
      const mods = Array.from(new Set(sources.map((s) => s.module).filter(Boolean))).sort();
      mods.forEach((m) => {
        const opt = document.createElement("option");
        opt.value = m;
        opt.textContent = m.replace(/_/g, " ");
        modSel.appendChild(opt);
      });
    }

    const filteredSources = sources.filter(
      (s) => STATE.sourceModule === "all" || s.module === STATE.sourceModule
    );
    $("#sources-tbody").innerHTML = filteredSources
      .map((s) => {
        const compCls =
          s.comparability_tag === "exact"
            ? "pill-emerald"
            : s.comparability_tag === "partial"
            ? "pill-amber"
            : "pill-crimson";
        const okStatus = String(s.http_verified_status || "").startsWith("2");
        return `<tr>
          <td><a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer"><strong>${esc(s.name)}</strong></a><br><span class="muted-note">${esc(s.licence)}</span></td>
          <td><code>${esc(s.module)}</code></td>
          <td>${esc(s.jurisdiction)}</td>
          <td><span class="pill ${compCls}">${esc(s.comparability_tag)}</span></td>
          <td>${esc(s.cadence)}<br><span class="muted-note">Lag: ${esc(s.typical_lag_days)}d</span></td>
          <td><span class="pill ${okStatus ? "pill-emerald" : "pill-amber"}">HTTP ${esc(s.http_verified_status)}</span></td>
          <td>${esc(s.known_blind_spots)}</td>
        </tr>`;
      })
      .join("");
  }

  /* ===================================================================== */
  /* TAB 3: CITIZEN FOI CAMPAIGN LAUNCHER                                  */
  /* ===================================================================== */
  function renderFoiTab() {
    const f = STATE.data.foi;
    if (!f || !f.campaigns || !f.campaigns.length) return;

    if (!f.campaigns.some((c) => c.id === STATE.selectedCampaignId)) {
      STATE.selectedCampaignId = f.campaigns[0].id;
    }

    const list = $("#foi-authority-list");
    const y = list.scrollTop;
    $("#foi-campaign-list").innerHTML = f.campaigns
      .map((c) => {
        const active = c.id === STATE.selectedCampaignId ? "is-active" : "";
        return `<button type="button" class="campaign-card ${active}" data-camp="${esc(c.id)}" aria-pressed="${!!active}">
          <div class="camp-top">
            <span class="camp-id">${esc(c.id)}</span>
            <span class="pill pill-navy">${fmtInt(c.link_count)} authorities</span>
          </div>
          <span class="camp-title">${esc(c.title)}</span>
          <p class="camp-desc">${esc(c.why_it_matters)}</p>
        </button>`;
      })
      .join("");

    $$("#foi-campaign-list .campaign-card").forEach((btn) => {
      btn.addEventListener("click", () => {
        STATE.selectedCampaignId = btn.dataset.camp;
        STATE.selectedAuthSlug = "";
        STATE.authSearch = $("#inp-auth-search").value = "";
        STATE.authJurisdiction = $("#sel-auth-jurisdiction").value = "all";
        renderFoiTab();
        list.scrollTop = 0;
        $("#inp-auth-search").focus();
      });
    });

    const camp = f.campaigns.find((c) => c.id === STATE.selectedCampaignId) || f.campaigns[0];
    const campLinks = (f.links || []).filter((l) => l.campaign_id === camp.id);

    const search = STATE.authSearch.trim().toLowerCase();
    const filteredAuths = campLinks.filter((l) => {
      const okJ = STATE.authJurisdiction === "all" || l.jurisdiction === STATE.authJurisdiction;
      const okQ =
        !search ||
        l.authority_name.toLowerCase().includes(search) ||
        l.authority_slug.toLowerCase().includes(search);
      return okJ && okQ;
    });

    if (!filteredAuths.some((a) => a.authority_slug === STATE.selectedAuthSlug)) {
      const dorset = filteredAuths.find((a) => a.authority_slug.includes("dorset"));
      STATE.selectedAuthSlug = dorset ? dorset.authority_slug : filteredAuths[0] ? filteredAuths[0].authority_slug : "";
    }

    $("#foi-auth-sub").textContent = `${filteredAuths.length} of ${campLinks.length} authorities match`;
    $("#foi-authority-list").innerHTML = filteredAuths
      .map((a) => {
        const active = a.authority_slug === STATE.selectedAuthSlug ? "is-active" : "";
        const claimKey = `${camp.id}::${a.authority_slug}`;
        const claimed = Boolean(STATE.claims?.[claimKey]);
        return `<button type="button" class="auth-btn ${active}" data-slug="${esc(a.authority_slug)}" aria-pressed="${!!active}">
          <span>${esc(a.authority_name)}</span>
          <span class="auth-meta">
            ${claimed ? `<span class="pill pill-amber">In progress</span>` : ""}
            <span class="pill ${a.statutory_regime.includes("FOISA") ? "pill-emerald" : "pill-navy"}">${esc(a.statutory_regime)}</span>
          </span>
        </button>`;
      })
      .join("");

    $$("#foi-authority-list .auth-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        STATE.selectedAuthSlug = btn.dataset.slug;
        renderFoiPreview(camp, campLinks);
        $$("#foi-authority-list .auth-btn").forEach((b) => {
          b.classList.toggle("is-active", b.dataset.slug === STATE.selectedAuthSlug);
          b.setAttribute("aria-pressed", String(b.dataset.slug === STATE.selectedAuthSlug));
        });
        if (window.innerWidth <= 1120) $("#foi-preview-card").scrollIntoView({block:"start"});
      });
    });
    list.scrollTop = y;
    renderFoiPreview(camp, filteredAuths);
  }

  function renderFoiPreview(camp, campLinks) {
    const linkObj = campLinks.find((l) => l.authority_slug === STATE.selectedAuthSlug);
    $("#foi-preview-card").hidden = !linkObj;
    if (!linkObj) {
      $("#foi-authority-list").textContent = "No matches. Clear the search or choose a different jurisdiction.";
      return;
    }
    const claimKey = `${camp.id}::${linkObj.authority_slug}`;
    const existing = STATE.claims?.[claimKey];
    const mine = existing && existing.claim_id === STATE.localClaims[claimKey]?.id;
    const locked = existing?.status === "locked";
    const busy = existing && (!mine || !locked);
    const btn = $("#btn-claim-slot");
    const follow = $("#foi-request-link");
    const field = $("#published-request");
    if (claimKey !== field.dataset.slot) {
      field.value = "";
      field.dataset.slot = claimKey;
      $("#manual-letter").hidden = true;
      $("#manual-letter").value = "";
    }
    $("#foi-prev-kicker").textContent = "3. Review the draft · " + camp.id;
    $("#foi-prev-title").textContent = linkObj.authority_name;
    const statBadge = $("#foi-prev-statute");
    statBadge.textContent = linkObj.statutory_regime;
    statBadge.className = "pill pill-navy";
    $("#foi-claim-box").classList.toggle("is-claimed",Boolean(existing) || !STATE.claims);
    const status = $("#foi-claim-status");
    if (!STATE.claims) status.textContent = "Shared reservations unavailable. Check previous requests on WhatDoTheyKnow before submitting.";
    else if (locked) status.textContent = (mine ? "Reserved in this browser until " : "Another visitor has reserved this until ") + new Date(existing.expires_at).toLocaleString("en-GB") + ".";
    else if (existing) status.textContent = "A request is already on file for this topic and authority.";
    else status.textContent = "No shared reservation found. Check previous requests before reserving.";
    btn.textContent = mine && locked ? "Release reservation" : "Reserve for 72 hours";
    btn.disabled = STATE.pendingAction || !STATE.claims || Boolean(busy);
    btn.hidden = Boolean(busy);
    $("#foi-confirm").hidden = !(mine && locked);
    $("#foi-confirm button").disabled = STATE.pendingAction;
    const feedback = $("#foi-feedback");
    feedback.hidden = STATE.claimError?.key !== claimKey;
    feedback.textContent = !feedback.hidden ? STATE.claimError.text : "";
    follow.hidden = true;
    follow.removeAttribute("href");
    if (existing?.wdtk_request_url?.startsWith("https://www.whatdotheyknow.com/request/")) {
      follow.href = existing.wdtk_request_url;
      follow.hidden = false;
    }
    $("#btn-wdtk-launch").hidden = Boolean(busy);
    $("#btn-copy-letter").hidden = Boolean(busy);
    $("#foi-actions-note").hidden = Boolean(busy);
    if (busy) $("#manual-letter").hidden = true;
    const exBanner = $("#foi-exempt-banner");
    const matchingExempt = ((STATE.data.foi && STATE.data.foi.exempt_notices) || []).filter(
      (n) => n.campaign_id === camp.id
    );
    if (exBanner) {
      if (matchingExempt.length) {
        exBanner.hidden = false;
        exBanner.textContent = "There is no National Crime Agency template. Choose a participating authority and request only its own aggregate records.";
      } else {
        exBanner.hidden = true;
      }
    }

    $("#foi-meta-grid").innerHTML = `
      <div class="foi-meta-cell"><span>Jurisdiction</span><strong>${esc(linkObj.jurisdiction)}</strong></div>
      <div class="foi-meta-cell"><span>Request archive</span><a href="https://www.whatdotheyknow.com/body/${encodeURIComponent(linkObj.authority_slug)}" target="_blank" rel="noopener noreferrer">View authority ↗</a></div>
      <div class="foi-meta-cell"><span>Cost Limit / Regulator</span><strong>£${esc(linkObj.cost_limit_gbp || 450)} · ${esc(linkObj.regulator || "ICO")}</strong></div>
    `;

    $("#foi-prev-subject").textContent = linkObj.subject || camp.subject_template;
    $("#foi-prev-body").textContent = linkObj.body || camp.body_template;

    const launchBtn = $("#btn-wdtk-launch");
    launchBtn.href = linkObj.wdtk_url;
    const preBtn = $("#btn-wdtk-precheck");
    if (preBtn) {
      preBtn.href = linkObj.precheck_url || "https://www.whatdotheyknow.com/body/" + encodeURIComponent(linkObj.authority_slug);
    }


    const safeguards = (camp.section12_safeguards || [])
      .map((s) => `<li>${esc(s)}</li>`)
      .join("");
    const cols = (camp.expected_schema || []).map((c) => `<code>${esc(c)}</code>`).join(" ");
    $("#foi-safeguards-body").innerHTML = `
      <ul class="bullet-tight">${safeguards}</ul>
      <p style="margin:6px 0 0"><strong>Expected CSV/JSON Return Columns:</strong> ${cols}</p>
    `;

    const playbooks = {
      "Cost": "Ask which part requires the most work and narrow the time period or request an existing table.",
      "Already published": "Ask for the exact dataset, release and table.",
      "Other grounds": "Review the reason and appeal instructions in the response. Check deadlines with the relevant information commissioner."
    };
    $("#foi-refusal-body").innerHTML = Object.entries(playbooks)
      .map(([k, v]) => `<p style="margin:6px 0"><strong>${esc(k)}:</strong> ${esc(v)}</p>`)
      .join("");
  }

  let claimSequence = 0;
  async function refreshClaims() {
    if (STATE.pendingAction) return;
    const id = ++claimSequence;
    try {
      const {claims} = await fetchJson("/v1/foi/claims");
      if (id !== claimSequence) return;
      STATE.claims = Object.fromEntries(claims.map(c => [c.campaign_id+"::"+c.authority_slug,c]));
    } catch {
      if (id !== claimSequence) return;
      STATE.claims = null;
    }
    renderFoiTab();
  }

  async function handleClaimToggle(event) {
    event.preventDefault();
    const creatingLink = event.type === "submit";
    const campaign_id = STATE.selectedCampaignId;
    const authority_slug = STATE.selectedAuthSlug;
    const key = campaign_id + "::" + authority_slug;
    if (!STATE.claims || !authority_slug || STATE.pendingAction) return;
    const existing = STATE.claims[key];
    const local = STATE.localClaims[key];
    if (existing && (existing.status !== "locked" || local?.id !== existing.claim_id)) return;
    if (creatingLink && !existing) return;
    const body = existing ? {claim_id:existing.claim_id} : {campaign_id,authority_slug};
    if (creatingLink) body.wdtk_request_url = $("#published-request").value.trim();
    const headers = {"Content-Type":"application/json"};
    if (existing) headers["X-Claim-Token"] = local.token;
    STATE.pendingAction = true;
    STATE.claimError = null;
    claimSequence++;
    renderFoiTab();
    try {
      const resp = await fetch("/v1/foi/claims", {
        method: !existing ? "POST" : creatingLink ? "PATCH" : "DELETE",
        headers,body: JSON.stringify(body)
      });
      const result = await resp.json().catch(()=>null);
      if (!resp.ok) throw new Error(result?.error?.message || "Unable to update this reservation. Check its status and try again.");
      if (existing) {
        if (result?.status !== (creatingLink ? "submitted" : "released")) throw new Error("Could not confirm this update.");
        delete STATE.localClaims[key];
      } else {
        if (!result?.claim_id || !result.claim_token || !result.expires_at) throw new Error("Could not confirm this reservation.");
        STATE.localClaims[key] = {id:result.claim_id, token:result.claim_token, expires_at:result.expires_at};
      }
      saveLocalClaims();
    } catch (e) {
      STATE.claimError = {key,text:e.message};
    } finally {
      STATE.pendingAction = false;
      await refreshClaims();
    }
  }

  function renderAccountabilityTab() {
    const acc = STATE.data.accountability;
    if (!acc) return;

    const macros = acc.macro_cards || [];
    $("#macro-context-grid").innerHTML = macros
      .map(
        (m) => `<article class="macro-card">
          <div class="macro-mod">${esc(m.module)} · ${esc(m.jurisdiction)}</div>
          <div class="macro-metric">${esc(m.headline_value)}</div>
          <h4 class="macro-title">${esc(m.title)}</h4>
          <p class="macro-caveat">${esc(m.caveat)} <a href="${esc(m.source_url)}" target="_blank" rel="noopener noreferrer">Source ↗</a></p>
        </article>`
      )
      .join("");

    const entries = acc.register || [];
    $("#accountability-tbody").innerHTML = entries
      .map((e) => {
        const stCls =
          e.status === "Resolved"
            ? "pill-emerald"
            : e.status === "Null Confirmed"
            ? "pill-navy"
            : "pill-amber";
        return `<tr>
          <td class="mono"><strong>${esc(e.id)}</strong></td>
          <td><strong>${esc(e.area)}</strong><br><span class="muted-note">${esc(e.module)}</span></td>
          <td>${esc(e.finding)}<br><span class="muted-note">Denominator: ${esc(e.denominator)}</span></td>
          <td>${esc(e.alternative_explanations)}</td>
          <td><span class="pill ${stCls}">${esc(e.status)}</span><br><span class="muted-note">${esc(e.right_of_reply)}</span></td>
          <td class="mono">${esc(e.retest_date)}</td>
        </tr>`;
      })
      .join("");

    const pred = acc.predictions || {};
    $("#pred-root-hash").textContent = `Chain Root SHA-256: ${(pred.chain_root_sha256 || "—").slice(0, 24)}…`;
    $("#pred-root-hash").title = pred.chain_root_sha256 || "";

    $("#predictions-tbody").innerHTML = (pred.items || [])
      .map(
        (p) => `<tr>
          <td class="mono"><strong>${esc(p.id)}</strong></td>
          <td>${esc(p.target_release)}<br><span class="muted-note">${esc(p.metric)}</span></td>
          <td><strong>${esc(p.statement)}</strong><br><span class="muted-note">${esc(p.quantitative_bound)}</span></td>
          <td>${esc(p.falsification_rule)}</td>
          <td class="mono" title="${esc(p.entry_sha256)}">${esc((p.entry_sha256 || "").slice(0, 16))}…</td>
        </tr>`
      )
      .join("");
  }

  /* ===================================================================== */
  /* TAB 5: SUB-£100/MO ARCHITECTURE & COST CALCULATOR                     */
  /* ===================================================================== */
  function renderArchitectureTab() {
    const cost = STATE.data.cost;
    if (!cost || !cost.tiers || !cost.tiers.length) return;

    if (!cost.tiers.some((t) => t.id === STATE.selectedTierId)) {
      const rec = cost.tiers.find((t) => t.recommended) || cost.tiers[1] || cost.tiers[0];
      STATE.selectedTierId = rec.id;
    }

    const labels = ["Launch", "Solo operation", "Larger archive"];
    const summaries = ["Static hosting and shared reservations", "Illustrative paid compute and storage", "Optional backups, processing and alerts"];
    $("#tier-selector").innerHTML = cost.tiers
      .map((t,i) => {
        const active = t.id === STATE.selectedTierId ? "is-active" : "";
        return `<button type="button" class="tier-card ${active}" data-tier="${esc(t.id)}" role="radio" aria-checked="${active ? "true" : "false"}">
          <div class="tier-head">
            <span class="tier-name">${esc(labels[i])}</span>
            <span class="tier-price">£${Number(t.total_gbp_monthly).toFixed(2)}/mo</span>
          </div>
          <p class="tier-desc">${esc(summaries[i])}</p>
        </button>`;
      })
      .join("");

    $$("#tier-selector .tier-card").forEach((btn) => {
      btn.addEventListener("click", () => {
        STATE.selectedTierId = btn.dataset.tier;
        renderArchitectureTab();
        $(".tier-card.is-active").focus({preventScroll:true});
      });
    });

    const tier = cost.tiers.find((t) => t.id === STATE.selectedTierId) || cost.tiers[0];
    $("#cost-table-title").textContent = `${labels[cost.tiers.indexOf(tier)]} · monthly estimate`;
    $("#cost-table-sub").textContent = cost.fx_note || "Estimated exchange rates";
    $("#cost-total-badge").textContent = `£${Number(tier.total_gbp_monthly).toFixed(2)} / mo ($${Number(tier.total_usd_monthly).toFixed(2)})`;

    $("#cost-tbody").innerHTML = (tier.items || [])
      .map(
        (it) => `<tr>
          <td><strong>${esc(it.component)}</strong></td>
          <td>${esc(it.provider.split(" (")[0])}</td>
          <td class="num">$${Number(it.usd_monthly).toFixed(2)}</td>
          <td class="num"><strong>£${Number(it.gbp_monthly).toFixed(2)}</strong></td>

        </tr>`
      )
      .join("");

    updateBudget();
  }

  function updateBudget() {
    const tier = STATE.data.cost?.tiers.find(t => t.id===STATE.selectedTierId);
    if (!tier) return;
    const field = $("#extra-cost");
    const total = Math.round((Number(tier.total_gbp_monthly) + Number(field.value))*100);
    const result = $("#cost-compare-bar");
    if (!field.validity.valid || !Number.isFinite(total)) {
      result.textContent = "Enter a non-negative amount in pounds and pence.";
      return;
    }
    result.innerHTML = `<strong>£${(total/100).toFixed(2)} per month</strong><p>£${(12*total/100).toFixed(2)} annually · ${total===10000 ? "At the £100 target" : "£"+(Math.abs(10000-total)/100).toFixed(2)+(total>10000?" over":" under")+" the monthly target"}</p>`;
  }

  function hydrateHero() {
    const meta = STATE.data.outcomes.meta;
    $("#badge-vintage").textContent = meta.release_label || "Home Office data";
    $("#footer-build-meta").textContent = "Statistical release compiled " + meta.built_at;
  }

  function populateOffenceSelector() {
    const o = STATE.data.outcomes;
    const sel = $("#sel-offence");
    if (!o || !sel) return;
    const offences = o.offences || Object.keys((o.periods && o.periods["June 2026"]) || {});
    const forces = o.periods[STATE.period][STATE.offence].map(r=>r.force).sort();
    $("#sel-force").innerHTML=forces.map(f=>`<option>${esc(f)}</option>`).join("");
    sel.innerHTML = offences.map((name) => `<option value="${esc(name)}">${esc(name)}</option>`).join("");
    if (offences.includes(STATE.offence)) sel.value = STATE.offence;
    else if (offences.length) {
      STATE.offence = offences[0];
      sel.value = STATE.offence;
    }
  }

  function bindEvents() {
    $$(".nav-tab").forEach((btn) => {
      btn.addEventListener("click", () => setActiveTab(btn.dataset.tab));
      btn.addEventListener("keydown",e=>{
        const tabs=$$(".nav-tab"),i=tabs.indexOf(btn);
        const index={ArrowLeft:(i+tabs.length-1)%tabs.length,ArrowRight:(i+1)%tabs.length,Home:0,End:tabs.length-1}[e.key];
        if(index==null)return;
        e.preventDefault();
        tabs[index].focus();
        setActiveTab(tabs[index].dataset.tab);
      });
    });

    $("#sel-force").addEventListener("change",e=>{STATE.selectedForce=e.target.value;renderOutcomesTab();});
    $("#extra-cost").addEventListener("input", updateBudget);
    $("#foi-confirm").addEventListener("submit",handleClaimToggle);
    $("#sel-offence").addEventListener("change", (e) => {
      STATE.offence = e.target.value;
      renderOutcomesTab();
    });
    $("#sel-metric").addEventListener("change", (e) => {
      STATE.metric = e.target.value;
      renderOutcomesTab();
    });
    $("#sel-view").addEventListener("change", (e) => {
      STATE.view = e.target.value;
      renderOutcomesTab();
    });
    $("#sel-period").addEventListener("change", (e) => {
      STATE.period = e.target.value;
      renderOutcomesTab();
    });
    $("#inp-force-search").addEventListener("input", (e) => {
      STATE.forceSearch = e.target.value;
      renderOutcomesTable(getActiveRows());
    });

    $$("#outcomes-table thead th[data-sort]").forEach((th) => {
      const button = document.createElement("button");
      button.type="button";
      button.textContent=th.textContent;
      th.replaceChildren(button);
      th.addEventListener("click", () => {
        const k = th.dataset.sort;
        if (STATE.sortKey === k) STATE.sortDir = STATE.sortDir === "desc" ? "asc" : "desc";
        else {
          STATE.sortKey = k;
          STATE.sortDir = k === "force" ? "asc" : "desc";
        }
        renderOutcomesTable(getActiveRows());
      });
    });

    $("#use-daily").addEventListener("change",renderHealthTab);
    $("#chk-gaps-only").addEventListener("change", (e) => {
      STATE.gapsOnly = e.target.checked;
      renderHealthTab();
    });
    $("#sel-source-module").addEventListener("change", (e) => {
      STATE.sourceModule = e.target.value;
      renderHealthTab();
    });

    $("#inp-auth-search").addEventListener("input", (e) => {
      STATE.authSearch = e.target.value;
      renderFoiTab();
    });
    $("#sel-auth-jurisdiction").addEventListener("change", (e) => {
      STATE.authJurisdiction = e.target.value;
      renderFoiTab();
    });
    $("#btn-claim-slot").addEventListener("click", handleClaimToggle);
    $("#btn-copy-letter").addEventListener("click", async () => {
      const txt = `Subject: ${$("#foi-prev-subject").textContent}\n\n${$("#foi-prev-body").textContent}`;
      try {
        await navigator.clipboard.writeText(txt);
        $("#manual-letter").hidden = true;
        $("#btn-copy-letter").textContent = "Copied ✓";
        setTimeout(() => {
          $("#btn-copy-letter").textContent = "Copy Letter Text";
        }, 1600);
      } catch (_e) {
        const manual = $("#manual-letter");
        manual.value = txt;
        manual.hidden = false;
        manual.focus();
        manual.select();
      }
    });

    let resize;
    window.addEventListener("resize",()=> {
      clearTimeout(resize);
      resize=setTimeout(()=>{if(STATE.data.outcomes && STATE.activeTab==="outcomes")renderOutcomesTab();},120);
    });
    window.addEventListener("storage",event=>{
      if (event.key === "uk_obs_foi_claims_v2" && !STATE.pendingAction && STATE.data.foi) {
        loadLocalClaims();
        if (STATE.activeTab === "foi") refreshClaims();
      }
    });
    window.addEventListener("hashchange", () => {
      const hash = window.location.hash.replace(/^#/, "");
      if (hash) setActiveTab(hash, false);
    });
  }

  async function init() {
    loadLocalClaims();
    const hash = window.location.hash.replace(/^#/, "");
    try {
      const [outcomes, health, foi, accountability, cost] = await Promise.all([
        fetchJson("./data/outcomes_bundle.json"),
        fetchJson("./data/health_bundle.json"),
        fetchJson("./data/foi_bundle.json"),
        fetchJson("./data/accountability_bundle.json"),
        fetchJson("./data/cost_bundle.json"),
      ]);
      STATE.data = { outcomes, health, foi, accountability, cost };
      bindEvents();
      hydrateHero();
      populateOffenceSelector();
      const q = new URLSearchParams(location.search);
      for (const [key,name,field] of [["force","selectedForce","force"],["offence","offence","offence"],
           ["metric","metric","metric"],["year","period","period"],["view","view","view"]]) {
        const el = $("#sel-"+field);
        if (q.has(key) && Array.from(el.options).some(o=>o.value===q.get(key))) {
          el.value = STATE[name] = q.get(key);
        }
      }
      setActiveTab(hash, false);
      requestAnimationFrame(()=>{STATE.initialized=true;});
      renderOutcomesTab();
      renderHealthTab();
      renderFoiTab();
      renderAccountabilityTab();
      renderArchitectureTab();
    } catch (err) {
      const banner = $("#load-status");
      banner.hidden = false;
      banner.textContent = "A dataset could not be loaded. Reload the page or use the CSV downloads. " + err.message;
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
