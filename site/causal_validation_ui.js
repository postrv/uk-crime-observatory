/* UK Crime & Justice Open Observatory (v0.3.0) — Causal Interventions & Retrospective Validation UI
 * Renders Tab 7 ("Causal & validation"):
 *   Section A: Verified UK Intervention Register (10 entries), Convex-Hull Synthetic Control (SCM)
 *              with in-space placebo fans, Staggered Callaway-Sant'Anna Cohort Event Study with
 *              uniform sup-t bands, 14–18yr National ITS + DiD, and UK GDPR Art. 10 Offline Protocol.
 *   Section B: Real-Data Retrospective Validation (37,311 Police.uk incidents, 192 held-out trials),
 *              Null Calibration audit, Dose-Response lift charts, and live Vickers-Elkin Decision-Curve
 *              & Analyst-Time Simulator powered directly by window.InvestigativeValue.
 * Pure static JS, zero external network calls, zero PII.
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

  function fmtNum(v, digits = 1) {
    if (v === null || v === undefined || !Number.isFinite(Number(v))) return "—";
    return Number(v).toLocaleString("en-GB", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  }

  function fmtSignedPct(v, digits = 1) {
    if (v === null || v === undefined || !Number.isFinite(Number(v))) return "—";
    const n = Number(v);
    return `${n > 0 ? "+" : ""}${n.toFixed(digits)}%`;
  }

  function fmtSigned(v, digits = 2) {
    if (v === null || v === undefined || !Number.isFinite(Number(v))) return "—";
    const n = Number(v);
    return `${n > 0 ? "+" : ""}${n.toFixed(digits)}`;
  }

  function fmtP(p) {
    if (p === null || p === undefined || !Number.isFinite(Number(p))) return "—";
    const n = Number(p);
    if (n < 0.0005) return "<0.001";
    return n.toFixed(3);
  }

  function fmtInt(n) {
    if (n === null || n === undefined || !Number.isFinite(Number(n))) return "—";
    return Math.round(Number(n)).toLocaleString("en-GB");
  }

  function verdictMeta(code) {
    switch (code) {
      case "INCREASE_SURVIVES_PLACEBO":
        return { label: "Exploratory increase", cls: "pill-crimson" };
      case "DECREASE_SURVIVES_PLACEBO":
        return { label: "Exploratory decrease", cls: "pill-emerald" };
      case "PREFIT_OR_ARTIFACT_WITHHELD":
        return { label: "Withheld (pre-fit / artifact)", cls: "pill-amber" };
      case "OFFLINE_PARTNER_PROTOCOL_ONLY":
        return { label: "Offline Art. 10 protocol only", cls: "pill-navy" };
      default:
        return { label: "Null / inconclusive", cls: "pill-slate" };
    }
  }

  function cleanOffenceLabel(rawKey) {
    if (!rawKey) return "";
    if (rawKey.startsWith("negative_control__")) {
      return `${rawKey.replace("negative_control__", "")} [Negative Control]`;
    }
    return rawKey;
  }

  const UI = {
    loaded: false,
    loading: null,
    data: {
      register: null,
      causal: null,
      validation: null,
      historical: null,
    },
    selectedId: "INT-2023-WETHERSFIELD",
    selectedPanel: "",
    selectedOffence: "",
    simBudget: "top_3",
    simThreshold: 0.10,
    simMinutes: 45,
    bound: false,
  };

  async function fetchJson(path) {
    const res = await fetch(path, { cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status} loading ${path}`);
    return res.json();
  }

  async function ensureLoaded(sharedHistorical = null) {
    if (UI.loaded) return UI.data;
    if (UI.loading) return UI.loading;
    UI.loading = (async () => {
      const [register, causal, validation, historical] = await Promise.all([
        fetchJson("./data/intervention_register.json"),
        fetchJson("./data/causal_intervention_results.json"),
        fetchJson("./data/validation_summary.json"),
        sharedHistorical ? Promise.resolve(sharedHistorical) : fetchJson("./data/historical_summary.json"),
      ]);
      UI.data = { register, causal, validation, historical };
      UI.loaded = true;
      return UI.data;
    })();
    try {
      return await UI.loading;
    } finally {
      UI.loading = null;
    }
  }

  function getRegisterEntry(id) {
    return (UI.data.register?.interventions || []).find((x) => x.id === id) || null;
  }

  function getPanelsForIntervention(id) {
    const ci = UI.data.causal;
    if (!ci) return [];
    if (id === "INT-OFFLINE-CUSTODY") return [];
    if (id === "INT-COHORT-LARGE-SITES") {
      const sc = ci.staggered_cohort_event_study || {};
      const out = [];
      if (sc.police_uk_monthly_log100) {
        out.push({ key: "cohort_puk_monthly", label: "Police.uk Monthly (108m · log points · group-time comparison)", kind: "cohort", map: sc.police_uk_monthly_log100 });
      }
      if (sc.home_office_csp_quarterly_log100) {
        out.push({ key: "cohort_csp_quarterly", label: "Home Office CSP Quarterly (45q · log points · group-time comparison)", kind: "cohort", map: sc.home_office_csp_quarterly_log100 });
      }
      return out;
    }
    const local = ci.local_site_synthetic_controls?.[id];
    if (local) {
      const out = [];
      if (local.police_uk_monthly && Object.keys(local.police_uk_monthly).length) {
        out.push({ key: "police_uk_monthly", label: "Police.uk Monthly District SCM (2017–2026)", kind: "scm", map: local.police_uk_monthly, site: local });
      }
      if (local.home_office_csp_quarterly && Object.keys(local.home_office_csp_quarterly).length) {
        out.push({ key: "home_office_csp_quarterly", label: id === "INT-2020-NAPIER-BARRACKS" ? "Home Office CSP quarterly · Kent series through 2023" : "Home Office CSP quarterly · 2015–2026", kind: "scm", map: local.home_office_csp_quarterly, site: local });
      }
      if (local.post_closure_phase && Object.keys(local.post_closure_phase).length) {
        out.push({ key: "post_closure_phase", label: "After closure · comparison with the pre-opening model", kind: "scm", map: local.post_closure_phase, site: local });
      }
      if (local.spillover_contiguous_neighbours && local.spillover_contiguous_neighbours.periods) {
        out.push({
          key: "spillover_contiguous_neighbours",
          label: "Contiguous-Neighbour Spillover SCM (Ring-of-Donors Check)",
          kind: "scm",
          map: { "All crime (contiguous neighbouring districts)": local.spillover_contiguous_neighbours },
          site: local,
        });
      }
      return out;
    }
    const its = ci.national_interrupted_time_series?.[id];
    const mod = ci.national_interrupted_time_series?.modern_era_2019_2026_sensitivity?.[id];
    if (its) {
      const out = [];
      if (its.knife_18yr_73q) {
        out.push({ key: "knife_18yr_73q", label: "Knife crime · 73 quarters from 2008 or 57 from 2012", kind: "its", map: its.knife_18yr_73q });
      }
      if (its.pfa_quarterly_57q) {
        out.push({ key: "pfa_quarterly_57q", label: "14-Year PFA Quarterly ITS (57q · 2012–2026)", kind: "its", map: its.pfa_quarterly_57q });
      }
      if (its.police_uk_monthly_108m) {
        out.push({ key: "police_uk_monthly_108m", label: "Police.uk · 33 forces · 108 months (2017–2026)", kind: "its", map: its.police_uk_monthly_108m });
      }
      if (mod) {
        out.push({ key: "modern_2019_2026", label: "Shorter trend comparison · 2019–2026", kind: "its", map: mod });
      }
      return out;
    }
    return [];
  }

  function populateInterventionControls() {
    const selInt = $("#int-causal-select");
    const selPanel = $("#int-causal-panel");
    const selOff = $("#int-causal-offence");
    if (!selInt || !selPanel || !selOff) return;

    const entries = UI.data.register?.interventions || [];
    if (!selInt.options.length) {
      const groups = [
        { label: "Local Accommodation Sites (SCM & Staggered Cohort)", domain: "verified_local_site_opening_closure" },
        { label: "National Sentencing & Policing Interventions (14–18 yr ITS)", domain: "national_sentencing_legislative" },
        { label: "Enforcement operations · national series", domain: "local_regional_enforcement" },
        { label: "Offline Authorised-Partner Protocol (UK GDPR Art. 10)", domain: "offline_authorised_partner_protocol" },
      ];
      const knownDomains = new Set(groups.map(group => group.domain));
      for (const { domain } of entries) {
        if (knownDomains.has(domain)) continue;
        knownDomains.add(domain);
        groups.push({ label: String(domain || "Other interventions").replaceAll("_", " "), domain });
      }
      selInt.innerHTML = groups
        .map((g) => {
          const items = entries.filter((e) => e.domain === g.domain);
          if (!items.length) return "";
          return `<optgroup label="${esc(g.label)}">${items
            .map((e) => `<option value="${esc(e.id)}">${esc(e.id)} · ${esc(e.title)}</option>`)
            .join("")}</optgroup>`;
        })
        .join("");
    }
    selInt.value = UI.selectedId;

    const panels = getPanelsForIntervention(UI.selectedId);
    if (!panels.length) {
      selPanel.innerHTML = `<option value="">Offline-only (no public web evaluation)</option>`;
      selPanel.disabled = true;
      selOff.innerHTML = `<option value="">Authorised force-internal data only</option>`;
      selOff.disabled = true;
      return;
    }

    selPanel.disabled = false;
    selPanel.innerHTML = panels.map((p) => `<option value="${esc(p.key)}">${esc(p.label)}</option>`).join("");
    if (!panels.some((p) => p.key === UI.selectedPanel)) {
      UI.selectedPanel = panels[0].key;
    }
    selPanel.value = UI.selectedPanel;

    const activePanel = panels.find((p) => p.key === UI.selectedPanel) || panels[0];
    const offKeys = Object.keys(activePanel.map || {});
    // Prefer a target offence (non-negative-control) as initial selection
    const preferred = offKeys.find((k) => k.includes("(57q w/ DiD)")) || offKeys.find((k) => !k.startsWith("negative_control__")) || offKeys[0] || "";
    selOff.disabled = false;
    selOff.innerHTML = offKeys
      .map((k) => `<option value="${esc(k)}">${esc(cleanOffenceLabel(k))}</option>`)
      .join("");
    if (!offKeys.includes(UI.selectedOffence)) {
      UI.selectedOffence = preferred;
    }
    selOff.value = UI.selectedOffence;
  }

  /* ===================================================================== */
  /* SVG CHART 1: SYNTHETIC CONTROL (OBSERVED vs SYNTHETIC + PLACEBO FAN)  */
  /* ===================================================================== */
  function renderScmSvg(spec, titleLabel, regEntry) {
    const periods = spec.periods || [];
    const tr = spec.series?.treated || [];
    const sy = spec.series?.synthetic || [];
    const gap = spec.series?.gap || [];
    const fan = spec.in_space_placebo?.fan_envelope || null;
    if (!periods.length || !tr.length) return `<p class="muted-note">No time-series points available.</p>`;

    const W = 680;
    const H = fan ? 378 : 225;
    const pad = { l: 54, r: 22, t: 24, b: 30 };
    const pw = W - pad.l - pad.r;
    const n = periods.length;
    const xOf = (i) => pad.l + (n > 1 ? (i / (n - 1)) * pw : pw / 2);

    // Top panel geometry
    const topY0 = pad.t;
    const topH = 165;
    const valsTop = [...tr, ...sy].filter((v) => v != null && Number.isFinite(v));
    const minT = Math.min(...valsTop);
    const maxT = Math.max(...valsTop);
    const spanT = Math.max(1e-6, maxT - minT);
    const yLoT = Math.max(0, minT - spanT * 0.12);
    const yHiT = maxT + spanT * 0.14;
    const yOfTop = (v) => topY0 + topH - ((v - yLoT) / Math.max(1e-6, yHiT - yLoT)) * topH;

    const postIdx = periods.indexOf(spec.post_start);
    const covidStartIdx = periods.findIndex((p) => p >= "2020-03");
    const covidEndIdx = periods.findIndex((p) => p >= "2021-07");

    function buildPath(arr, yFn) {
      let d = "";
      for (let i = 0; i < arr.length; i++) {
        const v = arr[i];
        if (v == null || !Number.isFinite(v)) continue;
        const prevValid = i > 0 && arr[i - 1] != null && Number.isFinite(arr[i - 1]);
        d += `${prevValid ? "L" : "M"}${xOf(i).toFixed(1)},${yFn(v).toFixed(1)} `;
      }
      return d.trim();
    }

    const covidRectTop =
      covidStartIdx >= 0 && covidEndIdx > covidStartIdx
        ? `<rect x="${xOf(covidStartIdx).toFixed(1)}" y="${topY0}" width="${(xOf(covidEndIdx) - xOf(covidStartIdx)).toFixed(1)}" height="${topH}" fill="#94a3b8" opacity="0.14"/>
           <text x="${((xOf(covidStartIdx) + xOf(covidEndIdx)) / 2).toFixed(1)}" y="${topY0 + 12}" text-anchor="middle" font-size="9.5" fill="#64748b">COVID-19</text>`
        : "";

    const postLineTop =
      postIdx >= 0
        ? `<line x1="${xOf(postIdx).toFixed(1)}" y1="${topY0}" x2="${xOf(postIdx).toFixed(1)}" y2="${topY0 + topH}" stroke="#b45309" stroke-width="1.8" stroke-dasharray="4 3"/>
           <text x="${Math.min(W - 68, xOf(postIdx) + 5).toFixed(1)}" y="${topY0 + 13}" font-size="10" font-weight="700" fill="#92400e">Start ${esc(spec.post_start)}</text>`
        : "";

    // Optional closure marker from registry secondary_milestones
    let closureMarkerTop = "";
    const closureMs = (regEntry?.secondary_milestones || []).find((m) => /final residents depart|use of .* ends/i.test(m.label || ""));
    if (closureMs?.month && spec.post_start !== closureMs.month) {
      const cIdx = periods.findIndex((p) => p >= closureMs.month);
      if (cIdx > 0 && cIdx < n - 1 && cIdx !== postIdx) {
        closureMarkerTop = `<line x1="${xOf(cIdx).toFixed(1)}" y1="${topY0}" x2="${xOf(cIdx).toFixed(1)}" y2="${topY0 + topH}" stroke="#0f766e" stroke-width="1.3" stroke-dasharray="2 3"/>
          <text x="${Math.min(W - 72, xOf(cIdx) + 4).toFixed(1)}" y="${topY0 + 26}" font-size="9.5" font-weight="600" fill="#0f766e">Use ends ${esc(closureMs.month)}</text>`;
      }
    }

    const yTicksTop = [yLoT, (yLoT + yHiT) / 2, yHiT].map((v) => {
      const y = yOfTop(v);
      return `<line x1="${pad.l}" x2="${W - pad.r}" y1="${y.toFixed(1)}" y2="${y.toFixed(1)}" stroke="#e2e8f0"/>
              <text x="${pad.l - 7}" y="${(y + 3.5).toFixed(1)}" text-anchor="end" font-size="10" fill="#475569">${v.toFixed(1)}</text>`;
    }).join("");

    // Bottom panel: Gap vs In-Space Placebo Fan (5th–95th & 10th–90th)
    let bottomSvg = "";
    const xLabelY = fan ? H - 10 : topY0 + topH + 18;
    if (fan && Array.isArray(fan.p05) && Array.isArray(fan.p95)) {
      const botY0 = topY0 + topH + 34;
      const botH = 122;
      const valsBot = [...gap, ...fan.p05, ...fan.p95].filter((v) => v != null && Number.isFinite(v));
      const maxAbs = Math.max(1, ...valsBot.map((v) => Math.abs(v))) * 1.12;
      const yOfBot = (v) => botY0 + botH / 2 - (v / maxAbs) * (botH / 2);

      function polyBand(loArr, hiArr) {
        const ptsHi = [];
        const ptsLo = [];
        for (let i = 0; i < n; i++) {
          if (loArr[i] != null && hiArr[i] != null && Number.isFinite(loArr[i]) && Number.isFinite(hiArr[i])) {
            ptsHi.push(`${xOf(i).toFixed(1)},${yOfBot(hiArr[i]).toFixed(1)}`);
            ptsLo.push(`${xOf(i).toFixed(1)},${yOfBot(loArr[i]).toFixed(1)}`);
          }
        }
        return ptsHi.length ? ptsHi.concat(ptsLo.reverse()).join(" ") : "";
      }

      const band90 = polyBand(fan.p05, fan.p95);
      const band80 = fan.p10 && fan.p90 ? polyBand(fan.p10, fan.p90) : "";
      const yZero = yOfBot(0);
      const yTicksBot = [-maxAbs * 0.75, 0, maxAbs * 0.75].map((v) => {
        const y = yOfBot(v);
        return `<line x1="${pad.l}" x2="${W - pad.r}" y1="${y.toFixed(1)}" y2="${y.toFixed(1)}" stroke="${v === 0 ? "#94a3b8" : "#e2e8f0"}" ${v === 0 ? 'stroke-dasharray="3 3"' : ""}/>
                <text x="${pad.l - 7}" y="${(y + 3.5).toFixed(1)}" text-anchor="end" font-size="9.5" fill="#475569">${v === 0 ? "0" : fmtSigned(v, 1)}</text>`;
      }).join("");

      bottomSvg = `
        <text x="${pad.l}" y="${botY0 - 8}" font-size="10.5" font-weight="700" fill="#1e3a5f">Observed minus synthetic · 5th to 95th percentiles of comparison gaps</text>
        <rect x="${pad.l}" y="${botY0}" width="${pw}" height="${botH}" fill="#fbfcfd" stroke="#e2e8f0"/>
        ${yTicksBot}
        ${band90 ? `<polygon points="${band90}" fill="#94a3b8" opacity="0.22"/>` : ""}
        ${band80 ? `<polygon points="${band80}" fill="#64748b" opacity="0.22"/>` : ""}
        ${postIdx >= 0 ? `<line x1="${xOf(postIdx).toFixed(1)}" y1="${botY0}" x2="${xOf(postIdx).toFixed(1)}" y2="${botY0 + botH}" stroke="#b45309" stroke-width="1.5" stroke-dasharray="4 3"/>` : ""}
        <line x1="${pad.l}" x2="${W - pad.r}" y1="${yZero.toFixed(1)}" y2="${yZero.toFixed(1)}" stroke="#64748b" stroke-width="1"/>
        <path d="${buildPath(gap, yOfBot)}" fill="none" stroke="#0f4c81" stroke-width="2.2"/>
      `;
    }

    const tickCount = Math.min(6, n);
    const xTicks = Array.from({ length: tickCount }, (_, k) => Math.round((k * (n - 1)) / Math.max(1, tickCount - 1)))
      .filter((v, i, a) => a.indexOf(v) === i)
      .map((idx) => `<text x="${xOf(idx).toFixed(1)}" y="${xLabelY}" text-anchor="middle" font-size="10" fill="#475569">${esc(periods[idx])}</text>`)
      .join("");

    return `
      <div class="causal-legend">
        <span><i class="lg-solid-navy"></i> Observed treated unit</span>
        <span><i class="lg-dash-teal"></i> Convex-hull synthetic control</span>
        ${fan ? `<span><i class="lg-fan"></i> 5th–95th in-space placebo fan (${fmtInt(spec.in_space_placebo?.retained_placebos)} donors)</span>` : ""}
      </div>
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(titleLabel)} synthetic control trajectory and placebo fan">
        <text x="${pad.l}" y="15" font-size="10.5" font-weight="700" fill="#1e3a5f">Recorded offences per day in each month or quarter</text>
        <rect x="${pad.l}" y="${topY0}" width="${pw}" height="${topH}" fill="#fbfcfd" stroke="#e2e8f0"/>
        ${covidRectTop}
        ${yTicksTop}
        ${postLineTop}
        ${closureMarkerTop}
        <path d="${buildPath(sy, yOfTop)}" fill="none" stroke="#0f766e" stroke-width="2.2" stroke-dasharray="6 4"/>
        <path d="${buildPath(tr, yOfTop)}" fill="none" stroke="#0f4c81" stroke-width="2.5"/>
        ${bottomSvg}
        ${xTicks}
      </svg>`;
  }

  /* ===================================================================== */
  /* SVG CHART 2: CALLAWAY–SANT'ANNA STAGGERED COHORT EVENT STUDY          */
  /* ===================================================================== */
  function renderCohortSvg(spec, titleLabel) {
    const dyn = spec.dynamic || [];
    if (!dyn.length) return `<p class="muted-note">No dynamic event-time estimates available.</p>`;

    const W = 680, H = 290;
    const pad = { l: 56, r: 24, t: 26, b: 38 };
    const pw = W - pad.l - pad.r;
    const ph = H - pad.t - pad.b;

    const allY = dyn.flatMap((d) => [d.att, ...(d.uniform_ci95 || []), ...(d.ci95 || [])]).filter((v) => v != null && Number.isFinite(v));
    const maxAbs = Math.max(10, ...allY.map((v) => Math.abs(v))) * 1.12;
    const eMin = dyn[0].event_time;
    const eMax = dyn[dyn.length - 1].event_time;
    const xOf = (e) => pad.l + ((e - eMin) / Math.max(1, eMax - eMin)) * pw;
    const yOf = (v) => pad.t + ph / 2 - (v / maxAbs) * (ph / 2);

    const hiPts = [];
    const loPts = [];
    for (const d of dyn) {
      if (d.uniform_ci95 && d.uniform_ci95[0] != null && d.uniform_ci95[1] != null) {
        hiPts.push(`${xOf(d.event_time).toFixed(1)},${yOf(d.uniform_ci95[1]).toFixed(1)}`);
        loPts.push(`${xOf(d.event_time).toFixed(1)},${yOf(d.uniform_ci95[0]).toFixed(1)}`);
      }
    }
    const uniformPoly = hiPts.length ? hiPts.concat(loPts.reverse()).join(" ") : "";

    const linePath = dyn
      .map((d, i) => `${i === 0 ? "M" : "L"}${xOf(d.event_time).toFixed(1)},${yOf(d.att).toFixed(1)}`)
      .join(" ");

    const errorBarsAndDots = dyn
      .map((d) => {
        const x = xOf(d.event_time);
        const y = yOf(d.att);
        const isPost = d.event_time >= 0;
        const fill = isPost ? "#0f4c81" : "#64748b";
        const bar =
          d.ci95 && d.ci95[0] != null
            ? `<line x1="${x.toFixed(1)}" y1="${yOf(d.ci95[0]).toFixed(1)}" x2="${x.toFixed(1)}" y2="${yOf(d.ci95[1]).toFixed(1)}" stroke="${fill}" stroke-width="1.6" opacity="0.8"/>`
            : "";
        return `${bar}<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="3.8" fill="${fill}" stroke="#ffffff" stroke-width="1">
          <title>e = ${d.event_time >= 0 ? "+" : ""}${d.event_time}: gap ${fmtSigned(d.att, 2)} log-pts (approximate 95% interval [${fmtSigned(d.ci95?.[0], 1)}, ${fmtSigned(d.ci95?.[1], 1)}])</title>
        </circle>`;
      })
      .join("");

    const yTicks = [-maxAbs * 0.75, -maxAbs * 0.375, 0, maxAbs * 0.375, maxAbs * 0.75].map((v) => {
      const y = yOf(v);
      return `<line x1="${pad.l}" x2="${W - pad.r}" y1="${y.toFixed(1)}" y2="${y.toFixed(1)}" stroke="${v === 0 ? "#475569" : "#e2e8f0"}" ${v === 0 ? 'stroke-dasharray="4 3"' : ""}/>
              <text x="${pad.l - 8}" y="${(y + 3.5).toFixed(1)}" text-anchor="end" font-size="10" fill="#475569">${v === 0 ? "0" : fmtSigned(v, 0)}</text>`;
    }).join("");

    const stepX = dyn.length > 16 ? 3 : 2;
    const xTicks = dyn
      .filter((d) => d.event_time === 0 || d.event_time === -1 || d.event_time % stepX === 0)
      .map((d) => `<text x="${xOf(d.event_time).toFixed(1)}" y="${H - 18}" text-anchor="middle" font-size="10" fill="#475569">${d.event_time > 0 ? "+" : ""}${d.event_time}</text>`)
      .join("");

    const refX = xOf(-0.5);

    return `
      <div class="causal-legend">
        <span><i class="lg-solid-navy"></i><span>Relative change in log points</span></span>
        <span><i class="lg-fan-teal"></i> Approximate 95% band · exploratory</span>
        <span><i class="lg-dash-amber"></i> Opening threshold (e = 0; ref e = −1)</span>
      </div>
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(titleLabel)} Callaway-Sant'Anna event study">
        <rect x="${pad.l}" y="${pad.t}" width="${pw}" height="${ph}" fill="#fbfcfd" stroke="#e2e8f0"/>
        ${yTicks}
        ${uniformPoly ? `<polygon points="${uniformPoly}" fill="#0f766e" opacity="0.16"/>` : ""}
        <line x1="${refX.toFixed(1)}" y1="${pad.t}" x2="${refX.toFixed(1)}" y2="${pad.t + ph}" stroke="#b45309" stroke-width="1.8" stroke-dasharray="4 3"/>
        <text x="${(refX + 6).toFixed(1)}" y="${pad.t + 14}" font-size="10" font-weight="700" fill="#92400e">Post-opening (e ≥ 0)</text>
        <text x="${(refX - 6).toFixed(1)}" y="${pad.t + 14}" text-anchor="end" font-size="10" fill="#64748b">Pre-trends (joint sup-t p = ${fmtP(spec.pretrend?.joint_p_value)})</text>
        <path d="${linePath}" fill="none" stroke="#0f4c81" stroke-width="2"/>
        ${errorBarsAndDots}
        ${xTicks}
        <text x="${pad.l + pw / 2}" y="${H - 3}" text-anchor="middle" font-size="10.5" fill="#475569">Periods relative to site opening (event time e)</text>
      </svg>`;
  }

  /* ===================================================================== */
  /* SVG CHART 3: NATIONAL INTERRUPTED TIME SERIES (14–18 YEAR SEASONAL)   */
  /* ===================================================================== */
  function renderItsSvg(spec, titleLabel) {
    const s = spec.series || {};
    const periods = s.periods || [];
    const obs = s.observed || [];
    const cf = s.counterfactual || [];
    const fit = s.fitted || [];
    if (!periods.length || !obs.length) return `<p class="muted-note">No ITS time-series points available.</p>`;

    const W = 680, H = 285;
    const pad = { l: 60, r: 24, t: 24, b: 34 };
    const pw = W - pad.l - pad.r;
    const ph = H - pad.t - pad.b;
    const n = periods.length;
    const xOf = (i) => pad.l + (n > 1 ? (i / (n - 1)) * pw : pw / 2);

    const vals = [...obs, ...cf, ...fit].filter((v) => v != null && Number.isFinite(v));
    const minV = Math.min(...vals);
    const maxV = Math.max(...vals);
    const span = Math.max(1, maxV - minV);
    const yLo = Math.max(0, minV - span * 0.1);
    const yHi = maxV + span * 0.12;
    const yOf = (v) => pad.t + ph - ((v - yLo) / Math.max(1, yHi - yLo)) * ph;

    function buildPath(arr, startIdx = 0) {
      let d = "";
      for (let i = startIdx; i < arr.length; i++) {
        const v = arr[i];
        if (v == null || !Number.isFinite(v)) continue;
        const prevValid = i > startIdx && arr[i - 1] != null && Number.isFinite(arr[i - 1]);
        d += `${prevValid ? "L" : "M"}${xOf(i).toFixed(1)},${yOf(v).toFixed(1)} `;
      }
      return d.trim();
    }

    const evIdx = periods.findIndex((p) => p >= spec.event_period);
    const covidStart = periods.findIndex((p) => p >= "2020-03");
    const covidEnd = periods.findIndex((p) => p >= "2021-07");

    const covidBand =
      covidStart >= 0 && covidEnd > covidStart
        ? `<rect x="${xOf(covidStart).toFixed(1)}" y="${pad.t}" width="${(xOf(covidEnd) - xOf(covidStart)).toFixed(1)}" height="${ph}" fill="#94a3b8" opacity="0.14"/>
           <text x="${((xOf(covidStart) + xOf(covidEnd)) / 2).toFixed(1)}" y="${pad.t + 12}" text-anchor="middle" font-size="9.5" fill="#64748b">COVID</text>`
        : "";

    const fmtAxis = (v) => (v >= 100000 ? `${(v / 1000).toFixed(0)}k` : v >= 1000 ? `${(v / 1000).toFixed(1)}k` : Math.round(v).toString());
    const yTicks = [yLo, (yLo + yHi) / 2, yHi].map((v) => {
      const y = yOf(v);
      return `<line x1="${pad.l}" x2="${W - pad.r}" y1="${y.toFixed(1)}" y2="${y.toFixed(1)}" stroke="#e2e8f0"/>
              <text x="${pad.l - 7}" y="${(y + 3.5).toFixed(1)}" text-anchor="end" font-size="10" fill="#475569">${fmtAxis(v)}</text>`;
    }).join("");

    const tickCount = Math.min(7, n);
    const xTicks = Array.from({ length: tickCount }, (_, k) => Math.round((k * (n - 1)) / Math.max(1, tickCount - 1)))
      .filter((v, i, a) => a.indexOf(v) === i)
      .map((idx) => `<text x="${xOf(idx).toFixed(1)}" y="${H - 12}" text-anchor="middle" font-size="10" fill="#475569">${esc(periods[idx])}</text>`)
      .join("");

    return `
      <div class="causal-legend">
        <span><i class="lg-solid-navy"></i> ${periods.length === 108 ? "Recorded offences per day" : "Recorded offences per quarter"}</span>
        <span><i class="lg-dash-crimson"></i> Seasonal counterfactual projection</span>
        <span><i class="lg-solid-teal-thin"></i> Fitted seasonal model</span>
      </div>
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(titleLabel)} interrupted time series">
        <rect x="${pad.l}" y="${pad.t}" width="${pw}" height="${ph}" fill="#fbfcfd" stroke="#e2e8f0"/>
        ${covidBand}
        ${yTicks}
        ${evIdx >= 0 ? `<line x1="${xOf(evIdx).toFixed(1)}" y1="${pad.t}" x2="${xOf(evIdx).toFixed(1)}" y2="${pad.t + ph}" stroke="#b45309" stroke-width="1.8" stroke-dasharray="4 3"/>
          <text x="${Math.min(W - 86, xOf(evIdx) + 5).toFixed(1)}" y="${pad.t + 14}" font-size="10" font-weight="700" fill="#92400e">Model ${esc(spec.event_period)}</text>` : ""}
        <path d="${buildPath(fit)}" fill="none" stroke="#0f766e" stroke-width="1.4" opacity="0.65"/>
        <path d="${buildPath(cf, Math.max(0, evIdx - 1))}" fill="none" stroke="#b91c1c" stroke-width="2.1" stroke-dasharray="6 4"/>
        <path d="${buildPath(obs)}" fill="none" stroke="#0f4c81" stroke-width="2.4"/>
        ${xTicks}
      </svg>`;
  }

  /* ===================================================================== */
  /* RENDER SECTION A: CAUSAL INTERVENTION STAGE & SCORECARD               */
  /* ===================================================================== */
  function renderCausalStage() {
    const stage = $("#causal-lab-stage");
    if (!stage) return;

    const reg = getRegisterEntry(UI.selectedId);
    if (!reg) {
      stage.innerHTML = `<p class="muted-note">Select an intervention above.</p>`;
      return;
    }

    // Special Offline UK GDPR Art. 10 Protocol Card
    if (!reg.public_data_eligible) {
      const ptr = UI.data.causal?.offline_protocol_pointer || {};
      const hyps = reg.pre_specified_hypotheses || {};
      stage.innerHTML = `
        <article class="card offline-protocol-card" id="offline-custody-card">
          <div class="card-head">
            <div>
              <p class="section-kicker">UK GDPR Article 10 &amp; Data Protection Act 2018 (Part 3) Boundary</p>
              <h3>${esc(reg.id)} · ${esc(reg.title)}</h3>
              <p class="card-sub">Strictly offline authorised-partner protocol · Public web evaluation intentionally disabled (<code>public_data_eligible: false</code>)</p>
            </div>
            <span class="pill pill-navy">Offline Art. 10 Protocol Only</span>
          </div>
          <div class="banner-warning" style="margin-bottom:14px">
            <strong>Legal &amp; Statistical Boundary:</strong> This project keeps custody, remand and release records offline. Authorised partners must assess the rules that apply to their processing, including UK GDPR Article 10 where relevant. Public Police.uk monthly data cannot isolate an individual's custody interval, and this public website never accepts, stores, or evaluates personal records.
          </div>
          <div class="viz-grid-2">
            <div>
              <h4 class="causal-subhead">Competing explanations for offline review</h4>
              <ul class="hyp-list">
                <li><strong>If increase:</strong> ${esc(hyps.increase_explanation || "")}</li>
                <li><strong>If decrease:</strong> ${esc(hyps.decrease_explanation || "")}</li>
                <li><strong>If null / inconclusive:</strong> ${esc(hyps.null_explanation || "")}</li>
              </ul>
            </div>
            <div>
              <h4 class="causal-subhead">Authorised Offline Analyst Kit Command (Zero Network)</h4>
              <p class="card-sub" style="margin-bottom:8px">Police intelligence analysts run the identical synthetic-control engine offline on internal aggregate counts using the standalone archive (<code>build/review/observatory-analyst-kit.zip</code>):</p>
              <pre class="cli-box"><code>${esc(ptr.cli_command || "node stats/compare_areas.cjs --month YYYY-MM --checked-areas --synthetic-control study.csv donor1.csv donor2.csv donor3.csv")}</code></pre>
              <p class="card-sub" style="margin-top:8px">
                Protocol specification: <a href="https://github.com/postrv/uk-crime-observatory/blob/main/${esc(ptr.protocol_doc || "docs/CUSTODY_PROTOCOL_OFFLINE.md")}" target="_blank" rel="noopener">${esc(ptr.protocol_doc || "docs/CUSTODY_PROTOCOL_OFFLINE.md")} ↗</a>
                · <a href="https://www.legislation.gov.uk/ukpga/2018/12/part/3/enacted" target="_blank" rel="noopener">DPA 2018 Part 3 ↗</a>
              </p>
            </div>
          </div>
        </article>`;
      return;
    }

    const panels = getPanelsForIntervention(UI.selectedId);
    const activePanel = panels.find((p) => p.key === UI.selectedPanel) || panels[0];
    const spec = activePanel?.map?.[UI.selectedOffence];
    if (!activePanel || !spec) {
      stage.innerHTML = `<p class="muted-note">No specification data found for this selection.</p>`;
      return;
    }

    const vm = spec.verdict ? verdictMeta(spec.verdict) : { label: "Descriptive comparison", cls: "pill-slate" };
    const hyps = reg.pre_specified_hypotheses || {};
    const kentWarn = activePanel.site?.kent_csp_unassigned_warning;

    let chartHtml = "";
    let diagRowsHtml = "";
    let extraNoteHtml = "";

    if (activePanel.kind === "scm") {
      chartHtml = renderScmSvg(spec, `${reg.title} — ${cleanOffenceLabel(UI.selectedOffence)}`, reg);
      const isp = spec.in_space_placebo || {};
      const itp = spec.in_time_placebo || {};
      const lodo = spec.lodo || {};
      const weightsStr = (spec.top_weights || [])
        .slice(0, 5)
        .map((w) => `${esc(w.id)} (${(Number(w.weight) * 100).toFixed(1)}%)`)
        .join(", ");

      diagRowsHtml = `
        <div class="causal-kpi-grid">
          <div class="mini-kpi">
            <span class="lbl">Avg Post-Period Gap</span>
            <span class="val">${fmtSignedPct(spec.average_post_pct_change)}</span>
            <span class="det">${fmtSigned(spec.average_post_effect, 2)} per day · Earlier mean ${fmtNum(spec.treated_pre_mean, 1)}</span>
          </div>
          <div class="mini-kpi">
            <span class="lbl">Two-sided gap placebo p</span>
            <span class="val">${fmtP(isp.p_value_two_sided_effect)}</span>
            <span class="det">RMSPE rank ${fmtInt(isp.rank)}/${fmtInt(isp.retained_placebos + 1)} · p = ${fmtP(isp.p_value_rmspe_ratio)} · ratio ${fmtNum(spec.rmspe_ratio, 2)}×</span>
          </div>
          <div class="mini-kpi">
            <span class="lbl">Backdated placebo · ${esc(itp.placebo_start_period)}</span>
            <span class="val">${fmtSignedPct(itp.avg_post_pct_change)}</span>
            <span class="det">Ratio ${fmtNum(itp.rmspe_ratio, 2)}× ${itp.spurious_jump_flag ? "· Spurious pre-drift flag" : "· No flag"}</span>
          </div>
          <div class="mini-kpi">
            <span class="lbl">Leave-One-Donor-Out</span>
            <span class="val">${lodo.pct_envelope ? `${fmtSignedPct(lodo.pct_envelope[0])} to ${fmtSignedPct(lodo.pct_envelope[1])}` : "—"}</span>
            <span class="det">${lodo.sign_flip ? "Sign flips across donors" : "No sign flip"} · ${fmtInt(spec.donor_count)} donors (N_eff ${fmtNum(spec.effective_donor_count, 1)})</span>
          </div>
        </div>
        ${spec.negative_control_offence ? `<p class="card-sub" style="margin-top:8px"><strong>Negative-Control Offence (${esc(spec.negative_control_offence)}):</strong> ${fmtSignedPct(spec.negative_control_pct)} (placebo p = ${fmtP(spec.negative_control_p)})</p>` : ""}
        ${weightsStr ? `<p class="card-sub" style="margin-top:6px"><strong>Top Convex-Hull Donors:</strong> ${weightsStr}</p>` : ""}
      `;
      if (kentWarn) {
        extraNoteHtml = `<div class="banner-warning" style="margin-top:10px;margin-bottom:0"><strong>Data Hygiene Warning (Kent CSP):</strong> ${esc(kentWarn)}</div>`;
      }
    } else if (activePanel.kind === "cohort") {
      chartHtml = renderCohortSvg(spec, `${reg.title} — ${cleanOffenceLabel(UI.selectedOffence)}`);
      const op = spec.overall_post || {};
      const pt = spec.pretrend || {};
      const nyt = spec.not_yet_treated_overall_post || {};
      const quarterly = activePanel.key === "cohort_csp_quarterly";
      const sched = (UI.data.causal?.staggered_cohort_event_study?.cohort_schedule || [])
        .filter((c) => spec.cohorts.includes(quarterly ? c.cohort_quarter : c.cohort_month))
        .map((c) => `${esc(c.unit)} (${esc(quarterly ? c.cohort_quarter : c.cohort_month)})`)
        .join(" · ");

      diagRowsHtml = `
        <div class="causal-kpi-grid">
          <div class="mini-kpi">
            <span class="lbl">Mean post-opening gap</span>
            <span class="val">${fmtSigned(op.att, 2)} log-pts</span>
            <span class="det">1 district per cohort · descriptive</span>
          </div>
          <div class="mini-kpi">
            <span class="lbl">Permutation p</span>
            <span class="val">${fmtP(op.p_value_ri)}</span>
            <span class="det">${fmtInt(op.ri_reps)} permutations · observational study</span>
          </div>
          <div class="mini-kpi">
            <span class="lbl">Joint Pre-Trend Sup-t</span>
            <span class="val">${fmtP(pt.joint_p_value)}</span>
            <span class="det">${pt.pass ? "No shift detected" : "Pre-trend caution"} (max |t| = ${fmtNum(pt.max_abs_t, 2)})</span>
          </div>
          ${nyt.att != null ? `<div class="mini-kpi">
            <span class="lbl">Not-Yet-Treated Check</span>
            <span class="val">${fmtSigned(nyt.att, 2)} log-pts</span>
            <span class="det">RI p = ${fmtP(nyt.p_value_ri)} · ${fmtInt(spec.n_never_treated)} never-treated donors</span>
          </div>` : `<div class="mini-kpi"><span class="lbl">Comparison districts</span><span class="val">${fmtInt(spec.n_never_treated)}</span></div>`}
        </div>
        <p class="card-sub" style="margin-top:8px"><strong>Opening periods (${fmtInt(spec.n_treated_units)} districts)</strong> ${sched}</p>
        <p class="card-sub">${esc(spec.inference_note || 'The small number of districts limits inference. The bands and diagnostics are exploratory.')}</p>
      `;
    } else {
      chartHtml = renderItsSvg(spec, `${reg.title} — ${cleanOffenceLabel(UI.selectedOffence)}`);
      const did = spec.did_vs_negative_control || {};
      diagRowsHtml = `
        <div class="causal-kpi-grid">
          <div class="mini-kpi">
            <span class="lbl">Level Shift (HAC)</span>
            <span class="val">${fmtSignedPct(spec.level_shift_pct)}</span>
            <span class="det">95% CI [${fmtSignedPct(spec.level_ci95_pct?.[0])}, ${fmtSignedPct(spec.level_ci95_pct?.[1])}] · p = ${fmtP(spec.level_p_value_hac)}</span>
          </div>
          <div class="mini-kpi">
            <span class="lbl">Avg Post vs Counterfactual</span>
            <span class="val">${fmtSignedPct(spec.avg_post_vs_counterfactual_pct)}</span>
            <span class="det">Slope Δ ${fmtSignedPct(spec.slope_change_pct_yr)}/yr (p = ${fmtP(spec.slope_p_value_hac)})</span>
          </div>
          <div class="mini-kpi">
            <span class="lbl">Pre-Event Placebo Shift</span>
            <span class="val">${fmtSignedPct(spec.pre_placebo_shift_pct)}</span>
            <span class="det">Placebo p = ${fmtP(spec.pre_placebo_p_value)} (${fmtInt(spec.n_pre)} pre / ${fmtInt(spec.n_post)} post)</span>
          </div>
          <div class="mini-kpi">
            <span class="lbl">Level shift vs comparison series</span>
            <span class="val">${did.did_level_shift_pct != null ? fmtSignedPct(did.did_level_shift_pct) : "—"}</span>
            <span class="det">${did.did_p_value != null ? `Relative shift p = ${fmtP(did.did_p_value)}` : "No paired negative control"}</span>
          </div>
        </div>
      `;
    }

    const sourcesHtml = (reg.primary_sources || [])
      .filter((s) => s.url && /^https?:\/\//.test(s.url))
      .map((s) => `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.label)} ↗</a>`)
      .join(" · ");

    stage.innerHTML = `
      <div class="causal-stage-grid">
        <article class="card causal-chart-card">
          <div class="card-head">
            <div>
              <p class="section-kicker">${esc(reg.id)} · ${esc(activePanel.label)}</p>
              <h3>${esc(cleanOffenceLabel(UI.selectedOffence))}</h3>
              <p class="card-sub">${esc(reg.title)}</p>
            </div>
            <span class="pill ${vm.cls}" id="causal-verdict-badge">${esc(vm.label)}</span>
          </div>
          <div class="svg-wrap" id="causal-svg-wrap">${chartHtml}</div>
          ${extraNoteHtml}
          <div class="guardrail-strip" style="margin-top:12px">
            <strong>Exploratory comparisons of recorded crime.</strong> The analysis examines multiple outcomes and periods without a study-wide adjustment. Changes in policing, reporting or recording can affect the results. Area totals cannot establish a cause or attribute offences to residents or groups.
          </div>
        </article>

        <article class="card causal-scorecard-card" id="causal-scorecard-wrap">
          <div class="card-head">
            <div>
              <p class="section-kicker">Model results</p>
              <h3>Inference &amp; Placebo Diagnostics</h3>
            </div>
          </div>
          <p class="causal-verdict-reason"><strong>Diagnostic summary</strong> ${esc(spec.verdict_reason || vm.label)}</p>
          ${diagRowsHtml}
          ${activePanel.key === "post_closure_phase" ? '<p class="card-sub">This compares the period after departure with a model fitted before opening. It cannot isolate the effect of closure.</p>' : ""}
          ${reg.confounders_and_caveats?.length && Array.isArray(reg.confounders_and_caveats) ? `<details class="causal-hyp-details"><summary>Factors that could affect this comparison</summary><ul class="hyp-list">${reg.confounders_and_caveats.map((item) => `<li>${esc(item)}</li>`).join("")}</ul></details>` : ""}
          <details class="causal-hyp-details" open>
            <summary>Competing explanations</summary>
            <ul class="hyp-list">
              <li><strong>Increase:</strong> ${esc(hyps.increase_explanation || "")}</li>
              <li><strong>Decrease:</strong> ${esc(hyps.decrease_explanation || "")}</li>
              <li><strong>Null / inconclusive:</strong> ${esc(hyps.null_explanation || "")}</li>
            </ul>
          </details>
          ${sourcesHtml ? `<div class="causal-sources"><strong>Primary Official Sources:</strong> ${sourcesHtml}</div>` : ""}
        </article>
      </div>`;
  }

  function renderRegisterTable() {
    const tbody = $("#causal-register-tbody");
    if (!tbody) return;
    const entries = UI.data.register?.interventions || [];
    const ci = UI.data.causal || {};
    tbody.innerHTML = entries
      .map((e) => {
        let primaryVerdict = "NULL_OR_INCONCLUSIVE";
        let summaryText = "Null / inconclusive across placebo gates";
        if (!e.public_data_eligible) {
          primaryVerdict = "OFFLINE_PARTNER_PROTOCOL_ONLY";
          summaryText = "UK GDPR Art. 10 offline partner CLI only";
        } else if (e.id === "INT-COHORT-LARGE-SITES") {
          const ac = ci.staggered_cohort_event_study?.police_uk_monthly_log100?.["all-crime"];
          primaryVerdict = ac?.verdict || "NULL_OR_INCONCLUSIVE";
          summaryText = ac ? `All-crime gap ${fmtSigned(ac.overall_post?.att, 2)} log-pts (permutation p=${fmtP(ac.overall_post?.p_value_ri)}; pre-trend p=${fmtP(ac.pretrend?.joint_p_value)})` : summaryText;
        } else if (ci.local_site_synthetic_controls?.[e.id]) {
          const ac = ci.local_site_synthetic_controls[e.id]?.police_uk_monthly?.["all-crime"];
          primaryVerdict = ac?.verdict || "NULL_OR_INCONCLUSIVE";
          summaryText = ac ? `All-crime ${fmtSignedPct(ac.average_post_pct_change)} (placebo p=${fmtP(ac.in_space_placebo?.p_value_two_sided_effect)})` : summaryText;
        } else if (ci.national_interrupted_time_series?.[e.id]) {
          const blk = ci.national_interrupted_time_series[e.id];
          const firstPanel = blk.knife_18yr_73q || blk.pfa_quarterly_57q || blk.police_uk_monthly_108m || {};
          const firstKey = Object.keys(firstPanel).find((k) => k.includes("(57q w/ DiD)")) || Object.keys(firstPanel)[0];
          const firstSpec = firstPanel[firstKey];
          primaryVerdict = firstSpec?.verdict || "NULL_OR_INCONCLUSIVE";
          summaryText = firstSpec ? `${firstKey}: ${fmtSignedPct(firstSpec.level_shift_pct)} (HAC p=${fmtP(firstSpec.level_p_value_hac)})` : summaryText;
        }
        const vm = verdictMeta(primaryVerdict);
        return `<tr>
          <td><button type="button" class="link-btn causal-jump-btn" data-int-id="${esc(e.id)}"><strong>${esc(e.id)}</strong></button></td>
          <td>${esc(e.title)}</td>
          <td>${esc(e.effective_date || "Offline only")}</td>
          <td><span class="pill ${vm.cls}">${esc(vm.label)}</span></td>
          <td>${esc(summaryText)}</td>
        </tr>`;
      })
      .join("");
    tbody.querySelectorAll(".causal-jump-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        UI.selectedId = btn.dataset.intId;
        UI.selectedPanel = "";
        UI.selectedOffence = "";
        populateInterventionControls();
        renderCausalStage();
        $("#causal-lab-stage")?.scrollIntoView({ behavior: "smooth", block: "start" });
      });
    });
  }

  /* ===================================================================== */
  /* SECTION B: RETROSPECTIVE VALIDATION & LIVE DECISION-CURVE SIMULATOR   */
  /* ===================================================================== */
  function renderValidationStaticCharts() {
    const vs = UI.data.validation;
    if (!vs) return;

    // 1. Null Calibration Callout
    const nullBox = $("#val-null-calibration");
    if (nullBox) {
      const h6 = vs.section_a_null_calibration?.horizons?.["6m"] || {};
      const h12 = vs.section_a_null_calibration?.horizons?.["12m"] || {};
      nullBox.innerHTML = `
        <div class="val-cal-grid">
          <div class="val-cal-stat">
            <span class="lbl">Flags after shuffling months</span>
            <strong>${((h6.exchangeable_month_null?.empirical_type1_error || 0) * 100).toFixed(1)}% (6m) · ${((h12.exchangeable_month_null?.empirical_type1_error || 0) * 100).toFixed(1)}% (12m)</strong>
            <small>5% threshold · ${fmtInt(h6.exchangeable_month_null?.replicates_tested)} six-month and ${fmtInt(h12.exchangeable_month_null?.replicates_tested)} annual simulations</small>
          </div>
          <div class="val-cal-stat is-warn">
            <span class="lbl">Flags in unlabelled urban reports</span>
            <strong>${((h6.real_uninjected?.positive_rate || 0) * 100).toFixed(1)}% (6m) · ${((h12.real_uninjected?.positive_rate || 0) * 100).toFixed(1)}% (12m)</strong>
            <small>These samples lack verified links, so the false-positive rate is unknown.</small>
          </div>
        </div>
        <p class="card-sub" style="margin-top:8px"><strong>Most urban samples pass the screen.</strong> A small p-value alone has little value for prioritisation. Repeat victims, reporting batches and genuine links could all contribute.</p>
        <p class="card-sub"><strong>Simulation limits.</strong> The benchmark reuses 24 backgrounds. Each trial adds one artificial series, starting outside the busiest 15% of points. That choice can favour recurrence over the busy-location baseline. The results concern offline location and month rankings. Police effectiveness remains unmeasured.</p>
      `;
    }

    // 2. Head-to-Head Recall & AUPRC Bar SVG
    const liftWrap = $("#val-lift-svg-wrap");
    const bc = vs.section_bc_injection_and_baselines || {};
    const ov = bc.overall || {};
    if (liftWrap && ov.budgets) {
      const rows = [
        {
          label: "Top-1 Recall",
          rec: (ov.budgets.top_1?.recurrence_screen?.series_recall || 0) * 100,
          busy: (ov.budgets.top_1?.busy_location_baseline?.series_recall || 0) * 100,
          rand: (ov.budgets.top_1?.random_baseline?.expected_series_recall || 0) * 100,
          unit: "%",
        },
        {
          label: "Top-3 Recall",
          rec: (ov.budgets.top_3?.recurrence_screen?.series_recall || 0) * 100,
          busy: (ov.budgets.top_3?.busy_location_baseline?.series_recall || 0) * 100,
          rand: (ov.budgets.top_3?.random_baseline?.expected_series_recall || 0) * 100,
          unit: "%",
        },
        {
          label: "Top-5 Recall",
          rec: (ov.budgets.top_5?.recurrence_screen?.series_recall || 0) * 100,
          busy: (ov.budgets.top_5?.busy_location_baseline?.series_recall || 0) * 100,
          rand: (ov.budgets.top_5?.random_baseline?.expected_series_recall || 0) * 100,
          unit: "%",
        },
        {
          label: "AP proxy (×100)",
          rec: (ov.mean_auprc?.recurrence_screen || 0) * 100,
          busy: (ov.mean_auprc?.busy_location_baseline || 0) * 100,
          rand: (ov.mean_auprc?.random_baseline || 0) * 100,
          unit: "",
        },
      ];
      const W = 460, H = 212, pad = { l: 112, r: 66, t: 12, b: 18 };
      const pw = W - pad.l - pad.r;
      const maxV = 45;
      const rowH = (H - pad.t - pad.b) / rows.length;
      const bars = rows
        .map((r, i) => {
          const y = pad.t + i * rowH;
          const wRec = (r.rec / maxV) * pw;
          const wBusy = (r.busy / maxV) * pw;
          const wRand = Math.max(1.5, (r.rand / maxV) * pw);
          return `
            <text x="${pad.l - 8}" y="${(y + rowH * 0.52).toFixed(1)}" text-anchor="end" font-size="10.5" font-weight="600" fill="#1e293b">${esc(r.label)}</text>
            <rect x="${pad.l}" y="${(y + 4).toFixed(1)}" width="${wRec.toFixed(1)}" height="11" rx="2" fill="#0f766e"/>
            <text x="${(pad.l + wRec + 5).toFixed(1)}" y="${(y + 13).toFixed(1)}" font-size="9.5" font-weight="700" fill="#0f766e">${r.rec.toFixed(1)}${r.unit}</text>
            <rect x="${pad.l}" y="${(y + 18).toFixed(1)}" width="${wBusy.toFixed(1)}" height="10" rx="2" fill="#d97706"/>
            <text x="${(pad.l + wBusy + 5).toFixed(1)}" y="${(y + 26.5).toFixed(1)}" font-size="9.5" fill="#92400e">${r.busy.toFixed(1)}${r.unit}</text>
            <rect x="${pad.l}" y="${(y + 30).toFixed(1)}" width="${wRand.toFixed(1)}" height="7" rx="2" fill="#94a3b8"/>
          `;
        })
        .join("");
      liftWrap.innerHTML = `
        <div class="causal-legend" style="margin-bottom:6px">
          <span><i class="lg-bar-teal"></i> Recurrence Screen</span>
          <span><i class="lg-bar-amber"></i> Busy-Location Baseline</span>
          <span><i class="lg-bar-slate"></i> Random Baseline</span>
        </div>
        <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Recall and approximate average precision across 192 simulations">${bars}</svg>
        <p class="card-sub">AP approximates average precision over 191 trials with a detectable location and month. It uses fractional credit for tied scores. The random reference is the proportion of positive windows.</p>`;
    }

    // 3. Dose-Response by Series Size SVG
    const doseWrap = $("#val-dose-svg-wrap");
    if (doseWrap && bc.by_series_size) {
      const sizes = ["4", "6", "10", "15"].filter((s) => bc.by_series_size[s]);
      const W = 460, H = 212, pad = { l: 48, r: 24, t: 18, b: 36 };
      const pw = W - pad.l - pad.r;
      const ph = H - pad.t - pad.b;
      const maxY = 50;
      const xOf = (i) => pad.l + (sizes.length > 1 ? (i / (sizes.length - 1)) * pw : pw / 2);
      const yOf = (v) => pad.t + ph - (v / maxY) * ph;

      const recPts = sizes.map((s, i) => [xOf(i), yOf((bc.by_series_size[s].budgets.top_3.recurrence_screen.series_recall || 0) * 100), (bc.by_series_size[s].budgets.top_3.recurrence_screen.series_recall || 0) * 100]);
      const busyPts = sizes.map((s, i) => [xOf(i), yOf((bc.by_series_size[s].budgets.top_3.busy_location_baseline.series_recall || 0) * 100), (bc.by_series_size[s].budgets.top_3.busy_location_baseline.series_recall || 0) * 100]);

      const yGrid = [0, 15, 30, 45].map((v) => {
        const y = yOf(v);
        return `<line x1="${pad.l}" x2="${W - pad.r}" y1="${y.toFixed(1)}" y2="${y.toFixed(1)}" stroke="#e2e8f0"/>
                <text x="${pad.l - 7}" y="${(y + 3.5).toFixed(1)}" text-anchor="end" font-size="10" fill="#475569">${v}%</text>`;
      }).join("");

      const pathOf = (pts) => pts.map((p, i) => `${i === 0 ? "M" : "L"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
      const dots = (pts, col, dy) =>
        pts
          .map((p) => `<circle cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="4.2" fill="${col}" stroke="#fff" stroke-width="1.2"/>
            <text x="${p[0].toFixed(1)}" y="${(p[1] + dy).toFixed(1)}" text-anchor="middle" font-size="9.5" font-weight="700" fill="${col}">${p[2].toFixed(1)}%</text>`)
          .join("");
      const xLabels = sizes
        .map((s, i) => `<text x="${xOf(i).toFixed(1)}" y="${H - 18}" text-anchor="middle" font-size="10" fill="#475569">n = ${s}</text>`)
        .join("");

      doseWrap.innerHTML = `
        <div class="causal-legend" style="margin-bottom:6px">
          <span><i class="lg-bar-teal"></i> Recurrence Top-3 Recall</span>
          <span><i class="lg-bar-amber"></i> Busy-Location Top-3 Recall</span>
        </div>
        <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Dose-response recall by injected series size">
          <rect x="${pad.l}" y="${pad.t}" width="${pw}" height="${ph}" fill="#fbfcfd" stroke="#e2e8f0"/>
          ${yGrid}
          <path d="${pathOf(busyPts)}" fill="none" stroke="#d97706" stroke-width="2.2" stroke-dasharray="5 3"/>
          <path d="${pathOf(recPts)}" fill="none" stroke="#0f766e" stroke-width="2.5"/>
          ${dots(recPts, "#0f766e", -9)}
          ${dots(busyPts, "#b45309", 14)}
          ${xLabels}
          <text x="${pad.l + pw / 2}" y="${H - 3}" text-anchor="middle" font-size="10" fill="#475569">Injected linked-series size (offences)</text>
        </svg>`;
    }

    // 4. Information-Loss Matrix (Section D)
    const lossTbody = $("#val-loss-tbody");
    const secD = vs.section_d_public_series_structural_check || {};
    if (lossTbody && Array.isArray(secD.information_loss_matrix)) {
      lossTbody.innerHTML = secD.information_loss_matrix
        .map(
          (row) => `<tr>
            <td><strong>${esc(row.dimension)}</strong></td>
            <td>${esc(row.police_held_rms)}</td>
            <td>${esc(row.public_police_uk)}</td>
            <td>${esc(row.impact_on_recurrence_screen)}</td>
          </tr>`
        )
        .join("");
    }
  }

  function renderDecisionSimulator() {
    const vs = UI.data.validation;
    const iv = root.InvestigativeValue;
    const kpiWrap = $("#val-sim-kpis");
    const svgWrap = $("#val-dca-svg-wrap");
    if (!vs || !iv || !kpiWrap || !svgWrap) return;

    const budgetObj = vs.section_bc_injection_and_baselines?.overall?.budgets?.[UI.simBudget];
    if (!budgetObj) return;

    const pt = Number(UI.simThreshold);
    const mins = Number(UI.simMinutes);
    const rec = budgetObj.recurrence_screen;
    const busy = budgetObj.busy_location_baseline;
    const overall = vs.section_bc_injection_and_baselines.overall;
    const exactN = overall.total_candidate_windows;
    const positives = overall.positive_candidate_windows;
    if (!Number.isSafeInteger(exactN) || exactN <= 0 || !Number.isSafeInteger(positives) ||
        positives < 0 || positives > exactN) {
      kpiWrap.textContent = "Candidate totals are unavailable. Reload the latest validation data.";
      svgWrap.replaceChildren();
      return;
    }
    const prev = positives / exactN;
    // Match the one-percentage-point resolution of the threshold control.
    const thresholds = Array.from({length:29}, (_,i) => (i+2)/100);
    const dca = iv.decisionCurve({
      totalWindows: exactN,
      minutesPerWindow: mins,
      prevalence: prev,
      thresholds,
      strategies: [
        { id: "recurrence", label: "Recurrence Screen", tp: rec.corroborated_windows, fp: rec.false_leads },
        { id: "busy", label: "Busy-Location Baseline", tp: busy.corroborated_windows, fp: busy.false_leads },
      ],
    });

    const nbRecNow = iv.netBenefitAtThreshold({ tp: rec.corroborated_windows, fp: rec.false_leads, n: exactN, threshold: pt, minutesPerWindow: mins });
    const nbBusyNow = iv.netBenefitAtThreshold({ tp: busy.corroborated_windows, fp: busy.false_leads, n: exactN, threshold: pt, minutesPerWindow: mins });
    const nbAllNow = iv.netBenefitAtThreshold({ tp: positives, fp: exactN - positives, n: exactN, threshold: pt, minutesPerWindow: mins });

    const recTime = iv.analystTimeMetrics({ tp: rec.corroborated_windows, fp: rec.false_leads, minutesPerWindow: mins });
    const busyTime = iv.analystTimeMetrics({ tp: busy.corroborated_windows, fp: busy.false_leads, minutesPerWindow: mins });
    const lift = iv.workloadMatchedLift({
      screenTp: rec.corroborated_windows,
      screenReviewed: recTime.reviewed,
      baselineTp: busy.corroborated_windows,
      baselineReviewed: busyTime.reviewed,
      totalPositive: positives,
      totalWindows: exactN,
    });

    const maxFalseLeads = (1 - pt) / pt;
    const savedMins = busyTime.minutesPerCorroborated && recTime.minutesPerCorroborated
      ? busyTime.minutesPerCorroborated - recTime.minutesPerCorroborated
      : 0;
    const posRange = dca.summary?.recurrence?.positiveThresholdRange;
    const busyRange = dca.summary?.busy?.positiveThresholdRange;

    const threshReadout = $("#val-sim-threshold-val");
    if (threshReadout) threshReadout.textContent = `p_t = ${pt.toFixed(2)} (≤ ${maxFalseLeads.toFixed(1)} false leads / hit)`;
    const minReadout = $("#val-sim-minutes-val");
    if (minReadout) minReadout.textContent = `${mins} min / review`;

    kpiWrap.innerHTML = `
      <div class="mini-kpi">
        <span class="lbl">Net benefit · 100h capacity</span>
        <span class="val" id="val-sim-nb-rec" style="color:${nbRecNow.netBenefitPer100h > 0 ? "#047857" : "#b91c1c"}">${fmtSigned(nbRecNow.netBenefitPer100h, 4)}</span>
        <span class="det">Busy: ${fmtSigned(nbBusyNow.netBenefitPer100h, 4)} · Review-All: ${fmtSigned(nbAllNow.netBenefitPer100h, 2)}</span>
      </div>
      <div class="mini-kpi">
        <span class="lbl">Assumed time / positive window</span>
        <span class="val" id="val-sim-mins-rec">${fmtInt(recTime.minutesPerCorroborated)} min</span>
        <span class="det">Busy: ${fmtInt(busyTime.minutesPerCorroborated)} min (difference ${fmtInt(savedMins)} min/hit)</span>
      </div>
      <div class="mini-kpi">
        <span class="lbl">Workload-Matched Precision &amp; Lift</span>
        <span class="val">${((recTime.precisionResolved || 0) * 100).toFixed(1)}%</span>
        <span class="det">${lift.precisionLiftVsBaseline ? lift.precisionLiftVsBaseline.toFixed(2) : "—"}× vs Busy (${((busyTime.precisionResolved || 0) * 100).toFixed(1)}%) · ${lift.liftVsRandom ? lift.liftVsRandom.toFixed(1) : "—"}× vs Random</span>
      </div>
      <div class="mini-kpi">
        <span class="lbl">Positive thresholds tested</span>
        <span class="val">${posRange ? `p_t ≤ ${posRange[1].toFixed(2)}` : "None"}</span>
        <span class="det">Busy positive only for ${busyRange ? `p_t ≤ ${busyRange[1].toFixed(2)}` : "none"} · Review-None = 0.000</span>
      </div>
    `;

    // Render live Vickers-Elkin Decision-Curve SVG
    const W = 620, H = 250, pad = { l: 62, r: 24, t: 20, b: 36 };
    const pw = W - pad.l - pad.r;
    const ph = H - pad.t - pad.b;
    const recArr = dca.curves.recurrence.netBenefitPer100h;
    const busyArr = dca.curves.busy.netBenefitPer100h;
    const allY = [...recArr, ...busyArr, 0];
    const minY = Math.min(-0.04, ...allY);
    const maxY = Math.max(0.03, ...allY) * 1.15;
    const xOf = (t) => pad.l + ((t - 0.02) / (0.30 - 0.02)) * pw;
    const yOf = (v) => pad.t + ph - ((v - minY) / Math.max(1e-6, maxY - minY)) * ph;

    const pathOf = (arr) =>
      thresholds.map((t, i) => `${i === 0 ? "M" : "L"}${xOf(t).toFixed(1)},${yOf(arr[i]).toFixed(1)}`).join(" ");

    const yZero = yOf(0);
    const yTicks = [minY, minY / 2, 0, maxY * 0.6, maxY].map((v) => {
      const y = yOf(v);
      return `<line x1="${pad.l}" x2="${W - pad.r}" y1="${y.toFixed(1)}" y2="${y.toFixed(1)}" stroke="${v === 0 ? "#475569" : "#e2e8f0"}" ${v === 0 ? 'stroke-dasharray="4 3"' : ""}/>
              <text x="${pad.l - 7}" y="${(y + 3.5).toFixed(1)}" text-anchor="end" font-size="9.5" fill="#475569">${v === 0 ? "0.00" : fmtSigned(v, 3)}</text>`;
    }).join("");

    const xTicks = [0.02, 0.06, 0.10, 0.14, 0.18, 0.22, 0.26, 0.30]
      .map((t) => `<text x="${xOf(t).toFixed(1)}" y="${H - 18}" text-anchor="middle" font-size="10" fill="#475569">${t.toFixed(2)}</text>`)
      .join("");

    const curX = xOf(pt);
    svgWrap.innerHTML = `
      <p class="card-sub">The model counts ${fmtInt(rec.corroborated_windows)} positive windows covering ${fmtInt(rec.confirmed_series_recovered)} distinct injected series. Several windows can cover the same series. Net benefit uses all ${fmtInt(exactN)} candidate windows, scaled to the capacity of 100 hours at the selected review time. Actual hours and operational findings are unknown.</p>
      <div class="causal-legend" style="margin-bottom:6px">
        <span><i class="lg-bar-teal"></i> Recurrence Screen</span>
        <span><i class="lg-dash-amber"></i> Busy-Location Baseline</span>
        <span><i class="lg-dash-slate"></i> Review-None (NB = 0)</span>
        <span class="muted-note" style="display:inline">(Review-All off-scale negative: ${fmtSigned(nbAllNow.netBenefitPer100h, 2)} at p<sub>t</sub>=${pt.toFixed(2)})</span>
      </div>
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Simulated decision curve scaled to 100 hours of candidate capacity">
        <rect x="${pad.l}" y="${pad.t}" width="${pw}" height="${ph}" fill="#fbfcfd" stroke="#e2e8f0"/>
        <rect x="${pad.l}" y="${pad.t}" width="${pw}" height="${Math.max(0, yZero - pad.t).toFixed(1)}" fill="#ecfdf5" opacity="0.55"/>
        ${yTicks}
        <line x1="${curX.toFixed(1)}" y1="${pad.t}" x2="${curX.toFixed(1)}" y2="${pad.t + ph}" stroke="#1d4ed8" stroke-width="1.6" stroke-dasharray="3 3"/>
        <path d="${pathOf(busyArr)}" fill="none" stroke="#d97706" stroke-width="2.2" stroke-dasharray="6 4"/>
        <path d="${pathOf(recArr)}" fill="none" stroke="#0f766e" stroke-width="2.6"/>
        <circle cx="${curX.toFixed(1)}" cy="${yOf(nbRecNow.netBenefitPer100h).toFixed(1)}" r="4.8" fill="#0f766e" stroke="#ffffff" stroke-width="1.5"/>
        <circle cx="${curX.toFixed(1)}" cy="${yOf(nbBusyNow.netBenefitPer100h).toFixed(1)}" r="4.2" fill="#d97706" stroke="#ffffff" stroke-width="1.5"/>
        ${xTicks}
        <text x="${pad.l + pw / 2}" y="${H - 3}" text-anchor="middle" font-size="10" fill="#475569">Minimum probability of a positive simulated window</text>
      </svg>`;
  }

  function bindEventsOnce() {
    if (UI.bound) return;
    UI.bound = true;

    $("#int-causal-select")?.addEventListener("change", (e) => {
      UI.selectedId = e.target.value;
      UI.selectedPanel = "";
      UI.selectedOffence = "";
      populateInterventionControls();
      renderCausalStage();
    });
    $("#int-causal-panel")?.addEventListener("change", (e) => {
      UI.selectedPanel = e.target.value;
      UI.selectedOffence = "";
      populateInterventionControls();
      renderCausalStage();
    });
    $("#int-causal-offence")?.addEventListener("change", (e) => {
      UI.selectedOffence = e.target.value;
      renderCausalStage();
    });
    $("#val-sim-budget")?.addEventListener("change", (e) => {
      UI.simBudget = e.target.value;
      renderDecisionSimulator();
    });
    $("#val-sim-threshold")?.addEventListener("input", (e) => {
      UI.simThreshold = Number(e.target.value);
      renderDecisionSimulator();
    });
    $("#val-sim-minutes")?.addEventListener("input", (e) => {
      UI.simMinutes = Number(e.target.value);
      renderDecisionSimulator();
    });
  }

  async function render(sharedHistorical = null) {
    const status = $("#causal-load-status");
    try {
      await ensureLoaded(sharedHistorical);
      if (status) status.hidden = true;
      const initial = new URLSearchParams(location.search).get("intervention");
      if (!UI.bound && initial && getRegisterEntry(initial)) UI.selectedId = initial;
      bindEventsOnce();
      populateInterventionControls();
      renderCausalStage();
      renderRegisterTable();
      renderValidationStaticCharts();
      renderDecisionSimulator();
    } catch (err) {
      if (status) {
        status.hidden = false;
        status.textContent = `Could not load v0.3.0 causal/validation datasets: ${err.message}`;
      }
    }
  }

  /* ===================================================================== */
  /* HELPER FOR MODE A MAP DRAWER: 14-YEAR HISTORICAL SPARKLINE (2012-26)  */
  /* ===================================================================== */
  function buildForceHistoricalDetailsHtml(forceName, offenceName, historical) {
    const pq = historical?.pfa_quarterly;
    if (!pq || !Array.isArray(pq.quarters) || !pq.quarters.length) return "";

    const isNat = forceName === "England and Wales";
    const seriesMap = isNat ? pq.national_ew43 : pq.forces?.[forceName];
    if (!seriesMap) return "";

    // A long-run series must use the exact selected offence definition.
    if (!Object.hasOwn(seriesMap, offenceName)) return "";
    const vals = seriesMap[offenceName];
    const quarters = pq.quarters;
    if (!Array.isArray(vals) || vals.length !== quarters.length) return "";
    const valid = vals.filter(Number.isFinite);
    if (valid.length < 4) return "";

    // The first four rows end in March 2013. Compare like-for-like June years
    // only when all four required quarters in each window are observed.
    const yearToJune = year => {
      const dates = [`${year - 1}-09`, `${year - 1}-12`, `${year}-03`, `${year}-06`];
      const counts = dates.map(date => vals[quarters.indexOf(date)]);
      return counts.every(Number.isFinite) ? counts.reduce((a, b) => a + b, 0) : null;
    };
    const first4 = yearToJune(2013);
    const last4 = yearToJune(2026);
    const change = first4 > 0 && last4 !== null ? ((last4 - first4) / first4) * 100 : null;

    const W = 320, H = 86, pad = { l: 6, r: 6, t: 10, b: 18 };
    const pw = W - pad.l - pad.r;
    const ph = H - pad.t - pad.b;
    const minV = Math.min(...valid);
    const maxV = Math.max(...valid);
    const span = Math.max(1, maxV - minV);
    const xOf = (i) => pad.l + (vals.length > 1 ? (i / (vals.length - 1)) * pw : pw / 2);
    const yOf = (v) => pad.t + ph - ((v - minV) / span) * ph;

    const path = vals
      .map((v, i) => (!Number.isFinite(v) ? "" : `${Number.isFinite(vals[i - 1]) ? "L" : "M"}${xOf(i).toFixed(1)},${yOf(v).toFixed(1)}`))
      .filter(Boolean)
      .join(" ");

    const cStart = quarters.findIndex((q) => q >= "2020-03");
    const cEnd = quarters.findIndex((q) => q >= "2021-07");
    const covidShade =
      cStart >= 0 && cEnd > cStart
        ? `<rect x="${xOf(cStart).toFixed(1)}" y="${pad.t}" width="${(xOf(cEnd) - xOf(cStart)).toFixed(1)}" height="${ph}" fill="#94a3b8" opacity="0.22"/>`
        : "";
    const latestShade = `<rect x="${xOf(Math.max(0, vals.length - 4)).toFixed(1)}" y="${pad.t}" width="${(xOf(vals.length - 1) - xOf(Math.max(0, vals.length - 4))).toFixed(1)}" height="${ph}" fill="#0f766e" opacity="0.16"/>`;

    return `
      <details class="hist-drawer-details" id="force-hist-details">
        <summary>Quarterly trend · 2012–2026 ${change != null ? `<span class="hist-delta">YE Jun 2013–26 · ${fmtSignedPct(change, 0)}</span>` : ""}</summary>
        <div class="hist-drawer-body">
          <p class="card-sub" style="margin-bottom:6px">${esc(offenceName)} · ${valid.length} of ${quarters.length} quarters (${esc(quarters[0])} – ${esc(quarters[quarters.length - 1])})</p>
          <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Quarterly ${esc(offenceName)} counts for ${esc(forceName)}">
            ${covidShade}
            ${latestShade}
            <path d="${path}" fill="none" stroke="#0f4c81" stroke-width="1.9"/>
            <text x="${pad.l}" y="${H - 4}" font-size="9" fill="#526b7a">2012</text>
            <text x="${(pad.l + pw / 2).toFixed(1)}" y="${H - 4}" text-anchor="middle" font-size="9" fill="#526b7a">2020–21 (COVID)</text>
            <text x="${W - pad.r}" y="${H - 4}" text-anchor="end" font-size="9" fill="#0f766e">2026</text>
          </svg>
          <p class="card-sub" style="margin-top:4px">YE Jun 2013: ${fmtInt(first4)} → YE Jun 2026: ${fmtInt(last4)}. Recording-rule changes affect long-run totals. <a href="/downloads/pfa_quarterly_2012_2026.parquet">Parquet ↓</a> · <a href="/downloads/pfa_quarterly_2012_2026.csv">CSV ↓</a></p>
        </div>
      </details>`;
  }

  root.CausalValidationUI = {
    render,
    ensureLoaded,
    buildForceHistoricalDetailsHtml,
  };
})(globalThis);
