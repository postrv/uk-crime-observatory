/* Quick-jump search (⌘K, Ctrl+K or "/").
 * Nothing is fetched until the first open. One compact index covers 46 forces,
 * 28 offence groups, 144 Home Office codes, 10 FOI topics and 10 interventions.
 * Queries stay in the browser.
 */
(function (root) {
  "use strict";

  const tab = (id, title, sub, words = "") => ({
    group: "Workspaces", title, sub, tag: "Tab", search: `${title} ${sub} ${words}`,
    action: { type: "tab", tab: id, href: `/#${id}` },
  });
  const link = (href, title, sub, words = "", tag = "Page") => ({
    group: "Workspaces", title, sub, tag, search: `${title} ${sub} ${words}`,
    action: { type: "href", href },
  });

  const CORE_WORKSPACES = [
    tab("map", "Map", "Crime outcomes across 43 police forces in England and Wales", "national choropleth atlas home"),
    link("/?mode=interrogate#map", "Local search", "Street-level Police.uk reports near a postcode or map point", "postcode nearby pattern review area", "Tab"),
    tab("outcomes", "Outcomes", "Compare 28 offence groups across forces", "explorer charge rate shrinkage case mix pending"),
    tab("justice", "Justice & harm", "Severity-weighted charge rates, courts, prisons, POCA and FNO returns", "ons css crime severity clearance lab"),
    tab("nations", "UK trends", "Local series for Scotland, Northern Ireland, Greater Manchester and districts", "nations devolved psni ward"),
    link("/dossier/", "Force dossiers", "Printable briefs for 46 UK police forces", "360 accountability directory"),
    link("/find/", "Find similar reports", "Compare a property crime with reviewed public appeals", "compare appeals matcher burglary"),
    link("/recover/", "Recovery kit", "Build searches and a checklist for stolen property", "watch marketplace evidence sheet"),
    link("/sources/", "Appeals index", "Appeal coverage and source checks for 48 forces", "sources coverage feeds"),
    link("/evidence/", "Matching tests", "How well the appeal search works in simulations", "evidence evaluation"),
    tab("foi", "FOI requests", "Ten research topics and 375 draft requests", "freedom of information whatdotheyknow campaign launcher"),
    tab("health", "Data quality", "Missing Police.uk uploads, source checks and the source catalogue", "health gaps missing catalog"),
    tab("interventions", "Interventions", "Ten policy and local event comparisons", "causal validation synthetic control lab"),
    link("/accommodation/", "Accommodation and crime", "Study of asylum accommodation, shared housing and recorded crime", "asylum seekers hotels hmo hmos houses multiple occupation migrant dispersal housing"),
    tab("accountability", "Research register", "National findings and pre-registered predictions", "accountability forecasts predictions findings"),
    tab("research", "Research", "Publication lag, trend detection and alert calibration", "signals calibration"),
    tab("evaluation", "Evaluation", "Review benchmark, 2027 follow-up studies and pilot design", "benchmark prospective future pilot"),
    tab("experiments", "Experiments", "Monthly replay, search radius, trend alerts and workload", "simulation replay"),
    tab("architecture", "Running costs", "Monthly infrastructure budget", "architecture cost budget hosting"),
    link("/about/", "Methods", "Definitions, limits, privacy and corrections", "about methodology privacy guide help", "Docs"),
    link("/about/#downloads", "Downloads", "54 CSV, Parquet and JSON files", "data export files tables", "Docs"),
    link("/v1/openapi.json", "OpenAPI specification", "Machine-readable description of 31 API paths", "api developer openapi", "API"),
  ];

  const sub = (href, title, detail, words) => ({
    group: "Sections", title, sub: detail, tag: "Section", search: `${title} ${detail} ${words}`,
    action: { type: "href", href },
  });
  const SECTIONS = [
    sub("/?view=courts#justice", "Courts and prisons", "Justice & harm · Crown Court backlog and remand", "crown court prison capacity hmpps"),
    sub("/?view=poca#justice", "Asset recovery", "Justice & harm · POCA proceeds of crime", "confiscation aris economic crime"),
    sub("/?view=fno#justice", "Foreign national offender returns", "Justice & harm · Immigration returns", "fno deportation"),
    sub("/?source=annual#nations", "Scotland crime trends", "UK trends · Official annual series", "scottish"),
    sub("/?source=psni#nations", "Northern Ireland crime trends", "UK trends · PSNI monthly series", "belfast"),
    sub("/?source=gmp#nations", "Greater Manchester crime trends", "UK trends · GMP district series", "gmp"),
    sub("/?source=districts#nations", "District crime trends", "UK trends · England and Wales districts", "local authority council"),
    sub("/?view=future#evaluation", "2027 follow-up studies", "Evaluation · Registered prospective comparisons", "future prospective"),
    sub("/about/#privacy", "Privacy", "Methods · What leaves your browser", "data protection"),
  ];

  const ALIASES = {
    metropolitan: "met london", "city-of-london": "city of london", "greater-manchester": "gmp",
    "northern-ireland": "psni belfast", scotland: "scottish", btp: "rail transport",
    "west-midlands": "birmingham", "west-yorkshire": "leeds", merseyside: "liverpool",
    "avon-and-somerset": "bristol", northumbria: "newcastle", "south-wales": "cardiff",
  };

  const PAL = {
    open: false,
    loaded: false,
    loading: null,
    failed: false,
    items: [...CORE_WORKSPACES, ...SECTIONS],
    filtered: [],
    activeIdx: 0,
    prevFocus: null,
    elBackdrop: null,
    elInput: null,
    elResults: null,
    elCount: null,
    onNavigate: null,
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

  const fold = (s) => String(s).toLowerCase().replace(/&/g, " and ").replace(/[_]+/g, " ");

  function buildItems(index) {
    const built = [...CORE_WORKSPACES, ...SECTIONS];
    for (const [slug, name, jurisdiction, wdtk, grade, vol, harm] of index.forces) {
      const rates = harm != null ? `Charged ${Number(vol).toFixed(1)}% · severity-weighted ${Number(harm).toFixed(1)}%` : jurisdiction;
      built.push({
        group: "Forces",
        title: name,
        sub: grade ? `${rates} · Coverage grade ${grade}` : rates,
        search: `${name} ${slug} ${jurisdiction} ${wdtk} ${ALIASES[slug] || ""} police dossier force`,
        tag: "Dossier",
        action: { type: "href", href: `/dossier/?force=${encodeURIComponent(slug)}` },
      });
    }
    for (const [id, name, group] of index.offences) {
      const title = id === "indictable_serious_composite" ? "Selected serious offences (custom)" : name;
      built.push({
        group: "Offence groups",
        title,
        sub: `${group || "Composite"} · Compare 43 forces`,
        search: `${title} ${name} ${id} ${group} offence`,
        tag: "Outcomes",
        action: { type: "href", href: `/?offence=${encodeURIComponent(id)}#outcomes` },
      });
    }
    for (const [id, title, subject] of index.campaigns) {
      built.push({
        group: "FOI topics",
        title,
        sub: subject || "Freedom of information draft",
        search: `${id} ${title} ${subject} foi`,
        tag: id,
        exact: id.toLowerCase(),
        action: { type: "href", href: `/?campaign=${encodeURIComponent(id)}#foi` },
      });
    }
    for (const [id, title, eligible, date, units] of index.interventions) {
      built.push({
        group: "Interventions",
        title,
        sub: eligible ? `Effective ${date || "on several dates"}` : "Offline protocol for authorised partners",
        search: `${id} ${title} ${units.join(" ")} causal intervention`,
        tag: eligible ? "Intervention" : "Offline",
        exact: id.toLowerCase(),
        action: { type: "href", href: `/?intervention=${encodeURIComponent(id)}#interventions` },
      });
    }
    for (const [code, title] of index.codes) {
      built.push({
        group: "Home Office codes",
        title: `${code} · ${title}`,
        sub: "View recorded counts on the map",
        search: `${code} ${title} home office code`,
        tag: `Code ${code}`,
        exact: code.toLowerCase(),
        action: { type: "href", href: `/?code=${encodeURIComponent(code)}#map` },
      });
    }
    return built;
  }

  async function ensureIndexLoaded() {
    if (PAL.loaded) return;
    PAL.loading ??= (async () => {
      try {
        const res = await fetch("/data/search_index.json", { cache: "no-cache" });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        PAL.items = buildItems(await res.json());
        PAL.loaded = true;
        PAL.failed = false;
      } catch (_e) {
        // Workspaces stay available. The next open tries again.
        PAL.failed = true;
      } finally {
        PAL.loading = null;
      }
    })();
    return PAL.loading;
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
          <input type="search" id="cmd-palette-input" autocomplete="off" spellcheck="false" placeholder="Find a force, offence, code or tool…" role="combobox" aria-expanded="true" aria-autocomplete="list" aria-controls="cmd-palette-results" aria-label="Quick jump query">
          <button type="button" class="cmd-esc-btn" id="cmd-palette-close" aria-label="Close search">Esc</button>
        </div>
        <div class="cmd-results" id="cmd-palette-results" role="listbox" aria-label="Quick jump results"></div>
        <div class="cmd-footer">
          <span class="cmd-keys"><kbd>↑</kbd><kbd>↓</kbd> navigate · <kbd>Enter</kbd> open · <kbd>Esc</kbd> close</span>
          <span id="cmd-palette-count" role="status"></span>
        </div>
      </div>`;
    document.body.appendChild(backdrop);

    PAL.elBackdrop = backdrop;
    PAL.elInput = backdrop.querySelector("#cmd-palette-input");
    PAL.elResults = backdrop.querySelector("#cmd-palette-results");
    PAL.elCount = backdrop.querySelector("#cmd-palette-count");

    backdrop.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        e.preventDefault();
        closePalette();
      }
      if (e.key === "Tab") {
        e.preventDefault();
        (document.activeElement === PAL.elInput ? backdrop.querySelector("#cmd-palette-close") : PAL.elInput).focus();
      }
    });
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) closePalette();
    });
    backdrop.querySelector("#cmd-palette-close").addEventListener("click", closePalette);
    PAL.elResults.addEventListener("click", (e) => {
      const btn = e.target.closest(".cmd-item");
      const item = btn && PAL.filtered[Number(btn.dataset.cmdIdx)];
      if (item) executeItem(item);
    });
    PAL.elInput.addEventListener("input", () => {
      PAL.activeIdx = 0;
      renderResults();
    });
    PAL.elInput.addEventListener("keydown", (e) => {
      const n = PAL.filtered.length;
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        if (n) setActive((PAL.activeIdx + (e.key === "ArrowDown" ? 1 : -1) + n) % n);
      } else if (e.key === "Enter" && !e.isComposing) {
        e.preventDefault();
        const chosen = PAL.filtered[PAL.activeIdx];
        if (chosen) executeItem(chosen);
      }
    });
  }

  function scoreMatch(item, q) {
    if (!q) return item.group === "Workspaces" ? 10 : 0;
    item.hay ??= fold(item.search || `${item.title} ${item.sub}`);
    item.key ??= fold(item.title);
    const terms = q.split(/\s+/).filter(Boolean);
    for (const t of terms) {
      if (!item.hay.includes(t)) return 0;
    }
    let s = 10;
    if (item.exact && (item.exact === q || `code ${item.exact}` === q)) s += 100;
    if (item.key === q) s += 50;
    else if (item.key.startsWith(q)) s += 30;
    else if (item.key.includes(q)) s += 15;
    if (item.group === "Forces") s += 6;
    if (item.group === "Workspaces") s += 5;
    if (item.group === "Sections") s += 3;
    return s;
  }

  function setActive(idx) {
    const options = PAL.elResults.querySelectorAll(".cmd-item");
    const prev = options[PAL.activeIdx];
    if (prev) {
      prev.classList.remove("is-active");
      prev.setAttribute("aria-selected", "false");
    }
    PAL.activeIdx = idx;
    const next = options[idx];
    if (!next) return;
    next.classList.add("is-active");
    next.setAttribute("aria-selected", "true");
    PAL.elInput.setAttribute("aria-activedescendant", next.id);
    next.scrollIntoView({ block: "nearest" });
  }

  function renderResults() {
    if (!PAL.elResults) return;
    PAL.elInput.removeAttribute("aria-activedescendant");
    const raw = (PAL.elInput.value || "").trim();
    const q = fold(raw);
    const scored = [];
    for (const item of PAL.items) {
      const sc = scoreMatch(item, q);
      if (sc > 0) scored.push({ item, sc });
    }
    scored.sort((a, b) => b.sc - a.sc);
    // Keep each group together, ordered by its best match.
    const groups = new Map();
    for (const { item } of scored.slice(0, q ? 30 : CORE_WORKSPACES.length)) {
      if (!groups.has(item.group)) groups.set(item.group, []);
      groups.get(item.group).push(item);
    }
    PAL.filtered = [...groups.values()].flat();

    PAL.elCount.textContent = PAL.failed
      ? "Some results are unavailable. Reopen search to retry."
      : !PAL.loaded
      ? "Loading forces and offences…"
      : q
      ? `${scored.length} ${scored.length === 1 ? "result" : "results"}`
      : "Searches stay in your browser";

    if (!PAL.filtered.length) {
      PAL.elResults.innerHTML = `<div class="cmd-empty">${PAL.loaded || PAL.failed ? `Nothing matches “${esc(raw)}”. Try a force, an offence or a code.` : "Searching…"}</div>`;
      return;
    }
    if (PAL.activeIdx >= PAL.filtered.length) PAL.activeIdx = 0;

    let html = "";
    let idx = 0;
    for (const [group, items] of groups) {
      html += `<div role="group" aria-label="${esc(group)}"><div class="cmd-group-label" aria-hidden="true">${esc(group)}</div>`;
      for (const item of items) {
        const active = idx === PAL.activeIdx;
        html += `<button type="button" class="cmd-item${active ? " is-active" : ""}" role="option" aria-selected="${active}" tabindex="-1" id="cmd-option-${idx}" data-cmd-idx="${idx}">
        <span class="cmd-item-main">
          <span class="cmd-item-title">${esc(item.title)}</span>
          <span class="cmd-item-sub">${esc(item.sub)}</span>
        </span>
        <span class="cmd-item-tag">${esc(item.tag)}</span>
      </button>`;
        idx++;
      }
      html += "</div>";
    }
    PAL.elResults.innerHTML = html;
    const activeEl = PAL.elResults.querySelector(".cmd-item.is-active");
    if (activeEl) {
      PAL.elInput.setAttribute("aria-activedescendant", activeEl.id);
      activeEl.scrollIntoView({ block: "nearest" });
    }
  }

  function executeItem(item) {
    closePalette();
    const act = item.action;
    if (!act) return;
    if (typeof PAL.onNavigate === "function" && PAL.onNavigate(act.href)) return;
    window.location.href = act.href;
  }

  async function openPalette() {
    ensureModalDom();
    if (PAL.open) return;
    PAL.prevFocus = document.activeElement;
    PAL.open = true;
    PAL.activeIdx = 0;
    PAL.failed = false;
    PAL.elBackdrop.hidden = false;
    PAL.elInput.value = "";
    renderResults();
    PAL.elResults.scrollTop = 0;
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
    if (PAL.prevFocus && typeof PAL.prevFocus.focus === "function" && PAL.prevFocus.isConnected) {
      PAL.prevFocus.focus({ preventScroll: true });
    }
  }

  function isEditableTarget(el) {
    if (!el) return false;
    const tag = (el.tagName || "").toLowerCase();
    return tag === "input" || tag === "textarea" || tag === "select" || el.isContentEditable;
  }

  function init({ onNavigate } = {}) {
    if (typeof onNavigate === "function") PAL.onNavigate = onNavigate;
    const mac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
    document.querySelectorAll("#cmd-palette-trigger").forEach((btn) => {
      if (btn.dataset.cmdBound) return;
      btn.dataset.cmdBound = "1";
      btn.setAttribute("aria-keyshortcuts", mac ? "Meta+K /" : "Control+K /");
      const kbd = btn.querySelector("kbd");
      if (kbd && !mac) kbd.textContent = "Ctrl K";
      btn.addEventListener("click", () => openPalette());
      btn.addEventListener("pointerenter", () => ensureIndexLoaded(), { once: true });
    });
    if (!root.__cmdPaletteKeyBound) {
      root.__cmdPaletteKeyBound = true;
      document.addEventListener("keydown", (e) => {
        if (typeof e.key !== "string") return;
        if ((e.metaKey || e.ctrlKey) && !e.altKey && e.key.toLowerCase() === "k") {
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

  root.CommandPalette = { init, open: openPalette, close: closePalette, buildItems, scoreMatch: (item, q) => scoreMatch(item, fold(q)) };
  if (typeof document !== "undefined") {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => init());
    else init();
  }
})(globalThis);
