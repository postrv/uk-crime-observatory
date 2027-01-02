/* UK Crime & Justice Open Observatory — Zero-Network /recover/ UI controller
 * Strictly client-side (CSP connect-src 'none'), zero browser storage persistence, zero inline handlers.
 */
(() => {
  "use strict";

  const Engine = window.RecoveryEngine;
  if (!Engine) return;

  const EXAMPLES = {
    watches: {
      brand: "Omega",
      model: "Seamaster 300M",
      keywords: "blue wave dial steel bracelet",
      date: "Example date",
      force: "Example police force",
      notes: "Box and warranty card still held at home",
    },
    medals: {
      brand: "General Service Medal",
      model: "Northern Ireland clasp",
      keywords: "court mounted miniature pair",
      date: "Example date",
      force: "Example police force",
      notes: "Original presentation box retained",
    },
    jewellery: {
      brand: "18ct yellow gold",
      model: "sapphire cluster ring",
      keywords: "Birmingham hallmark claw setting",
      date: "Example date",
      force: "Example police force",
      notes: "Insurance valuation photos available for police",
    },
    bicycles: {
      brand: "Brompton",
      model: "C Line Explore",
      keywords: "racing green 6 speed folding",
      date: "Example date",
      force: "Example police force",
      notes: "Frame number registered on BikeRegister",
    },
    electronics: {
      brand: "Sony",
      model: "Alpha A7 IV",
      keywords: "24-70mm GM lens black",
      date: "Example date",
      force: "Example police force",
      notes: "Original box and separate lens serial available",
    },
    tools_rural: {
      brand: "Makita",
      model: "18V LXT combi drill",
      keywords: "green paint mark carry case",
      date: "Example date",
      force: "Example police force",
      notes: "Invoice serial numbers logged on Immobilise",
    },
    vehicles: {
      brand: "Triumph",
      model: "Street Triple RS",
      keywords: "matte silver aftermarket exhaust",
      date: "Example date",
      force: "Example police force",
      notes: "V5C and spare key retained; PNC marker confirmed",
    },
  };

  const state = {
    profileId: "watches",
  };

  const $ = (id) => document.getElementById(id);

  function clearChildren(el) {
    while (el.firstChild) el.removeChild(el.firstChild);
  }

  function el(tag, attrs, text) {
    const node = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v === null || v === undefined || v === false) continue;
        if (k === "class") node.className = String(v);
        else node.setAttribute(k, String(v));
      }
    }
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function readInputs() {
    return {
      profileId: state.profileId,
      brand: $("inp-brand").value,
      model: $("inp-model").value,
      keywords: $("inp-keywords").value,
      incidentDate: $("inp-date").value,
      forceName: $("inp-force").value,
      crimeRefPlaceholder: $("inp-ref").value,
      additionalNotes: $("inp-notes").value,
      checkedIdentifiers: Array.from($("identifiers-list").querySelectorAll("input"), x => x.checked),
      checkedSteps: Array.from($("preservation-list").querySelectorAll("input"), x => x.checked),
    };
  }

  function renderProfilePills() {
    const wrap = $("profile-pills");
    if (wrap.firstChild) {
      // Update in place so keyboard focus stays on the chosen profile.
      for (const btn of wrap.children) {
        btn.setAttribute("aria-pressed", btn.dataset.profile === state.profileId ? "true" : "false");
      }
      return;
    }
    for (const p of Engine.PROFILES) {
      const btn = el(
        "button",
        {
          type: "button",
          class: "pill",
          "data-profile": p.id,
          "aria-pressed": p.id === state.profileId ? "true" : "false",
        },
        p.short_label
      );
      btn.addEventListener("click", () => {
        if (state.profileId === p.id) return;
        state.profileId = p.id;
        renderAll();
      });
      wrap.appendChild(btn);
    }
  }

  function renderProfileDetails(profile) {
    $("profile-summary").textContent = profile.summary;
    $("inp-brand").placeholder = profile.placeholder_brand;
    $("inp-model").placeholder = profile.placeholder_model;
    $("inp-keywords").placeholder = profile.placeholder_features;

    const idList = $("identifiers-list");
    clearChildren(idList);
    profile.key_identifiers.forEach((text, i) => {
      const li = el("li");
      const lbl = el("label");
      const cb = el("input", { type: "checkbox", id: `ident-${profile.id}-${i}` });
      lbl.appendChild(cb);
      lbl.appendChild(document.createTextNode(text));
      li.appendChild(lbl);
      idList.appendChild(li);
    });

    const presList = $("preservation-list");
    clearChildren(presList);
    profile.checklist.forEach((text, i) => {
      const li = el("li");
      const lbl = el("label");
      const cb = el("input", { type: "checkbox", id: `pres-${profile.id}-${i}` });
      lbl.appendChild(cb);
      lbl.appendChild(document.createTextNode(text));
      li.appendChild(lbl);
      presList.appendChild(li);
    });
  }

  function renderOutputs() {
    const inputs = readInputs();
    const watch = Engine.buildWatchLinks(inputs);
    const guide = Engine.getResurfacingGuide(state.profileId);
    const sheet = Engine.generateEvidenceSheet(inputs);

    // Privacy check across all text fields
    const combinedPrivacy = Engine.detectPrivacyRisk(
      [inputs.brand, inputs.model, inputs.keywords, inputs.additionalNotes].join(" ")
    );
    const warnEl = $("privacy-warn");
    if (combinedPrivacy.hasRisk) {
      warnEl.textContent = combinedPrivacy.flags.join(" ");
      warnEl.hidden = false;
    } else {
      warnEl.textContent = "";
      warnEl.hidden = true;
    }

    // Query status badge & preview
    const badge = $("query-badge");
    if (watch.queries.privacy.hasRisk) {
      badge.textContent = "Links paused";
      badge.className = "badge";
      $("query-preview").textContent = "Remove possible private details from the search fields to enable links.";
    } else if (watch.queries.hasQuery) {
      badge.textContent = `${watch.marketplace_links.length} channels ready`;
      badge.className = "badge is-ready";
      $("query-preview").textContent = watch.queries.hasDistinctBroadAndNarrow
        ? `Targeted query: "${watch.queries.primaryQuery}" · Broad query: "${watch.queries.broadQuery}"`
        : `Search query: "${watch.queries.primaryQuery}"`;
    } else {
      badge.textContent = "Enter keywords";
      badge.className = "badge";
      $("query-preview").textContent =
        "Type a brand, model or item type on the left (or click 'Try profile example') to activate direct UK marketplace and auction search links.";
    }

    // Marketplace cards
    const chGrid = $("marketplace-list");
    clearChildren(chGrid);
    const horizonLabel = {
      immediate: "Resale",
      short_term: "Marketplace",
      medium_long: "Auction",
    };

    for (const ch of watch.marketplace_links) {
      const card = el("article", { class: "channel-card" });
      card.appendChild(el("span", { class: "channel-meta" }, horizonLabel[ch.horizon] || "UK channel"));
      card.appendChild(el("h4", null, ch.name));
      card.appendChild(el("p", null, ch.note));
      const linksRow = el("div", { class: "channel-links" });
      if (ch.ready && ch.url) {
        linksRow.appendChild(
          el(
            "a",
            {
              class: "btn-link",
              href: ch.url,
              target: "_blank",
              rel: "noopener noreferrer",
            },
            ch.manual ? "Open archive ↗" : ch.broad_url ? "Targeted search ↗" : "Open search ↗"
          )
        );
        if (ch.broad_url) {
          linksRow.appendChild(
            el(
              "a",
              {
                class: "btn-link broad",
                href: ch.broad_url,
                target: "_blank",
                rel: "noopener noreferrer",
              },
              "Broad search ↗"
            )
          );
        }
      } else {
        linksRow.appendChild(el("span", { class: "btn-link is-disabled" }, watch.queries.privacy.hasRisk ? "Links paused" : "Add keywords to search"));
      }
      card.appendChild(linksRow);
      chGrid.appendChild(card);
    }

    $("safety-notice").textContent = watch.safety_notice;

    // Official registries
    const regWrap = $("registries-list");
    clearChildren(regWrap);
    for (const reg of watch.official_portals) {
      const row = el("div", { class: "registry-item" });
      const info = el("div");
      info.appendChild(el("strong", null, reg.name));
      info.appendChild(el("span", null, reg.role));
      row.appendChild(info);
      row.appendChild(
        el(
          "a",
          { href: reg.url, target: "_blank", rel: "noopener noreferrer" },
          "Visit website ↗"
        )
      );
      regWrap.appendChild(row);
    }

    // Resurfacing horizons
    const hWrap = $("horizons-list");
    clearChildren(hWrap);
    for (const h of guide.horizons) {
      const card = el("article", { class: "horizon-card", "data-horizon": h.id });
      card.appendChild(el("div", { class: "horizon-window" }, h.window));
      card.appendChild(el("h3", null, h.title));
      card.appendChild(el("p", null, h.profile_note));
      card.appendChild(el("div", { class: "horizon-cadence" }, h.action_cadence));
      hWrap.appendChild(card);
    }
    $("epistemic-caveat").textContent = guide.epistemic_caveat;

    // Printable evidence sheet preview
    $("sheet-preview").value = sheet.text;
    $("printed").textContent = sheet.text;
  }

  function renderAll() {
    const profile = Engine.getProfile(state.profileId) || Engine.PROFILES[0];
    renderProfilePills();
    renderProfileDetails(profile);
    renderOutputs();
  }

  function bindEvents() {
    for (const id of ["inp-brand", "inp-model", "inp-keywords", "inp-date", "inp-force", "inp-ref", "inp-notes"]) {
      $(id).addEventListener("input", renderOutputs);
    }

    for (const id of ["identifiers-list", "preservation-list"]) {
      $(id).addEventListener("change", renderOutputs);
    }
    function resetChecks() {
      for (const box of document.querySelectorAll(".checklist input")) box.checked = false;
    }

    $("btn-example").addEventListener("click", () => {
      resetChecks();
      const ex = EXAMPLES[state.profileId] || EXAMPLES.watches;
      $("inp-brand").value = ex.brand;
      $("inp-model").value = ex.model;
      $("inp-keywords").value = ex.keywords;
      $("inp-date").value = ex.date;
      $("inp-force").value = ex.force;
      $("inp-ref").value = "";
      $("inp-notes").value = ex.notes;
      $("sheet-status").textContent = "Loaded non-PII example for this profile. Edit or clear before exporting.";
      renderOutputs();
    });

    $("btn-clear").addEventListener("click", () => {
      for (const id of ["inp-brand", "inp-model", "inp-keywords", "inp-date", "inp-force", "inp-ref", "inp-notes"]) {
        $(id).value = "";
      }
      resetChecks();
      $("sheet-status").textContent = "Cleared all fields locally.";
      renderOutputs();
    });

    $("btn-download").addEventListener("click", () => {
      const sheet = Engine.generateEvidenceSheet(readInputs());
      const blob = new Blob([sheet.text], { type: "text/plain;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = el("a", { href: url, download: sheet.filename });
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      $("sheet-status").textContent = `Downloaded ${sheet.filename} locally (zero network upload).`;
    });

    $("btn-print").addEventListener("click", () => {
      const sheet = Engine.generateEvidenceSheet(readInputs());
      $("printed").textContent = sheet.text;
      window.print();
    });

    $("btn-copy").addEventListener("click", async () => {
      const text = $("sheet-preview").value;
      try {
        if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
          await navigator.clipboard.writeText(text);
          $("sheet-status").textContent = "Evidence sheet copied to clipboard.";
          return;
        }
      } catch (_e) {
        // Fallback below
      }
      $("sheet-preview").focus();
      $("sheet-preview").select();
      $("sheet-status").textContent = "Evidence sheet selected — press Ctrl/Cmd+C to copy.";
    });
  }

  renderAll();
  bindEvents();
})();
