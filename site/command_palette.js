/* Global ⌘K / "/" Quick-Jump Command Palette (v0.9.0)
 * Zero upfront network fetches; lazy-loads local static JSON indices only on first open.
 * Searches across 46 UK police forces, 28 offence groups, 176 Home Office codes,
 * 10 FOI campaigns, 10 causal interventions, and core Observatory workspaces.
 * Zero PII; zero external requests.
 */
(function (root) {
  "use strict";

  const CORE_WORKSPACES = [
    { group: "Workspaces", title: "Justice & harm lab (ONS CSS, Courts, Prisons, POCA, FNO)", sub: "Multi-agency bottlenecks & 43-force harm-weighted clearance", tag: "Tab", action: { type: "tab", tab: "justice", href: "/#justice" } },
    { group: "Workspaces", title: "Force 360° Accountability Dossiers (All 46 UK Forces)", sub: "Printable multi-agency force briefs & data integrity grades", tag: "Page", action: { type: "href", href: "/dossier/" } },
    { group: "Workspaces", title: "Stolen Property Watch & Forensic Recovery Kit", sub: "Zero-network query builder, 7 UK profiles & printable sheet", tag: "Page", action: { type: "href", href: "/recover/" } },
    { group: "Workspaces", title: "Find Similar Public Appeals", sub: "Compare burglary/property descriptions against reviewed appeals", tag: "Page", action: { type: "href", href: "/find/" } },
    { group: "Workspaces", title: "Appeals Coverage Index (48 Forces)", sub: "Monitor feed health, discovery routes & review queues", tag: "Page", action: { type: "href", href: "/sources/" } },
    { group: "Workspaces", title: "Appeal Matching Evaluation & Simulations", sub: "Controlled ranking tests & synthetic precision audit", tag: "Page", action: { type: "href", href: "/evidence/" } },
    { group: "Workspaces", title: "National Crime Outcomes Map & Local Search", sub: "43-force choropleth + street-level Police.uk pattern review", tag: "Tab", action: { type: "tab", tab: "map", href: "/#map" } },
    { group: "Workspaces", title: "28-Offence Outcomes Explorer", sub: "Case-mix standardisation, hierarchical shrinkage & pending bounds", tag: "Tab", action: { type: "tab", tab: "outcomes", href: "/#outcomes" } },
    { group: "Workspaces", title: "Citizen FOI Campaign Launcher (375 routes)", sub: "FOIA 2000 / FOISA 2002 templates", tag: "Tab", action: { type: "tab", tab: "foi", href: "/#foi" } },
    { group: "Workspaces", title: "Causal Interventions & Validation Lab", sub: "10 UK interventions, SCM placebo fans & decision-curve simulator", tag: "Tab", action: { type: "tab", tab: "interventions", href: "/#interventions" } },
    { group: "Workspaces", title: "OpenAPI 3.1.0 Developer Specification", sub: "Machine-readable schema for all 31 API paths", tag: "API", action: { type: "href", href: "/v1/openapi.json" } },
    { group: "Workspaces", title: "Methods, Downloads & Privacy Guide", sub: "54 downloads, curl/Python examples & OGL v3.0 terms", tag: "Docs", action: { type: "href", href: "/about/" } },
  ];

  const PAL = {
    open: false,
    loaded: false,
    loading: null,
    items: [...CORE_WORKSPACES],
    filtered: [],
    activeIdx: 0,
    prevFocus: null,
    elBackdrop: null,
    elInput: null,
    elResults: null,
    onNavigateTab: null,
  };

  function esc(val) {
    if (val === null || val === undefined) return "";
    return String(val)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  async function safeJson(url) {
    try {
      const res = await fetch(url, { cache: "no-store" });
      return res.ok ? await res.json() : null;
    } catch (_e) {
      return null;
    }
  }

  async function ensureIndexLoaded() {
    if (PAL.loaded) return;
    if (PAL.loading) return PAL.loading;
    PAL.loading = (async () => {
      const [dossiers, allCrime, codes, foi, interventions] = await Promise.all([
        safeJson("/data/dossiers_bundle.json"),
        safeJson("/data/all_crime_bundle.json"),
        safeJson("/data/code_index.json"),
        safeJson("/data/foi_bundle.json"),
        safeJson("/data/intervention_register.json"),
      ]);

      const built = [...CORE_WORKSPACES];

      for (const d of dossiers?.directory || []) {
        const grade = d.transparency_grade ? `Grade ${d.transparency_grade}` : d.jurisdiction;
        const chg = d.harm_weighted_charge_pct != null
          ? `Vol ${Number(d.volume_charge_pct).toFixed(1)}% · Harm ${Number(d.harm_weighted_charge_pct).toFixed(1)}%`
          : d.jurisdiction;
        built.push({
          group: "Forces (360° Dossiers)",
          title: d.force_name,
          sub: `${chg} · ${grade}`,
          search: `${d.force_name} ${d.slug} ${d.jurisdiction} ${d.wdtk_slug || ""} dossier force`,
          tag: d.transparency_grade ? `Grade ${d.transparency_grade}` : "Dossier",
          action: { type: "href", href: `/dossier/?force=${encodeURIComponent(d.slug)}` },
        });
      }

      for (const t of allCrime?.taxonomy || []) {
        built.push({
          group: "Offence Groups (28)",
          title: t.name,
          sub: `${t.group || "Composite"} · Compare 43 England & Wales forces`,
          search: `${t.name} ${t.id} ${t.group || ""} offence`,
          tag: "Outcomes",
          action: { type: "href", href: `/?offence=${encodeURIComponent(t.id)}#outcomes` },
        });
      }

      for (const c of foi?.campaigns || []) {
        built.push({
          group: "Citizen FOI Campaigns (10)",
          title: `${c.id} · ${c.title}`,
          sub: c.subject_template || "FOIA 2000 / FOISA 2002 template",
          search: `${c.id} ${c.title} ${c.subject_template || ""} foi`,
          tag: c.id,
          action: { type: "href", href: `/?campaign=${encodeURIComponent(c.id)}#foi` },
        });
      }

      for (const iv of interventions?.interventions || []) {
        built.push({
          group: "Causal Interventions (10)",
          title: `${iv.id} · ${iv.title}`,
          sub: iv.public_data_eligible ? `Effective ${iv.effective_date || "multi-date"}` : "UK GDPR Art. 10 offline protocol only",
          search: `${iv.id} ${iv.title} ${(iv.treated_units || []).join(" ")} causal intervention`,
          tag: iv.public_data_eligible ? "Causal" : "Offline",
          action: { type: "href", href: `/?intervention=${encodeURIComponent(iv.id)}#interventions` },
        });
      }

      for (const cd of codes?.codes || []) {
        if (cd.expired) continue;
        built.push({
          group: "Home Office Offence Codes",
          title: `Code ${cd.code} · ${cd.title}`,
          sub: "View exact recorded counts on National Map",
          search: `${cd.code} ${cd.title} home office code`,
          tag: `Code ${cd.code}`,
          action: { type: "href", href: `/?code=${encodeURIComponent(cd.code)}#map` },
        });
      }

      PAL.items = built;
      PAL.loaded = true;
    })();
    try {
      await PAL.loading;
    } finally {
      PAL.loading = null;
    }
  }

  function ensureModalDom() {
    if (PAL.elBackdrop) return;
    const backdrop = document.createElement("div");
    backdrop.className = "cmd-backdrop";
    backdrop.id = "cmd-palette-backdrop";
    backdrop.hidden = true;
    backdrop.innerHTML = `
      <div class="cmd-dialog" role="dialog" aria-modal="true" aria-label="Quick jump search">
        <div class="cmd-input-row">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
            <circle cx="11" cy="11" r="7"></circle><path d="m20 20-3.5-3.5"></path>
          </svg>
          <input type="search" id="cmd-palette-input" autocomplete="off" spellcheck="false" placeholder="Jump to any UK police force, offence, Home Office code, FOI or tool…" role="combobox" aria-expanded="true" aria-controls="cmd-palette-results" aria-label="Quick jump query">
          <button type="button" class="cmd-esc-btn" id="cmd-palette-close">Esc</button>
        </div>
        <div class="cmd-results" id="cmd-palette-results" role="listbox" aria-label="Quick jump results"></div>
        <div class="cmd-footer">
          <span><kbd>↑</kbd><kbd>↓</kbd> navigate · <kbd>Enter</kbd> open · <kbd>Esc</kbd> close</span>
          <span>100% browser-local · 46 forces · 28 offences · 144 codes</span>
        </div>
      </div>`;
    document.body.appendChild(backdrop);

    PAL.elBackdrop = backdrop;
    PAL.elInput = backdrop.querySelector("#cmd-palette-input");
    PAL.elResults = backdrop.querySelector("#cmd-palette-results");

    backdrop.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closePalette();
      if (e.key === "Tab") {
        e.preventDefault();
        (document.activeElement === PAL.elInput ? backdrop.querySelector("#cmd-palette-close") : PAL.elInput).focus();
      }
    });
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) closePalette();
    });
    backdrop.querySelector("#cmd-palette-close").addEventListener("click", closePalette);
    PAL.elInput.addEventListener("input", () => {
      PAL.activeIdx = 0;
      renderResults();
    });
    PAL.elInput.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        e.preventDefault();
        closePalette();
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        if (PAL.filtered.length) {
          PAL.activeIdx = (PAL.activeIdx + 1) % PAL.filtered.length;
          renderResults();
        }
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        if (PAL.filtered.length) {
          PAL.activeIdx = (PAL.activeIdx - 1 + PAL.filtered.length) % PAL.filtered.length;
          renderResults();
        }
      } else if (e.key === "Enter") {
        e.preventDefault();
        const chosen = PAL.filtered[PAL.activeIdx];
        if (chosen) executeItem(chosen);
      }
    });
  }

  function scoreMatch(item, q) {
    if (!q) return item.group === "Workspaces" ? 10 : item.group === "Forces (360° Dossiers)" ? 5 : 1;
    const hay = (item.search || `${item.title} ${item.sub}`).toLowerCase();
    const title = item.title.toLowerCase();
    const terms = q.split(/\s+/).filter(Boolean);
    for (const t of terms) {
      if (!hay.includes(t)) return 0;
    }
    let s = 10;
    if (title.startsWith(q)) s += 30;
    else if (title.includes(q)) s += 15;
    if (item.group === "Forces (360° Dossiers)") s += 6;
    if (item.group === "Workspaces") s += 4;
    return s;
  }

  function renderResults() {
    if (!PAL.elResults) return;
    PAL.elInput.removeAttribute("aria-activedescendant");
    const q = (PAL.elInput?.value || "").trim().toLowerCase();
    const scored = [];
    for (const item of PAL.items) {
      const sc = scoreMatch(item, q);
      if (sc > 0) scored.push({ item, sc });
    }
    scored.sort((a, b) => b.sc - a.sc);
    PAL.filtered = (q ? scored.slice(0, 28) : scored.slice(0, 16)).map((x) => x.item);

    if (!PAL.filtered.length) {
      PAL.elResults.innerHTML = `<div class="cmd-empty">No matching force, offence, code or tool for “${esc(q)}”.</div>`;
      return;
    }
    if (PAL.activeIdx >= PAL.filtered.length) PAL.activeIdx = 0;

    let html = "";
    let lastGroup = "";
    PAL.filtered.forEach((item, idx) => {
      if (item.group !== lastGroup) {
        html += `<div class="cmd-group-label">${esc(item.group)}</div>`;
        lastGroup = item.group;
      }
      const active = idx === PAL.activeIdx;
      html += `<button type="button" class="cmd-item${active ? " is-active" : ""}" role="option" aria-selected="${active}" tabindex="-1" id="cmd-option-${idx}" data-cmd-idx="${idx}">
        <span class="cmd-item-main">
          <span class="cmd-item-title">${esc(item.title)}</span>
          <span class="cmd-item-sub">${esc(item.sub)}</span>
        </span>
        <span class="cmd-item-tag">${esc(item.tag)}</span>
      </button>`;
    });

    PAL.elResults.innerHTML = html;
    PAL.elResults.querySelectorAll(".cmd-item").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = Number(btn.dataset.cmdIdx);
        if (PAL.filtered[idx]) executeItem(PAL.filtered[idx]);
      });
    });
    const activeEl = PAL.elResults.querySelector(".cmd-item.is-active");
    if (activeEl) PAL.elInput.setAttribute("aria-activedescendant", activeEl.id);
    if (activeEl) activeEl.scrollIntoView({ block: "nearest" });
  }

  function executeItem(item) {
    closePalette();
    const act = item.action;
    if (!act) return;
    const onHome = window.location.pathname === "/" || window.location.pathname === "/index.html";
    if (act.type === "tab" && onHome && typeof PAL.onNavigateTab === "function") {
      PAL.onNavigateTab(act.tab);
      window.scrollTo(0, 0);
      return;
    }
    window.location.href = act.href;
  }

  async function openPalette() {
    ensureModalDom();
    if (PAL.open) return;
    PAL.prevFocus = document.activeElement;
    PAL.open = true;
    PAL.activeIdx = 0;
    PAL.elBackdrop.hidden = false;
    PAL.elInput.value = "";
    renderResults();
    PAL.elInput.focus();
    if (!PAL.loaded) {
      await ensureIndexLoaded();
      if (PAL.open) renderResults();
    }
  }

  function closePalette() {
    if (!PAL.open || !PAL.elBackdrop) return;
    PAL.open = false;
    PAL.elBackdrop.hidden = true;
    if (PAL.prevFocus && typeof PAL.prevFocus.focus === "function") {
      PAL.prevFocus.focus();
    }
  }

  function isEditableTarget(el) {
    if (!el) return false;
    const tag = (el.tagName || "").toLowerCase();
    return tag === "input" || tag === "textarea" || tag === "select" || el.isContentEditable;
  }

  function init({ onNavigateTab } = {}) {
    if (typeof onNavigateTab === "function") PAL.onNavigateTab = onNavigateTab;
    document.querySelectorAll("#cmd-palette-trigger").forEach((btn) => {
      if (btn.dataset.cmdBound) return;
      btn.dataset.cmdBound = "1";
      btn.addEventListener("click", () => openPalette());
    });
    if (!root.__cmdPaletteKeyBound) {
      root.__cmdPaletteKeyBound = true;
      document.addEventListener("keydown", (e) => {
        if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
          e.preventDefault();
          if (PAL.open) closePalette();
          else openPalette();
        } else if (e.key === "/" && !e.metaKey && !e.ctrlKey && !e.altKey && !PAL.open && !isEditableTarget(e.target)) {
          e.preventDefault();
          openPalette();
        }
      });
    }
  }

  root.CommandPalette = { init, open: openPalette, close: closePalette };
  document.addEventListener("DOMContentLoaded", () => init());
})(globalThis);
