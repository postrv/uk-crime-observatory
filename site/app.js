/* UK Crime & Justice Open Observatory (v0.10.0) — Zero-Build Static Civic Web App
 * Self-hosted Leaflet 1.9.4 + Universal Arbitrary-Crime Interrogation Engine
 * Runs offline via local HTTP server or on Cloudflare Workers Static Assets (<£100/mo).
 * The national map is local. Street searches use third-party services.
 */
(() => {
  "use strict";

  const RELEASE = "v0.10.0";
  const SITE_TITLE = document.title;
  const TABS = ["map", "outcomes", "justice", "nations", "research", "evaluation", "experiments", "interventions", "accountability", "health", "foi", "architecture"];
  // Each workspace loads its code the first time it opens.
  const MODULES = {
    justice: ["justice_ui.js"],
    nations: ["nations.js"],
    research: ["research6.js"],
    evaluation: ["evaluation.js"],
    experiments: ["experiments.js"],
    interventions: ["investigative_value.js", "causal_validation_ui.js"],
    local: ["interrogate_engine.js", "area_coverage.js", "recurrence.js", "event_study.js", "pattern_review.js"],
  };

  const STATE = {
    activeTab: "map",
    mapMode: "choropleth",
    mapOffence: "all_recorded_crime",
    mapMetric: "charge",
    mapPeriod: "June 2026",
    mapSelectedForce: "England and Wales",
    // Tab 2 (All-Offence Outcomes)
    offence: "all_recorded_crime",
    metric: "charge",
    view: "shrunken",
    period: "June 2026",
    forceSearch: "",
    selectedForce: "Metropolitan Police",
    sortKey: "raw_pct",
    sortDir: "desc",
    // Tab 3 (Health)
    gapsOnly: false,
    sourceModule: "all",
    daily: null,
    dailyLoading: null,
    review: null,
    localHealth: null,
    // Tab 4 (FOI)
    selectedCampaignId: "CAMP-01",
    selectedAuthSlug: "",
    authSearch: "",
    authJurisdiction: "all",
    claims: null,
    claimsChecked: false,
    canConfirm: true,
    localClaims: {},
    pendingAction: false,
    claimError: null,
    // Tab 6 (Cost)
    selectedTierId: "",
    // Mode B Interrogation state
    activeFixtureId: null,
    intPoint: null,
    intAnchor: null,
    intDossier: null,
    intRawIncidents: [],
    intAllIncidents: null,
    intOtherSummary: null,
    intNeighbourhood: null,
    intQueryMeta: null,
    intAbort: null,
    showRings: true,
    showHotspots: true,
    // Loaded bundles
    data: {
      allCrime: null,
      boundaries: null,
      allCrimeRaw: null,
      showcase: null,
      health: null,
      foi: null,
      accountability: null,
      cost: null,
      historical: null,
    },
    initialized: false,
  };

  let LEAFLET_MAP = null;
  let GEO_LAYER = null;
  let OVERLAY_GROUP = null;
  let MARKER_GROUP = null;

  const METRIC_META = {
    charge: { label: "Charge or summons (1)", short: "Charge %", higherIsBetter: true, color: "#047857" },
    no_suspect: { label: "No suspect identified (18)", short: "No suspect %", higherIsBetter: false, color: "#b91c1c" },
    victim_attrition: { label: "No victim support (14 + 16)", short: "No victim support %", higherIsBetter: false, color: "#b45309" },
    evidential_suspect_id: { label: "Evidence difficulties (15)", short: "Evidential O15 %", higherIsBetter: false, color: "#6d28d9" },
    pending: { label: "Pending / Open (O0)", short: "Pending %", higherIsBetter: false, color: "#475569" },
    shrunk_gap: { label: "Shrunken Gap vs National (pp)", short: "Gap (pp)", higherIsBetter: true, color: "#1d4ed8" },
    rate_per_100k: { label: "Recorded per 100k pop (ONS)", short: "Per 100k", higherIsBetter: false, color: "#0f4c81" },
  };

  const GROUP_ORDER = [
    "Composite",
    "Violence against the person",
    "Sexual offences",
    "Robbery",
    "Theft offences",
    "Criminal damage and arson",
    "Drug offences",
    "Possession of weapons offences",
    "Public order offences",
    "Miscellaneous crimes against society",
  ];

  const OUTCOME_COLORS = {
    "No suspect identified": "#dc2626",
    "Unable to prosecute": "#d97706",
    "Under investigation": "#64748b",
    "Awaiting court / Formal": "#047857",
    "Out-of-court disposal": "#0284c7",
    "Other / No outcome recorded": "#94a3b8",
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

  function fmtPVal(p) {
    if (p === null || p === undefined || Number.isNaN(Number(p))) return "—";
    const n = Number(p);
    if (n < 0.0001) return "<0.0001";
    if (n < 0.01) return n.toFixed(4);
    return n.toFixed(3);
  }

  function loadLocalClaims() {
    try {
      const raw = window.localStorage.getItem("uk_obs_foi_claims_v2") || window.localStorage.getItem("uk_obs_foi_claims_v1");
      if (raw) STATE.localClaims = JSON.parse(raw) || {};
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

  async function fetchJson(path, signal) {
    // Reviewed static files revalidate against their ETag. Live status is never reused.
    const live = path.startsWith("/v1/") || path.startsWith("http");
    const res = await fetch(path, { cache: live ? "no-store" : "no-cache", signal });
    if (!res.ok) throw new Error(`HTTP ${res.status} loading ${path}`);
    return res.json();
  }

  const BUNDLES = {
    foi: "foi_bundle.json", accountability: "accountability_bundle.json", cost: "cost_bundle.json",
    historical: "historical_summary.json", showcase: "showcase_fixtures_bundle.json",
  };
  const pendingBundles = {};
  function loadBundle(key) {
    if (STATE.data[key]) return Promise.resolve(STATE.data[key]);
    return pendingBundles[key] ??= fetchJson("./data/" + BUNDLES[key])
      .then((data) => (STATE.data[key] = data))
      .finally(() => { delete pendingBundles[key]; });
  }

  const scripts = {};
  function loadScript(src) {
    return scripts[src] ??= new Promise((resolve, reject) => {
      const el = document.createElement("script");
      el.src = "./" + src;
      el.async = false;
      el.onload = resolve;
      el.onerror = () => { delete scripts[src]; el.remove(); reject(new Error("Could not load " + src)); };
      document.head.appendChild(el);
    });
  }
  const loadModule = (name) => Promise.all((MODULES[name] || []).map(loadScript));

  function panelStatus(tab, message, retry) {
    const panel = $("#panel-" + tab);
    let box = panel.querySelector(":scope > .panel-status");
    if (!message) { box?.remove(); return; }
    if (!box) {
      box = document.createElement("div");
      box.className = "panel-status";
      panel.prepend(box);
    }
    box.className = "panel-status " + (retry ? "status-banner" : "muted-note");
    box.setAttribute("role", retry ? "alert" : "status");
    box.textContent = message + " ";
    if (retry) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "btn btn-outline";
      button.textContent = "Try again";
      button.onclick = retry;
      box.append(button);
    }
  }

  const rendered = new Set();
  const OWN_TABS = {
    outcomes: [null, () => renderOutcomesTab()],
    health: [null, () => { renderHealthTab(); refreshHealth(); }],
    foi: ["foi", () => { renderFoiTab(); refreshClaims(); }],
    accountability: ["accountability", () => renderAccountabilityTab()],
    architecture: ["cost", () => renderArchitectureTab()],
  };
  const MODULE_TABS = {
    justice: (q) => window.JusticeUI.render({
      onJumpFoi: (camp) => jumpToFoi("", camp), onChange: syncLink,
      view: q?.get("view"), force: q?.get("force"),
    }),
    nations: (q) => window.ObservatoryNations.open({ source: q?.get("source"), area: q?.get("area"), onChange: syncLink }),
    research: (q) => window.ObservatoryResearch.open({ view: q?.get("view"), onChange: syncLink }),
    evaluation: (q) => window.ObservatoryEvaluation.render({ view: q?.get("view"), onChange: syncLink }),
    experiments: (q) => window.ObservatoryExperiments.render(q?.get("study")),
    interventions: (q) => window.CausalValidationUI.render({ id: q?.get("intervention"), onChange: syncLink }),
  };

  async function openTab(tab, q) {
    const retry = () => openTab(tab, q);
    try {
      if (MODULE_TABS[tab]) {
        if (!rendered.has(tab)) panelStatus(tab, "Loading…");
        await loadModule(tab);
        rendered.add(tab);
        panelStatus(tab, "");
        await MODULE_TABS[tab](q);
        return;
      }
      if (tab === "map") return;
      if (!STATE.initialized) { if (!STATE.loadFailed) panelStatus(tab, "Loading…"); return; }
      const [bundle, draw] = OWN_TABS[tab];
      if (rendered.has(tab)) {
        panelStatus(tab, "");
        if (tab === "health") refreshHealth();
        if (tab === "foi") refreshClaims();
        return;
      }
      if (bundle && !STATE.data[bundle]) {
        panelStatus(tab, "Loading…");
        await loadBundle(bundle);
        if (rendered.has(tab)) return;
      }
      panelStatus(tab, "");
      rendered.add(tab);
      draw();
    } catch (err) {
      console.warn(err);
      panelStatus(tab, "This section could not be loaded.", retry);
    }
  }

  function setActiveTab(tabId, updateHash = true, q = null) {
    const target = TABS.includes(tabId) ? tabId : "map";
    const changed = target !== STATE.activeTab;
    STATE.activeTab = target;
    $$(".nav-tab").forEach((btn) => {
      const active = btn.dataset.tab === target;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
      btn.tabIndex = active ? 0 : -1;
    });
    $$(".tab-panel").forEach((panel) => {
      panel.classList.toggle("is-active", panel.id === `panel-${target}`);
    });
    const tabButton = $("#tab-btn-" + target);
    document.title = target === "map" ? SITE_TITLE : `${tabButton.textContent.trim()} · ${SITE_TITLE}`;
    if (updateHash) {
      // A new tab gets its own history entry so Back returns to the previous one.
      const next = location.pathname + (q && q.size ? "?" + q : "") + "#" + target;
      if (changed || q) history.pushState(null, "", next);
    }
    const strip = tabButton.parentElement;
    if (strip.scrollWidth > strip.clientWidth) strip.scrollLeft = tabButton.offsetLeft - strip.offsetLeft - 14;
    if (target === "map" && LEAFLET_MAP) {
      setTimeout(() => {
        LEAFLET_MAP.invalidateSize();
        if (STATE.mapUnfitted) { STATE.mapUnfitted = false; resetMap(); }
      }, 60);
    }
    const opened = openTab(target, q);
    if (updateHash && !q) syncLink();
    else if (q) opened.then(() => { if (STATE.activeTab === target) syncLink(); });
    return opened;
  }

  // Follow a link to another view of this page without reloading it.
  function navigate(href) {
    const url = new URL(href, location.href);
    if (url.origin !== location.origin || !["/", "/index.html"].includes(url.pathname)) return false;
    const q = url.searchParams;
    const tab = q.get("mode") === "interrogate" ? "map" : url.hash.slice(1) || "map";
    if (!TABS.includes(tab)) return false;
    if (!STATE.initialized && !MODULE_TABS[tab]) return false;
    if (tab === "map") {
      history.pushState(null, "", url.pathname + url.search + "#map");
      setActiveTab("map", false);
      applyMapLink(q);
      syncLink();
    } else if (tab === "outcomes") {
      applyControls("outcomes", q);
      STATE.forceSearch = $("#inp-force-search").value = "";
      setActiveTab("outcomes", true, q);
      renderOutcomesTab();
    } else if (tab === "foi") {
      jumpToFoi(q.get("authority") || "", q.get("campaign") || "");
      return true;
    } else {
      setActiveTab(tab, true, q.size ? q : null);
    }
    window.scrollTo(0, 0);
    return true;
  }

  /* ===================================================================== */
  /* ALL-CRIME BUNDLE UNPACKING HELPERS (28 offences × 43 forces × 4 dims) */
  /* ===================================================================== */
  let taxonomyIndex = null;
  function getTaxonomyById(oid) {
    const list = STATE.data.allCrime?.taxonomy || [];
    if (!list.length) return null;
    taxonomyIndex ??= new Map(list.map((t) => [t.id, t]));
    return taxonomyIndex.get(oid) || list[0];
  }
  const forceSlug = (name) => STATE.data.allCrime?.force_profiles?.[name]?.police_uk_id ||
    name.toLowerCase().replace(/[^a-z0-9]+/g, "-");

  function populateGroupedOffenceSelect(selectEl, defaultId) {
    const tax = STATE.data.allCrime?.taxonomy || [];
    if (!selectEl || !tax.length) return;
    const buckets = new Map();
    for (const t of tax) {
      const g = t.is_composite ? "Composite" : (t.group || "Other");
      if (!buckets.has(g)) buckets.set(g, []);
      buckets.get(g).push(t);
    }
    const groups = Array.from(buckets.keys()).sort((a, b) => {
      const ia = GROUP_ORDER.indexOf(a);
      const ib = GROUP_ORDER.indexOf(b);
      return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
    });
    selectEl.innerHTML = groups
      .map((g) => {
        const label = g === "Composite" ? "National Composites" : g;
        const opts = buckets
          .get(g)
          .map((t) => `<option value="${esc(t.id)}">${esc(displayOffence(t))}</option>`)
          .join("");
        return `<optgroup label="${esc(label)}">${opts}</optgroup>`;
      })
      .join("");
    if (tax.some((t) => t.id === defaultId)) selectEl.value = defaultId;
  }

  function unpackAllCrimeRows(period, oid, metric) {
    const ac = STATE.data.allCrime;
    if (!ac) return [];
    const forces = ac.forces || [];
    const pBlock = ac.periods?.[period]?.[oid];
    if (!pBlock) return [];
    const base = pBlock.b || [];
    const mArr = pBlock[metric] || [];
    const anat = ac.ye26_anatomy?.[oid] || [];
    const isCharge = metric === "charge";

    return forces.map((fname, idx) => {
      const b = base[idx] || [0, null, 1];
      const cell = mArr[idx];
      const a = anat[idx] || [];
      const prof = ac.force_profiles?.[fname] || {};
      const source = rawRow(period,oid,fname);
      const qa = !source?.at(-1)?.startsWith("Negative") ? "OK" : "Negative pending cell — comparison withheld";

      let raw = null, asg = null, cl = null, shrunk = null, ciLo = null, ciHi = null;
      let exp = null, msfExp = null, pMin = null, pMax = null, flag = 0;

      const displayable=qa==="OK" && source?.[0]>=20;
      if(displayable && Array.isArray(cell)) [shrunk,ciLo,ciHi,exp,msfExp,pMin,pMax,flag]=cell;
      const pos={charge:2,no_suspect:6,victim_attrition:4,evidential_suspect_id:5}[metric];
      if(displayable) {
        raw=source[0]>0 ? 100*source[pos]/source[0] : null;
        asg=source[0]>source[1]&&!source.at(-1).startsWith("Negative")?100*source[pos]/(source[0]-source[1]):null;
        cl=source[8]>0?100*source[pos+7]/source[8]:null;
      }
      const gap = raw !== null && exp !== null ? Number((raw - exp).toFixed(1)) : null;
      const shrunkGap = shrunk !== null && exp !== null ? Number((shrunk - exp).toFixed(1)) : null;
      const msfGap = raw !== null && msfExp !== null ? Number((raw - msfExp).toFixed(1)) : null;

      let direction = "normal";
      if (flag === 1 || flag === 3) direction = "worst";
      else if (flag === 2 || flag === 4) direction = "best";

      return {
        force: fname,
        qa,
        qa_ok: qa==="OK",
        recorded: b[0],
        pending_pct: displayable?100*source[1]/source[0]:null,
        rate_per_100k: !displayable||prof.suppress_pc||!prof.pop ? null : source?.[0]*100000/prof.pop,
        suppress_pc: Boolean(prof.suppress_pc),
        raw_pct: raw,
        assigned_pct: asg,
        closed_pct: cl,
        shrunken_pct: shrunk,
        cri_low: ciLo,
        cri_high: ciHi,
        expected_pct: exp,
        gap_pp: gap,
        shrunk_gap_pp: displayable?(cell?.[10]??shrunkGap):null,
        family_q:displayable?cell?.[8]:null, fallback_n:displayable?cell?.[9]:null,
        msf_expected_pct: msfExp,
        msf_gap_pp: msfGap,
        pending_min_pp: pMin,
        pending_max_pp: pMax,
        flag,
        persistent_2yr: flag === 1 || flag === 2,
        direction,
        is_charge: isCharge,
        msf_peers: ac.msf_peers?.[fname] || [],
        buckets_ye26: a.length >= 8 ? {
          charge: a[1], oocd: a[2], va: a[3], sid: a[4], ns: a[5], oth: a[6], pend: a[7],
        } : null,
        yoy_vol: a[8] ?? null,
        chg_slope: a[9] ?? null,
      };
    });
  }

  /* ===================================================================== */
  /* TAB 1: INTERACTIVE UK MAP & ARBITRARY-CRIME INTERROGATION WORKBENCH   */
  /* ===================================================================== */
  function interpolateColor(t, palette) {
    const clamped = Math.max(0, Math.min(1, t));
    const idx = clamped * (palette.length - 1);
    const lo = Math.floor(idx);
    const hi = Math.min(palette.length - 1, Math.ceil(idx));
    const frac = idx - lo;
    const hex = (h) => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
    const c1 = hex(palette[lo]);
    const c2 = hex(palette[hi]);
    const rgb = c1.map((v, i) => Math.round(v + (c2[i] - v) * frac));
    return `rgb(${rgb[0]},${rgb[1]},${rgb[2]})`;
  }

  // Use the original recorded-cohort counts, never rounded percentages, for totals.
  const NATIONAL = "England and Wales";
  const BUCKETS = [
    ["charge","Charge or summons", "#087c77"],
    ["oocd","Out-of-court disposal", "#4fa6ac"],
    ["victim_attrition","No victim support (14 + 16)", "#9972b2"],
    ["evidential_suspect_id","Evidence difficulties (15)", "#cd9354"],
    ["no_suspect","No suspect identified", "#395b89"],
    ["other","Other outcomes", "#abb4c6"],
    ["pending","Pending", "#9fc6d5"]
  ];
  const SEQUENTIAL = ["#d6f3e7","#86dac3","#36adab","#177995","#143e71","#112748"];
  const DIVERGING = ["#9e4c18","#e7a961","#f7f5e8","#6fc5ba","#105576"];
  let TILE_LAYER, CITY_LAYER;
  function chosenCode() {
    return STATE.codes?.codes.find(c=>!c.expired && c.code===STATE.code);
  }
  function rawRow(period,oid,force) {
    return STATE.data.allCrimeRaw.periods[period]?.[getTaxonomyById(oid)?.name]?.[force];
  }
  function getCounts(force,period=STATE.mapPeriod,offence=STATE.mapOffence,useCode=true) {
    const code=useCode ? chosenCode() : null;
    if(code) {
      const y=STATE.codes.periods.indexOf(period), f=STATE.codes.forces.indexOf(force);
      const v=force===NATIONAL ? code.totals[y] : code.rows[y]?.[f];
      if(!v) return null;
      return {n:v[0], counts:[v[2],v[3],v[4]+v[6],v[5],v[7],v[8],v[1]],ok:!code.qa[y].includes(f)};
    }
    const forces=force===NATIONAL?STATE.data.allCrime.forces:[force];
    const rows=forces.map(f=>rawRow(period,offence,f));
    if(rows.some(r=>!r))return null;
    const sum=i=>rows.reduce((n,r)=>n+r[i],0);
    return {n:sum(0),counts:[2,3,4,5,6,7,1].map(sum),ok:force===NATIONAL||!rows[0].at(-1).startsWith("Negative")};
  }
  function mapMeasure() {
    return ({rate_per_100k:"Offences per 100,000",shrunk_gap:"Adjusted charge gap"})[STATE.mapMetric] ||
      BUCKETS.find(([id])=>id===STATE.mapMetric)[1];
  }
  function measureValue(force,raw,model) {
    if(!raw?.ok||raw.n<20)return null;
    const profile=STATE.data.allCrime.force_profiles[force];
    if(STATE.mapMetric==="rate_per_100k") {
      const pop=force===NATIONAL ? 62010000 : profile?.pop;
      return pop&&!profile?.suppress_pc ? raw.n*1e5/pop : null;
    }
    if(STATE.mapMetric==="shrunk_gap")return model?.shrunk_gap_pp??null;
    return 100*raw.counts[BUCKETS.findIndex(([id])=>id===STATE.mapMetric)]/raw.n;
  }
  function mapFormat(v) {
    return v==null?"—":STATE.mapMetric==="rate_per_100k"?Number(v.toFixed(1)).toLocaleString("en-GB"):
      STATE.mapMetric==="shrunk_gap"?fmtSignedPP(v):fmtPct(v, v>0&&v<1?2:1);
  }
  function getChoroplethValueMap() {
    const byForce=new Map(),vals=[];
    for(const row of unpackAllCrimeRows(STATE.mapPeriod,STATE.mapOffence,"charge")) {
      const raw=getCounts(row.force),val=measureValue(row.force,raw,row);
      byForce.set(row.force,{val,raw,row});
      if(Number.isFinite(val))vals.push(val);
    }
    let min=vals.length?Math.min(...vals):0,max=vals.length?Math.max(...vals):0;
    const gap=STATE.mapMetric==="shrunk_gap";
    if(gap){max=Math.max(Math.abs(min),Math.abs(max));min=-max;}
    return {byForce,min,max,palette:gap?DIVERGING:SEQUENTIAL};
  }
  function resetMap() {
    if(!LEAFLET_MAP)return;
    LEAFLET_MAP.invalidateSize({pan:false});
    const local=STATE.mapMode==="interrogate";
    const narrow=LEAFLET_MAP.getSize().x<500&&!local;
    LEAFLET_MAP.fitBounds(local?[[49.85,-7.86],[58.70,1.85]]:[[49.88,-6.43],[55.94,1.88]],
      {paddingTopLeft:[16,18],paddingBottomRight:narrow?[36,104]:[16,18],animate:false});
  }
  function initLeafletMap() {
    if(LEAFLET_MAP||!window.L)return;
    LEAFLET_MAP=L.map("uk-map",{center:[53,-2],zoom:6,zoomSnap:0.1,minZoom:4,maxZoom:18,preferCanvas:true,scrollWheelZoom:false});
    LEAFLET_MAP.attributionControl.setPrefix(false);
    LEAFLET_MAP.attributionControl.addAttribution('Boundaries © <a href="/about/">ONS · OS</a>');
    TILE_LAYER=L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png",{
      attribution:'© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',maxZoom:19,
      referrerPolicy:"strict-origin"
    });
    CITY_LAYER=L.layerGroup();
    for(const [name,lat,lng] of [["London",51.5,-.13],["Cardiff",51.48,-3.18],["Birmingham",52.48,-1.89],["Manchester",53.48,-2.24],["Newcastle",54.97,-1.61],["Plymouth",50.37,-4.14],["Norwich",52.63,1.29],["Edinburgh",55.95,-3.19],["Belfast",54.6,-5.93],["Hull",53.74,-.34]]) {
      L.marker([lat,lng],{interactive:false,keyboard:false,icon:L.divIcon({className:"city-label",html:"<i></i>"+name,iconSize:[0,0],iconAnchor:[0,0]})}).addTo(CITY_LAYER);
    }
    CITY_LAYER.addTo(LEAFLET_MAP);
    OVERLAY_GROUP=L.layerGroup().addTo(LEAFLET_MAP);
    MARKER_GROUP=L.layerGroup().addTo(LEAFLET_MAP);
    $("#map-reset").addEventListener("click",resetMap);
    LEAFLET_MAP.on("click",ev=>{
      if(STATE.mapMode==="interrogate") {
        $("#int-postcode").value="";
        runLiveInterrogationAt(ev.latlng.lat,ev.latlng.lng);
      }
    });
    // A map created inside a hidden panel has no size yet.
    STATE.mapUnfitted = STATE.activeTab !== "map";
    resetMap();renderChoroplethLayer();
  }
  function renderChoroplethLayer() {
    if(!LEAFLET_MAP)return;
    GEO_LAYER?.remove();
    const {byForce,min,max,palette}=getChoroplethValueMap(),local=STATE.mapMode==="interrogate";
    $("#map-key").hidden=local;
    $("#legend-title").textContent=mapMeasure();
    $("#map-legend-bar").innerHTML=max===min ?
      '<span>'+ (Array.from(byForce.values()).some(x=>x.val!=null)?mapFormat(min):"No comparable rates")+'</span>' :
      '<div class="legend-ramp" style="background:linear-gradient(90deg,'+palette.join(",")+')"></div><div class="legend-ticks"><span>'+mapFormat(min)+'</span><span>'+mapFormat(max)+'</span></div>';
    const features=[...STATE.data.boundaries.features].sort((a,b)=>
      Number(a.properties.force_name==="London, City of")-Number(b.properties.force_name==="London, City of"));
    GEO_LAYER=L.geoJSON({type:"FeatureCollection",features},{
      interactive:!local,
      style:({properties:p})=>{
        const name=p.force_name,selected=STATE.mapSelectedForce===name;
        const rec=byForce.get(name);
        if(local)return {color:"#557284",weight:1,opacity:.65,fillOpacity:0,interactive:false};
        return {color:selected?"#ffac36":(rec?"#ffffff":"#b3c4cb"),weight:selected?3.5:1.25,
          fillColor:rec?.val!=null?interpolateColor(max===min?.5:(rec.val-min)/(max-min),palette):"#cbd6db",
          fillOpacity:1,dashArray:rec?.val==null?"3 3":null};
      },
      onEachFeature:({properties:p},layer)=>{
        if(local)return;
        const name=p.force_name,rec=byForce.get(name);
        const label=!rec?"Separate series":rec.val!=null?mapMeasure()+" · "+mapFormat(rec.val):
          !rec.raw?.ok?"Data quality warning":rec.raw?.n<20?"Fewer than 20 offences":"Estimate unavailable";
        layer.bindTooltip('<strong>'+esc(name)+'</strong><br>'+esc(label)+(rec?'<br>'+fmtInt(rec.raw?.n)+' recorded':''),{sticky:true});
        layer.on("click",()=>selectArea(name));
      }
    }).addTo(LEAFLET_MAP);
  }
  function selectArea(force){
    STATE.mapSelectedForce=force;
    $("#map-force-jump").value=force;
    renderChoroplethLayer();renderForceScorecardDrawer(force);
  }
  function renderDevolvedDrawer(props) {
    const isScot = props.jurisdiction === "Scotland";
    const trends = `/?source=${isScot ? "annual" : "psni"}#nations`;
    $("#read-map").innerHTML=`<p>Scotland and Northern Ireland use separate recording systems. <a href="${trends}">Explore ${isScot ? "Scotland’s" : "Northern Ireland’s"} figures in UK trends →</a></p>`;
    $("#map-force-drawer").innerHTML = `
      <div class="drawer-head">
        <p class="eyebrow">${esc(props.jurisdiction)} · Separate Statutory Regime</p>
        <h3>${esc(props.force_name)}</h3>
        <p class="card-sub">${isScot ? "FOISA 2002 (£600 / OSIC) · SCRS counting rules" : "FOIA 2000 (£450 / ICO) · PSNI separate series"}</p>
      </div>
      <div class="guardrail-strip">
        <strong>Non-mergeable jurisdiction:</strong> ${
          isScot
            ? "Scotland uses Scots criminal law, SCRS counting rules, and clear-up rates (333,115 crimes, 7,533 housebreaking in YE Sep 2026; 56.7% overall clear-up). Police.uk only covers British Transport Police records in Scotland."
            : "Northern Ireland publishes separate PSNI recorded-crime and annual outcome tables (95,513 crimes to Nov 2026; 20.6% all-crime / 15.0% burglary charge in FY 2025/26). PSNI street feeds are available on Police.uk."
        }
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <a class="btn btn-primary" href="${trends}">Open UK trends →</a>
        <a class="btn btn-outline" href="/dossier/?force=${encodeURIComponent(isScot ? "scotland" : "northern-ireland")}">Force dossier</a>
        <button type="button" class="btn btn-outline" id="btn-drawer-foi-devolved">Draft an FOI request</button>
        ${!isScot ? `<button type="button" class="btn btn-outline" id="btn-drawer-int-ni">Local search →</button>` : ""}
      </div>
    `;
    $("#btn-drawer-foi-devolved")?.addEventListener("click", () => {
      jumpToFoi(props.wdtk_slug, "CAMP-01");
    });
    $("#btn-drawer-int-ni")?.addEventListener("click", () => {
      $("#int-postcode").value = "";
      runLiveInterrogationAt(54.5973, -5.9301, null, true);
    });
  }

  function displayOffence(t) {
    return t.id==="indictable_serious_composite"?"Selected serious offences (custom)":t.name;
  }
  function renderQuarters(){
    const target=$("#quarters"),data=STATE.quarters;
    const area=STATE.mapSelectedForce, group=data?.groups[STATE.mapOffence];
    target.hidden=!group||!!chosenCode()||STATE.mapMode!=="choropleth"||(!group[area]&&area!==NATIONAL);
    if(target.hidden)return;
    const counts=group[area]||data.dates.map((_,i)=>Object.values(group).reduce((n,row)=>n+row[i],0));
    const maximum=Math.max(1,...counts);
    const start={"June 2025":1,"March 2026":4,"June 2026":5}[STATE.mapPeriod];
    const labels=data.dates.map(date=>new Date(date+"-01T00:00Z").toLocaleDateString("en-GB",{month:"short",year:"2-digit",timeZone:"UTC"}));
    target.innerHTML=`
      <div class="card-head"><div><h3>Recorded offences by quarter</h3>
      <p class="card-sub">${esc(area)} · ${esc(displayOffence(getTaxonomyById(STATE.mapOffence)))}</p></div>
      <span class="quarter-key">Year ending ${esc(STATE.mapPeriod)}</span></div>
      <div class="quarter-chart">${counts.map((n,i)=>`<div class="quarter ${i>=start&&i<start+4?"in-year":""}">
        <strong>${fmtInt(n)}</strong><div style="height:${n*92/maximum}px;--share:${n*100/maximum}%"></div><span>${labels[i]}</span></div>`).join("")}</div>
      <p class="card-sub">Each bar covers three months. The years to March and June 2026 share nine months. Compare June 2025 with June 2026 for separate years. <a href="/downloads/all_crime_quarterly.csv">Quarterly CSV ↓</a></p>`;
  }
  function renderForceScorecardDrawer(fname) {
    renderQuarters();syncLink();
    const isNat=fname===NATIONAL;
    const feat=STATE.data.boundaries.features.find(f=>f.properties.force_name===fname);
    if(feat&&feat.properties.jurisdiction!=="England & Wales")return renderDevolvedDrawer(feat.properties);
    const code=chosenCode(),tax=getTaxonomyById(STATE.mapOffence),period=STATE.mapPeriod;
    const raw=getCounts(fname);
    const row=unpackAllCrimeRows(period,tax.id,"charge").find(r=>r.force===fname);
    const value=measureValue(fname,raw,row);
    const title=code?code.code+" · "+code.title:displayOffence(tax);
    const ok=raw?.ok&&raw.n>=20;
    const pct=i=>ok?raw.counts[i]*100/raw.n:null;
    const metric=BUCKETS.findIndex(([id])=>id===STATE.mapMetric);
    const reference=getCounts(NATIONAL);
    const pop=STATE.data.allCrime.force_profiles[fname]?.pop;
    const base=value==null?(raw?.n<20?"Below 20 records":isNat?"Force level only":"Comparison withheld"):
      metric>=0?fmtInt(raw.counts[metric])+" of "+fmtInt(raw.n)+" offences":
      STATE.mapMetric==="rate_per_100k"?"Mid-2025 population · "+fmtInt(isNat?62010000:pop):
      "Smoothed rate less expected rate";
    const previous=period==="June 2026"?getCounts(fname,"June 2025"):null;
    window.ChartReading.mount("read-map",{area:fname,period,offence:title,metric:STATE.mapMetric,
      raw,value,model:STATE.mapMetric==="shrunk_gap" ? row : null,ref:reference,i:metric,prior:previous,
      pop:isNat?62010000:pop,code:code?.code,group:tax.id});
    const volume=previous?.n&&raw?100*(raw.n-previous.n)/previous.n:null;
    const caption=STATE.mapMetric==="shrunk_gap"?(isNat?"Choose a force to compare with its expected charge rate.":value==null?"Adjusted charge comparison unavailable for this selection.":"Gap in percentage points against the expected rate for this force’s mix of offences."):
      !raw?.ok?"Negative pending count in source data. Rates withheld.":
      !ok?"Rates are withheld below 20 recorded offences.":
      STATE.mapMetric==="rate_per_100k"&&value==null?"The resident population is unsuitable for this area.":
      isNat?"Includes all 43 territorial forces. British Transport Police is separate.":
      "England and Wales · "+mapMeasure().toLowerCase()+" "+mapFormat(measureValue(NATIONAL,reference));
    const parts=BUCKETS.map(([id,label,color],i)=>({id,label,color,i,value:raw?.counts[i]})).sort((a,b)=>b.value-a.value);
    $("#map-force-drawer").innerHTML=`
      <div class="overview-head">
        <div class="overview-date">${isNat?"National overview":"Force overview"} · Year to ${esc(period)}</div>
        <h3>${esc(fname)}</h3><p>${esc(title)}</p>
      </div>
      <div class="measure-pair">
        <div><span>Recorded offences</span><strong>${fmtInt(raw?.n)}</strong>
          <small>${volume!=null?(volume>0?"+":"")+volume.toFixed(1)+"% vs year to June 2025":"Recorded in this period"}</small>
        </div>
        <div><span>${esc(mapMeasure())}</span><strong>${mapFormat(value)}</strong><small>${esc(base)}</small></div>
      </div>
      <div class="breakdown">
        <h4>Investigation outcomes</h4>
        ${ok?`<div class="outcome-strip" aria-hidden="true">${parts.map(x=>`<i style="background:${x.color};flex:${x.value}"></i>`).join("")}</div>`:""}
        ${parts.map(({color,label,i,value,id})=>`<div class="split-row${STATE.mapMetric===id?" current":""}">
          <span><i style="background:${color}"></i>${esc(label)}</span><span>${fmtInt(value)}</span><b>${fmtPct(pct(i))}</b></div>`).join("")}
        <p class="overview-caption">${esc(caption)}</p>
      </div>
      ${!code ? trendShell(fname, tax?.name || "") : ""}
      <div class="drawer-actions"><button type="button" class="btn btn-primary" id="btn-drawer-open-outcomes">${code?"Compare parent group":"Compare forces"} <span>→</span></button>
        <button type="button" class="btn btn-outline" id="btn-drawer-interrogate">Local search</button>
        <a class="btn btn-outline" href="${isNat ? "/dossier/" : `/dossier/?force=${encodeURIComponent(forceSlug(fname))}`}">${isNat ? "Force dossiers" : "Force dossier"}</a>
      </div>`;
    $("#map-force-drawer").scrollTop=0;
    bindTrend(fname, tax?.name || "");
    $("#btn-drawer-interrogate").onclick=async()=>{
      const category=tax.police_uk;
      clearLocal();
      STATE.intPoint=null;
      $("#int-postcode").value="";
      if(!await openLocal())return;
      $("#int-category").value=Array.from($("#int-category").options).some(o=>o.value===category)?category:"all-crime";
      if(feat)LEAFLET_MAP.fitBounds(L.geoJSON(feat).getBounds(),{padding:[15,15]});
    };
    $("#btn-drawer-open-outcomes").onclick=()=>{
      STATE.selectedForce=isNat?"Metropolitan Police":fname;
      STATE.offence=STATE.mapOffence;
      STATE.period=period;
      STATE.metric=["charge","no_suspect","victim_attrition","evidential_suspect_id"].includes(STATE.mapMetric)?STATE.mapMetric:"charge";
      STATE.view=STATE.mapMetric==="shrunk_gap"?"casemix":"raw";
      STATE.forceSearch=$("#inp-force-search").value="";
      applyControls("outcomes");
      if(rendered.has("outcomes"))renderOutcomesTab();
      setActiveTab("outcomes");
      window.scrollTo(0,0);
    };
  }
  // Long-run trend in the map drawer. The series loads when someone reaches for it.
  const NO_TREND = new Set(["Indictable & serious offence composite", "Home burglary",
    "Burglary of an unconnected building", "Business and community burglary"]);
  function trendShell(force, offence) {
    if (!offence || NO_TREND.has(offence)) return "";
    if (STATE.data.historical) return trendHtml(force, offence, STATE.data.historical);
    return `<details class="hist-drawer-details" id="force-hist-details"><summary>Quarterly trend · 2012–2026</summary>
      <div class="hist-drawer-body"><p class="card-sub" role="status">Loading the long-run series…</p></div></details>`;
  }
  function bindTrend(force, offence) {
    const box = $("#force-hist-details");
    if (!box || STATE.data.historical) return;
    const fill = async () => {
      try {
        const data = await loadBundle("historical");
        const current = $("#force-hist-details");
        if (!current || current !== box) return;
        const focused = box.contains(document.activeElement);
        box.outerHTML = trendHtml(force, offence, data) ||
          '<p class="card-sub">No long-run series matches this selection.</p>';
        const next = $("#force-hist-details");
        if (next) {
          next.open = box.open;
          if (focused) next.querySelector("summary").focus({ preventScroll: true });
        }
      } catch {
        box.querySelector(".hist-drawer-body").innerHTML =
          '<p class="card-sub">The long-run series could not be loaded. Close and reopen this panel to try again.</p>';
      }
    };
    box.addEventListener("toggle", () => { if (box.open) fill(); });
    box.addEventListener("pointerenter", fill, { once: true });
  }
  function trendHtml(forceName, offenceName, historical) {
    const pq = historical?.pfa_quarterly;
    if (!pq || !Array.isArray(pq.quarters) || !pq.quarters.length) return "";
    const seriesMap = forceName === NATIONAL ? pq.national_ew43 : pq.forces?.[forceName];
    // A long-run series must use the exact selected offence definition.
    if (!seriesMap || !Object.hasOwn(seriesMap, offenceName)) return "";
    const vals = seriesMap[offenceName], quarters = pq.quarters;
    if (!Array.isArray(vals) || vals.length !== quarters.length) return "";
    const valid = vals.filter(Number.isFinite);
    if (valid.length < 4) return "";
    // Compare like-for-like June years only when all four quarters are observed.
    const yearToJune = (year) => {
      const counts = [`${year - 1}-09`, `${year - 1}-12`, `${year}-03`, `${year}-06`].map((d) => vals[quarters.indexOf(d)]);
      return counts.every(Number.isFinite) ? counts.reduce((a, b) => a + b, 0) : null;
    };
    const first4 = yearToJune(2013), last4 = yearToJune(2026);
    const change = first4 > 0 && last4 !== null ? ((last4 - first4) / first4) * 100 : null;
    const W = 320, H = 86, pad = { l: 6, r: 6, t: 10, b: 18 };
    const pw = W - pad.l - pad.r, ph = H - pad.t - pad.b;
    const minV = Math.min(...valid), span = Math.max(1, Math.max(...valid) - minV);
    const xOf = (i) => pad.l + (i / (vals.length - 1)) * pw;
    const yOf = (v) => pad.t + ph - ((v - minV) / span) * ph;
    const path = vals.map((v, i) => (!Number.isFinite(v) ? "" : `${Number.isFinite(vals[i - 1]) ? "L" : "M"}${xOf(i).toFixed(1)},${yOf(v).toFixed(1)}`)).filter(Boolean).join(" ");
    const cStart = quarters.findIndex((q) => q >= "2020-03"), cEnd = quarters.findIndex((q) => q >= "2021-07");
    const covid = cStart >= 0 && cEnd > cStart ? `<rect x="${xOf(cStart).toFixed(1)}" y="${pad.t}" width="${(xOf(cEnd) - xOf(cStart)).toFixed(1)}" height="${ph}" fill="#94a3b8" opacity="0.22"/>` : "";
    const from = xOf(Math.max(0, vals.length - 4));
    return `<details class="hist-drawer-details" id="force-hist-details">
        <summary>Quarterly trend · 2012–2026 ${change != null ? `<span class="hist-delta">YE Jun 2013–26 · ${change > 0 ? "+" : ""}${change.toFixed(0)}%</span>` : ""}</summary>
        <div class="hist-drawer-body">
          <p class="card-sub" style="margin-bottom:6px">${esc(offenceName)} · ${valid.length} of ${quarters.length} quarters (${esc(quarters[0])} – ${esc(quarters.at(-1))})</p>
          <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Quarterly ${esc(offenceName)} counts for ${esc(forceName)}">
            ${covid}<rect x="${from.toFixed(1)}" y="${pad.t}" width="${(xOf(vals.length - 1) - from).toFixed(1)}" height="${ph}" fill="#0f766e" opacity="0.16"/>
            <path d="${path}" fill="none" stroke="#0f4c81" stroke-width="1.9"/>
            <text x="${pad.l}" y="${H - 4}" font-size="9" fill="#526b7a">2012</text>
            <text x="${(pad.l + pw / 2).toFixed(1)}" y="${H - 4}" text-anchor="middle" font-size="9" fill="#526b7a">2020–21 (COVID)</text>
            <text x="${W - pad.r}" y="${H - 4}" text-anchor="end" font-size="9" fill="#0f766e">2026</text>
          </svg>
          <p class="card-sub" style="margin-top:4px">YE Jun 2013: ${fmtInt(first4)} → YE Jun 2026: ${fmtInt(last4)}. Recording-rule changes affect long-run totals. <a href="/downloads/pfa_quarterly_2012_2026.parquet">Parquet ↓</a> · <a href="/downloads/pfa_quarterly_2012_2026.csv">CSV ↓</a></p>
        </div>
      </details>`;
  }

  const MODULE_PARAMS = {
    justice: () => window.JusticeUI?.params(),
    nations: () => window.ObservatoryNations?.params(),
    research: () => window.ObservatoryResearch?.params(),
    evaluation: () => window.ObservatoryEvaluation?.params(),
    experiments: () => window.ObservatoryExperiments?.params(),
    interventions: () => window.CausalValidationUI?.params(),
  };
  function syncLink(){
    if(!STATE.initialized&&!MODULE_PARAMS[STATE.activeTab])return;
    let q=new URLSearchParams();
    const tab=STATE.activeTab;
    if(MODULE_PARAMS[tab]){
      const params=MODULE_PARAMS[tab]();
      // Keep a deep link intact until its workspace has read it.
      if(!params)return;
      q=new URLSearchParams(params);
    }else if(tab==="foi"){
      if(!STATE.data.foi)return;
      q.set("campaign",STATE.selectedCampaignId);
      if(STATE.selectedAuthSlug)q.set("authority",STATE.selectedAuthSlug);
    }else if(tab==="outcomes"){
      q=new URLSearchParams({force:STATE.selectedForce,offence:STATE.offence,metric:STATE.metric,year:STATE.period,view:STATE.view});
    }else if(tab==="map"){
      if(STATE.mapMode==="interrogate"){
        q.set("mode","interrogate");
        if(STATE.activeFixtureId)q.set("fx",STATE.activeFixtureId);
      }else{
        q=new URLSearchParams({force:STATE.mapSelectedForce,offence:STATE.mapOffence,metric:STATE.mapMetric,year:STATE.mapPeriod});
        if(STATE.code||STATE.pendingCode)q.set("code",STATE.code||STATE.pendingCode);
      }
    }
    const next=location.pathname+(q.size?"?"+q:"")+"#"+tab;
    if(next!==location.pathname+location.search+location.hash)history.replaceState(null,"",next);
  }
  function applyMapLink(q){
    if(q.get("mode")==="interrogate"){
      if(q.get("fx"))runShowcaseById(q.get("fx"));else openLocal();
      return;
    }
    if(STATE.mapMode!=="choropleth")setMapMode("choropleth");
    if(!q.size)return;
    applyControls("map",q);
    if(q.get("code"))requestCode(q.get("code"));
    else setCode(null);
  }
  function applyControls(tab,q=null){
    const pairs=tab==="map"?[["force","map-force-jump","mapSelectedForce"],["offence","map-offence","mapOffence"],["metric","map-metric","mapMetric"],["year","map-period","mapPeriod"]]:
      [["force","sel-force","selectedForce"],["offence","sel-offence","offence"],["metric","sel-metric","metric"],["year","sel-period","period"],["view","sel-view","view"]];
    for(const [key,id,k] of pairs){
      const el=$("#"+id),v=q?.get(key);
      const item=v==null?null:Array.from(el.options).find(o=>o.value===v||o.label===v||(key==="force"&&v===forceSlug(o.value)));
      if(item)STATE[k]=item.value;
      el.value=STATE[k];
    }
  }
  function setCode(c) {
    STATE.code=c?.code||null;
    STATE.pendingCode=null;
    $("#code-query").value=c?c.code:"";
    const note=$("#code-note");
    note.hidden=!c;
    const option=$('#map-metric option[value="shrunk_gap"]');
    option.disabled=!!c;
    if(c){
      if(STATE.mapMetric==="shrunk_gap")STATE.mapMetric="charge";
      STATE.mapOffence=c.category_ids.findLast(id=>getTaxonomyById(id)?.id===id)||"all_recorded_crime";
      note.innerHTML='<strong>'+esc(c.code)+" · "+esc(c.title)+'</strong> Individual codes show recorded counts and rates. Models apply to groups. <button class="btn btn-outline" type="button">Clear code ×</button>';
      note.querySelector("button").onclick=()=>setCode(null);
    }
    applyControls("map");selectArea(STATE.mapSelectedForce);
  }
  let codesLoading=null;
  function loadCodes(){
    if(STATE.codes)return Promise.resolve(STATE.codes);
    return codesLoading??=fetchJson("./data/code_index.json").then(d=>STATE.codes=d).finally(()=>{codesLoading=null;});
  }
  async function requestCode(code){
    STATE.pendingCode=code;
    try{
      const found=(await loadCodes()).codes.find(c=>!c.expired&&c.code===code);
      if(STATE.pendingCode!==code)return;
      setCode(found||null);
      if(!found){
        const note=$("#code-note");
        note.hidden=STATE.mapMode!=="choropleth";
        note.textContent="That Home Office code is unavailable. The map shows the offence group instead.";
      }
    }catch(e){
      console.warn(e);
      STATE.pendingCode=null;
      const note=$("#code-note");
      note.hidden=false;
      note.textContent="Offence codes could not be loaded. Use the code search to try again.";
    }
  }
  function bindCodeLookup() {
    const input=$("#code-query"),box=$("#code-results");
    const close=()=>{box.hidden=true;input.setAttribute("aria-expanded","false");input.removeAttribute("aria-activedescendant");};
    let active=-1;
    const choose=button=>{if(button){setCode(STATE.codes.codes[Number(button.dataset.index)]);close();}};
    function show() {
      if(!STATE.codes){
        box.innerHTML="<p>Loading offence codes…</p>";box.hidden=false;
        loadCodes().then(()=>{if(document.activeElement===input)show();})
          .catch(()=>{box.innerHTML="<p>Offence codes are unavailable. Type again to retry.</p>";});
        return;
      }
      input.removeAttribute("aria-activedescendant");
      const value=input.value.trim().toLowerCase();
      const found=STATE.codes.codes.map((c,i)=>({...c,i})).filter(c=>!c.expired&&
        (c.code+" "+c.title).toLowerCase().includes(value)).sort((a,b)=>Number(b.code.toLowerCase()===value)-Number(a.code.toLowerCase()===value));
      active=-1;
      box.innerHTML=found.map(c=>'<button type="button" tabindex="-1" role="option" data-index="'+c.i+'" id="code-opt-'+c.i+'" aria-selected="false"><b>'+esc(c.code)+'</b> '+esc(c.title)+'</button>').join("")||"<p>No matching recordable code</p>";
      box.hidden=false;input.setAttribute("aria-expanded","true");
    }
    box.addEventListener("click",e=>choose(e.target.closest("button")));
    input.addEventListener("focus",show);
    input.addEventListener("input",()=>{if(!input.value&&STATE.code)setCode(null);show();});
    input.addEventListener("keydown",e=>{
      if(e.key==="Escape")return close();
      if(!["Enter","ArrowDown","ArrowUp"].includes(e.key))return;
      e.preventDefault();
      if(!STATE.codes){
        if(e.key==="Enter")loadCodes().then(()=>{show();choose(box.querySelector("button"));}).catch(()=>{});
        return;
      }
      if(box.hidden)show();
      const opts=Array.from(box.querySelectorAll("button"));
      if(e.key==="Enter")return choose(opts[Math.max(0,active)]);
      if(!opts.length)return;
      active=(active+opts.length+(e.key==="ArrowDown"?1:-1))%opts.length;
      opts.forEach((o,i)=>o.setAttribute("aria-selected",String(i===active)));
      input.setAttribute("aria-activedescendant",opts[active].id);
      opts[active].scrollIntoView({block:"nearest"});
    });
    input.addEventListener("pointerenter",()=>loadCodes().catch(()=>{}),{once:true});
    document.addEventListener("pointerdown",e=>{if(!e.target.closest(".code-picker"))close();});
    document.addEventListener("focusin",e=>{if(!e.target.closest(".code-picker"))close();});
  }
  async function openLocal(){
    if(window.PatternReview&&STATE.localReady){setMapMode("interrogate");return true;}
    const prog=$("#map-progress");
    prog.hidden=false;prog.textContent="Opening local search…";
    try{
      await prepareLocal();
      prog.hidden=true;
      setMapMode("interrogate");
      return true;
    }catch(err){
      console.warn(err);
      prog.textContent="Local search could not be loaded. Try again.";
      return false;
    }
  }
  async function prepareLocal(){
    loadBundle("foi").catch(()=>{});
    await loadModule("local");
    if(STATE.localReady)return;
    STATE.localReady=true;
    const catsRaw = window.UKCrimeInterrogator.POLICE_UK_CATEGORIES || {};
    const cats = Array.isArray(catsRaw) ? catsRaw : Object.values(catsRaw);
    $("#int-category").innerHTML = cats.map((c) => `<option value="${esc(c.slug)}">${esc(c.label)}</option>`).join("");
    $("#int-category").value = "theft-from-the-person";
  }
  function setMapMode(mode) {
    STATE.mapMode = mode === "interrogate" ? "interrogate" : "choropleth";
    const isInt = STATE.mapMode === "interrogate";

    $("#btn-mode-choropleth").classList.toggle("is-active", !isInt);
    $("#btn-mode-choropleth").setAttribute("aria-pressed", String(!isInt));
    $("#btn-mode-interrogate").classList.toggle("is-active", isInt);
    $("#btn-mode-interrogate").setAttribute("aria-pressed", String(isInt));

    $("#read-map").hidden=isInt;
    $("#map-controls-choropleth").hidden = isInt;
    $("#map-controls-interrogate").hidden = !isInt;
    $("#map-overlay-toggles").hidden = !isInt;
    $("#interrogate-dossier").hidden = !isInt || !STATE.intDossier || STATE.intDossier.coverage.unavailable;

    $("#map-hint-bar").hidden=!isInt;
    $("#map-link").hidden=isInt;
    $("#map-notes").hidden=isInt;
    renderQuarters();
    $("#code-note").hidden=isInt||!STATE.code;
    $("#map-title").textContent=isInt?"Local crime search":"Crime outcomes map";
    $("#map-kicker").textContent=isInt?"Police.uk · Approximate locations · Coverage varies by area and month":"England and Wales · 43 police forces · Home Office release of 22 October 2026";
    $("#map-hint-text").textContent="Select a point on the map or enter a postcode.";
    if(isInt){if(!STATE.daily&&!STATE.dailyLoading)loadDaily();CITY_LAYER.remove();TILE_LAYER.addTo(LEAFLET_MAP);}
    else {TILE_LAYER.remove();CITY_LAYER.addTo(LEAFLET_MAP);STATE.review?.cancel();STATE.intAbort?.abort();$("#map-progress").hidden=true;}
    syncLink();
    renderChoroplethLayer();
    if (!isInt) {
      OVERLAY_GROUP?.clearLayers();
      MARKER_GROUP?.clearLayers();
      renderForceScorecardDrawer(STATE.mapSelectedForce);
      resetMap();
    } else {
      if (!STATE.intDossier) {
        // Default immediately to first showcase or welcome state
        renderInterrogateWelcomeDrawer();
      } else {
        renderInterrogateMapOverlays();
        renderInterrogateAnchorDrawer();
      }
    }
    if (LEAFLET_MAP) setTimeout(() => LEAFLET_MAP.invalidateSize(), 60);
  }

  function checkLocalArea(inputs) {
    return window.AreaCoverage.check({...inputs,engine:window.UKCrimeInterrogator});
  }

  function clearLocal(){
    STATE.review?.cancel();
    STATE.review=null;
    STATE.localHealth=null;
    $("#interrogate-dossier").replaceChildren();
    STATE.intAbort?.abort(); STATE.activeFixtureId=null; STATE.intAnchor=null;
    STATE.intDossier=null;STATE.intQueryMeta=null;STATE.intRawIncidents=[];STATE.intAllIncidents=null;
    STATE.intAbort=null;STATE.intOtherSummary=null;STATE.intNeighbourhood=null;
    $("#interrogate-dossier").hidden=true;
    $("#map-progress").hidden=true;
    OVERLAY_GROUP?.clearLayers();MARKER_GROUP?.clearLayers();
    renderShowcasePills();
  }
  function renderInterrogateWelcomeDrawer() {
    $("#map-force-drawer").innerHTML=`
      <div class="drawer-head"><p class="eyebrow">Police.uk street records</p>
        <h3>Choose a location</h3></div>
      <p>Search a postcode or click the map to examine nearby reports. Start with a saved example to see the analysis without querying a location.</p>
      <p><strong>What you can learn</strong></p>
      <p>Check for repeated reports and compare changes around a known event. Choose one category for up to 36 months of history. Locations are anonymised and may combine many incidents at one point.</p>
      <p><strong>Limits of the data</strong></p><p>Street categories are broader than Home Office codes. Coverage varies in Northern Ireland. Only British Transport Police supplies Scottish street data. Missing uploads can hide activity.</p>
      <a href="/about/#local">Read the methods and privacy notes</a>`;
  }
  function inflatePackedFixture(fx) {
    if (Array.isArray(fx.target_incidents)) return fx;
    const pk = fx.packed || {};
    const months = pk.months || [];
    const streets = pk.streets || [];
    const outcomes = pk.outcomes || [];
    const cat = fx.police_uk_category;
    const incidents = (pk.rows || []).map((row) => {
      const st = streets[row[4]] || [null, ""];
      const oc = row[5] >= 0 ? { category: outcomes[row[5]] } : null;
      return {
        id: row[0],
        category: cat,
        month: months[row[1]] || "",
        location: {
          latitude: row[2] != null ? String(row[2]) : null,
          longitude: row[3] != null ? String(row[3]) : null,
          street: { id: st[0], name: st[1] },
        },
        outcome_status: oc,
      };
    });
    return { ...fx, target_incidents: incidents };
  }

  function renderShowcasePills() {
    const wrap = $("#showcase-pills");
    if (!wrap) return;
    const pills = [
      { id: "westminster_oxford_st_theft_person", label: "Westminster · Theft from the person" },
      { id: "birmingham_digbeth_vehicle_crime", label: "Birmingham · Vehicle Crime" },
      { id: "leeds_centre_violent_crime", label: "Leeds · Violent Crime" },
      { id: "bristol_broadmead_shoplifting", label: "Bristol · Shoplifting" },
      { id: "newcastle_centre_robbery", label: "Newcastle · Robbery" },
      { id: "manchester_piccadilly_gmp_missing_gate", label: "Manchester · Missing data", alert: true },
    ];
    wrap.innerHTML = pills
      .map(
        (p) =>
          `<button type="button" class="showcase-pill ${p.alert ? "is-alert" : ""} ${STATE.activeFixtureId === p.id ? "is-active" : ""}" data-fixture="${esc(p.id)}" aria-pressed="${STATE.activeFixtureId === p.id}">${esc(p.label)}</button>`
      )
      .join("");
    $$("#showcase-pills .showcase-pill").forEach((btn) => {
      btn.addEventListener("click", () => runShowcaseById(btn.dataset.fixture));
    });
  }

  async function runShowcaseById(fixtureId) {
    clearLocal();
    STATE.intPoint=null;
    const controller=STATE.intAbort=new AbortController();
    if(STATE.localReady)setMapMode("interrogate");
    const prog = $("#map-progress");
    prog.hidden = false;
    prog.textContent = "Analysing the saved six-month sample…";
    try {
      const [sc] = await Promise.all([loadBundle("showcase"), prepareLocal(), loadBundle("foi").catch(()=>null)]);
      if(controller.signal.aborted)return;
      const eng = window.UKCrimeInterrogator;
      if(STATE.mapMode!=="interrogate")setMapMode("interrogate");
      const rawFx = (sc.fixtures || []).find((x) => x.fixture_id === fixtureId);
      if (!rawFx) throw new Error("That saved example is unavailable. Choose another example.");
      const fx = inflatePackedFixture(rawFx);
      STATE.activeFixtureId = fixtureId; syncLink();
      $("#int-radius").value="1.609";
      renderShowcasePills();

      // Sync controls
      $("#int-postcode").value = fx.postcode || "";
      if (fx.police_uk_category) $("#int-category").value = fx.police_uk_category;
      if (fx.target_month) $("#int-month").value = fx.target_month;
      $("#int-window").value = String((fx.window_months || []).length || 6);

      const startIso = $("#int-start").value ? $("#int-start").value : null;
      const endIso = $("#int-end").value ? $("#int-end").value : null;

      STATE.localHealth = STATE.data.health;
      const dossier = eng.runShowcaseFixture(
        fx,
        {
          areaCheck: checkLocalArea,
          boundariesGeoJson: STATE.data.boundaries,
          healthBundle: STATE.localHealth,
          allCrimeOutcomesBundle: STATE.data.allCrimeRaw,
          foiCampaignsBundle: STATE.data.foi,
        },
        {startISO:startIso,endISO:endIso,generatedAtISO:fx.fetched_at_utc || sc.generated_at_utc}
      );

      STATE.intAnchor = { lat: fx.lat, lng: fx.lng, label: $(".showcase-pill.is-active")?.textContent||fx.postcode, incidentId: null };
      STATE.intRawIncidents = fx.target_incidents.filter(i=>!dossier.coverage||dossier.coverage.included_months.includes(i.month));
      STATE.intAllIncidents = null;
      STATE.intOtherSummary = fx.summary?.other_crimes_outcomes_6m || null;
      STATE.intNeighbourhood = fx.neighbourhood || null;
      STATE.intQueryMeta = {
        lat: fx.lat,
        lng: fx.lng,
        postcode: fx.postcode,
        category: fx.police_uk_category,
        homeOfficeOffence: fx.home_office_offence,
        targetMonth: fx.target_month,
        months: fx.window_months,
        radiusKm: 1.609344,
        startISO:startIso,
        endISO:endIso,
      };
      STATE.intDossier = dossier;
      prog.hidden = true;
      renderInterrogateMapOverlays();
      renderInterrogateAnchorDrawer();
      renderInterrogateDossier();
    } catch (err) {
      if(controller.signal.aborted)return;
      prog.textContent = `The saved example could not be opened. ${err.message}`;
    }
  }

  async function runLiveInterrogationAt(lat, lng, postcode = null, enter = false) {
    if(enter&&!await openLocal())return;
    const eng = window.UKCrimeInterrogator;
    if (!eng) return;
    if(!Number.isFinite(lat)||!Number.isFinite(lng)||lat<49||lat>61.5||lng< -9||lng>2.5){
      $("#map-progress").hidden=false;$("#map-progress").textContent="Please choose a point within the UK.";return;
    }
    clearLocal(); renderInterrogateWelcomeDrawer(); syncLink();
    // Survives filter changes so "Search area" can repeat a point picked on the map.
    STATE.intPoint = postcode ? null : { lat, lng };
    const controller=STATE.intAbort=new AbortController();
    $("#map-progress").hidden=false;
    $("#map-progress").textContent="Checking coverage…";
    const foiReady = loadBundle("foi").catch(()=>null);
    if(!STATE.daily) await loadDaily();
    if(controller.signal.aborted)return;
    STATE.localHealth = STATE.daily ? {police_uk:STATE.daily} : STATE.data.health;
    const category = $("#int-category").value || "all-crime";
    const targetMonth = $("#int-month").value || STATE.data.health?.police_uk?.latest_month || "2026-10";
    const winN = Number($("#int-window").value || 6);
    const radiusKm = Number($("#int-radius").value || 1.609344);
    const months = eng.generateMonthRange(targetMonth, winN);
    const startIso = $("#int-start").value ? $("#int-start").value : null;
    const endIso = $("#int-end").value ? $("#int-end").value : null;

    const prog = $("#map-progress");
    prog.hidden = false;
    prog.textContent = `Asking Police.uk for ${months.length} months of reports…`;

    try {
      const fetched = await eng.fetchLocalCrimeWindow({
        lat,
        lng,
        category,
        months,
        radiusKm: Math.abs(radiusKm - 1.609) < 0.02 ? null : radiusKm,
        maxConcurrent: 2, spacingMs: 275,
        signal: controller.signal,
        onProgress: (ev) => {
          if (!controller.signal.aborted && ev && ev.completed != null && ev.total != null) {
            prog.textContent = `Fetching Police.uk reports: ${ev.completed} of ${ev.total} requests${ev.month ? " · " + ev.month : ""}…`;
          }
        },
      });

      await foiReady;
      if(controller.signal.aborted)return;
      const query = {
        lat,
        lng,
        postcode,
        category,
        targetMonth,
        months,
        radiusKm,
        startISO:startIso,
        endISO:endIso,
      };
      const dossier = eng.buildStatisticalDossier({
        query,
        boundariesGeoJson: STATE.data.boundaries,
        areaCheck: checkLocalArea,
        healthBundle: STATE.localHealth,
        allCrimeOutcomesBundle: STATE.data.allCrimeRaw,
        foiCampaignsBundle: STATE.data.foi,
        targetIncidents: fetched.target_incidents || [],
        allIncidents: fetched.all_incidents || null,
        neighbourhood: fetched.neighbourhood || null,
        fetchMeta: fetched,
      });

      STATE.intAnchor = { lat, lng, label: postcode || `${lat.toFixed(4)}, ${lng.toFixed(4)}`, incidentId: null };
      STATE.intRawIncidents = (fetched.target_incidents||[]).filter(i=>!dossier.coverage||dossier.coverage.included_months.includes(i.month));
      STATE.intAllIncidents = fetched.all_incidents || null;
      STATE.intOtherSummary = null;
      STATE.intNeighbourhood = fetched.neighbourhood || null;
      STATE.intQueryMeta = query;
      STATE.intDossier = dossier;

      prog.hidden = true;
      renderInterrogateMapOverlays();
      renderInterrogateAnchorDrawer();
      renderInterrogateDossier();
    } catch (err) {
      if (controller.signal.aborted||err.name === "AbortError") return;
      prog.textContent = `The Police.uk search failed: ${err.message}. Try again or choose a saved example.`;
    }
  }

  function reanchorOnIncident(inc) {
    const eng = window.UKCrimeInterrogator;
    if (!eng || !STATE.intDossier || !STATE.intRawIncidents.length) return;
    const lat = Number(inc.lat ?? inc.location?.latitude);
    const lng = Number(inc.lng ?? inc.location?.longitude);
    if (!Number.isFinite(lat) || !Number.isFinite(lng)) return;

    if ((inc.id == null && !inc.persistent_id) || !STATE.intRawIncidents.includes(inc)) {
      $("#map-progress").hidden=false;
      $("#map-progress").textContent="This report lacks a current identifier. Choose a different record.";
      return;
    }
    const normAnchor = {
      id: inc.id, persistent_id: inc.persistent_id,
      lat,
      lng,
      month: inc.month || STATE.intQueryMeta?.targetMonth,
      street_id: inc.street_id ?? inc.location?.street?.id ?? null,
      street_name: inc.street_name ?? inc.location?.street?.name ?? "",
      category: inc.category || STATE.intQueryMeta?.category,
    };

    const prox = eng.analyzeProximityAndSensitivity(
      normAnchor,
      STATE.intRawIncidents,
      { topN: 10 }
    );
    STATE.intDossier = { ...STATE.intDossier, proximity_sensitivity: prox };
    STATE.intAnchor = {
      lat,
      lng,
      label: `Selected report (${normAnchor.street_name || normAnchor.month})`,
      incidentId: inc.id,
    };
    renderInterrogateMapOverlays();
    renderInterrogateAnchorDrawer();
    renderInterrogateDossier();
  }

  function renderInterrogateMapOverlays() {
    if (!LEAFLET_MAP || !STATE.intDossier) return;
    OVERLAY_GROUP.clearLayers();
    MARKER_GROUP.clearLayers();

    const q = STATE.intDossier.query;
    const lat = q.lat;
    const lng = q.lng;
    const L = window.L;

    const limit=Math.round(1000*q.radius_km);
    // For polygon searches this is the circumscribed radius, not a circular search.

    // Concentric distance rings
    if (STATE.showRings) {
      const custom=limit!==1609;
      if(custom){
        const boundary=window.UKCrimeInterrogator.buildOctagonPolygon?.(lat,lng,q.radius_km);
        if(boundary?.vertices)L.polygon(boundary.vertices,{color:"#1e3a5f",weight:1.5,dashArray:"5 4",fillOpacity:.02,interactive:false}).addTo(OVERLAY_GROUP);
      }
      for (const meters of [250,500,1000,1500,2000].filter(m=>m<limit-150).concat(custom?[]:[limit])) {
        L.circle([lat, lng], {
          radius: meters,
          color: meters === limit ? "#1e3a5f" : "#64748b",
          weight: meters === limit ? 1.5 : 1,
          dashArray: meters === limit ? "5 4" : "3 3",
          fillOpacity: 0.02,
          interactive: false,
        }).addTo(OVERLAY_GROUP);
      }
    }

    // Top hotspot intensity circles
    if (STATE.showHotspots) {
      const hotspots = STATE.intDossier.spatial?.top_hotspots || [];
      for (const h of hotspots.slice(0, 8)) {
        if (h.lat == null || h.lng == null) continue;
        const rad = Math.min(180, Math.max(35, Math.sqrt(h.count) * 14));
        L.circle([h.lat, h.lng], {
          radius: rad,
          color: "#b91c1c",
          weight: 1,
          fillColor: "#ef4444",
          fillOpacity: 0.22,
        })
          .bindTooltip(
            `<strong>Hotspot #${h.rank}: ${esc(h.street_name)}</strong><br>${fmtInt(h.count)} incidents (${fmtPct(h.share_pct)}) · No suspect: ${fmtPct(h.no_suspect_rate_pct)}`
          )
          .addTo(OVERLAY_GROUP);
      }
    }

    // Street-crime markers (cap at 350 nearest to keep Leaflet crisp while engine analyses 100%)
    const eng = window.UKCrimeInterrogator;
    const withDist = [];
    for (const raw of STATE.intRawIncidents) {
      if ((raw.location?.latitude??raw.lat)==null||(raw.location?.longitude??raw.lng)==null)continue;
      const ilat = Number(raw.location?.latitude ?? raw.lat);
      const ilng = Number(raw.location?.longitude ?? raw.lng);
      if (!Number.isFinite(ilat) || !Number.isFinite(ilng)) continue;
      withDist.push({ raw, ilat, ilng, d: eng.haversineKm(lat, lng, ilat, ilng) });
    }
    withDist.sort((a, b) => a.d - b.d);
    for (const item of withDist.slice(0, 350)) {
      const bucket = eng.classifyPoliceUkOutcome(item.raw.outcome_status);
      const fill = OUTCOME_COLORS[bucket] || "#64748b";
      const streetName = item.raw.location?.street?.name || "Anonymised street";
      const m = L.circleMarker([item.ilat, item.ilng], {
        radius: 5,
        color: "#ffffff",
        weight: 1,
        fillColor: fill,
        fillOpacity: 0.85,
      });
      m.bindTooltip(
        `<strong>${esc(streetName)}</strong> (${esc(item.raw.month)})<br>Outcome: ${esc(bucket)} · ${(item.d * 1000).toFixed(0)}m<br><em>Select to compare nearby reports from here</em>`
      );
      m.on("click", (ev) => {
        L.DomEvent.stopPropagation(ev);
        reanchorOnIncident(item.raw);
      });
      m.addTo(MARKER_GROUP);
    }

    // Anchor pin
    L.circleMarker([STATE.intAnchor?.lat ?? lat, STATE.intAnchor?.lng ?? lng], {
      radius: 9,
      color: "#ffffff",
      weight: 2.5,
      fillColor: "#1d4ed8",
      fillOpacity: 1,
    })
      .bindTooltip(`<strong>Search centre</strong><br>${esc(STATE.intAnchor?.label || "")}`)
      .addTo(OVERLAY_GROUP);

    LEAFLET_MAP.fitBounds(L.latLng(lat,lng).toBounds(limit*2),{padding:[6,6],maxZoom:16});
  }

  function trendSource(jf, gate) {
    const id = gate.force_id || jf.police_uk_id;
    if (id === "greater-manchester") return "gmp";
    if (gate.status === "UNSUPPORTED_JURISDICTION" || jf.jurisdiction === "Scotland") return "annual";
    if (id === "northern-ireland") return "psni";
    return "";
  }

  // Offer only a draft that exists. When the suggested topic is handled by a
  // national body, say so instead of naming the local force.
  function foiTarget(d) {
    const rec = d.recommended_foi || {}, jf = d.jurisdiction_and_force || {};
    const slug = rec.wdtk_slug || jf.wdtk_slug || "";
    const campaign = rec.campaign_id || "CAMP-01";
    const links = (STATE.data.foi?.links || []).filter((l) => l.campaign_id === campaign);
    const local = links.find((l) => l.authority_slug === slug);
    if (local) return { slug, campaign, label: `Draft FOI request to ${local.authority_name}`, short: "Draft an FOI request" };
    if (!links.length) return { slug, campaign, label: "Browse FOI topics", short: "Browse FOI topics" };
    const scot = (rec.jurisdiction || jf.jurisdiction) === "Scotland";
    const pick = (scot && links.find((l) => l.jurisdiction === "Scotland")) || links[0];
    return { slug: pick.authority_slug, campaign, label: `Draft FOI request to ${pick.authority_name}`, short: "Draft a related FOI request" };
  }

  const GATE_LABELS = {
    OK: "uploads available", OK_WITH_CAVEAT: "check the notes below", AREA_PARTIAL: "some months missing",
    FETCH_PARTIAL: "some months missing", WINDOW_PARTIAL_MISSING: "some months missing",
    COMPARISON_PARTIAL: "partial comparison", UNAUDITED_MONTHS: "some months unverified",
    TARGET_MONTH_MISSING: "latest month missing",
  };
  function gateNotes(gate) {
    const generic = window.UKCrimeInterrogator?.COURT_BLACKOUT_CAVEAT;
    const notes = (gate.caveats || []).filter((c) => c !== generic && !(gate.summary_message || "").includes(c) &&
      !/^(DATA BLACKOUT|MISSING UPLOAD|PARTIAL UPLOAD GAP|Target month|Upload coverage could not)/.test(c));
    // Prefer the publisher's own notice over the built-in paraphrase of the same issue.
    const official = notes.some((c) => c.startsWith("Police.uk notice:"));
    return official ? notes.filter((c) => !c.startsWith("Police.uk known issue:")) : notes;
  }

  function renderInterrogateAnchorDrawer() {
    const d = STATE.intDossier;
    if (!d) return;
    const jf = d.jurisdiction_and_force || {};
    const gate = d.data_health_gate || {};
    if(d.coverage?.unavailable){
      $("#map-force-drawer").innerHTML=`<div class="drawer-head"><p class="eyebrow">Coverage unavailable</p><h3>${esc(jf.force_name||"Local search")}</h3></div>
       <p>${esc(gate.summary_message||"No usable months for this location.")}</p><p>Missing reports cannot establish that no offences occurred. Try another period or area.</p>
       <div class="drawer-actions"><button type="button" class="btn btn-outline" id="view-health">View data quality →</button>
       ${trendSource(jf,gate)?`<a class="btn btn-outline" href="/?source=${trendSource(jf,gate)}#nations">Open UK trends</a>`:""}</div>`;
      $("#view-health").onclick=()=>setActiveTab("health");
      $("#interrogate-dossier").hidden=true;
      return;
    }
    const sp = d.spatial || {};
    const tp = d.temporal || {};
    const oc = d.outcomes?.summary || {};
    const gateCls = gate.severity === "critical" ? "pill-crimson" : gate.severity === "warning" ? "pill-amber" : "pill-emerald";

    $("#map-force-drawer").innerHTML = `
      <div class="drawer-head">
        <p class="eyebrow">${STATE.activeFixtureId?"Saved example":"Police.uk search"} · ${esc(d.query.category_label || d.query.category)}</p>
        <h3>${esc(STATE.intAnchor?.label || jf.force_name || "UK Location")}</h3>
        <p class="card-sub">${esc(jf.force_name || "Unresolved")} · ${esc(d.query.months?.[0] || "")}–${esc(d.query.target_month || "")}</p>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap">
        <span class="pill ${gateCls}">${d.coverage.included_months.length} of ${d.query.months.length} months available</span>
        <span class="pill pill-navy">${fmtInt(sp.n_total)} incidents</span>
        ${d.neighbourhood?.neighbourhood ? `<span class="pill pill-slate">Beat: ${esc(d.neighbourhood.neighbourhood)}</span>` : ""}
      </div>
      <div class="mini-kpi-grid">
        <div class="mini-kpi">
          <span class="lbl">Monthly count ratio</span>
          <span class="val">${tp.irr != null ? `${tp.irr.toFixed(2)}×` : "—"}</span>
          <span class="det">NB2 CI: ${tp.nb2_ci95 && tp.nb2_ci95[0] != null && tp.nb2_ci95[1] != null ? `[${tp.nb2_ci95[0].toFixed(2)}, ${tp.nb2_ci95[1].toFixed(2)}]` : "—"}</span>
        </div>
        <div class="mini-kpi">
          <span class="lbl">Local No-Suspect</span>
          <span class="val">${fmtPct(oc.no_suspect_rate_pct)}</span>
          <span class="det">Formal: ${fmtPct(oc.formal_rate_pct)} · Open: ${fmtPct(oc.under_investigation_rate_pct)}</span>
        </div>
        <div class="mini-kpi">
          <span class="lbl">Street Concentration</span>
          <span class="val">Gini ${sp.concentration?.gini != null ? sp.concentration.gini.toFixed(2) : "—"}</span>
          <span class="det">Busiest 10% (interpolated) · ${fmtPct(sp.concentration?.lorenz_top_10pct_share_pct)}</span>
        </div>
        <div class="mini-kpi">
          <span class="lbl">Area coverage</span>
          <span class="val">${d.coverage.included_months.length} / ${d.query.months.length}</span>
          <span class="det">Months with verified uploads</span>
        </div>
      </div>
      <p class="card-sub">The map shows up to 350 nearby records with approximate locations. Select a marker to explore proximity. All eligible records enter the analysis.</p>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button type="button" class="btn btn-primary" id="btn-drawer-scroll-dossier">Review patterns ↓</button>
        <button type="button" class="btn btn-outline" id="btn-drawer-foi-quick">${esc(foiTarget(d).short)} →</button>
      </div>
    `;
    $("#btn-drawer-scroll-dossier")?.addEventListener("click", () => {
      $("#interrogate-dossier")?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
    $("#btn-drawer-foi-quick")?.addEventListener("click", () => {
      const target = foiTarget(d);
      jumpToFoi(target.slug, target.campaign);
    });
  }

  function renderDistanceBandsSvg(bands) {
    if (!bands || !bands.length) return `<p class="muted-note">No geolocated incidents.</p>`;
    const W = 460, H = 148, pad = { l: 76, r: 96, t: 10, b: 18 };
    const maxC = Math.max(1, ...bands.map((b) => b.count));
    const pw = W - pad.l - pad.r;
    const rowH = (H - pad.t - pad.b) / bands.length;
    const bars = bands
      .map((b, i) => {
        const y = pad.t + i * rowH;
        const bw = (b.count / maxC) * pw;
        return `<text x="${pad.l - 6}" y="${(y + rowH * 0.65).toFixed(1)}" text-anchor="end" font-size="10.5" fill="#334155">${esc(b.label)}</text>
          <rect x="${pad.l}" y="${(y + 3).toFixed(1)}" width="${Math.max(2, bw).toFixed(1)}" height="${Math.max(8, rowH - 7).toFixed(1)}" rx="2" fill="#1e40af" opacity="0.85"/>
          <text x="${(pad.l + bw + 5).toFixed(1)}" y="${(y + rowH * 0.65).toFixed(1)}" font-size="10" font-weight="700" fill="#0f172a">${fmtInt(b.count)} (${b.share_pct.toFixed(0)}%)</text>`;
      })
      .join("");
    return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Distance bands histogram">${bars}</svg>`;
  }

  function renderTemporalSvg(series, baselineMean) {
    if (!series || !series.length) return `<p class="muted-note">No monthly counts available.</p>`;
    const W = 460, H = 165, pad = { l: 38, r: 14, t: 16, b: 30 };
    const pw = W - pad.l - pad.r, ph = H - pad.t - pad.b;
    const maxV = Math.max(4, baselineMean || 0, ...series.map((s) => s.count || 0)) * 1.15;
    const step = pw / series.length;
    const bw = Math.max(12, step * 0.58);
    const yS = (v) => pad.t + ph * (1 - v / maxV);

    const bars = series
      .map((s, i) => {
        const x = pad.l + i * step + (step - bw) / 2;
        const y = yS(s.count || 0);
        const h = pad.t + ph - y;
        const fill = s.is_missing_upload ? "#fca5a5" : s.is_target ? "#1d4ed8" : "#64748b";
        return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(2, h).toFixed(1)}" rx="2" fill="${fill}">
          <title>${esc(s.month)}: ${fmtInt(s.count)}${s.is_missing_upload ? " (MISSING UPLOAD)" : ""}</title>
        </rect>
        <text x="${(x + bw / 2).toFixed(1)}" y="${(y - 3).toFixed(1)}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#0f172a">${s.is_missing_upload ? "MISS" : s.count}</text>
        <text x="${(x + bw / 2).toFixed(1)}" y="${H - 10}" text-anchor="middle" font-size="9.5" fill="#475569">${esc(s.month.slice(2))}</text>`;
      })
      .join("");

    const meanLine =
      baselineMean != null && baselineMean > 0
        ? `<line x1="${pad.l}" y1="${yS(baselineMean).toFixed(1)}" x2="${W - pad.r}" y2="${yS(baselineMean).toFixed(1)}" stroke="#b45309" stroke-width="1.5" stroke-dasharray="4,3"/>`
        : "";

    return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Monthly crime count trajectory">
      <rect x="${pad.l}" y="${pad.t}" width="${pw}" height="${ph}" fill="#fbfcfd" stroke="#e2e8f0"/>
      ${meanLine}
      ${bars}
    </svg>`;
  }

  function cohortTable(curve) {
    const points=[...(curve?.points||[])].sort((a,b)=>a.cohort_month.localeCompare(b.cohort_month));
    if(!points.length)return '<p class="muted-note">No cohort data available.</p>';
    return `<div class="table-scroll"><table class="data-table"><thead><tr>
      <th>Month</th><th>Reports</th><th>Unknown</th><th>Investigating</th><th>95% Wilson</th></tr></thead>
      <tbody>${points.map(r=>`<tr><td>${esc(r.cohort_month)}</td><td>${fmtInt(r.n_cohort)}</td>
        <td>${fmtInt(r.n_no_outcome_recorded)}</td><td>${fmtPct(r.under_investigation_pct)}</td>
        <td>${fmtPct(r.ci95_low_pct)} – ${fmtPct(r.ci95_high_pct)}</td></tr>`).join("")}</tbody></table></div>
      <p class="muted-note">Each month contains different reports. These are latest published statuses. Unknown statuses count separately. Wilson intervals assume independent reports.</p>`;
  }

  function renderInterrogateDossier() {
    const d = STATE.intDossier;
    const wrap = $("#interrogate-dossier");
    if (!d || !wrap||d.coverage?.unavailable) return;
    wrap.hidden = false;

    const gate = d.data_health_gate || {};
    const jf = d.jurisdiction_and_force || {};
    const ho = d.home_office_benchmark;
    const sp = d.spatial || {};
    const ce = sp.clark_evans || {};
    const conc = sp.concentration || {};
    const tp = d.temporal || {};
    const oc = d.outcomes || {};
    const os = oc.summary || {};
    const bt = oc.benchmark_test;
    const mc = oc.matched_control;
    const pr = d.proximity_sensitivity || {};
    const aor = d.aoristic;
    const voi = d.evidential_voi || {};
    const foiRec = foiTarget(d);
    const notes = gateNotes(gate);

    const gateCls = gate.severity === "critical" ? "gate-critical" : gate.severity === "warning" ? "gate-warn" : "gate-ok";

    // Card 2: Home Office Baseline
    const hoCardHtml = ho
      ? `
        <div class="mini-kpi-grid" style="grid-template-columns:repeat(3,minmax(0,1fr));margin-bottom:8px">
          <div class="mini-kpi"><span class="lbl">Force Charge (O1)</span><span class="val">${fmtPct(ho.charge_pct)}</span><span class="det">${fmtInt(ho.recorded)} recorded</span></div>
          <div class="mini-kpi"><span class="lbl">No Suspect (O18)</span><span class="val">${fmtPct(ho.no_suspect_pct)}</span><span class="det">Pending: ${fmtPct(ho.pending_pct)}</span></div>
          <div class="mini-kpi"><span class="lbl">Victim / Evid. (O14–16)</span><span class="val">${fmtPct(ho.victim_nosupport_pct==null||ho.suspect_id_pct==null?null:ho.victim_nosupport_pct+ho.suspect_id_pct)}</span><span class="det">O14+16 ${fmtPct(ho.victim_nosupport_pct)} · O15 ${fmtPct(ho.suspect_id_pct)}</span></div>
        </div>
        <p class="card-sub"><strong>Mapped Home Office Offence:</strong> ${esc(ho.offence_name)} (${esc(ho.force_name)}, YE ${esc(ho.period)}, QA: ${esc(ho.qa_status)})</p>`
      : `<p class="muted-note">No matched E&amp;W Home Office force benchmark for this jurisdiction/category (${esc(jf.jurisdiction || "Unmatched")}).</p>`;

    // Card 3: Spatial Hotspots
    const hotspotsRows = (sp.top_hotspots || [])
      .slice(0, 5)
      .map(
        (h) => `<tr>
          <td>#${h.rank} ${esc(h.street_name)}</td>
          <td class="num">${(h.distance_km * 1000).toFixed(0)}m</td>
          <td class="num"><strong>${fmtInt(h.count)}</strong> (${fmtPct(h.share_pct)})</td>
          <td class="num">${fmtPct(h.no_suspect_rate_pct)}</td>
        </tr>`
      )
      .join("");

    // Card 5: Outcomes stacked bar + Matched Control
    const bucketBar = (os.buckets || [])
      .map(
        (b) => `<span style="width:${b.share_pct}%;background:${OUTCOME_COLORS[b.bucket] || "#94a3b8"}" title="${esc(b.bucket)}: ${fmtInt(b.count)} (${fmtPct(b.share_pct)})"></span>`
      )
      .join("");

    const mcHtml = mc && mc.no_suspect
      ? `<div class="mini-kpi-grid" style="margin-top:8px">
          <div class="mini-kpi">
            <span class="lbl">No suspect · unadjusted difference</span>
            <span class="val">${fmtSignedPP(mc.no_suspect?.diff_pp, 1)}</span>
            <span class="det">Target ${fmtPct(mc.no_suspect?.target_rate_pct)} vs Other ${fmtPct(mc.no_suspect?.control_rate_pct)} (OR ${mc.no_suspect?.odds_ratio != null ? mc.no_suspect.odds_ratio.toFixed(2) : "—"}, Fisher p=${fmtPVal(mc.no_suspect?.p_value)})</span>
          </div>
          <div class="mini-kpi">
            <span class="lbl">Formal · unadjusted difference</span>
            <span class="val">${fmtSignedPP(mc.formal?.diff_pp, 1)}</span>
            <span class="det">Target ${fmtPct(mc.formal?.target_rate_pct)} vs Other ${fmtPct(mc.formal?.control_rate_pct)} (n_ctrl=${fmtInt(mc.control_n)}, excl. ${fmtInt(mc.excluded_asb_count)} ASB)</span>
          </div>
        </div>`
      : `<p class="muted-note" style="margin-top:8px">A comparison requires other local offence categories in the same months. Anti-social behaviour is excluded.</p>`;

    // Card 6: Proximity Sensitivity Table
    const proxRows = (pr.top_neighbours || [])
      .slice(0, 8)
      .map(
        (n) => `<tr>
          <td><strong>${esc(n.street_name || "Anonymised street")}</strong><br><span class="muted-note">${esc(n.month)} · ${esc(n.outcome_bucket)}</span></td>
          <td class="num">${n.distance_m != null ? `${n.distance_m.toFixed(0)}m` : "—"}</td>
          <td class="num">${n.delta_months}m</td>
          <td class="num"><strong>${esc(n.top5_stability_label)}</strong> ${n.top5_stability_pct==null?"":"("+fmtPct(n.top5_stability_pct,0)+")"}</td>
          <td class="num">#${n.median_rank} [${n.min_rank}–${n.max_rank}]</td>
        </tr>`
      )
      .join("");

    // Card 7: Aoristic + VoI
    const aorHtml = aor && aor.valid === false
      ? `<p class="card-sub" role="alert">The time window could not be used. Set the latest discovery after the earliest occurrence.</p>`
      : aor && aor.shifts?.length
      ? `<div>
          <span class="control-label-static">Overlap with four daily shifts (${aor.duration_hours?.toFixed(1)}h window · Weekend ${fmtPct(aor.weekend_pct)})</span>
          <div class="anatomy-bar-stack" style="margin-top:5px">
            ${aor.shifts
              .map((s, idx) => {
                const cols = ["#1e293b", "#0284c7", "#d97706", "#7c3aed"];
                return `<span style="width:${s.share_pct}%;background:${cols[idx % 4]}" title="${esc(s.label)}: ${fmtPct(s.share_pct)}"></span>`;
              })
              .join("")}
          </div>
          <div class="anatomy-legend-mini">${aor.shifts.map((s) => `<span><strong>${esc(s.label)}:</strong> ${fmtPct(s.share_pct)}</span>`).join("")}</div>
        </div>`
      : `<p class="card-sub">Add an optional time window in the controls above to estimate how it overlaps four daily shifts.</p>`;

    const voiRows = (voi.rankings || [])
      .map(
        (v) => `<div class="voi-row">
          <div><strong>#${v.rank} ${esc(v.name)}</strong><br><span class="muted-note">${esc(v.action_window)}</span></div>
          <div class="voi-bar-track"><div class="voi-bar-fill" style="width:${Math.min(100, v.normalized_score_100 || 0)}%"></div></div>
          <div class="num mono"><strong>${v.scenario_score.toFixed(2)} score</strong><br><span class="muted-note">${v.scenario_score_low.toFixed(2)}–${v.scenario_score_high.toFixed(2)}</span></div>
        </div>`
      )
      .join("");

    wrap.innerHTML = `
      <!-- CARD 1: JURISDICTION & DATA-HEALTH GATE -->
      <div class="gate-banner ${gateCls}">
        <div>
          <p class="section-kicker" style="color:inherit">Police.uk upload coverage</p>
          <h3>${esc(jf.force_name || "Selected area")} · ${esc(GATE_LABELS[gate.status || "OK"] || String(gate.status).toLowerCase().replace(/_/g, " "))}</h3>
          <p>${esc(gate.summary_message || "Police.uk upload coverage verified for queried window.")}</p>
          ${notes.length ? `<ul class="gate-notes">${notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>` : ""}
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <span class="pill pill-slate">${d.query.lat.toFixed(4)}, ${d.query.lng.toFixed(4)}</span>
          ${d.query.postcode ? `<span class="pill pill-navy">${esc(d.query.postcode)}</span>` : ""}
          <span class="pill ${gate.allow_zero_crime_interpretation === false ? "pill-crimson" : notes.length ? "pill-amber" : "pill-emerald"}">
            ${gate.allow_zero_crime_interpretation === false ? "Check missing months" : notes.length ? "Provider caveat" : "Uploads available"}
          </span>
        </div>
      </div>

      <section class="card pattern-review" id="pattern-review" aria-label="Local pattern review"></section>

      <div class="dossier-grid-2">
        <!-- CARD 2: FORCE & NATIONAL HOME OFFICE BASELINE -->
        <article class="card dossier-card">
          <div class="card-head">
            <div>
              <p class="section-kicker">Home Office · force context</p>
              <h3>Outcomes across the force area</h3>
            </div>
          </div>
          ${hoCardHtml}
        </article>

        <!-- CARD 4: TEMPORAL ANOMALY, OVERDISPERSION & POWER -->
        <article class="card dossier-card">
          <div class="card-head">
            <div>
              <p class="section-kicker">Monthly counts</p>
              <h3>Latest month compared with earlier months</h3>
            </div>
            ${tp.power?.small_n_warning ? `<span class="pill pill-amber">Small-n Power Warning</span>` : `<span class="pill pill-emerald">80% MDE: ${tp.power?.min_detectable_irr_80?.toFixed(2) || "—"}×</span>`}
          </div>
          ${renderTemporalSvg(tp.series, tp.baseline_mean)}
          <div class="mini-kpi-grid" style="margin-top:8px">
            <div class="mini-kpi">
              <span class="lbl">Monthly count ratio (${esc(tp.target_month)})</span>
              <span class="val">${tp.irr != null ? `${tp.irr.toFixed(2)}×` : "—"}</span>
              <span class="det">Poisson CI: ${tp.poisson_ci95 && tp.poisson_ci95[0] != null && tp.poisson_ci95[1] != null ? `[${tp.poisson_ci95[0].toFixed(2)}, ${tp.poisson_ci95[1].toFixed(2)}]` : "—"}<br>NB2 CI: <strong>${tp.nb2_ci95 && tp.nb2_ci95[0] != null && tp.nb2_ci95[1] != null ? `[${tp.nb2_ci95[0].toFixed(2)}, ${tp.nb2_ci95[1].toFixed(2)}]` : "—"}</strong></span>
            </div>
            <div class="mini-kpi">
              <span class="lbl">Overdispersion &amp; CUSUM</span>
              <span class="val">φ̂ = ${tp.dispersion_phi != null ? tp.dispersion_phi.toFixed(2) : "—"}</span>
              <span class="det">CUSUM score = ${tp.cusum?.cusum_z != null ? tp.cusum.cusum_z.toFixed(2) : "—"} · Poisson p = ${fmtPVal(tp.poisson_p_value)}</span>
            </div>
          </div>
          <p class="card-sub">Daily rate ratio · ${tp.daily_irr==null?"Unavailable":tp.daily_irr.toFixed(2)+"×"}. ${esc(tp.caveat||"")} A missing month is excluded, even when the other months have data.</p>
          ${tp.power?.warning_message ? `<p class="muted-note" style="margin-top:6px;color:#b45309">${esc(tp.power.warning_message)}</p>` : ""}
        </article>
      </div>

      <div class="dossier-grid-2">
        <!-- CARD 3: SPATIAL POINT-PROCESS & REPEAT-STREET CONCENTRATION -->
        <article class="card dossier-card">
          <div class="card-head">
            <div>
              <p class="section-kicker">Approximate locations</p>
              <h3>Clustering and concentration</h3>
            </div>
          </div>
          <div class="mini-kpi-grid" style="margin-bottom:8px">
            <div class="mini-kpi">
              <span class="lbl">Clark–Evans R (All vs Unique)</span>
              <span class="val">${ce.R != null ? ce.R.toFixed(2) : "—"} / ${ce.unique_snapped_streets_R != null ? ce.unique_snapped_streets_R.toFixed(2) : "—"}</span>
              <span class="det">Zero-dist ties: ${fmtPct(ce.zero_distance_ties_pct)}</span>
            </div>
            <div class="mini-kpi">
              <span class="lbl">Repeat-Street Pareto / Gini</span>
              <span class="val">Gini ${conc.gini != null ? conc.gini.toFixed(2) : "—"}</span>
              <span class="det">${fmtInt(conc.unique_streets)} street points · Busiest 10% (interpolated) · ${fmtPct(conc.lorenz_top_10pct_share_pct)}</span>
            </div>
          </div>
          ${renderDistanceBandsSvg(sp.distance_bands?.filter(b=>b.min_km<d.query.radius_km||b.count))}
          <p class="muted-note" style="margin:6px 0">${esc(ce.discretization_caveat || "")}</p>
          ${hotspotsRows ? `<div class="table-scroll"><table class="data-table"><thead><tr><th>Top Hotspot Snapped Street</th><th class="num">Dist</th><th class="num">Count</th><th class="num">No Suspect</th></tr></thead><tbody>${hotspotsRows}</tbody></table></div>` : ""}
        </article>

        <!-- CARD 5: HYPER-LOCAL OUTCOME ATTRITION, SURVIVAL & MATCHED CONTROL -->
        <article class="card dossier-card">
          <div class="card-head">
            <div>
              <p class="section-kicker">Local outcomes</p>
              <h3>Published status by recording month</h3>
            </div>
          </div>
          <div class="anatomy-bar-stack">${bucketBar}</div>
          <div class="anatomy-legend-mini" style="margin-bottom:8px">
            <span><strong>No suspect:</strong> ${fmtPct(os.no_suspect_rate_pct)}</span>
            <span><strong>Unable to pros.:</strong> ${fmtPct(os.unable_to_prosecute_rate_pct)}</span>
            <span><strong>Open:</strong> ${fmtPct(os.under_investigation_rate_pct)}</span>
            <span><strong>Formal:</strong> ${fmtPct(os.formal_rate_pct)}</span>
          </div>
          <p class="card-sub">${fmtInt(os.n)} eligible records · ${fmtInt(os.unknown_status_count)} unknown statuses. Anti-social behaviour is excluded from outcomes.</p>
          ${bt?`<p class="card-sub"><strong>No suspect identified</strong> · ${fmtPct(bt.observed_rate_pct)} locally, 95% Wilson interval ${fmtPct(bt.ci95_low_pct)} to ${fmtPct(bt.ci95_high_pct)}. ${esc(bt.caveat)}</p>`:""}
          ${os.no_suspect_sensitivity_pct?.[0]!=null?`<p class="card-sub">If none or all of the unknown and open reports end with no suspect, this share ranges from ${fmtPct(os.no_suspect_sensitivity_pct[0])} to ${fmtPct(os.no_suspect_sensitivity_pct[1])}.</p>`:""}
          <h4>Compared with other local categories</h4>
          ${mcHtml}
          ${mc?.month_standardised_no_suspect?.diff_pp!=null?`<p class="card-sub">No-suspect difference after weighting other categories to the same month mix · ${fmtSignedPP(mc.month_standardised_no_suspect.diff_pp)}. Offence and evidence differences remain.</p>`:""}
          <div style="margin-top:10px">
            <span class="control-label-static">Share marked under investigation</span>
            ${cohortTable(oc.survival_curve)}
          </div>
        </article>
      </div>

      <div class="dossier-grid-2">
        <!-- CARD 6: EXPLORATORY PROXIMITY & 18-CONFIG SPECIFICATION CURVE -->
        <article class="card dossier-card">
          <div class="card-head">
            <div>
              <p class="section-kicker">Proximity sensitivity</p>
              <h3>How sensitive are nearby rankings?</h3>
            </div>
          </div>
          <div class="guardrail-strip">${esc(pr.guardrail_notice || "")} ${pr.n_candidates<=5?"With five candidates or fewer a top-five position is automatic.":""}</div>
          <details class="pick-list"><summary>Browse all ${STATE.intRawIncidents.length} rows · the map shows up to 350 markers</summary>
          <p>Grouped by month, category and published place. Several reports may share a point. Selecting a report changes the proximity calculation only.</p>
          <input type="search" id="pick-filter" aria-label="Filter published groups" placeholder="Filter by place or month"><select id="public-picks" aria-label="Published group"></select><select id="pick-rows" aria-label="Choose a report to anchor"></select></details>
          ${
            proxRows
              ? `<div class="table-scroll"><table class="data-table"><thead><tr><th>Nearby Snapped Incident</th><th class="num">Dist</th><th class="num">ΔMo</th><th class="num">Top-5 Stability</th><th class="num">Rank</th></tr></thead><tbody>${proxRows}</tbody></table></div>`
              : `<p class="muted-note">No candidate incidents within the window to rank (e.g. missing upload or zero incidents).</p>`
          }
        </article>

        <!-- CARD 7: AORISTIC, BAYESIAN VOI & ACTIONS -->
        <article class="card dossier-card">
          <div class="card-head">
            <div>
              <p class="section-kicker">Timing and evidence</p>
              <h3>Illustrative evidence scenarios</h3>
            </div>
            <span class="pill pill-navy">Bottleneck: ${esc((voi.dominant_force_bottleneck || "mixed").replace(/_/g, " "))}</span>
          </div>
          ${aorHtml}
          <div style="margin-top:10px">${voiRows}</div>
          <p class="muted-note" style="margin-top:6px">${esc(voi.guardrail_notice || "")}</p>
          <div class="dossier-actions">
            <button type="button" class="btn btn-primary" id="btn-dos-foi">
              ${esc(foiRec.label)} →
            </button>
            <button type="button" class="btn btn-outline" id="btn-dos-md">↓ Markdown report</button>
            <button type="button" class="btn btn-outline" id="btn-dos-json">↓ JSON report</button>
            <button type="button" class="btn btn-outline" id="btn-dos-print">Print / PDF</button>
            <button type="button" class="btn btn-outline" id="btn-dos-link">Copy safe link</button>
          </div>
        </article>
      </div>
    `;

    const picks = $("#public-picks");
    if (picks) {
      const groups = new Map();
      for (const raw of STATE.intRawIncidents) {
        const title = [raw.month,raw.category,raw.street_name||raw.location?.street?.name||"Place unavailable"].join(" · ");
        if(!groups.has(title))groups.set(title,[]);
        groups.get(title).push(raw);
      }
      const browse=()=> {
        const options=[new Option("Choose a published group","")];
        groups.forEach((rows,k)=>{if(k.toLowerCase().includes($("#pick-filter").value.toLowerCase()))options.push(new Option(k+" · "+rows.length+" rows",k))});
        picks.replaceChildren(...options);
        $("#pick-rows").replaceChildren();
      };
      $("#pick-filter").oninput=browse;
      picks.onchange=()=>{
        const rows=groups.get(picks.value)||[];
        $("#pick-rows").replaceChildren(new Option("Choose a record",""),...rows.map((r,i)=>new Option("Report "+(i+1)+" · "+(r.id??r.persistent_id?.slice(0,10)??"no identifier"),i)));
        $("#pick-rows").onchange=ev=>{if(ev.target.value!=="")reanchorOnIncident(rows[Number(ev.target.value)])};
      };
      browse();
    }
    const panel = $("#pattern-review");
    try {
      STATE.review ??= window.PatternReview.create({
        dossier:d, incidents:STATE.intRawIncidents, snapshot:!!STATE.activeFixtureId,
        health:STATE.localHealth, historical:STATE.data.historical,
        getHistorical: async () => {
          return loadBundle("historical");
        },
        boundaries:STATE.data.boundaries, download:downloadBlob,
        onUpdate: review => { STATE.intDossier.pattern_review=review; },
      });
      STATE.review.mount(panel);
    } catch (error) {
      panel.textContent="Pattern review unavailable. "+error.message;
      console.error(error);
    }
    $("#btn-dos-foi")?.addEventListener("click", () => {
      jumpToFoi(foiRec.slug, foiRec.campaign);
    });
    function approveFullExport(){
      return STATE.activeFixtureId || window.confirm("This local export includes precise coordinates, dates, times and public identifiers. Keep it private. Continue?");
    }
    $("#btn-dos-md")?.addEventListener("click", () => {
      if(!approveFullExport())return;
      const md = window.UKCrimeInterrogator.dossierToMarkdown(STATE.intDossier) +
        (d.pattern_review ? "\n\n"+window.PatternReview.brief(d.pattern_review) : "");
      downloadBlob(md, `uk-crime-dossier-${d.query.category}-${d.query.target_month}.md`, "text/markdown");
    });
    $("#btn-dos-json")?.addEventListener("click", () => {
      if(!approveFullExport())return;
      downloadBlob(JSON.stringify(STATE.intDossier, null, 2), `uk-crime-dossier-${d.query.category}-${d.query.target_month}.json`, "application/json");
    });
    $("#btn-dos-print")?.addEventListener("click", () => {if(approveFullExport())window.print()});
    $("#btn-dos-link")?.addEventListener("click", async () => {
      const u = new URL(window.location.href);
      u.search="";u.hash = "#map";
      u.searchParams.set("mode", "interrogate");
      if (STATE.activeFixtureId) {
        u.searchParams.set("fx", STATE.activeFixtureId);
      }
      try {
        await navigator.clipboard.writeText(u.toString());
        $("#btn-dos-link").textContent = "Link copied ✓";
        setTimeout(() => { $("#btn-dos-link").textContent = "Copy safe link"; }, 1800);
      } catch (_e) {
        window.prompt("Copy this link. Private locations are omitted.",u.toString());
      }
    });
  }

  function downloadBlob(content, filename, mime) {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function jumpToFoi(wdtkSlug, campaignId) {
    if (campaignId) STATE.selectedCampaignId = campaignId;
    if (wdtkSlug) STATE.selectedAuthSlug = wdtkSlug;
    STATE.preferAuthority = Boolean(wdtkSlug && !campaignId);
    STATE.authSearch = $("#inp-auth-search").value = "";
    STATE.authJurisdiction = $("#sel-auth-jurisdiction").value = "all";
    const q = new URLSearchParams();
    if (campaignId) q.set("campaign", campaignId);
    if (wdtkSlug) q.set("authority", wdtkSlug);
    if (rendered.has("foi")) renderFoiTab();
    setActiveTab("foi", true, q).then(() => {
      if (STATE.activeTab === "foi" && (campaignId || wdtkSlug)) $("#foi-preview-card")?.scrollIntoView({ behavior: "smooth", block: "start" });
      else window.scrollTo(0, 0);
    });
  }

  /* ===================================================================== */
  /* TAB 2: ALL-OFFENCE NATIONAL OUTCOMES EXPLORER (28 CATEGORIES)         */
  /* ===================================================================== */
  function getActiveOutcomeRows() {
    return unpackAllCrimeRows(STATE.period, STATE.offence, STATE.metric);
  }

  function keepFocus(draw) {
    const el = document.activeElement;
    const host = el?.closest?.("[id]");
    let sel = null;
    if (el && host && host !== el && el.closest(".tab-panel")) {
      const attr = ["data-oid", "data-force", "data-camp", "data-tier", "data-slug"].find((a) => el.hasAttribute(a));
      const row = el.closest("tr[data-force]");
      if (attr) sel = `[${attr}="${CSS.escape(el.getAttribute(attr))}"]`;
      else if (row) sel = `tr[data-force="${CSS.escape(row.dataset.force)}"] button`;
    }
    draw();
    if (sel && !el.isConnected) document.getElementById(host.id)?.querySelector(sel)?.focus({ preventScroll: true });
  }

  function renderOutcomesTab() {
    rendered.add("outcomes");
    keepFocus(drawOutcomesTab);
  }
  function drawOutcomesTab() {
    syncLink();
    const rows = getActiveOutcomeRows();
    const tax = getTaxonomyById(STATE.offence);
    const caveats = (tax?.caveats || []).join(" ");
    $("#offence-caveat-strip").innerHTML = `<strong>${esc(displayOffence(tax))} (${esc(STATE.period)}):</strong> ${esc(caveats || "Compare raw recorded, assigned-only, and closed cohorts alongside pending bounds and MSF peers.")}`;

    if (!rows.length) {
      $("#funnel-svg-wrap").innerHTML = `<p class="muted-note">No rows loaded for this selection.</p>`;
      $("#bar-svg-wrap").innerHTML = "";
      $("#outcomes-tbody").innerHTML = "";
      return;
    }

    if (!rows.some((r) => r.force === STATE.selectedForce)) {
      STATE.selectedForce = "Metropolitan Police";
    }
    if ($("#sel-force")) $("#sel-force").value = STATE.selectedForce;

    renderNationalAnatomySvg();
    renderFunnelPlot(rows);
    renderAnomalyBarChart(rows);
    renderForceInspector(rows);
    renderOutcomesTable(rows);
  }

  function renderNationalAnatomySvg() {
    const wrap = $("#anatomy-svg-wrap");
    const list = (STATE.data.allCrime?.national_anatomy || []).filter(
      (a) => !a.is_composite || a.id === "all_recorded_crime" || a.id === "indictable_serious_composite"
    );
    if (!wrap || !list.length) return;

    // Show 14 highest-impact / diverse offences cleanly sorted by charge rate
    const picks = [
      "all_recorded_crime",
      "indictable_serious_composite",
      "homicide",
      "possession_of_weapons",
      "shoplifting",
      "trafficking_of_drugs",
      "violence_with_injury",
      "violence_without_injury",
      "robbery_personal",
      "home_burglary",
      "stalking_and_harassment",
      "rape",
      "vehicle_offences",
      "theft_from_person",
    ];
    if(!picks.includes(STATE.offence))picks.push(STATE.offence);
    const items = picks.map(id=>STATE.data.allCrime.national_anatomy.find(x=>x.id===id)).filter(Boolean);
    const W = 980, rowH = 22, pad = { l: 215, r: 95, t: 10, b: 18 };
    const H = pad.t + pad.b + items.length * rowH;
    const pw = W - pad.l - pad.r;

    const bars = items
      .map((a, i) => {
        const y = pad.t + i * rowH;
        const active = a.id === STATE.offence;
        const segs = [
          { w: a.chg, c: "#087c77", n: "Charge or summons" },
          { w: a.oocd, c: "#4fa6ac", n: "Out-of-court disposal" },
          { w: a.va, c: "#9972b2", n: "No victim support" },
          { w: a.sid, c: "#cd9354", n: "Evidence difficulties" },
          { w: a.ns, c: "#395b89", n: "No suspect identified" },
          { w: a.oth, c: "#abb4c6", n: "Other outcomes" },
          { w: a.pend, c: "#9fc6d5", n: "Pending" },
        ];
        let xCur = pad.l;
        const rects = segs
          .map((s) => {
            const sw = (Math.max(0, s.w || 0) / 100) * pw;
            const out = `<rect x="${xCur.toFixed(1)}" y="${(y + 3).toFixed(1)}" width="${sw.toFixed(1)}" height="14" fill="${s.c}"><title>${esc(displayOffence(a))} — ${s.n}: ${s.w}%</title></rect>`;
            xCur += sw;
            return out;
          })
          .join("");
        return `<g class="anat-row" role="button" tabindex="0" data-oid="${esc(a.id)}" aria-pressed="${active}" aria-label="${esc(displayOffence(a))}: ${a.chg.toFixed(1)}% charged or summonsed" style="cursor:pointer">
          <text x="${pad.l - 8}" y="${(y + 13.5).toFixed(1)}" text-anchor="end" font-size="11" font-weight="${active ? 800 : 600}" fill="${active ? "#1d4ed8" : "#1e293b"}">${esc(a.id==="indictable_serious_composite"?"Selected serious offences":a.name.length > 32 ? a.name.slice(0, 31) + "…" : a.name)}</text>
          ${rects}
          ${active ? `<rect x="${pad.l}" y="${(y + 3).toFixed(1)}" width="${pw}" height="14" fill="none" stroke="#0f172a" stroke-width="1.8"/>` : ""}
          <text x="${pad.l + pw + 7}" y="${(y + 13.5).toFixed(1)}" font-size="10.5" font-weight="700" fill="#334155">${a.chg.toFixed(1)}% charged</text>
        </g>`;
      })
      .join("");

    wrap.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="group" aria-label="Outcome shares across major offence groups">${bars}</svg>`;
    $$("#anatomy-svg-wrap .anat-row").forEach((g) => {
      g.addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();g.dispatchEvent(new MouseEvent("click"));}});
      g.addEventListener("click", () => {
        STATE.offence = g.dataset.oid;
        $("#sel-offence").value = STATE.offence;
        renderOutcomesTab();
      });
    });
  }

  function renderFunnelPlot(rows) {
    const clean = rows.filter((r) => r.qa_ok && r.recorded > 0 && r.raw_pct !== null);
    if (!clean.length) {
      $("#funnel-svg-wrap").textContent="No comparable observations.";
      $("#funnel-title").textContent="Rates by volume";$("#funnel-sub").textContent=STATE.period;
      return;
    }

    const useShrunken = STATE.view === "shrunken";
    if(useShrunken&&!clean.some(r=>r.shrunken_pct!=null)){
      $("#funnel-svg-wrap").innerHTML='<p>Fewer than five outcomes across the comparison panel. Select recorded rates to view the counts.</p>';
      $("#funnel-title").textContent="Smoothed estimates withheld";$("#funnel-sub").textContent=STATE.period;
      return;
    }
    const yKey = useShrunken ? "shrunken_pct" : "raw_pct";
    const vals = clean.map((r) => r[yKey]).filter(Number.isFinite);
    const totalN = clean.reduce((a, r) => a + r.recorded, 0);
    const totalObs = clean.reduce((a, r) => a + (r.recorded * r.raw_pct) / 100, 0);
    const pBar = totalN > 0 ? totalObs / totalN : 0.1;
    const pBarPct = pBar * 100;

    const minY = Math.max(0, Math.floor((Math.min(...vals, pBarPct) - 6) / 5) * 5);
    const maxY = Math.min(100, Math.ceil((Math.max(...vals, pBarPct) + 6) / 5) * 5);
    const maxN = Math.max(...clean.map((r) => r.recorded), 100);
    const minN = Math.max(1, Math.min(...clean.map((r) => r.recorded)));

    const W = 620, H = 310, pad = { l: 48, r: 22, t: 18, b: 38 };
    const pw = W - pad.l - pad.r, ph = H - pad.t - pad.b;

    const logMin = Math.log10(minN);
    const logMax = Math.log10(maxN * 1.15);
    const xScale = (n) => pad.l + ((Math.log10(Math.max(n, minN)) - logMin) / Math.max(0.01, logMax - logMin)) * pw;
    const yScale = (pct) => pad.t + (1 - (pct - minY) / Math.max(1, maxY - minY)) * ph;

    const steps = 60, c95Hi = [], c95Lo = [], c99Hi = [], c99Lo = [];
    for (let i = 0; i <= steps; i++) {
      const n = Math.pow(10, logMin + (i / steps) * (logMax - logMin));
      // Score limits avoid negative probabilities for rare outcomes.
      const score=(z,sign)=>100*(pBar+z*z/(2*n)+sign*z*Math.sqrt((pBar*(1-pBar)+z*z/(4*n))/n))/(1+z*z/n);
      const x = xScale(n);
      c95Hi.push(`${x.toFixed(1)},${yScale(Math.min(maxY, score(1.96,+1))).toFixed(1)}`);
      c95Lo.push(`${x.toFixed(1)},${yScale(Math.max(minY, score(1.96,-1))).toFixed(1)}`);
      c99Hi.push(`${x.toFixed(1)},${yScale(Math.min(maxY, score(3.09,+1))).toFixed(1)}`);
      c99Lo.push(`${x.toFixed(1)},${yScale(Math.max(minY, score(3.09,-1))).toFixed(1)}`);
    }

    const yTicks = [];
    const yStep = maxY - minY <= 30 ? 5 : 10;
    for (let v = minY; v <= maxY; v += yStep) yTicks.push(v);

    const xTicks = [10, 50, 100, 250, 500, 1000, 2500, 5000, 10000, 25000, 50000, 100000, 250000, 500000].filter(
      (v) => v >= minN * 0.8 && v <= maxN * 1.15
    );

    const dots = clean.filter(r=>r[yKey]!=null)
      .map((r) => {
        const yv = r[yKey] !== null ? r[yKey] : r.raw_pct;
        const cx = xScale(r.recorded);
        const cy = yScale(yv);
        const cls = r.force === STATE.selectedForce ? "selected" : r.direction;
        const fill = cls === "selected" ? "#1d4ed8" : cls === "worst" ? "#b91c1c" : cls === "best" ? "#087c77" : "#64748b";
        const rad = cls === "selected" ? 6.5 : cls === "worst" || cls === "best" ? 5 : 3.8;
        const stroke = cls === "selected" ? "#0f172a" : "#ffffff";
        return `<g class="funnel-dot" data-force="${esc(r.force)}" style="cursor:pointer">
          <circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${rad}" fill="${fill}" stroke="${stroke}" stroke-width="${cls === "selected" ? 2 : 1}">
            <title>${esc(r.force)}: ${fmtPct(yv)} (n=${fmtInt(r.recorded)}, exp=${fmtPct(r.expected_pct)})</title>
          </circle>
        </g>`;
      })
      .join("");

    const toLabel = [];
    const sel = clean.find((r) => r.force === STATE.selectedForce);
    if (sel&&sel[yKey]!=null) toLabel.push(sel);
    const sortedByY = [...clean].filter((r) => r.force !== STATE.selectedForce&&r[yKey]!=null).sort((a, b) => (b[yKey] ?? 0) - (a[yKey] ?? 0));
    if (sortedByY[0]) toLabel.push(sortedByY[0]);
    if (sortedByY[sortedByY.length - 1]) toLabel.push(sortedByY[sortedByY.length - 1]);

    const placed = [];
    const labels = toLabel
      .map((r) => {
        const yv = r[yKey] !== null ? r[yKey] : r.raw_pct;
        const cx = xScale(r.recorded);
        let cy = yScale(yv) + 3.5;
        let anchor = cx > W - 165 ? "end" : "start";
        for (const p of placed) {
          if (Math.abs(cx - p.x) < 150 && Math.abs(cy - p.y) < 15) {
            if (anchor === "start" && cx > pad.l + 150) anchor = "end";
            else cy = cy <= p.y ? p.y - 15 : p.y + 15;
          }
        }
        cy = Math.max(pad.t + 12, Math.min(H - pad.b - 6, cy));
        placed.push({ x: cx, y: cy });
        const dx = anchor === "end" ? -9 : 9;
        return `<text x="${(cx + dx).toFixed(1)}" y="${cy.toFixed(1)}" text-anchor="${anchor}" font-size="10.5" font-weight="700" fill="#0f172a">${esc(r.force)} (${yv.toFixed(1)}%)</text>`;
      })
      .join("");

    const tax = getTaxonomyById(STATE.offence);
    $("#funnel-title").textContent = `${useShrunken ? "Smoothed rates by volume" : "Recorded rates by volume"} · ${displayOffence(tax)}`;
    $("#funnel-sub").textContent = `${clean.length} eligible forces (${STATE.period}) · Pooled ${pBarPct.toFixed(1)}% · ${METRIC_META[STATE.metric]?.label || STATE.metric}`;

    $("#funnel-sub").textContent+=useShrunken?" · Point estimates only":" · 95% and 99.8% Wilson reference bands around the pooled rate. Flags use a separate adjusted model.";
    $("#funnel-svg-wrap").innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Funnel plot across forces">
        <rect x="${pad.l}" y="${pad.t}" width="${pw}" height="${ph}" fill="#fbfcfd" stroke="#e2e8f0"/>
        ${yTicks.map((t) => `<line x1="${pad.l}" y1="${yScale(t).toFixed(1)}" x2="${W - pad.r}" y2="${yScale(t).toFixed(1)}" stroke="#e2e8f0"/><text x="${pad.l - 7}" y="${(yScale(t) + 3.5).toFixed(1)}" text-anchor="end" font-size="10.5" fill="#64748b">${t}%</text>`).join("")}
        ${xTicks.map((t) => `<line x1="${xScale(t).toFixed(1)}" y1="${pad.t}" x2="${xScale(t).toFixed(1)}" y2="${H - pad.b}" stroke="#f1f5f9"/><text x="${xScale(t).toFixed(1)}" y="${H - pad.b + 14}" text-anchor="middle" font-size="10" fill="#64748b">${t >= 1000 ? `${t / 1000}k` : t}</text>`).join("")}
        <line x1="${pad.l}" y1="${yScale(pBarPct).toFixed(1)}" x2="${W - pad.r}" y2="${yScale(pBarPct).toFixed(1)}" stroke="#16324f" stroke-width="1.5" stroke-dasharray="5,3"/>
        ${useShrunken?"":`        <polyline points="${c95Hi.join(" ")}" fill="none" stroke="#abb4c6" stroke-width="1.2" stroke-dasharray="4,3"/>
        <polyline points="${c95Lo.join(" ")}" fill="none" stroke="#abb4c6" stroke-width="1.2" stroke-dasharray="4,3"/>
        <polyline points="${c99Hi.join(" ")}" fill="none" stroke="#9fc6d5" stroke-width="1.1" stroke-dasharray="2,3"/>
        <polyline points="${c99Lo.join(" ")}" fill="none" stroke="#9fc6d5" stroke-width="1.1" stroke-dasharray="2,3"/>
`}
        ${dots}
        ${labels}
        <text x="${pad.l + pw / 2}" y="${H - 6}" text-anchor="middle" font-size="11" font-weight="600" fill="#475569">Recorded offences in the period (log scale)</text>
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
    const clean = rows.filter((r) => r.qa_ok && r.gap_pp !== null);
    $("#bar-title").textContent = "Gap against the comparison group";
    $("#bar-sub").textContent = STATE.period;
    if (!clean.length) {
      $("#bar-svg-wrap").innerHTML = `<p class="muted-note">No comparative benchmark available for this selection.</p>`;
      return;
    }

    const useMsf = STATE.view === "msf";
    const usePending = STATE.view === "pending";
    const gapField = useMsf ? "msf_gap_pp" : "gap_pp";
    const valid = clean.filter((r) => r[gapField] !== null && r[gapField] !== undefined);
    if (!valid.length) {
      $("#bar-svg-wrap").innerHTML = `<p class="muted-note">No similar-force comparison available.</p>`;
      return;
    }

    const sorted = [...valid].sort((a, b) => b[gapField] - a[gapField]);
    const pick = [];
    const seen = new Set();
    [...sorted.slice(0, 6), ...sorted.slice(-5)].forEach((r) => {
      if (!seen.has(r.force)) { seen.add(r.force); pick.push(r); }
    });
    const sel = valid.find((r) => r.force === STATE.selectedForce);
    if (sel && !seen.has(sel.force)) pick.splice(6, 0, sel);

    const allVals = [];
    pick.forEach((r) => {
      allVals.push(r[gapField]);
      if (usePending && r.pending_min_pp !== null && r.pending_max_pp !== null) {
        allVals.push(r.pending_min_pp, r.pending_max_pp);
      }
    });
    const maxAbs = Math.max(5, ...allVals.map((v) => Math.abs(v))) * 1.14;

    const W = 620, rowH = 22, pad = { l: 156, r: 62, t: 16, b: 34 };
    const H = pad.t + pad.b + pick.length * rowH;
    const pw = W - pad.l - pad.r;
    const xScale = (v) => pad.l + ((v + maxAbs) / (2 * maxAbs)) * pw;
    const x0 = xScale(0);

    const isCharge = STATE.metric === "charge";
    $("#bar-title").textContent = useMsf ? "Widest gaps against similar forces" : usePending ? "Widest gaps with pending bounds" : "Widest case-mix gaps";
    $("#bar-sub").textContent = isCharge
      ? "Positive values indicate higher charge rates than the comparison group."
      : "Positive values indicate a higher share of this outcome than the comparison group.";

    const bars = pick
      .map((r, i) => {
        const y = pad.t + i * rowH;
        const v = r[gapField];
        const bx = v >= 0 ? x0 : xScale(v);
        const bw = Math.max(1.5, Math.abs(xScale(v) - x0));
        const isWorse = isCharge ? v < 0 : v > 0;
        const fill = r.force === STATE.selectedForce ? "#1d4ed8" : isWorse ? "#dc2626" : "#059669";

        let whisker = "";
        if (usePending && r.pending_min_pp !== null && r.pending_max_pp !== null) {
          whisker = `<line x1="${xScale(r.pending_min_pp).toFixed(1)}" y1="${(y + 10).toFixed(1)}" x2="${xScale(r.pending_max_pp).toFixed(1)}" y2="${(y + 10).toFixed(1)}" stroke="#0f172a" stroke-width="1.6"/>`;
        }
        const labelX = v >= 0 ? xScale(v) + 5 : xScale(v) - 5;
        const anchor = v >= 0 ? "start" : "end";
        return `<g class="bar-row" data-force="${esc(r.force)}" style="cursor:pointer">
          <text x="${pad.l - 8}" y="${(y + 14).toFixed(1)}" text-anchor="end" font-size="11" font-weight="${r.force === STATE.selectedForce ? 800 : 600}" fill="${r.force === STATE.selectedForce ? "#1d4ed8" : "#1e293b"}">${esc(r.force)}</text>
          <rect x="${bx.toFixed(1)}" y="${(y + 4).toFixed(1)}" width="${bw.toFixed(1)}" height="12" rx="2" fill="${fill}" opacity="0.86"/>
          ${whisker}
          <text x="${labelX.toFixed(1)}" y="${(y + 13.5).toFixed(1)}" text-anchor="${anchor}" font-size="10.5" font-weight="700" fill="#334155">${fmtSignedPP(v, 1)}</text>
        </g>`;
      })
      .join("");

    const ticks = [-Math.round(maxAbs * 0.7), 0, Math.round(maxAbs * 0.7)];
    $("#bar-svg-wrap").innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Diverging bar chart of force gaps">
        ${ticks.map((t) => `<line x1="${xScale(t).toFixed(1)}" y1="${pad.t}" x2="${xScale(t).toFixed(1)}" y2="${H - pad.b}" stroke="${t === 0 ? "#0f172a" : "#e2e8f0"}" stroke-width="${t === 0 ? 1.5 : 1}"/><text x="${xScale(t).toFixed(1)}" y="${H - pad.b + 14}" text-anchor="middle" font-size="10.5" fill="#64748b">${t > 0 ? `+${t}` : t} pp</text>`).join("")}
        ${bars}
        <text x="${pad.l + pw / 2}" y="${H - 5}" text-anchor="middle" font-size="10.5" font-weight="600" fill="#475569">Gap against the comparison group (percentage points)</text>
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
    const tax = getTaxonomyById(STATE.offence);
    const meta = METRIC_META[STATE.metric] || METRIC_META.charge;
    const dataFor=(area,period=STATE.period)=>getCounts(area,period,STATE.offence,false);
    window.ChartReading.mount("read-outcomes",{
      area:r.force,period:STATE.period,offence:displayOffence(tax),metric:STATE.metric,
      raw:dataFor(r.force),ref:dataFor(NATIONAL),i:BUCKETS.findIndex(([id])=>id===STATE.metric),
      prior:STATE.period==="June 2026"?dataFor(r.force,"June 2025"):null,
      model:r,view:STATE.view,value:r.raw_pct,group:tax.id});
    const qaNote = r.recorded<20 ? '<span class="pill pill-amber">Below 20 · rates withheld</span>' : !r.qa_ok
      ? `<span class="pill pill-amber">QA Flag: ${esc(r.qa)}</span>`
      : r.persistent_2yr
      ? `<span class="pill">Flagged · two years</span>`
      : `<span class="pill">QA: OK</span>`;

    const peerText = r.msf_peers.length
      ? `Similar forces (${r.msf_peers.length}): ${r.msf_peers.join(", ")}`
      : "No Home Office similar-force group";

    const pcStr = r.suppress_pc
      ? "Suppressed [u1]"
      : r.rate_per_100k != null
      ? `${Number(r.rate_per_100k.toFixed(1)).toLocaleString("en-GB")} per 100,000`
      : "—";

    $("#force-inspector").innerHTML = `
      <div class="card-head" style="margin-bottom:10px">
        <div>
          <p class="eyebrow">${esc(displayOffence(tax))} · ${esc(STATE.period)} · ${esc(meta.label)}</p>
          <h3>${esc(r.force)} <span>(${fmtInt(r.recorded)} recorded · ${esc(pcStr)})</span></h3>
          <p class="adjusted">${esc(peerText)}</p>
          <p class="adjusted">Multiple comparisons · ${r.family_q==null?"Insufficient data for screening":"BY-adjusted q "+(r.family_q<0.0001?"&lt;0.0001":r.family_q.toFixed(4))}
          ${r.fallback_n?" · Broader comparison used for "+fmtInt(r.fallback_n)+" records":""} · <a style="color:inherit" href="/about/#estimates">How to read this</a></p>
          <p class="adjusted inspector-links"><a href="/?${esc(new URLSearchParams({force:r.force,offence:STATE.offence,metric:STATE.metric,year:STATE.period}).toString())}#map">Show on map</a> · <a href="/dossier/?force=${encodeURIComponent(forceSlug(r.force))}">Force dossier</a> · <a href="/?force=${encodeURIComponent(forceSlug(r.force))}#justice">Severity and justice</a></p>
        </div>
        <div>${qaNote}</div>
      </div>
      <div class="inspector-grid">
        <div class="ins-stat">
          <span class="lbl">Recorded rate</span>
          <span class="val">${fmtPct(r.raw_pct)}</span>
          <span class="det">Assigned: <strong>${fmtPct(r.assigned_pct)}</strong> · Closed: <strong>${fmtPct(r.closed_pct)}</strong></span>
        </div>
        <div class="ins-stat">
          <span class="lbl">Smoothed estimate</span>
          <span class="val">${fmtPct(r.shrunken_pct)}</span>
          <span class="det">95% interval: ${r.cri_low != null ? `[${fmtPct(r.cri_low)}, ${fmtPct(r.cri_high)}]` : "—"}</span>
        </div>
        <div class="ins-stat">
          <span class="lbl">Case-mix gap</span>
          <span class="val">${fmtSignedPP(r.gap_pp)}</span>
          <span class="det">Case-mix expectation: <strong>${fmtPct(r.expected_pct)}</strong></span>
        </div>
        <div class="ins-stat">
          <span class="lbl">Similar-force gap</span>
          <span class="val">${fmtSignedPP(r.msf_gap_pp)}</span>
          <span class="det">Similar forces: <strong>${fmtPct(r.msf_expected_pct)}</strong></span>
        </div>
        <div class="ins-stat">
          <span class="lbl">Pending and bounds</span>
          <span class="val">${fmtPct(r.pending_pct)}</span>
          <span class="det">Bounds: <strong>${r.pending_min_pp != null && r.pending_max_pp != null ? `[${fmtSignedPP(r.pending_min_pp)}, ${fmtSignedPP(r.pending_max_pp)}]` : r.pending_min_pp != null ? `min ${fmtSignedPP(r.pending_min_pp)}` : "—"}</strong></span>
        </div>
      </div>
    `;
  }

  function renderOutcomesTable(rows) {
    const q = STATE.forceSearch.trim().toLowerCase();
    const filtered = rows.filter((r) => !q || r.force.toLowerCase().includes(q));
    const key = STATE.sortKey;
    const dir = STATE.sortDir === "asc" ? 1 : -1;

    filtered.sort((a, b) => {
      if (key === "force") return dir * a.force.localeCompare(b.force);
      if (key === "status") return dir * (a.flag - b.flag);
      if(a[key]==null||b[key]==null)return Number(a[key]==null)-Number(b[key]==null);
      const va=Number(a[key]),vb=Number(b[key]);
      return dir * (va - vb);
    });

    $("#table-summary-meta").textContent = `Showing ${filtered.length} of ${rows.length} forces`;
    const isCharge = STATE.metric === "charge";

    const html = filtered
      .map((r) => {
        const rowCls = [
          "clickable",
          r.force === STATE.selectedForce ? "is-selected" : "",
          !r.qa_ok ? "is-qa" : "",
        ].filter(Boolean).join(" ");

        const msfCls = r.msf_gap_pp === null ? "" : (isCharge ? r.msf_gap_pp > 0 : r.msf_gap_pp < 0) ? "num-pos" : "num-neg";
        let badge = `<span class="pill pill-slate">${r.family_q==null?"Unscreened":r.family_q<.05?"Pending sensitive":"No flag"}</span>`;
        if (!r.qa_ok) badge = `<span class="pill pill-amber">QA withheld</span>`;
        else if(r.recorded<20) badge=`<span class="pill pill-slate">Below 20</span>`;
        else if (r.flag === 1) badge = `<span class="pill pill-crimson">2-year flag</span>`;
        else if (r.flag === 2) badge = `<span class="pill pill-emerald">2-year flag</span>`;
        else if (r.flag === 3) badge = `<span class="pill pill-amber">1-year flag</span>`;
        else if (r.flag === 4) badge = `<span class="pill pill-emerald">1-year flag</span>`;

        const boundsText =
          r.pending_min_pp !== null && r.pending_max_pp !== null
            ? `[${fmtSignedPP(r.pending_min_pp, 1)}, ${fmtSignedPP(r.pending_max_pp, 1)}]`
            : r.pending_min_pp !== null
            ? `min ${fmtSignedPP(r.pending_min_pp, 1)}`
            : "—";

        const shrunkText =
          r.shrunken_pct !== null
            ? `${fmtPct(r.shrunken_pct)}${r.cri_low != null ? ` <span class="muted-note">(${r.cri_low.toFixed(1)}–${r.cri_high.toFixed(1)})</span>` : ""}`
            : "—";

        const pcText = r.suppress_pc
          ? `<span class="muted-note">[u1]</span>`
          : r.rate_per_100k != null
          ? fmtInt(Math.round(r.rate_per_100k))
          : "—";

        return `<tr class="${rowCls}" data-force="${esc(r.force)}">
          <td><button type="button" class="row-button">${esc(r.force)}</button></td>
          <td class="num">${fmtInt(r.recorded)}</td>
          <td class="num">${pcText}</td>
          <td class="num">${fmtPct(r.pending_pct)}</td>
          <td class="num"><strong>${fmtPct(r.raw_pct)}</strong></td>
          <td class="num">${shrunkText}</td>
          <td class="num">${fmtPct(r.expected_pct)}</td>
          <td class="num ${msfCls}">${fmtSignedPP(r.msf_gap_pp)}</td>
          <td class="num mono">${boundsText}</td>
          <td class="num">${r.family_q==null?"—":r.family_q<.0001?"&lt;0.0001":r.family_q.toFixed(4)}</td>
          <td>${badge}</td>
        </tr>`;
      })
      .join("");

    $$("#outcomes-table th[data-sort]").forEach((th) =>
      th.setAttribute("aria-sort", th.dataset.sort === key ? (dir === 1 ? "ascending" : "descending") : "none")
    );
    $("#outcomes-tbody").innerHTML = html || '<tr><td colspan="11">No force matches this search.</td></tr>';
    $$("#outcomes-tbody tr[data-force]").forEach((tr) => {
      tr.addEventListener("click", () => {
        STATE.selectedForce = tr.dataset.force;
        renderOutcomesTab();
      });
    });
  }

  /* ===================================================================== */
  /* TAB 3: DATA QUALITY & MISSING-UPLOADS MONITOR                         */
  /* ===================================================================== */
  function fmtStamp(value) {
    const d = new Date(value);
    return Number.isNaN(d.getTime()) ? String(value) :
      d.toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "UTC" }) + " UTC";
  }
  function monthRange(last, count) {
    if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(last || "")) return [];
    const [y, m] = last.split("-").map(Number);
    return Array.from({ length: count }, (_, i) => new Date(Date.UTC(y, m - count + i, 1)).toISOString().slice(0, 7));
  }

  async function refreshHealth() {
    const el = $("#service-health");
    if (!STATE.daily && !STATE.dailyLoading) loadDaily();
    try {
      const h = await fetchJson("/v1/health");
      const police = h.sources?.find((s) => s.source_id === "police_uk_street_dates");
      const feeds = h.sources?.filter((s) => s.source_id.startsWith("wdtk")) || [];
      const daily = h.daily_summary;
      const info = [];
      if (h.last_probe_at) info.push("Last automated feed check " + fmtStamp(h.last_probe_at) + ".");
      if (police) info.push(`Police.uk · ${police.state}${police.latest_period ? " · " + police.latest_period : ""}${police.missing_force_count != null ? " · " + police.missing_force_count + " missing uploads" : ""}.`);
      if (feeds.length) info.push("WhatDoTheyKnow · " + feeds.map((s) => s.state).join(", ") + ".");
      if (daily?.wdtk?.status === "ok") info.push(`${daily.wdtk.responses} responses in the latest daily feed check.`);
      if (daily?.home_office?.status === "ok" && daily.home_office.review_required) info.push("A newer Home Office release needs review.");
      else if (daily?.home_office?.status === "ok") info.push("The Home Office release shown here is current.");
      else if (daily?.home_office) info.push("The daily Home Office check was unavailable.");
      el.textContent = info.join(" ") || "Awaiting the first automated feed check.";
    } catch {
      el.textContent = "Automated feed status unavailable locally. The reviewed snapshot below is active.";
    }
  }

  function loadDaily() {
    return STATE.dailyLoading ??= fetchDaily().finally(() => { STATE.dailyLoading=null; });
  }
  async function fetchDaily() {
    const note = $("#daily-note"), toggle = $("#use-daily");
    try {
      const timeout = AbortSignal.timeout(6500);
      const base = "https://raw.githubusercontent.com/postrv/uk-crime-observatory/public-data/";
      const [summary, matrix] = await Promise.all(["latest.json", "police_uk_matrix.json"].map((n) => fetchJson(base + n, timeout)));
      const x = summary.police_uk, orig = STATE.data.health.police_uk;
      const date = Date.parse(matrix.checked_at);
      if (summary.checked_at !== matrix.checked_at || !Number.isFinite(date) ||
          Date.now() - date > 48 * 3600000 || date < Date.parse(orig.checked_at) ||
          date > Date.now() + 600000 || x?.status !== "ok" || matrix.months?.length !== 24 ||
          matrix.months[23] !== x.latest_month || x.providers !== orig.force_rows.length ||
          matrix.months.join() !== monthRange(x.latest_month,24).join()) throw Error("stale");
      const labels = { A: "available", B: "backfilled_late", C: "available_with_caveat", M: "missing" };
      let missing = 0, late = 0;
      const rows = orig.force_rows.map((row) => {
        const seq = matrix.by_provider[row.id];
        if (typeof seq !== "string" || !/^[ABCM]{24}$/.test(seq)) throw Error("invalid");
        const missed = seq.split("M").length - 1, backfilled = seq.split("B").length - 1;
        missing += missed; late += backfilled;
        return { ...row, missing_count: missed, backfilled_count: backfilled, initial_gap_count: missed + backfilled,
          has_caveat: seq.includes("C"),
          known_issues: seq.includes("C") ? (row.known_issues?.length ? row.known_issues : [`${row.name} carries an active Police.uk known-issue caveat.`]) : [],
          by_month: Object.fromEntries(matrix.months.map((m, i) => [m, { s: labels[seq[i]] }])) };
      });
      STATE.daily = { ...orig, checked_at: matrix.checked_at, latest_month: x.latest_month, reporting_lag_days: x.lag_days,
        total_initial_gaps: missing + late, total_missing_force_months: missing, total_backfilled_late: late,
        completeness_pct: 100 * (1 - missing / (24 * rows.length)), force_rows: rows, months: matrix.months };
      toggle.disabled = false; toggle.checked = true;
      const months=$("#int-month"), current=months.value;
      if(!Array.from(months.options).some(o=>o.value===x.latest_month) && matrix.months.every(m=>/^\d{4}-\d{2}$/.test(m))){
        months.replaceChildren(...[...matrix.months].reverse().map(m=>new Option(m,m)));
        if((STATE.intDossier||current!==orig.latest_month)&&matrix.months.includes(current))months.value=current;
      }
      note.textContent = "Daily check " + fmtStamp(matrix.checked_at);
      if (rendered.has("health")) renderHealthTab();
    } catch {
      note.textContent = "Showing the reviewed release snapshot.";
    }
  }

  function renderHealthTab() {
    const h = STATE.data.health;
    if (!h) return;
    const p = ($("#use-daily").checked && STATE.daily) || h.police_uk || {};
    $("#health-kpis").innerHTML = `
      <article class="kpi-card"><span class="kpi-label">Latest Police.uk Month</span><strong class="kpi-val">${esc(p.latest_month || "—")}</strong><span class="kpi-sub">Reporting lag: ${esc(p.reporting_lag_days != null ? `${p.reporting_lag_days} days` : "—")}</span></article>
      <article class="kpi-card"><span class="kpi-label">Street-Crime Gaps (24m)</span><strong class="kpi-val" style="color:var(--crimson)">${fmtInt(p.total_initial_gaps)} initial</strong><span class="kpi-sub">${fmtInt(p.total_missing_force_months)} still missing · ${fmtInt(p.total_backfilled_late)} backfilled late</span></article>
      <article class="kpi-card"><span class="kpi-label">Stop &amp; Search Gaps (E&amp;W)</span><strong class="kpi-val" style="color:var(--amber)">${fmtInt(p.stop_search_missing)} / 1,032</strong><span class="kpi-sub">${fmtInt(p.stop_search_latest_missing)} / 43 missing in ${esc(h.police_uk.latest_month)}</span></article>
      <article class="kpi-card"><span class="kpi-label">Overall Street Completeness</span><strong class="kpi-val">${fmtPct(p.completeness_pct, 2)}</strong><span class="kpi-sub">${fmtInt((p.force_rows || []).length)} providers · Court blackout ${fmtInt(p.court_blackout_months)}m</span></article>
    `;

    $("#matrix-audit-stamp").textContent = p.checked_at ? `Snapshot taken ${fmtStamp(p.checked_at)}` : "";
    const months = p.months || [];
    const matrixRows = (p.force_rows || []).filter((r) => !STATE.gapsOnly || r.initial_gap_count > 0 || r.has_caveat);
    const thead = `<tr><th class="force-col">Police Provider (${matrixRows.length})</th>${months.map((m) => `<th>${esc(m.slice(2))}</th>`).join("")}<th>Miss</th><th>Late</th></tr>`;
    const tbody = matrixRows
      .map((r) => {
        const cells = months
          .map((m) => {
            const cell = (r.by_month && r.by_month[m]) || { s: "missing" };
            const st = typeof cell === "object" ? cell.s : cell ? "available" : "missing";
            if (st === "available") return `<td class="cell-ok" title="${esc(r.name)} ${esc(m)}: Uploaded">✓</td>`;
            if (st === "available_with_caveat") return `<td class="cell-caveat" title="${esc(r.name)} ${esc(m)}: Uploaded with Police.uk caveat">!</td>`;
            if (st === "backfilled_late") return `<td class="cell-late" title="${esc(r.name)} ${esc(m)}: Backfilled late">◷</td>`;
            return `<td class="cell-miss" title="${esc(r.name)} ${esc(m)}: STILL MISSING">✕</td>`;
          })
          .join("");
        const issues = (r.known_issues || []).join(" ");
        return `<tr><td class="force-col"${issues ? ` title="${esc(issues)}"` : ""}>${esc(r.name)}</td>${cells}<td class="${r.missing_count > 0 ? "num-neg" : "num-pos"}">${r.missing_count}</td><td class="${r.backfilled_count > 0 ? "num-neu" : "muted-note"}">${r.backfilled_count}</td></tr>`;
      })
      .join("");
    $("#police-matrix-wrap").innerHTML = `<table class="gap-matrix"><thead>${thead}</thead><tbody>${tbody}</tbody></table>`;

    $("#ho-qa-list").innerHTML = (h.home_office_qa || [])
      .map((q) => `<div class="qa-item"><h4>${esc(q.title)} <span class="pill pill-amber">${esc(q.tag)}</span></h4><p>${esc(q.detail)}</p></div>`)
      .join("");

    $("#nations-comparability").innerHTML = (h.four_nations || [])
      .map((n) => {
        const pCls = n.comparability === "exact" ? "pill-emerald" : n.comparability === "partial" ? "pill-amber" : "pill-crimson";
        return `<div class="nation-card"><div class="nation-top"><strong>${esc(n.jurisdiction)}</strong><span class="pill ${pCls}">${esc(n.comparability)}</span></div><p>${esc(n.summary)}</p></div>`;
      })
      .join("");

    const sources = h.sources || [];
    $("#sources-count").textContent = String(sources.length);
    const modSel = $("#sel-source-module");
    if (modSel && modSel.options.length <= 1) {
      Array.from(new Set(sources.map((s) => s.module).filter(Boolean))).sort().forEach((m) => {
        const opt = document.createElement("option");
        opt.value = m; opt.textContent = m.replace(/_/g, " ");
        modSel.appendChild(opt);
      });
    }
    const filteredSources = sources.filter((s) => STATE.sourceModule === "all" || s.module === STATE.sourceModule);
    $("#sources-tbody").innerHTML = filteredSources
      .map((s) => {
        const compCls = s.comparability_tag === "exact" ? "pill-emerald" : s.comparability_tag === "partial" ? "pill-amber" : "pill-crimson";
        const okStatus = String(s.http_verified_status || "").startsWith("2");
        const status = s.http_verified_status == null
          ? `<span class="pill pill-slate">Not recorded</span>`
          : `<span class="pill ${okStatus ? "pill-emerald" : "pill-amber"}">HTTP ${esc(s.http_verified_status)}</span>`;
        const lag = s.typical_lag_days == null ? "Lag not recorded" : `Lag: ${esc(s.typical_lag_days)} ${s.typical_lag_days === 1 ? "day" : "days"}`;
        return `<tr>
          <td><a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer"><strong>${esc(s.name)}</strong></a><br><span class="muted-note">${esc(s.licence)}</span></td>
          <td>${esc(String(s.module || "").replace(/_/g, " "))}</td>
          <td>${esc(s.jurisdiction)}</td>
          <td><span class="pill ${compCls}">${esc(s.comparability_tag)}</span></td>
          <td>${esc(s.cadence || "Not recorded")}<br><span class="muted-note">${lag}</span></td>
          <td>${status}</td>
          <td>${esc(s.known_blind_spots)}</td>
        </tr>`;
      })
      .join("");
  }

  /* ===================================================================== */
  /* TAB 4: CITIZEN FOI CAMPAIGN LAUNCHER (10 CAMPAIGNS / 375 LINKS)       */
  /* ===================================================================== */
  function renderFoiTab() {
    keepFocus(drawFoiTab);
  }
  function drawFoiTab() {
    const f = STATE.data.foi;
    if (!f || !f.campaigns || !f.campaigns.length) return;
    if (!f.campaigns.some((c) => c.id === STATE.selectedCampaignId)) {
      STATE.selectedCampaignId = f.campaigns[0].id;
    }
    // Arriving for one authority: open a topic that covers it.
    if (STATE.preferAuthority) {
      const own = (f.links || []).filter((l) => l.authority_slug === STATE.selectedAuthSlug);
      if (own.length && !own.some((l) => l.campaign_id === STATE.selectedCampaignId)) STATE.selectedCampaignId = own[0].campaign_id;
      STATE.preferAuthority = false;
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
        STATE.authSearch = $("#inp-auth-search").value = "";
        STATE.authJurisdiction = $("#sel-auth-jurisdiction").value = "all";
        renderFoiTab();
        list.scrollTop = 0;
      });
    });

    const camp = f.campaigns.find((c) => c.id === STATE.selectedCampaignId) || f.campaigns[0];
    const campLinks = (f.links || []).filter((l) => l.campaign_id === camp.id);
    const search = STATE.authSearch.trim().toLowerCase();
    const filteredAuths = campLinks.filter((l) => {
      const okJ = STATE.authJurisdiction === "all" || l.jurisdiction === STATE.authJurisdiction;
      const okQ = !search || l.authority_name.toLowerCase().includes(search) || l.authority_slug.toLowerCase().includes(search);
      return okJ && okQ;
    });

    if (!filteredAuths.some((a) => a.authority_slug === STATE.selectedAuthSlug)) {
      const met = filteredAuths.find((a) => a.authority_slug === "the_met");
      STATE.selectedAuthSlug = met ? met.authority_slug : filteredAuths[0] ? filteredAuths[0].authority_slug : "";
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
      .join("") || '<p class="muted-note">No authority matches this filter.</p>';

    $$("#foi-authority-list .auth-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        STATE.selectedAuthSlug = btn.dataset.slug;
        renderFoiPreview(camp, campLinks);
        $$("#foi-authority-list .auth-btn").forEach((b) => {
          b.classList.toggle("is-active", b.dataset.slug === STATE.selectedAuthSlug);
          b.setAttribute("aria-pressed", String(b.dataset.slug === STATE.selectedAuthSlug));
        });
      });
    });
    list.scrollTop = y;
    renderFoiPreview(camp, filteredAuths);
  }

  function renderFoiPreview(camp, campLinks) {
    const linkObj = campLinks.find((l) => l.authority_slug === STATE.selectedAuthSlug);
    if (STATE.activeTab === "foi") syncLink();
    $("#foi-preview-card").hidden = !linkObj;
    if (!linkObj) return;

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
    statBadge.className = `pill ${linkObj.statutory_regime.includes("FOISA") ? "pill-emerald" : "pill-navy"}`;
    $("#foi-claim-box").classList.toggle("is-claimed", Boolean(existing) || !STATE.claims);
    const status = $("#foi-claim-status");
    if (!STATE.claims) status.textContent = STATE.claimsChecked
      ? "Shared reservations are unavailable right now. Check previous requests on WhatDoTheyKnow before submitting."
      : "Checking shared reservations…";
    else if (locked) status.textContent = (mine ? "Reserved in this browser until " : "Another visitor has reserved this until ") + new Date(existing.expires_at).toLocaleString("en-GB") + ".";
    else if (existing) status.textContent = "A request is already on file for this topic and authority.";
    else status.textContent = "No shared reservation found. Check previous requests before reserving.";
    if (STATE.claims && !STATE.canConfirm && (!existing || (mine && locked))) {
      status.textContent += " WhatDoTheyKnow is currently blocking automated checks, so a published request cannot be linked here and the reservation ends at expiry.";
    }

    btn.textContent = mine && locked ? "Release reservation" : "Reserve for 72 hours";
    btn.disabled = STATE.pendingAction || !STATE.claims || Boolean(busy);
    btn.hidden = Boolean(busy);
    $("#foi-confirm").hidden = !(mine && locked) || !STATE.canConfirm;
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
        exBanner.innerHTML = matchingExempt
          .map((n) => `<strong>Statutory Exemption (${esc(n.official_name)}):</strong> ${esc(n.reason)} Lawful routing: ${esc((n.alternative_routes || []).join(" · "))}.`)
          .join("<br>");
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
    $("#btn-wdtk-launch").href = linkObj.wdtk_url;
    $("#btn-wdtk-precheck").href = linkObj.precheck_url || `https://www.whatdotheyknow.com/body/${encodeURIComponent(linkObj.authority_slug)}`;

    const safeguards = (camp.section12_safeguards || []).map((s) => `<li>${esc(s)}</li>`).join("");
    const cols = (camp.expected_schema || []).map((c) => `<code>${esc(c)}</code>`).join(" ");
    $("#foi-safeguards-body").innerHTML = `<ul class="bullet-tight">${safeguards}</ul><p style="margin:6px 0 0"><strong>Columns requested:</strong> ${cols}</p>`;

    const playbooks = {
      Cost: "Ask which part requires the most work and narrow the time period or request an existing table.",
      "Already published": "Ask for the exact dataset, release and table.",
      "Other grounds": "Review the reason and appeal instructions in the response. Check deadlines with the ICO / OSIC.",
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
      const { claims, confirmation_available } = await fetchJson("/v1/foi/claims");
      if (id !== claimSequence) return;
      STATE.canConfirm = confirmation_available !== false;
      STATE.claims = Object.fromEntries(claims.map((c) => [`${c.campaign_id}::${c.authority_slug}`, c]));
    } catch {
      if (id !== claimSequence) return;
      STATE.claims = null;
    }
    STATE.claimsChecked = true;
    renderFoiTab();
  }

  async function handleClaimToggle(event) {
    event.preventDefault();
    const creatingLink = event.type === "submit";
    const campaign_id = STATE.selectedCampaignId;
    const authority_slug = STATE.selectedAuthSlug;
    const key = `${campaign_id}::${authority_slug}`;
    if (!STATE.claims || !authority_slug || STATE.pendingAction) return;
    const existing = STATE.claims[key];
    const local = STATE.localClaims[key];
    if (existing && (existing.status !== "locked" || local?.id !== existing.claim_id)) return;
    if (creatingLink && !existing) return;
    const body = existing ? { claim_id: existing.claim_id } : { campaign_id, authority_slug };
    if (creatingLink) body.wdtk_request_url = $("#published-request").value.trim();
    const headers = { "Content-Type": "application/json" };
    if (existing) headers["X-Claim-Token"] = local.token;
    STATE.pendingAction = true;
    STATE.claimError = null;
    claimSequence++;
    renderFoiTab();
    try {
      const resp = await fetch("/v1/foi/claims", {
        method: !existing ? "POST" : creatingLink ? "PATCH" : "DELETE",
        headers,
        body: JSON.stringify(body),
      });
      const result = await resp.json().catch(() => null);
      if (!resp.ok) throw new Error(result?.error?.message || "Unable to update this reservation.");
      if (existing) {
        if (result?.status !== (creatingLink ? "submitted" : "released")) throw new Error("Could not confirm this update.");
        delete STATE.localClaims[key];
      } else {
        if (!result?.claim_id || !result.claim_token || !result.expires_at) throw new Error("Could not confirm this reservation.");
        STATE.localClaims[key] = { id: result.claim_id, token: result.claim_token, expires_at: result.expires_at };
      }
      saveLocalClaims();
    } catch (e) {
      STATE.claimError = { key, text: e.message };
    } finally {
      STATE.pendingAction = false;
      await refreshClaims();
    }
  }

  /* ===================================================================== */
  /* TAB 5: NATIONAL RESEARCH REGISTER & PREDICTIONS (v0.2.0 + v0.1.0)     */
  /* ===================================================================== */
  function renderPredictionRows(predObj, tbodySel, hashSel, label) {
    if (!predObj) return;
    const hEl = $(hashSel);
    if (hEl) {
      hEl.textContent = `${label} SHA-256: ${(predObj.chain_root_sha256 || "—").slice(0, 24)}…`;
      hEl.title = predObj.chain_root_sha256 || "";
    }
    const tb = $(tbodySel);
    if (tb) {
      tb.innerHTML = (predObj.items || [])
        .map(
          (p) => `<tr>
            <td class="mono"><strong>${esc(p.id)}</strong>${p.id==="PRED-2026-05"?"<br>Scoring on hold · conflicting year labels":""}</td>
            <td>${esc(p.target_release)}<br><span class="muted-note">${esc(p.metric)}</span></td>
            <td><strong>${esc(p.statement)}</strong><br><span class="muted-note">${esc(p.quantitative_bound)}</span></td>
            <td>${esc(p.falsification_rule)}</td>
            <td class="mono" title="${esc(p.entry_sha256)}">${esc((p.entry_sha256 || "").slice(0, 16))}…</td>
          </tr>`
        )
        .join("");
    }
  }

  function renderScreenResults() {
    const signals=[];
    for(const t of STATE.data.allCrime.taxonomy){
      for(const metric of ["charge","no_suspect","victim_attrition","evidential_suspect_id"]){
        for(const row of unpackAllCrimeRows("June 2026",t.id,metric)){
          if(row.family_q!=null&&row.family_q<.05)signals.push({t,metric,row});
        }
      }
    }
    signals.sort((a,b)=>a.row.family_q-b.row.family_q||a.row.force.localeCompare(b.row.force));
    $("#screen-results").innerHTML=signals.map(({t,metric,row:r})=>{
      const query=new URLSearchParams({force:r.force,offence:t.id,metric,year:"June 2026",view:"pending"});
      const stable=r.persistent_2yr?"Same direction both years":r.pending_min_pp>0||r.pending_max_pp<0?"Same direction this year":"Could reverse";
      return `<tr><td>${esc(r.force)}</td><td><a href="?${esc(query.toString())}#outcomes">${esc(displayOffence(t))}</a></td>
        <td>${esc(METRIC_META[metric].label)}</td><td class="num">${fmtSignedPP(r.shrunk_gap_pp,2)}</td>
        <td class="num">${fmtSignedPP(r.pending_min_pp)} to ${fmtSignedPP(r.pending_max_pp)}</td>
        <td class="num">${r.family_q.toFixed(4)}</td><td>${stable}</td></tr>`;
    }).join("");
  }
  function renderAccountabilityTab() {
    const acc = STATE.data.accountability;
    if (!acc) return;
    $("#macro-context-grid").innerHTML = (acc.macro_cards || [])
      .map(
        (m) => `<article class="macro-card">
          <div class="macro-mod">${esc(String(m.module || "").replace(/_/g, " "))} · ${esc(m.jurisdiction)}</div>
          <div class="macro-metric">${esc(m.headline_value)}</div>
          <h4 class="macro-title">${esc(m.title)}</h4>
          <p class="macro-caveat">${esc(m.caveat)} <a href="${esc(m.source_url)}" target="_blank" rel="noopener noreferrer">Source ↗</a></p>
        </article>`
      )
      .join("");

    $("#accountability-tbody").innerHTML = (acc.register || [])
      .map((e) => {
        const stCls =
          e.status === "Positive Benchmark" || e.status === "Resolved"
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

    renderPredictionRows(acc.predictions_v2, "#predictions-v2-tbody", "#pred-v2-root-hash", "v0.2.0 Root");
    renderPredictionRows(acc.predictions, "#predictions-tbody", "#pred-root-hash", "v0.1.0 Root");
  }

  /* ===================================================================== */
  /* TAB 6: RUNNING COSTS & CIRCUIT BREAKERS                               */
  /* ===================================================================== */
  function renderArchitectureTab() {
    keepFocus(drawArchitectureTab);
  }
  function drawArchitectureTab() {
    const cost = STATE.data.cost;
    if (!cost || !cost.tiers || !cost.tiers.length) return;
    if (!cost.tiers.some((t) => t.id === STATE.selectedTierId)) {
      const rec = cost.tiers.find((t) => t.recommended) || cost.tiers[0];
      STATE.selectedTierId = rec.id;
    }

    $("#tier-selector").innerHTML = cost.tiers
      .map((t) => {
        const active = t.id === STATE.selectedTierId ? "is-active" : "";
        return `<button type="button" class="tier-card ${active}" data-tier="${esc(t.id)}" role="radio" aria-checked="${active ? "true" : "false"}">
          <div class="tier-head">
            <span class="tier-name">${esc(t.short_name || t.name)}</span>
            <span class="tier-price">£${Number(t.total_gbp_monthly).toFixed(2)}/mo</span>
          </div>
          <p class="tier-desc">${esc(t.summary)}</p>
        </button>`;
      })
      .join("");

    $$("#tier-selector .tier-card").forEach((btn) => {
      btn.addEventListener("click", () => {
        STATE.selectedTierId = btn.dataset.tier;
        renderArchitectureTab();
      });
    });

    const tier = cost.tiers.find((t) => t.id === STATE.selectedTierId) || cost.tiers[0];
    $("#cost-table-title").textContent = `${tier.short_name || tier.name} · monthly estimate`;
    $("#cost-table-sub").textContent = [cost.fx_note, cost.verified_date && `Prices checked ${cost.verified_date}`].filter(Boolean).join(" · ");
    $("#cost-total-badge").textContent = `£${Number(tier.total_gbp_monthly).toFixed(2)} / mo ($${Number(tier.total_usd_monthly).toFixed(2)})`;

    $("#cost-tbody").innerHTML = (tier.items || [])
      .map(
        (it) => `<tr>
          <td><strong>${esc(it.component)}</strong>${it.notes ? `<br><span class="muted-note">${esc(it.notes)}</span>` : ""}</td>
          <td>${esc(it.provider.split(" (")[0])}</td>
          <td class="num">$${Number(it.usd_monthly).toFixed(2)}</td>
          <td class="num"><strong>£${Number(it.gbp_monthly).toFixed(2)}</strong></td>
        </tr>`
      )
      .join("");

    const cbBody = $("#circuit-breakers-tbody");
    if (cbBody) {
      cbBody.innerHTML = (cost.circuit_breakers || [])
        .map(
          (cb) => `<tr>
            <td><strong>${esc(cb.layer)}</strong></td>
            <td>${esc(cb.mechanism)}</td>
            <td class="mono">${esc(cb.threshold_tier1)}</td>
            <td class="mono">${esc(cb.threshold_tier2)}</td>
            <td>${esc(cb.graceful_degradation)}</td>
          </tr>`
        )
        .join("");
    }
    updateBudget();
  }

  function updateBudget() {
    const tier = STATE.data.cost?.tiers.find((t) => t.id === STATE.selectedTierId);
    if (!tier) return;
    const field = $("#extra-cost");
    const total = Math.round((Number(tier.total_gbp_monthly) + Number(field.value)) * 100);
    const result = $("#cost-compare-bar");
    if (!field.validity.valid || !Number.isFinite(total)) {
      result.textContent = "Enter a non-negative amount in pounds and pence.";
      return;
    }
    result.innerHTML = `<strong>£${(total / 100).toFixed(2)} per month</strong><p>£${((12 * total) / 100).toFixed(2)} annually · ${total === 10000 ? "At the £100 target" : "£" + (Math.abs(10000 - total) / 100).toFixed(2) + (total > 10000 ? " over" : " under") + " the £100 monthly target"}</p>`;
  }

  /* ===================================================================== */
  /* BOOTSTRAP & EVENT WIRING                                              */
  /* ===================================================================== */
  function populateSelectors() {
    const ac = STATE.data.allCrime;
    const forces = ac?.forces || [];

    populateGroupedOffenceSelect($("#map-offence"), STATE.mapOffence);
    populateGroupedOffenceSelect($("#sel-offence"), STATE.offence);

    const forceOpts = forces.map((f) => `<option value="${esc(f)}">${esc(f)}</option>`).join("");
    const other=STATE.data.boundaries.features.map(f=>f.properties).filter(f=>f.jurisdiction!=="England & Wales");
    $("#map-force-jump").innerHTML = "<option>England and Wales</option>"+forceOpts+'<optgroup label="Separate series">'+other.map(p=>'<option value="'+esc(p.force_name)+'">'+esc(p.jurisdiction)+'</option>').join("")+'</optgroup>';
    $("#map-force-jump").value = STATE.mapSelectedForce;
    $("#sel-force").innerHTML = forceOpts;
    $("#sel-force").value = STATE.selectedForce;

    const months = [...(STATE.data.health?.police_uk?.months || ["2026-10"])].reverse();
    $("#int-month").innerHTML = months.map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join("");
    $("#int-month").value = months[0];

    $("#badge-vintage").textContent = ac?.meta?.release_label || "Home Office 22 Oct 2026";
    $("#footer-build-meta").textContent = `${RELEASE} · Outcomes compiled ${ac?.meta?.built_at || "2026-12-27"} · ${ac.meta.n_models} models`;
  }

  function bindNavigation() {
    const tabs = $$(".nav-tab");
    tabs.forEach((btn) => {
      btn.setAttribute("aria-controls", "panel-" + btn.dataset.tab);
      btn.addEventListener("click", () => setActiveTab(btn.dataset.tab));
      btn.addEventListener("pointerenter", () => loadModule(btn.dataset.tab).catch(() => {}), { once: true });
      btn.addEventListener("keydown", (e) => {
        const i = tabs.indexOf(btn);
        const idx = { ArrowLeft: (i + tabs.length - 1) % tabs.length, ArrowRight: (i + 1) % tabs.length, Home: 0, End: tabs.length - 1 }[e.key];
        if (idx == null) return;
        e.preventDefault();
        tabs[idx].focus();
        // Arrow keys move through tabs without filling the history.
        setActiveTab(tabs[idx].dataset.tab, false);
        history.replaceState(null, "", location.pathname + "#" + STATE.activeTab);
        syncLink();
      });
    });
    $(".skip-link")?.addEventListener("click", (e) => {
      e.preventDefault();
      $("#main-content").focus();
    });
    document.addEventListener("click", (e) => {
      if (e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      const a = e.target.closest?.("a[href]");
      if (!a || a.target || a.hasAttribute("download") || a.closest(".brand, .skip-link")) return;
      const href = a.getAttribute("href");
      if (!/^(\/|\?)[^/]*#|^#[a-z]+$/.test(href)) return;
      if (navigate(a.href)) e.preventDefault();
    });
    // replaceState never fires these events, so only real navigation arrives here.
    const restore = () => {
      const q = new URLSearchParams(location.search);
      const tab = q.get("mode") === "interrogate" ? "map" : location.hash.slice(1) || "map";
      if (!TABS.includes(tab)) return;
      if (STATE.initialized) {
        if (tab === "map") applyMapLink(q);
        if (tab === "outcomes" && q.size) { applyControls("outcomes", q); if (rendered.has("outcomes")) renderOutcomesTab(); }
        if (tab === "foi" && q.size) {
          STATE.selectedCampaignId = q.get("campaign") || STATE.selectedCampaignId;
          STATE.selectedAuthSlug = q.get("authority") || STATE.selectedAuthSlug;
          if (rendered.has("foi")) renderFoiTab();
        }
      }
      setActiveTab(tab, false, q);
    };
    window.addEventListener("popstate", restore);
    window.addEventListener("hashchange", () => { if (location.hash.slice(1) !== STATE.activeTab) restore(); });
    window.CommandPalette?.init({ onNavigate: navigate });
  }

  function bindEvents() {
    // Tab 1 Map controls
    $("#btn-mode-choropleth").addEventListener("click", () => setMapMode("choropleth"));
    $("#btn-mode-interrogate").addEventListener("click", () => openLocal());
    $("#btn-mode-interrogate").addEventListener("pointerenter", () => prepareLocal().catch(() => {}), { once: true });
    $("#map-offence").addEventListener("change", (e) => {
      STATE.mapOffence = e.target.value; if(STATE.code)return setCode(null);
      renderChoroplethLayer();
      renderForceScorecardDrawer(STATE.mapSelectedForce);
    });
    $("#map-metric").addEventListener("change", (e) => {
      STATE.mapMetric = e.target.value;
      renderChoroplethLayer();
      renderForceScorecardDrawer(STATE.mapSelectedForce);
    });
    $("#map-period").addEventListener("change", (e) => {
      STATE.mapPeriod = e.target.value;
      renderChoroplethLayer();
      renderForceScorecardDrawer(STATE.mapSelectedForce);
    });
    $("#map-force-jump").addEventListener("change", (e) => {
      selectArea(e.target.value);
      const f=STATE.data.boundaries.features.find(x=>x.properties.force_name===STATE.mapSelectedForce);
      if(!f)resetMap();
      else if(f.properties.jurisdiction!=="England & Wales"||!LEAFLET_MAP.getBounds().contains(f.properties.centroid) || LEAFLET_MAP.getZoom()>8)
        LEAFLET_MAP.fitBounds(L.geoJSON(f).getBounds(),{padding:[35,35],maxZoom:10});
    });
    $("#map-link").onclick=async()=>{
      syncLink();
      try {await navigator.clipboard.writeText(location.href);
        $("#map-link span").textContent="Copied";
        setTimeout(()=>$("#map-link span").textContent="Share",1500);
      }catch {window.prompt("Copy this map link",location.href);}
    };

    $("#chk-map-rings").addEventListener("change", (e) => {
      STATE.showRings = e.target.checked;
      renderInterrogateMapOverlays();
    });
    $("#chk-map-hotspots").addEventListener("change", (e) => {
      STATE.showHotspots = e.target.checked;
      renderInterrogateMapOverlays();
    });

    $("#btn-int-go").addEventListener("click", async () => {
      const raw = $("#int-postcode").value.trim();
      if (!raw) return;
      const prog = $("#map-progress");
      prog.hidden = false;
      STATE.intAbort?.abort();
      const lookup=STATE.intAbort=new AbortController();
      prog.textContent = `Looking up postcode "${raw}"…`;
      try {
        const geo = await window.UKCrimeInterrogator.lookupPostcode(raw,{signal:lookup.signal});
        if(lookup.signal.aborted)return;
        if(!geo.ok)throw Error(geo.error||"Postcode unavailable");
        await runLiveInterrogationAt(geo.lat, geo.lng, geo.postcode);
      } catch (err) {
        if(lookup.signal.aborted)return;
        prog.textContent = `Postcode lookup failed: ${err.message}`;
      }
    });
    $("#int-postcode").addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); $("#btn-int-go").click(); }
    });
    $("#btn-int-run").addEventListener("click", () => {
      if($("#int-postcode").value.trim())$("#btn-int-go").click();
      else if(STATE.intPoint)runLiveInterrogationAt(STATE.intPoint.lat,STATE.intPoint.lng);
      else {$("#map-progress").hidden=false;$("#map-progress").textContent="Enter a postcode or select a point on the map.";}
    });
    $("#btn-int-clear-window").addEventListener("click", () => {
      $("#int-start").value = "";
      $("#int-end").value = "";
      clearLocal();renderInterrogateWelcomeDrawer();syncLink();
    });
    for(const id of ["int-start","int-end","int-postcode","int-month","int-window","int-category","int-radius"]){
      $("#"+id).addEventListener("input",()=>{
        if(id==="int-postcode")STATE.intPoint=null;
        if(STATE.intDossier || STATE.intAbort){
          clearLocal();renderInterrogateWelcomeDrawer();syncLink();
          if(id!=="int-postcode"&&(STATE.intPoint||$("#int-postcode").value.trim())){
            $("#map-progress").hidden=false;
            $("#map-progress").textContent="Filters changed. Select Search area to update the results.";
          }
        }
      });
    }

    // Tab 2 Outcomes controls
    $("#sel-force").addEventListener("change", (e) => { STATE.selectedForce = e.target.value; renderOutcomesTab(); });
    $("#sel-offence").addEventListener("change", (e) => { STATE.offence = e.target.value; renderOutcomesTab(); });
    $("#sel-metric").addEventListener("change", (e) => { STATE.metric = e.target.value; renderOutcomesTab(); });
    $("#sel-view").addEventListener("change", (e) => { STATE.view = e.target.value; renderOutcomesTab(); });
    $("#sel-period").addEventListener("change", (e) => { STATE.period = e.target.value; renderOutcomesTab(); });
    $("#inp-force-search").addEventListener("input", (e) => { STATE.forceSearch = e.target.value; renderOutcomesTable(getActiveOutcomeRows()); });

    $$("#outcomes-table thead th[data-sort]").forEach((th) => {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = th.textContent;
      th.replaceChildren(button);
      th.addEventListener("click", () => {
        const k = th.dataset.sort;
        if (STATE.sortKey === k) STATE.sortDir = STATE.sortDir === "desc" ? "asc" : "desc";
        else { STATE.sortKey = k; STATE.sortDir = k === "force" ? "asc" : "desc"; }
        renderOutcomesTable(getActiveOutcomeRows());
      });
    });

    // Tab 3 Health
    $("#use-daily").addEventListener("change", renderHealthTab);
    $("#chk-gaps-only").addEventListener("change", (e) => { STATE.gapsOnly = e.target.checked; renderHealthTab(); });
    $("#sel-source-module").addEventListener("change", (e) => { STATE.sourceModule = e.target.value; renderHealthTab(); });

    // Tab 4 FOI
    $("#inp-auth-search").addEventListener("input", (e) => { STATE.authSearch = e.target.value; renderFoiTab(); });
    $("#sel-auth-jurisdiction").addEventListener("change", (e) => { STATE.authJurisdiction = e.target.value; renderFoiTab(); });
    $("#btn-claim-slot").addEventListener("click", handleClaimToggle);
    $("#foi-confirm").addEventListener("submit", handleClaimToggle);
    $("#btn-copy-letter").addEventListener("click", async () => {
      const txt = `Subject: ${$("#foi-prev-subject").textContent}\n\n${$("#foi-prev-body").textContent}`;
      try {
        await navigator.clipboard.writeText(txt);
        $("#manual-letter").hidden = true;
        $("#btn-copy-letter").textContent = "Copied ✓";
        setTimeout(() => { $("#btn-copy-letter").textContent = "Copy letter"; }, 1600);
      } catch (_e) {
        const manual = $("#manual-letter");
        manual.value = txt;
        manual.hidden = false;
        manual.focus();
        manual.select();
      }
    });

    // Tab 6 Costs
    $("#extra-cost").addEventListener("input", updateBudget);

    $("#btn-outcomes-export")?.addEventListener("click", exportOutcomes);
  }

  function exportOutcomes() {
    const cols = [["Force", "force"], ["Recorded", "recorded"], ["Per 100,000", "rate_per_100k"], ["Pending %", "pending_pct"],
      ["Recorded %", "raw_pct"], ["Smoothed %", "shrunken_pct"], ["95% interval low", "cri_low"], ["95% interval high", "cri_high"],
      ["Expected %", "expected_pct"], ["Similar-force gap pp", "msf_gap_pp"], ["Pending bound low pp", "pending_min_pp"],
      ["Pending bound high pp", "pending_max_pp"], ["Adjusted q", "family_q"], ["Data check", "qa"]];
    const cell = (v) => v == null ? "" : typeof v === "number" ? String(Number(v.toPrecision(8))) : '"' + String(v).replace(/"/g, '""') + '"';
    const lead = [STATE.period, displayOffence(getTaxonomyById(STATE.offence)), METRIC_META[STATE.metric].label];
    const lines = [["Year ending", "Offence group", "Outcome", ...cols.map((c) => c[0])].map(cell).join(",")];
    for (const r of getActiveOutcomeRows()) lines.push([...lead, ...cols.map(([, k]) => r[k])].map(cell).join(","));
    downloadBlob(lines.join("\r\n") + "\r\n", `outcomes-${STATE.offence}-${STATE.metric}-${STATE.period.replace(" ", "-")}.csv`, "text/csv");
  }

  async function init() {
    // Remove legacy location parameters before loading a dataset or enabling share controls.
    const previousURL = new URL(location.href);
    const legacyLocation = ["lat","lng","lon","postcode"].some(key=>previousURL.searchParams.has(key));
    if (legacyLocation) {
      const safe = previousURL.searchParams.get("mode")==="interrogate" ? "?mode=interrogate" : "";
      history.replaceState(null,"",location.pathname+safe+location.hash);
    }
    loadLocalClaims();
    bindNavigation();
    const q = new URLSearchParams(window.location.search);
    const local = q.get("mode") === "interrogate";
    const hash = window.location.hash.replace(/^#/, "");
    const startTab = !local && TABS.includes(hash) ? hash : "map";
    // Self-contained workspaces open while the core statistics load.
    setActiveTab(startTab, false, q);
    if (startTab === "foi") {
      if (q.get("campaign")) STATE.selectedCampaignId = q.get("campaign");
      if (q.get("authority")) STATE.selectedAuthSlug = q.get("authority");
      STATE.preferAuthority = Boolean(q.get("authority") && !q.get("campaign"));
    }
    if (OWN_TABS[startTab]?.[0]) loadBundle(OWN_TABS[startTab][0]).catch(() => {});
    if (local) prepareLocal().catch(() => {});
    const quarters = fetchJson("./data/quarterly_counts.json");
    quarters.catch(() => {});
    if (startTab === "map" && q.get("code")) loadCodes().catch(() => {});
    try {
      const [allCrime, boundaries, health, allCrimeRaw] = await Promise.all([
        fetchJson("./data/all_crime_bundle.json"),
        fetchJson("./data/uk_pfa_boundaries.geojson"),
        fetchJson("./data/health_bundle.json"),
        fetchJson("./data/all_crime_outcomes.json"),
      ]);
      STATE.data = { ...STATE.data, allCrime, boundaries, health, allCrimeRaw };

      bindEvents();
      populateSelectors();
      applyControls(startTab==="outcomes"?"outcomes":"map",q);
      $("#map-hint-bar").hidden=true;
      bindCodeLookup();
      quarters.then(data=>{STATE.quarters=data; renderQuarters();})
        .catch(()=>{
          $("#quarters").hidden=false;
          $("#quarters").innerHTML='Quarterly chart unavailable. <a href="/downloads/all_crime_quarterly.csv">Download the quarterly CSV</a>.';
        });
      renderShowcasePills();
      initLeafletMap();
      $$(".mode-btn").forEach(b=>b.disabled=false);
      renderForceScorecardDrawer(STATE.mapSelectedForce);
      if (startTab === "map" && !local && q.get("code")) requestCode(q.get("code"));
      renderScreenResults();
      STATE.initialized = true;
      $("#main-content").removeAttribute("aria-busy");

      if (OWN_TABS[STATE.activeTab]) openTab(STATE.activeTab, q);
      if (local && STATE.activeTab === "map") {
        if (q.get("fx")) {
          await runShowcaseById(q.get("fx"));
        } else if (await openLocal() && legacyLocation) {
          $("#map-progress").hidden=false;
          $("#map-progress").textContent="Old shared coordinates were removed. Choose a point yourself to run a new search.";
        }
      }
    } catch (err) {
      console.warn(err);
      STATE.loadFailed = true;
      $("#main-content").removeAttribute("aria-busy");
      $$(".panel-status").forEach((el) => { if (OWN_TABS[el.parentElement.id.slice(6)]) el.remove(); });
      const banner = $("#load-status");
      banner.hidden = false;
      banner.innerHTML = 'The crime statistics could not be loaded. <button type="button" class="btn btn-outline">Try again</button> or <a href="/downloads/all_crime_outcomes.csv">download the CSV</a>.';
      banner.querySelector("button").onclick = () => location.reload();
    }
  }

  init();
})();
