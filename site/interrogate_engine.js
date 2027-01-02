/* UK Crime & Justice Open Observatory — Interactive UK Map & Arbitrary-Crime Statistical Deep-Dive Engine
 * Universal Pure-JS Module (Browser window.UKCrimeInterrogator + Node ESM/CJS exports)
 * Engine schema 0.2.0 · See the release documentation for data handling
 */
(function (root, factory) {
  "use strict";
  const api = factory();
  if (root && typeof root === "object") {
    root.UKCrimeInterrogator = api;
  }
  if (typeof module === "object" && module && module.exports) {
    Object.assign(module.exports, api);
  }
})(
  typeof globalThis !== "undefined"
    ? globalThis
    : typeof window !== "undefined"
      ? window
      : this,
  function () {
    "use strict";

    // =========================================================================
    // 1. Constants, Guardrails, Force Registry & Offence Mapping
    // =========================================================================

    const ENGINE_VERSION = "0.2.0";
    const EARTH_RADIUS_KM = 6371.0088; // IUGG mean Earth radius
    const DEFAULT_POLICE_UK_MILE_KM = 1.609344;
    const Z_95 = 1.959963984540054;
    const Z_80_ONE_SIDED = 0.8416212335729143;

    const PROXIMITY_GUARDRAIL_NOTICE =
      "Exploratory spatio-temporal proximity only — coarse monthly timestamps and anonymised Police.uk snap-points cannot establish a common offender. Tied reports share top-five credit equally.";

    const DISCRETIZATION_CAVEAT =
      "Locations are anonymised. Repeated coordinates, roads and boundaries invalidate a uniform spatial null. Both R values are descriptive. Gini covers only locations with at least one report.";

    const COURT_BLACKOUT_CAVEAT =
      "Police.uk shows the latest published status, which may be absent. Court-related labels here cannot establish whether a conviction followed.";

    const VOI_GUARDRAIL_NOTICE =
      "This unitless score combines 55% assumed coverage and 45% modelled mutual information. They illustrate sensitivity to assumptions and have no validated predictive or causal interpretation.";

    const OUTCOME_BUCKETS = [
      "No suspect identified",
      "Unable to prosecute",
      "Under investigation",
      "Awaiting court / Formal",
      "Out-of-court disposal",
      "Other / No outcome recorded",
    ];

    /**
     * Authoritative UK Police Force crosswalk between Police.uk slugs, Home Office
     * force names, WDTK slugs, and UK statutory jurisdictions.
     */
    const UK_FORCE_CROSSWALK = [
      { police_uk_id: "avon-and-somerset", home_office_name: "Avon and Somerset", display_name: "Avon and Somerset Constabulary", wdtk_slug: "avon_and_somerset_police", jurisdiction: "England & Wales" },
      { police_uk_id: "bedfordshire", home_office_name: "Bedfordshire", display_name: "Bedfordshire Police", wdtk_slug: "bedfordshire_police", jurisdiction: "England & Wales" },
      { police_uk_id: "cambridgeshire", home_office_name: "Cambridgeshire", display_name: "Cambridgeshire Constabulary", wdtk_slug: "cambridgeshire_police", jurisdiction: "England & Wales" },
      { police_uk_id: "cheshire", home_office_name: "Cheshire", display_name: "Cheshire Constabulary", wdtk_slug: "cheshire_police", jurisdiction: "England & Wales" },
      { police_uk_id: "city-of-london", home_office_name: "London, City of", display_name: "City of London Police", wdtk_slug: "city_of_london_police", jurisdiction: "England & Wales" },
      { police_uk_id: "cleveland", home_office_name: "Cleveland", display_name: "Cleveland Police", wdtk_slug: "cleveland_police", jurisdiction: "England & Wales" },
      { police_uk_id: "cumbria", home_office_name: "Cumbria", display_name: "Cumbria Constabulary", wdtk_slug: "cumbria_police", jurisdiction: "England & Wales" },
      { police_uk_id: "derbyshire", home_office_name: "Derbyshire", display_name: "Derbyshire Constabulary", wdtk_slug: "derbyshire_police", jurisdiction: "England & Wales" },
      { police_uk_id: "devon-and-cornwall", home_office_name: "Devon and Cornwall", display_name: "Devon & Cornwall Police", wdtk_slug: "devon_and_cornwall_police", jurisdiction: "England & Wales" },
      { police_uk_id: "dorset", home_office_name: "Dorset", display_name: "Dorset Police", wdtk_slug: "dorset_police", jurisdiction: "England & Wales" },
      { police_uk_id: "durham", home_office_name: "Durham", display_name: "Durham Constabulary", wdtk_slug: "durham_police", jurisdiction: "England & Wales" },
      { police_uk_id: "dyfed-powys", home_office_name: "Dyfed-Powys", display_name: "Dyfed-Powys Police", wdtk_slug: "dyfed_powys_police", jurisdiction: "England & Wales" },
      { police_uk_id: "essex", home_office_name: "Essex", display_name: "Essex Police", wdtk_slug: "essex_police", jurisdiction: "England & Wales" },
      { police_uk_id: "gloucestershire", home_office_name: "Gloucestershire", display_name: "Gloucestershire Constabulary", wdtk_slug: "gloucestershire_police", jurisdiction: "England & Wales" },
      { police_uk_id: "greater-manchester", home_office_name: "Greater Manchester", display_name: "Greater Manchester Police", wdtk_slug: "gmp", jurisdiction: "England & Wales" },
      { police_uk_id: "gwent", home_office_name: "Gwent", display_name: "Gwent Police", wdtk_slug: "gwent_police", jurisdiction: "England & Wales" },
      { police_uk_id: "hampshire", home_office_name: "Hampshire", display_name: "Hampshire Constabulary", wdtk_slug: "hampshire_police", jurisdiction: "England & Wales" },
      { police_uk_id: "hertfordshire", home_office_name: "Hertfordshire", display_name: "Hertfordshire Constabulary", wdtk_slug: "hertfordshire_police", jurisdiction: "England & Wales" },
      { police_uk_id: "humberside", home_office_name: "Humberside", display_name: "Humberside Police", wdtk_slug: "humberside_police", jurisdiction: "England & Wales" },
      { police_uk_id: "kent", home_office_name: "Kent", display_name: "Kent Police", wdtk_slug: "kent_police", jurisdiction: "England & Wales" },
      { police_uk_id: "lancashire", home_office_name: "Lancashire", display_name: "Lancashire Constabulary", wdtk_slug: "lancashire_police", jurisdiction: "England & Wales" },
      { police_uk_id: "leicestershire", home_office_name: "Leicestershire", display_name: "Leicestershire Police", wdtk_slug: "leicestershire_police", jurisdiction: "England & Wales" },
      { police_uk_id: "lincolnshire", home_office_name: "Lincolnshire", display_name: "Lincolnshire Police", wdtk_slug: "lincolnshire_police", jurisdiction: "England & Wales" },
      { police_uk_id: "merseyside", home_office_name: "Merseyside", display_name: "Merseyside Police", wdtk_slug: "merseyside_police", jurisdiction: "England & Wales" },
      { police_uk_id: "metropolitan", home_office_name: "Metropolitan Police", display_name: "Metropolitan Police Service", wdtk_slug: "the_met", jurisdiction: "England & Wales" },
      { police_uk_id: "norfolk", home_office_name: "Norfolk", display_name: "Norfolk Constabulary", wdtk_slug: "norfolk_police", jurisdiction: "England & Wales" },
      { police_uk_id: "north-wales", home_office_name: "North Wales", display_name: "North Wales Police", wdtk_slug: "north_wales_police", jurisdiction: "England & Wales" },
      { police_uk_id: "north-yorkshire", home_office_name: "North Yorkshire", display_name: "North Yorkshire Police", wdtk_slug: "nyp", jurisdiction: "England & Wales" },
      { police_uk_id: "northamptonshire", home_office_name: "Northamptonshire", display_name: "Northamptonshire Police", wdtk_slug: "northamptonshire_police", jurisdiction: "England & Wales" },
      { police_uk_id: "northumbria", home_office_name: "Northumbria", display_name: "Northumbria Police", wdtk_slug: "northumbria_police", jurisdiction: "England & Wales" },
      { police_uk_id: "nottinghamshire", home_office_name: "Nottinghamshire", display_name: "Nottinghamshire Police", wdtk_slug: "nottinghamshire_police", jurisdiction: "England & Wales" },
      { police_uk_id: "south-wales", home_office_name: "South Wales", display_name: "South Wales Police", wdtk_slug: "south_wales_police", jurisdiction: "England & Wales" },
      { police_uk_id: "south-yorkshire", home_office_name: "South Yorkshire", display_name: "South Yorkshire Police", wdtk_slug: "syp", jurisdiction: "England & Wales" },
      { police_uk_id: "staffordshire", home_office_name: "Staffordshire", display_name: "Staffordshire Police", wdtk_slug: "staffordshire_police", jurisdiction: "England & Wales" },
      { police_uk_id: "suffolk", home_office_name: "Suffolk", display_name: "Suffolk Constabulary", wdtk_slug: "suffolk_police", jurisdiction: "England & Wales" },
      { police_uk_id: "surrey", home_office_name: "Surrey", display_name: "Surrey Police", wdtk_slug: "surrey_police", jurisdiction: "England & Wales" },
      { police_uk_id: "sussex", home_office_name: "Sussex", display_name: "Sussex Police", wdtk_slug: "sussex_police", jurisdiction: "England & Wales" },
      { police_uk_id: "thames-valley", home_office_name: "Thames Valley", display_name: "Thames Valley Police", wdtk_slug: "thames_valley_police", jurisdiction: "England & Wales" },
      { police_uk_id: "warwickshire", home_office_name: "Warwickshire", display_name: "Warwickshire Police", wdtk_slug: "warwickshire_police", jurisdiction: "England & Wales" },
      { police_uk_id: "west-mercia", home_office_name: "West Mercia", display_name: "West Mercia Police", wdtk_slug: "west_mercia_police", jurisdiction: "England & Wales" },
      { police_uk_id: "west-midlands", home_office_name: "West Midlands", display_name: "West Midlands Police", wdtk_slug: "wmp", jurisdiction: "England & Wales" },
      { police_uk_id: "west-yorkshire", home_office_name: "West Yorkshire", display_name: "West Yorkshire Police", wdtk_slug: "west_yorkshire_police", jurisdiction: "England & Wales" },
      { police_uk_id: "wiltshire", home_office_name: "Wiltshire", display_name: "Wiltshire Police", wdtk_slug: "wiltshire_police", jurisdiction: "England & Wales" },
      { police_uk_id: "btp", home_office_name: "British Transport Police", display_name: "British Transport Police", wdtk_slug: "british_transport_police", jurisdiction: "Non-territorial (Rail)" },
      { police_uk_id: "northern-ireland", home_office_name: "Police Service of Northern Ireland", display_name: "Police Service of Northern Ireland", wdtk_slug: "psni", jurisdiction: "Northern Ireland" },
      { police_uk_id: "police-scotland", home_office_name: "Police Scotland", display_name: "Police Scotland", wdtk_slug: "police_scotland", jurisdiction: "Scotland" },
    ];

    const FORCE_BY_KEY = new Map();
    for (const f of UK_FORCE_CROSSWALK) {
      const keys = [
        f.police_uk_id,
        f.home_office_name,
        f.display_name,
        f.wdtk_slug,
        f.home_office_name.replace(/&/g, "and"),
        f.display_name.replace(/&/g, "and"),
      ];
      for (const k of keys) {
        FORCE_BY_KEY.set(normalizeKey(k), f);
      }
    }
    // Common ONS / postcodes.io aliases
    FORCE_BY_KEY.set("cityoflondon", FORCE_BY_KEY.get("cityoflondonpolice"));
    FORCE_BY_KEY.set("londoncityof", FORCE_BY_KEY.get("cityoflondonpolice"));
    FORCE_BY_KEY.set("metropolitanpolice", FORCE_BY_KEY.get("metropolitan"));
    FORCE_BY_KEY.set("psni", FORCE_BY_KEY.get("northernireland"));
    FORCE_BY_KEY.set("scotland", FORCE_BY_KEY.get("policescotland"));
    FORCE_BY_KEY.set("devoncornwall", FORCE_BY_KEY.get("devonandcornwall"));
    FORCE_BY_KEY.set("gmp", FORCE_BY_KEY.get("greatermanchester"));
    FORCE_BY_KEY.set("britishtransportpolice", FORCE_BY_KEY.get("btp"));

    const POLICE_UK_CATEGORIES = {
      "all-crime": {
        slug: "all-crime",
        label: "All Police.uk reports including ASB",
        home_office_candidates: ["All recorded crime (excl. fraud)"],
        default_campaign_id: "CAMP-04",
        outcome_eligible: true,
        mapping_caveat: "Police.uk 'all-crime' includes Anti-Social Behaviour (which has no Home Office outcome); ASB is excluded from all outcome denominators.",
      },
      burglary: {
        slug: "burglary",
        label: "Burglary",
        home_office_candidates: ["All burglary"],
        default_campaign_id: "CAMP-01",
        outcome_eligible: true,
        mapping_caveat: "Police.uk 'burglary' merges home, unconnected building (sheds/garages), and business burglary; Home Office splits these into distinct sub-codes with markedly different no-suspect rates.",
      },
      shoplifting: {
        slug: "shoplifting",
        label: "Shoplifting",
        home_office_candidates: ["Shoplifting"],
        default_campaign_id: "CAMP-02",
        outcome_eligible: true,
        mapping_caveat: "Police-recorded shoplifting omits unreported retail losses (severe dark figure) and varies substantially with store reporting policies and pending backlogs.",
      },
      "theft-from-the-person": {
        slug: "theft-from-the-person",
        label: "Theft from the person",
        home_office_candidates: ["Theft from the person"],
        default_campaign_id: "CAMP-03",
        outcome_eligible: true,
        mapping_caveat: "Covers bags, wallets, and phones stolen without force; does not isolate mobile phones (use CAMP-03 property-flag FOI) and excludes phones taken in robberies or burglaries.",
      },
      robbery: {
        slug: "robbery",
        label: "Robbery",
        home_office_candidates: ["All robbery"],
        default_campaign_id: "CAMP-03",
        outcome_eligible: true,
        mapping_caveat: "Police.uk merges personal and business robbery; robbery investigations mature more slowly than acquisitive theft, creating higher 'Under investigation' shares in recent months.",
      },
      "vehicle-crime": {
        slug: "vehicle-crime",
        label: "Vehicle crime",
        home_office_candidates: ["Vehicle offences"],
        default_campaign_id: "CAMP-09",
        outcome_eligible: true,
        mapping_caveat: "Combines theft of a motor vehicle, theft from a vehicle, aggravated vehicle taking, and vehicle interference.",
      },
      "bicycle-theft": {
        slug: "bicycle-theft",
        label: "Bicycle theft",
        home_office_candidates: ["Bicycle theft"],
        default_campaign_id: "CAMP-01",
        outcome_eligible: true,
        mapping_caveat: "The number of unreported thefts and the availability of frame numbers are unknown here.",
      },
      "other-theft": {
        slug: "other-theft",
        label: "Other theft",
        home_office_candidates: ["All other theft offences"],
        default_campaign_id: "CAMP-03",
        outcome_eligible: true,
        mapping_caveat: "Heterogeneous category covering making off without payment, theft in a dwelling, blackmail-adjacent and miscellaneous thefts.",
      },
      "violent-crime": {
        slug: "violent-crime",
        label: "Violence and sexual offences",
        home_office_candidates: ["Homicide", "Death or serious injury - unlawful driving", "Violence with injury", "Violence without injury", "Stalking and harassment", "Rape", "Other sexual offences"],
        default_campaign_id: "CAMP-07",
        outcome_eligible: true,
        mapping_caveat: "Police.uk 'violent-crime' merges Violence Against the Person (homicide, injury, non-injury, stalking/harassment) WITH Sexual Offences (including rape); never treat as pure assault or compare 1:1 with a single Home Office sub-group without noting this merge.",
      },
      "criminal-damage-arson": {
        slug: "criminal-damage-arson",
        label: "Criminal damage and arson",
        home_office_candidates: ["Criminal damage and arson"],
        default_campaign_id: "CAMP-04",
        outcome_eligible: true,
        mapping_caveat: "The combined local category cannot distinguish arson from other forms of damage.",
      },
      drugs: {
        slug: "drugs",
        label: "Drugs",
        home_office_candidates: ["Trafficking of drugs", "Possession of drugs"],
        default_campaign_id: "CAMP-10",
        outcome_eligible: true,
        mapping_caveat: "Police.uk 'drugs' merges drug possession with indictable drug trafficking/supply; drugs counts reflect proactive police enforcement activity as much as underlying market prevalence.",
      },
      "possession-of-weapons": {
        slug: "possession-of-weapons",
        label: "Possession of weapons",
        home_office_candidates: ["Possession of weapons offences"],
        default_campaign_id: "CAMP-08",
        outcome_eligible: true,
        mapping_caveat: "Includes bladed articles, offensive weapons, and firearms possession; strongly driven by proactive stop-and-search and targeted operations.",
      },
      "public-order": {
        slug: "public-order",
        label: "Public order",
        home_office_candidates: ["Public order offences"],
        default_campaign_id: "CAMP-04",
        outcome_eligible: true,
        mapping_caveat: "Police.uk statuses cannot separate the Home Office evidential difficulty codes.",
      },
      "other-crime": {
        slug: "other-crime",
        label: "Other crime",
        home_office_candidates: ["Miscellaneous crimes against society"],
        default_campaign_id: "CAMP-06",
        outcome_eligible: true,
        mapping_caveat: "Covers miscellaneous notifiable crimes against society (e.g. forgery, perjury, wildlife, obscene publications).",
      },
      "anti-social-behaviour": {
        slug: "anti-social-behaviour",
        label: "Anti-social behaviour",
        home_office_candidates: [],
        default_campaign_id: "CAMP-02",
        outcome_eligible: false,
        mapping_caveat: "Anti-social behaviour (ASB) is NOT a notifiable crime under Home Office Counting Rules; Police.uk never records outcome_status for ASB incidents, so Home Office outcome benchmarks do not apply.",
      },
    };

    const FALLBACK_CAMPAIGN_TITLES = {
      "CAMP-01": "Burglary Evidence Attrition & Reporting Delay",
      "CAMP-02": "Shoplifting Attendance, Value Thresholds & CCTV Evidence Use",
      "CAMP-03": "True Mobile Phone Theft Counts via Property Flags",
      "CAMP-04": "Offence-to-Conviction Cohort Attrition & Court/Prison Bottlenecks",
      "CAMP-05": "FNO Deportation Administrative Funnel & Post-Barrier Latency",
      "CAMP-06": "High-Street Cash-Business Enforcement Yield & POCA Cash Recovery",
      "CAMP-07": "Rape & Serious Sexual Offences — Outcome 15/16 Attrition & CPS Charging Referral Delays",
      "CAMP-08": "Knife, Bladed Article & Firearms Possession — Charges vs Out-of-Court Disposals & Repeat Offending",
      "CAMP-09": "Vehicle Theft & Organised Chop-Shops — Recovery Rates, Tracker Follow-Up & Outcome 18 Attrition",
      "CAMP-10": "Drug Trafficking & County Lines — Supply Charges, Disruption & POCA Confiscation Yield",
    };

    function normalizeKey(str) {
      return String(str || "")
        .toLowerCase()
        .replace(/&/g, "and")
        .replace(/[^a-z0-9]/g, "");
    }

    function normalizeForceRecord(input) {
      if (!input) return null;
      if (typeof input === "string") {
        const hit = FORCE_BY_KEY.get(normalizeKey(input));
        if (hit) return { ...hit };
        return {
          police_uk_id: input.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, ""),
          home_office_name: input,
          display_name: input,
          wdtk_slug: null,
          jurisdiction: "Unknown",
        };
      }
      const candidates = [
        input.police_uk_id,
        input.id,
        input.force_name,
        input.home_office_name,
        input.name,
        input.force,
        input.PFA23NM,
        input.CTRY23NM,
      ];
      for (const c of candidates) {
        if (!c) continue;
        const hit = FORCE_BY_KEY.get(normalizeKey(c));
        if (hit) {
          return {
            ...hit,
            pfa_code: input.pfa_code || input.PFA23CD || input.CTRY23CD || null,
            wdtk_slug: input.wdtk_slug || hit.wdtk_slug,
            jurisdiction: input.jurisdiction || hit.jurisdiction,
            centroid: input.centroid || null,
            bbox: input.bbox || null,
          };
        }
      }
      const rawName = input.force_name || input.name || input.PFA23NM || input.CTRY23NM || input.id || null;
      if (!rawName) return null;
      return {
        police_uk_id: input.police_uk_id || input.id || String(rawName).toLowerCase().replace(/[^a-z0-9]+/g, "-"),
        home_office_name: rawName,
        display_name: rawName,
        pfa_code: input.pfa_code || input.PFA23CD || input.CTRY23CD || null,
        wdtk_slug: input.wdtk_slug || null,
        jurisdiction: input.jurisdiction || "Unknown",
        centroid: input.centroid || null,
        bbox: input.bbox || null,
      };
    }

    // =========================================================================
    // 2. Core Statistical & Numerical Math Primitives (Zero External Deps)
    // =========================================================================

    function roundTo(val, digits = 4) {
      if (val === null || val === undefined || !Number.isFinite(val)) return null;
      const f = Math.pow(10, digits);
      return Math.round(val * f) / f;
    }

    /**
     * Lanczos approximation to ln(Gamma(z)) accurate to ~1e-15 for Re(z) > 0.
     */
    function lgamma(z) {
      if (z <= 0) return Infinity;
      const g = 7;
      const p = [
        0.99999999999980993,
        676.5203681218851,
        -1259.1392167224028,
        771.32342877765313,
        -176.61502916214059,
        12.507343278686905,
        -0.13857109526572012,
        9.9843695780195716e-6,
        1.5056327351493116e-7,
      ];
      if (z < 0.5) {
        return Math.log(Math.PI / Math.sin(Math.PI * z)) - lgamma(1 - z);
      }
      const zm1 = z - 1;
      let x = p[0];
      for (let i = 1; i < p.length; i++) {
        x += p[i] / (zm1 + i);
      }
      const t = zm1 + g + 0.5;
      return 0.5 * Math.log(2 * Math.PI) + (zm1 + 0.5) * Math.log(t) - t + Math.log(x);
    }

    function logFactorial(n) {
      if (n < 0) return -Infinity;
      if (n <= 1) return 0;
      return lgamma(n + 1);
    }

    function logChoose(n, k) {
      if (k < 0 || k > n) return -Infinity;
      if (k === 0 || k === n) return 0;
      return lgamma(n + 1) - lgamma(k + 1) - lgamma(n - k + 1);
    }

    /**
     * High-accuracy complementary error function erfc(x).
     * Uses Numerical Recipes Chebyshev rational approximation (<1.2e-7 max abs err)
     * plus exact asymptotic tail for large |x| > 6 to avoid underflow artifacts.
     */
    function erfc(x) {
      const ax = Math.abs(x);
      if (ax === 0) return 1.0;
      if (ax > 26) return x > 0 ? 0.0 : 2.0;
      const t = 1.0 / (1.0 + 0.5 * ax);
      const ans =
        t *
        Math.exp(
          -ax * ax -
            1.26551223 +
            t *
              (1.00002368 +
                t *
                  (0.37409196 +
                    t *
                      (0.09678418 +
                        t *
                          (-0.18628806 +
                            t *
                              (0.27886807 +
                                t *
                                  (-1.13520398 +
                                    t *
                                      (1.48851587 +
                                        t * (-0.82215223 + t * 0.17087277))))))))
        );
      return x >= 0 ? ans : 2.0 - ans;
    }

    function normalTwoSidedP(z) {
      if (!Number.isFinite(z)) return null;
      return Math.min(1, Math.max(0, erfc(Math.abs(z) / Math.SQRT2)));
    }

    /**
     * Regularized incomplete beta function I_x(a, b) via Lentz continued fraction.
     */
    function betacf(a, b, x) {
      const MAXIT = 200;
      const EPS = 3e-12;
      const FPMIN = 1e-300;
      const qab = a + b;
      const qap = a + 1;
      const qam = a - 1;
      let c = 1;
      let d = 1 - (qab * x) / qap;
      if (Math.abs(d) < FPMIN) d = FPMIN;
      d = 1 / d;
      let h = d;
      for (let m = 1; m <= MAXIT; m++) {
        const m2 = 2 * m;
        let aa = (m * (b - m) * x) / ((qam + m2) * (a + m2));
        d = 1 + aa * d;
        if (Math.abs(d) < FPMIN) d = FPMIN;
        c = 1 + aa / c;
        if (Math.abs(c) < FPMIN) c = FPMIN;
        d = 1 / d;
        h *= d * c;
        aa = (-(a + m) * (qab + m) * x) / ((a + m2) * (qap + m2));
        d = 1 + aa * d;
        if (Math.abs(d) < FPMIN) d = FPMIN;
        c = 1 + aa / c;
        if (Math.abs(c) < FPMIN) c = FPMIN;
        d = 1 / d;
        const del = d * c;
        h *= del;
        if (Math.abs(del - 1) < EPS) break;
      }
      return h;
    }

    function betainc(a, b, x) {
      if (x <= 0) return 0;
      if (x >= 1) return 1;
      const bt = Math.exp(
        lgamma(a + b) - lgamma(a) - lgamma(b) + a * Math.log(x) + b * Math.log(1 - x)
      );
      if (x < (a + 1) / (a + b + 2)) {
        return (bt * betacf(a, b, x)) / a;
      }
      return 1 - (bt * betacf(b, a, 1 - x)) / b;
    }

    function clopperPearsonCI(k, n, alpha = 0.05) {
      if (!Number.isFinite(n) || n <= 0) return { low: null, high: null };
      const kk = Math.max(0, Math.min(n, Math.round(k)));
      const half = alpha / 2;

      let low = 0;
      if (kk > 0) {
        let lo = 0;
        let hi = kk / n;
        for (let i = 0; i < 60; i++) {
          const mid = 0.5 * (lo + hi);
          // P(X >= k) = I_mid(k, n - k + 1)
          const tail = betainc(kk, n - kk + 1, mid);
          if (tail < half) lo = mid;
          else hi = mid;
        }
        low = 0.5 * (lo + hi);
      }

      let high = 1;
      if (kk < n) {
        let lo = kk / n;
        let hi = 1;
        for (let i = 0; i < 60; i++) {
          const mid = 0.5 * (lo + hi);
          // P(X <= k) = 1 - I_mid(k + 1, n - k)
          const tail = 1 - betainc(kk + 1, n - kk, mid);
          if (tail > half) lo = mid;
          else hi = mid;
        }
        high = 0.5 * (lo + hi);
      }
      return { low, high };
    }

    function wilsonCI(k, n, z = Z_95) {
      if (!Number.isFinite(n) || n <= 0) return { low: null, high: null };
      const p = k / n;
      const z2 = z * z;
      const denom = 1 + z2 / n;
      const center = (p + z2 / (2 * n)) / denom;
      const margin = (z / denom) * Math.sqrt((p * (1 - p)) / n + z2 / (4 * n * n));
      return {
        low: Math.max(0, center - margin),
        high: Math.min(1, center + margin),
      };
    }

    function binomLogPmf(k, n, p) {
      if (k < 0 || k > n) return -Infinity;
      if (p <= 0) return k === 0 ? 0 : -Infinity;
      if (p >= 1) return k === n ? 0 : -Infinity;
      return logChoose(n, k) + k * Math.log(p) + (n - k) * Math.log(1 - p);
    }

    function poissonLogPmf(k, lambda) {
      if (k < 0) return -Infinity;
      if (lambda <= 0) return k === 0 ? 0 : -Infinity;
      return k * Math.log(lambda) - lambda - logFactorial(k);
    }

    /**
     * Exact two-sided Binomial test (matches R binom.test).
     */
    function exactBinomialTest(k, n, p0) {
      if (!Number.isFinite(n) || n <= 0 || !Number.isFinite(p0) || p0 < 0 || p0 > 1) {
        return {
          k: k ?? null,
          n: n ?? 0,
          p0: p0 ?? null,
          observed_rate: null,
          ci95_low: null,
          ci95_high: null,
          p_value: null,
          method: "insufficient_data",
        };
      }
      const kk = Math.max(0, Math.min(n, Math.round(k)));
      const ci = clopperPearsonCI(kk, n, 0.05);
      const obsRate = kk / n;

      if (p0 === 0) {
        return {
          k: kk,
          n,
          p0,
          observed_rate: obsRate,
          ci95_low: ci.low,
          ci95_high: ci.high,
          p_value: kk === 0 ? 1 : 0,
          method: "exact_binomial",
        };
      }
      if (p0 === 1) {
        return {
          k: kk,
          n,
          p0,
          observed_rate: obsRate,
          ci95_low: ci.low,
          ci95_high: ci.high,
          p_value: kk === n ? 1 : 0,
          method: "exact_binomial",
        };
      }

      // Find the opposite probability-ordering tail by bisection. Evaluate
      // both tails directly instead of clipping rare outcomes at ±10 SD.
      const method = "exact_binomial";
      const lp = x => binomLogPmf(x, n, p0);
      const mode = Math.min(n, Math.floor((n + 1) * p0));
      const cutoff = lp(kk) + 1e-8;
      const lower = x => x < 0 ? 0 : betainc(n - x, x + 1, 1 - p0);
      const upper = x => x > n ? 0 : betainc(x, n - x + 1, p0);
      let pValue = 1;
      if (cutoff < lp(mode)) {
        let lo = kk < mode ? mode : -1;
        let hi = kk < mode ? n + 1 : mode;
        while (hi - lo > 1) {
          const mid = Math.floor((lo + hi) / 2);
          if ((lp(mid) <= cutoff) === (kk < mode)) hi = mid;
          else lo = mid;
        }
        pValue = Math.min(1, kk < mode ? lower(kk) + upper(hi) : upper(kk) + lower(lo));
      }

      return {
        k: kk,
        n,
        p0,
        observed_rate: obsRate,
        ci95_low: ci.low,
        ci95_high: ci.high,
        p_value: pValue,
        method,
      };
    }

    /**
     * Exact two-sided one-sample Poisson test against fixed mean lambda0.
     */
    function exactOneSamplePoissonP(k, lambda0) {
      if (!Number.isFinite(k) || k < 0 || !Number.isFinite(lambda0) || lambda0 < 0) return null;
      const kk = Math.round(k);
      if (lambda0 === 0) return kk === 0 ? 1 : 0;
      const logPobs = poissonLogPmf(kk, lambda0);
      const tol = 1e-12;
      const sd = Math.sqrt(lambda0);
      const lo = Math.max(0, Math.floor(Math.min(kk, lambda0) - 12 * sd - 40));
      const hi = Math.ceil(Math.max(kk, lambda0) + 12 * sd + 40);
      let sumP = 0;
      for (let x = lo; x <= hi; x++) {
        const lp = poissonLogPmf(x, lambda0);
        if (lp <= logPobs + tol) {
          sumP += Math.exp(lp);
        }
      }
      return Math.min(1, Math.max(0, sumP));
    }

    /**
     * Exact two-sided Fisher's exact test for a 2x2 contingency table:
     *   [[a, b], [c, d]]
     * Returns exact p-value, odds ratio, Haldane-Anscombe OR, risk difference (pp), and 95% CI.
     */
    function fisherExactTest2x2(a, b, c, d) {
      const aa = Math.max(0, Math.round(a || 0));
      const bb = Math.max(0, Math.round(b || 0));
      const cc = Math.max(0, Math.round(c || 0));
      const dd = Math.max(0, Math.round(d || 0));
      const r1 = aa + bb;
      const r2 = cc + dd;
      const c1 = aa + cc;
      const n = r1 + r2;

      if (r1 === 0 || r2 === 0 || n === 0) {
        return {
          table: [
            [aa, bb],
            [cc, dd],
          ],
          p_value: null,
          rate1: r1 > 0 ? aa / r1 : null,
          rate2: r2 > 0 ? cc / r2 : null,
          diff_pp: null,
          diff_ci95_low_pp: null,
          diff_ci95_high_pp: null,
          odds_ratio: null,
          odds_ratio_smoothed: null,
          method: "insufficient_data",
        };
      }

      const p1 = aa / r1;
      const p2 = cc / r2;
      const diff = p1 - p2;
      // Newcombe-Wilson hybrid 95% CI for difference in proportions (well-behaved at 0/1 boundaries)
      const w1 = wilsonCI(aa, r1);
      const w2 = wilsonCI(cc, r2);
      const diffLow = diff - Math.sqrt(Math.pow(p1 - w1.low, 2) + Math.pow(w2.high - p2, 2));
      const diffHigh = diff + Math.sqrt(Math.pow(w1.high - p1, 2) + Math.pow(p2 - w2.low, 2));

      const oddsRatio = bb * cc === 0 ? (aa * dd === 0 ? null : Infinity) : (aa * dd) / (bb * cc);
      const oddsRatioSmoothed = ((aa + 0.5) * (dd + 0.5)) / ((bb + 0.5) * (cc + 0.5));

      const xMin = Math.max(0, c1 - r2);
      const xMax = Math.min(r1, c1);
      const supportWidth = xMax - xMin + 1;

      let pValue;
      let method = "fisher_exact";
      if (supportWidth <= 50000) {
        const denomLog = logChoose(n, c1);
        const logP = (x) => logChoose(r1, x) + logChoose(r2, c1 - x) - denomLog;
        const logPobs = logP(aa);
        const tol = 1e-12;
        let sumP = 0;
        for (let x = xMin; x <= xMax; x++) {
          const lp = logP(x);
          if (lp <= logPobs + tol) {
            sumP += Math.exp(lp);
          }
        }
        pValue = Math.min(1, Math.max(0, sumP));
      } else {
        method = "two_proportion_z_large_n";
        const pPool = c1 / n;
        const se = Math.sqrt(pPool * (1 - pPool) * (1 / r1 + 1 / r2));
        const z = se > 0 ? diff / se : 0;
        pValue = normalTwoSidedP(z);
      }

      return {
        table: [
          [aa, bb],
          [cc, dd],
        ],
        p_value: pValue,
        rate1: p1,
        rate2: p2,
        diff_pp: diff * 100,
        diff_ci95_low_pp: Math.max(-100, diffLow * 100),
        diff_ci95_high_pp: Math.min(100, diffHigh * 100),
        odds_ratio: Number.isFinite(oddsRatio) ? oddsRatio : null,
        odds_ratio_smoothed: oddsRatioSmoothed,
        method,
      };
    }

    function quantile(sortedVals, q) {
      if (!sortedVals || sortedVals.length === 0) return null;
      if (sortedVals.length === 1) return sortedVals[0];
      const pos = (sortedVals.length - 1) * q;
      const base = Math.floor(pos);
      const rest = pos - base;
      if (sortedVals[base + 1] !== undefined) {
        return sortedVals[base] + rest * (sortedVals[base + 1] - sortedVals[base]);
      }
      return sortedVals[base];
    }

    function monthsBetween(m1, m2) {
      const a = parseYearMonth(m1);
      const b = parseYearMonth(m2);
      if (!a || !b) return null;
      return (b.year - a.year) * 12 + (b.month - a.month);
    }

    function parseYearMonth(ym) {
      if (typeof ym !== "string") return null;
      const m = /^(\d{4})-(\d{2})$/.exec(ym.trim());
      if (!m) return null;
      const year = Number(m[1]);
      const month = Number(m[2]);
      if (month < 1 || month > 12) return null;
      return { year, month };
    }

    function formatYearMonth(year, month) {
      return `${String(year).padStart(4, "0")}-${String(month).padStart(2, "0")}`;
    }

    function generateMonthRange(targetMonth, numMonths = 6) {
      const parsed = parseYearMonth(targetMonth);
      if (!parsed) return [];
      const count = Math.max(1, Math.min(36, Math.round(numMonths || 6)));
      const out = [];
      let y = parsed.year;
      let mo = parsed.month - (count - 1);
      while (mo <= 0) {
        mo += 12;
        y -= 1;
      }
      for (let i = 0; i < count; i++) {
        out.push(formatYearMonth(y, mo));
        mo += 1;
        if (mo > 12) {
          mo = 1;
          y += 1;
        }
      }
      return out;
    }

    // =========================================================================
    // SECTION A: Spatial Resolution & Data-Health Gate
    // =========================================================================

    /**
     * Exact Haversine great-circle distance in kilometres.
     */
    function haversineKm(lat1, lng1, lat2, lng2) {
      const a1 = Number(lat1);
      const o1 = Number(lng1);
      const a2 = Number(lat2);
      const o2 = Number(lng2);
      if (![a1, o1, a2, o2].every(Number.isFinite)) return NaN;
      const toRad = Math.PI / 180;
      const dLat = (a2 - a1) * toRad;
      const dLng = (o2 - o1) * toRad;
      const phi1 = a1 * toRad;
      const phi2 = a2 * toRad;
      const sLat = Math.sin(dLat / 2);
      const sLng = Math.sin(dLng / 2);
      const h = sLat * sLat + Math.cos(phi1) * Math.cos(phi2) * sLng * sLng;
      const c = 2 * Math.atan2(Math.sqrt(Math.min(1, h)), Math.sqrt(Math.max(0, 1 - h)));
      return EARTH_RADIUS_KM * c;
    }

    function haversineMeters(lat1, lng1, lat2, lng2) {
      return haversineKm(lat1, lng1, lat2, lng2) * 1000;
    }

    function pointOnSegment(px, py, x1, y1, x2, y2, eps = 1e-10) {
      const cross = Math.abs((py - y1) * (x2 - x1) - (px - x1) * (y2 - y1));
      if (cross > eps * (Math.hypot(x2 - x1, y2 - y1) + 1)) return false;
      const minX = Math.min(x1, x2) - eps;
      const maxX = Math.max(x1, x2) + eps;
      const minY = Math.min(y1, y2) - eps;
      const maxY = Math.max(y1, y2) + eps;
      return px >= minX && px <= maxX && py >= minY && py <= maxY;
    }

    /**
     * Ray-casting point-in-ring test (GeoJSON coordinate order: ring vertices are [lng, lat]).
     * Boundary points count as inside.
     */
    function pointInRing(lng, lat, ring) {
      if (!Array.isArray(ring) || ring.length < 3) return false;
      let inside = false;
      for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
        const xi = ring[i][0];
        const yi = ring[i][1];
        const xj = ring[j][0];
        const yj = ring[j][1];
        if (pointOnSegment(lng, lat, xi, yi, xj, yj)) return true;
        const intersect =
          yi > lat !== yj > lat &&
          lng < ((xj - xi) * (lat - yi)) / (yj - yi) + xi;
        if (intersect) inside = !inside;
      }
      return inside;
    }

    /**
     * Point-in-polygon supporting GeoJSON outer ring + interior holes.
     */
    function pointInPolygon(lng, lat, rings) {
      if (!Array.isArray(rings) || rings.length === 0) return false;
      if (!pointInRing(lng, lat, rings[0])) return false;
      for (let h = 1; h < rings.length; h++) {
        if (pointInRing(lng, lat, rings[h])) return false;
      }
      return true;
    }

    function computeGeometryBbox(geometry) {
      let minLng = Infinity;
      let minLat = Infinity;
      let maxLng = -Infinity;
      let maxLat = -Infinity;
      const visitRing = (ring) => {
        for (let i = 0; i < ring.length; i++) {
          const x = ring[i][0];
          const y = ring[i][1];
          if (x < minLng) minLng = x;
          if (x > maxLng) maxLng = x;
          if (y < minLat) minLat = y;
          if (y > maxLat) maxLat = y;
        }
      };
      if (geometry.type === "Polygon") {
        if (geometry.coordinates[0]) visitRing(geometry.coordinates[0]);
      } else if (geometry.type === "MultiPolygon") {
        for (const poly of geometry.coordinates) {
          if (poly[0]) visitRing(poly[0]);
        }
      }
      return [minLng, minLat, maxLng, maxLat];
    }

    function minDistancePointToGeometryKm(lat, lng, geometry) {
      let minKm = Infinity;
      const checkRing = (ring) => {
        for (let i = 0; i < ring.length; i++) {
          const d = haversineKm(lat, lng, ring[i][1], ring[i][0]);
          if (d < minKm) minKm = d;
        }
      };
      if (geometry.type === "Polygon") {
        for (const ring of geometry.coordinates) checkRing(ring);
      } else if (geometry.type === "MultiPolygon") {
        for (const poly of geometry.coordinates) {
          for (const ring of poly) checkRing(ring);
        }
      }
      return minKm;
    }

    /**
     * Offline ray-casting resolver mapping any (lat, lng) to its UK Police Force Area
     * from GeoJSON Polygon & MultiPolygon features.
     * Enclave-safe: when multiple polygons contain a point (e.g., City of London inside
     * simplified Met boundary without a hole), selects the smallest-bbox containing feature.
     */
    function resolvePointToForce(lat, lng, boundariesGeoJson, options = {}) {
      const la = Number(lat);
      const ln = Number(lng);
      const coastalFallbackKm = Number(options.coastalFallbackKm || 0);

      if (!Number.isFinite(la) || !Number.isFinite(ln) || la < -90 || la > 90 || ln < -180 || ln > 180) {
        return {
          matched: false,
          match_method: "invalid_coordinates",
          force_name: null,
          home_office_name: null,
          police_uk_id: null,
          pfa_code: null,
          wdtk_slug: null,
          jurisdiction: null,
          properties: null,
          error: "Coordinates must be finite lat in [-90,90], lng in [-180,180].",
        };
      }

      let features = [];
      if (Array.isArray(boundariesGeoJson)) {
        features = boundariesGeoJson;
      } else if (boundariesGeoJson && boundariesGeoJson.type === "FeatureCollection") {
        features = boundariesGeoJson.features || [];
      } else if (boundariesGeoJson && boundariesGeoJson.type === "Feature") {
        features = [boundariesGeoJson];
      }

      const matches = [];
      for (const feat of features) {
        if (!feat || !feat.geometry) continue;
        const geom = feat.geometry;
        if (geom.type !== "Polygon" && geom.type !== "MultiPolygon") continue;

        const bbox =
          Array.isArray(feat.bbox) && feat.bbox.length === 4
            ? feat.bbox
            : Array.isArray(feat.properties?.bbox) && feat.properties.bbox.length === 4
              ? feat.properties.bbox
              : computeGeometryBbox(geom);

        if (ln < bbox[0] - 1e-9 || ln > bbox[2] + 1e-9 || la < bbox[1] - 1e-9 || la > bbox[3] + 1e-9) {
          continue;
        }

        let inside = false;
        if (geom.type === "Polygon") {
          inside = pointInPolygon(ln, la, geom.coordinates);
        } else if (geom.type === "MultiPolygon") {
          for (const poly of geom.coordinates) {
            if (pointInPolygon(ln, la, poly)) {
              inside = true;
              break;
            }
          }
        }
        if (inside) {
          const bboxArea = Math.abs((bbox[2] - bbox[0]) * (bbox[3] - bbox[1]));
          matches.push({ feat, bboxArea });
        }
      }

      if (matches.length > 0) {
        matches.sort((a, b) => a.bboxArea - b.bboxArea);
        const winner = matches[0].feat;
        const props = winner.properties || {};
        const norm = normalizeForceRecord(props);
        return {
          matched: true,
          match_method: "polygon",
          force_name: props.force_name || norm?.home_office_name || props.name || null,
          home_office_name: norm?.home_office_name || props.force_name || null,
          display_name: norm?.display_name || props.force_name || null,
          police_uk_id: props.police_uk_id !== undefined ? props.police_uk_id : (norm?.police_uk_id ?? null),
          pfa_code: props.pfa_code || props.PFA23CD || props.CTRY23CD || norm?.pfa_code || null,
          wdtk_slug: props.wdtk_slug || norm?.wdtk_slug || null,
          jurisdiction: props.jurisdiction || norm?.jurisdiction || "England & Wales",
          centroid: props.centroid || null,
          population_mid2025: props.population_mid2025 ?? null,
          households_2025_proj: props.households_2025_proj ?? null,
          suppress_per_capita_default: Boolean(props.suppress_per_capita_default),
          properties: props,
        };
      }

      // Optional coastal simplification tolerance (strictly opt-in via coastalFallbackKm > 0)
      if (coastalFallbackKm > 0 && features.length > 0) {
        let bestFeat = null;
        let bestDist = Infinity;
        for (const feat of features) {
          if (!feat || !feat.geometry) continue;
          const d = minDistancePointToGeometryKm(la, ln, feat.geometry);
          if (d < bestDist) {
            bestDist = d;
            bestFeat = feat;
          }
        }
        if (bestFeat && bestDist <= coastalFallbackKm) {
          const props = bestFeat.properties || {};
          const norm = normalizeForceRecord(props);
          return {
            matched: true,
            match_method: "coastal_boundary_fallback",
            distance_to_boundary_km: roundTo(bestDist, 3),
            force_name: props.force_name || norm?.home_office_name || props.name || null,
            home_office_name: norm?.home_office_name || props.force_name || null,
            display_name: norm?.display_name || props.force_name || null,
            police_uk_id: props.police_uk_id !== undefined ? props.police_uk_id : (norm?.police_uk_id ?? null),
            pfa_code: props.pfa_code || props.PFA23CD || props.CTRY23CD || norm?.pfa_code || null,
            wdtk_slug: props.wdtk_slug || norm?.wdtk_slug || null,
            jurisdiction: props.jurisdiction || norm?.jurisdiction || "England & Wales",
            centroid: props.centroid || null,
            population_mid2025: props.population_mid2025 ?? null,
            households_2025_proj: props.households_2025_proj ?? null,
            suppress_per_capita_default: Boolean(props.suppress_per_capita_default),
            properties: props,
            note: `Point lay ${bestDist.toFixed(2)} km outside simplified coastal boundary; snapped to nearest Police Force Area.`,
          };
        }
      }

      return {
        matched: false,
        match_method: "outside_boundaries",
        force_name: null,
        home_office_name: null,
        display_name: null,
        police_uk_id: null,
        pfa_code: null,
        wdtk_slug: null,
        jurisdiction: "Outside UK Police Force Areas",
        properties: null,
      };
    }

    /**
     * Validate and normalize a UK postcode (Royal Mail PAF pattern).
     */
    function validatePostcode(postcode) {
      if (typeof postcode !== "string") {
        return { valid: false, normalized: "", error: "Postcode must be a string." };
      }
      const cleaned = postcode.trim().toUpperCase().replace(/\s+/g, "");
      if (cleaned.length < 5 || cleaned.length > 7) {
        return {
          valid: false,
          normalized: cleaned,
          error: "Enter a full UK postcode (e.g. SW1A 1AA, M1 1AE, LS1 4DY).",
        };
      }
      const formatted = `${cleaned.slice(0, -3)} ${cleaned.slice(-3)}`;
      const ukPostcodeRx =
        /^(GIR 0AA|[A-PR-UWYZ][A-HK-Y]?\d[A-Z\d]? \d[ABD-HJLNP-UW-Z]{2})$/;
      if (!ukPostcodeRx.test(formatted)) {
        return {
          valid: false,
          normalized: formatted,
          error: `Invalid UK postcode format: "${postcode.trim()}".`,
        };
      }
      return { valid: true, normalized: formatted, compact: cleaned, error: null };
    }

    /**
     * Resolve UK postcode to (lat, lng, PFA, country) via https://api.postcodes.io (open CORS, £0).
     */
    async function lookupPostcode(postcode, options = {}) {
      const check = validatePostcode(postcode);
      if (!check.valid) {
        return {
          ok: false,
          postcode: String(postcode || ""),
          normalized: check.normalized,
          lat: null,
          lng: null,
          error: check.error,
          status: 400,
          source: "postcodes.io",
        };
      }

      const fetchImpl = options.fetchImpl || (typeof fetch === "function" ? fetch : null);
      if (!fetchImpl) {
        return {
          ok: false,
          postcode: check.normalized,
          normalized: check.normalized,
          lat: null,
          lng: null,
          error: "No fetch implementation available in this runtime.",
          status: null,
          source: "postcodes.io",
        };
      }

      const url = `https://api.postcodes.io/postcodes/${encodeURIComponent(check.compact)}`;
      try {
        const res = await fetchImpl(url, {
          method: "GET",
          headers: { Accept: "application/json" },
          signal: options.signal,
        });
        let body = null;
        try {
          body = await res.json();
        } catch (_e) {
          body = null;
        }
        if (!res.ok || !body || body.status !== 200 || !body.result) {
          return {
            ok: false,
            postcode: check.normalized,
            normalized: check.normalized,
            lat: null,
            lng: null,
            status: res.status,
            error:
              (body && body.error) ||
              (res.status === 404
                ? `UK postcode ${check.normalized} was not found in postcodes.io.`
                : `postcodes.io lookup failed with HTTP ${res.status}.`),
            source: "postcodes.io",
          };
        }
        const r = body.result;
        if (!extractCoords({lat: r.latitude, lng: r.longitude})) {
          return {ok: false, status: 200, postcode: check.normalized, normalized: check.normalized,
            lat: null, lng: null, source: "postcodes.io", error: "No usable coordinates for this postcode."};
        }
        const normForce = r.pfa ? normalizeForceRecord(r.pfa) : null;
        return {
          ok: true,
          postcode: r.postcode || check.normalized,
          normalized: check.normalized,
          lat: Number(r.latitude),
          lng: Number(r.longitude),
          country: r.country || null,
          region: r.region || null,
          admin_district: r.admin_district || null,
          pfa: r.pfa || null,
          police_uk_id: normForce ? normForce.police_uk_id : null,
          lsoa: r.lsoa || null,
          msoa: r.msoa || null,
          status: 200,
          error: null,
          source: "postcodes.io",
        };
      } catch (err) {
        const aborted = err && err.name === "AbortError";
        return {
          ok: false,
          aborted,
          postcode: check.normalized,
          normalized: check.normalized,
          lat: null,
          lng: null,
          status: null,
          error: aborted
            ? "Postcode lookup aborted."
            : `Network error contacting postcodes.io: ${err && err.message ? err.message : String(err)}`,
          source: "postcodes.io",
        };
      }
    }

    /**
     * Check Police.uk Data-Health Gate so missing uploads (e.g. GMP 24/24, BTP 20/24,
     * Cumbria/Notts/Sussex gaps, Police Scotland non-coverage) NEVER masquerade as zero crime.
     * Supports BOTH raw data/police_uk_health.json AND slim site/data/health_bundle.json.
     */
    function checkDataHealthGate(forceSlug, targetMonth, healthBundle, options = {}) {
      const norm = normalizeForceRecord(forceSlug);
      const slug = norm ? norm.police_uk_id : String(forceSlug || "").toLowerCase().trim();
      const forceName = norm ? norm.display_name : String(forceSlug || "Unknown force");
      const checkedMonths =
        Array.isArray(options.months) && options.months.length > 0
          ? [...options.months]
          : targetMonth
            ? [targetMonth]
            : [];

      // Explicit Police Scotland gate: never published to Police.uk
      if (slug === "police-scotland" || slug === "scotland") {
        return {
          force_id: "police-scotland",
          force_name: "Police Scotland",
          jurisdiction: "Scotland",
          target_month: targetMonth || null,
          checked_months: checkedMonths,
          status: "UNSUPPORTED_JURISDICTION",
          severity: "critical",
          is_target_month_available: false,
          allow_zero_crime_interpretation: false,
          missing_months_in_window: checkedMonths,
          backfilled_months_in_window: [],
          missing_count_24m: null,
          backfilled_count_24m: null,
          latest_available_month: null,
          reporting_lag_days: null,
          known_issues: [
            "Police Scotland does not publish street-level crime to Police.uk (separate Scots law & Scottish Crime Recording Standard).",
          ],
          caveats: [
            "Police Scotland is excluded from data.police.uk. Any zero count from Police.uk API represents jurisdictional non-coverage, NOT zero crime. Use Scottish Government Recorded Crime & FOISA 2002 requests.",
          ],
          summary_message:
            "Police Scotland is not covered by Police.uk street-level data. Do NOT interpret empty API responses as zero crime.",
        };
      }

      if (!healthBundle || typeof healthBundle !== "object") {
        return {
          force_id: slug || null,
          force_name: forceName,
          jurisdiction: norm?.jurisdiction || "Unknown",
          target_month: targetMonth || null,
          checked_months: checkedMonths,
          status: "NO_HEALTH_DATA",
          severity: "warning",
          is_target_month_available: null,
          allow_zero_crime_interpretation: false,
          missing_months_in_window: [],
          unaudited_months_in_window: checkedMonths,
          backfilled_months_in_window: [],
          missing_count_24m: null,
          backfilled_count_24m: null,
          latest_available_month: null,
          reporting_lag_days: null,
          known_issues: [],
          caveats: ["Police.uk data-health bundle not loaded; upload completeness could not be verified."],
          summary_message: "Police.uk upload health could not be verified (health bundle unavailable).",
        };
      }

      // Support BOTH raw data/police_uk_health.json AND slim site/data/health_bundle.json
      const isSlim = Boolean(healthBundle.police_uk && Array.isArray(healthBundle.police_uk.force_rows));
      const latestMonth = isSlim
        ? healthBundle.police_uk.latest_month
        : healthBundle.metadata?.latest_available_month || null;
      const lagDays = isSlim
        ? healthBundle.police_uk.reporting_lag_days
        : healthBundle.metadata?.reporting_lag_days_from_month_end ?? null;
      const windowMonths = isSlim
        ? healthBundle.police_uk.months || []
        : healthBundle.metadata?.window_months || [];
      const rows = isSlim ? healthBundle.police_uk.force_rows : healthBundle.forces || [];

      const row = rows.find((r) => {
        if (!r) return false;
        const rNorm = normalizeForceRecord(r);
        return (
          r.id === slug ||
          (rNorm && rNorm.police_uk_id === slug) ||
          normalizeKey(r.name) === normalizeKey(forceSlug)
        );
      });

      if (!row) {
        return {
          force_id: slug || null,
          force_name: forceName,
          jurisdiction: norm?.jurisdiction || "Unknown",
          target_month: targetMonth || null,
          checked_months: checkedMonths,
          status: "UNKNOWN_FORCE",
          severity: "warning",
          is_target_month_available: false,
          allow_zero_crime_interpretation: false,
          missing_months_in_window: checkedMonths,
          backfilled_months_in_window: [],
          missing_count_24m: null,
          backfilled_count_24m: null,
          latest_available_month: latestMonth,
          reporting_lag_days: lagDays,
          known_issues: [],
          caveats: [`Force "${forceSlug}" was not found in the Police.uk upload-health audit.`],
          summary_message: `Force "${forceName}" not found in Police.uk upload-health audit; treat zero counts with caution.`,
        };
      }

      const monthLookup = (m) => {
        if (isSlim) {
          const cell = row.by_month && row.by_month[m];
          return cell ? { status: cell.s, delay: cell.d } : null;
        }
        const cell = row.months && row.months[m];
        return cell ? { status: cell.street_crime, delay: cell.delay_months } : null;
      };

      const missingInWindow = [];
      const backfilledInWindow = [];
      const unpublishedInWindow = [];
      const unaudited = [];

      for (const m of checkedMonths) {
        if (latestMonth && m > latestMonth) {
          unpublishedInWindow.push(m);
          continue;
        }
        const cell = monthLookup(m);
        if (!cell || !["missing", "available", "available_with_caveat", "backfilled_late"].includes(cell.status)) {
          unaudited.push(m);
          continue;
        }
        if (cell.status === "missing") {
          missingInWindow.push(m);
        } else if (cell.status === "backfilled_late") {
          backfilledInWindow.push({ month: m, delay_months: cell.delay });
        }
      }

      const missingCount24m = isSlim
        ? row.missing_count ?? 0
        : row.street_crime_still_missing_count ?? 0;
      const backfilledCount24m = isSlim
        ? row.backfilled_count ?? 0
        : row.street_crime_backfilled_late_count ?? 0;

      const knownIssues = [];
      if (Array.isArray(row.known_issues)) {
        for (const issue of row.known_issues) {
          knownIssues.push(
            typeof issue === "string"
              ? issue
              : issue.summary || issue.description || issue.detail || issue.notice || JSON.stringify(issue)
          );
        }
      } else if (row.has_caveat) {
        knownIssues.push(`${row.name} carries an active Police.uk known-issue caveat.`);
      }

      const targetCell = targetMonth ? monthLookup(targetMonth) : null;
      const targetUnpublished = Boolean(targetMonth && latestMonth && targetMonth > latestMonth);
      const targetMissing = Boolean(targetCell && targetCell.status === "missing");

      const caveats = [COURT_BLACKOUT_CAVEAT];
      if (row.id === "northern-ireland") {
        caveats.push(
          "PSNI anti-double-count caveat: Northern Ireland street-level data appears on Police.uk AND in separate PSNI statistical releases; never sum both."
        );
      }
      if (row.id === "avon-and-somerset") {
        caveats.push(
          "Police.uk known issue: Avon and Somerset omits coordinates on ~2,000 street-crime records/month (since Oct 2015), depressing local spatial counts."
        );
      }
      if (row.id === "devon-and-cornwall") {
        caveats.push(
          "Police.uk known issue: Devon and Cornwall outcome statuses have reliability flags since Nov 2022; cross-check against Home Office outcomes."
        );
      }
      for (const ki of knownIssues) {
        if (!caveats.includes(ki)) caveats.push(ki);
      }

      let status = "OK";
      let severity = "ok";
      let allowZero = true;
      let summary = `${row.name} Police.uk street-crime uploads are present for the selected window (latest audited month: ${latestMonth || "n/a"}).`;

      if (checkedMonths.length > 0 && missingInWindow.length === checkedMonths.length) {
        status = "BLACKOUT_MISSING";
        severity = "critical";
        allowZero = false;
        summary = `DATA BLACKOUT — ${row.name} is missing ${missingCount24m}/${windowMonths.length || 24} audited months on Police.uk (${missingInWindow.length}/${checkedMonths.length} in requested window). Missing uploads MUST NEVER be interpreted as zero crime!`;
        caveats.unshift(summary);
      } else if (targetUnpublished) {
        status = "NOT_YET_PUBLISHED";
        severity = "critical";
        allowZero = false;
        summary = `Target month ${targetMonth} is newer than the latest Police.uk release (${latestMonth}; ~${lagDays ?? 57}-day reporting lag). Zero counts reflect publication lag, not zero crime.`;
        caveats.unshift(summary);
      } else if (targetMissing) {
        status = "TARGET_MONTH_MISSING";
        severity = "critical";
        allowZero = false;
        summary = `MISSING UPLOAD — ${row.name} has NO Police.uk street-crime upload for target month ${targetMonth} (${missingCount24m}/${windowMonths.length || 24} audited months missing). Do NOT treat zero incidents as zero crime.`;
        caveats.unshift(summary);
      } else if (unaudited.length > 0) {
        status = "UNAUDITED_MONTHS";
        severity = unaudited.includes(targetMonth) ? "critical" : "warning";
        allowZero = false;
        summary = "Upload coverage could not be verified for " + unaudited.join(", ") + ". Those months are excluded.";
        caveats.unshift(summary);
      } else if (missingInWindow.length > 0 || unpublishedInWindow.length > 0) {
        status = "WINDOW_PARTIAL_MISSING";
        severity = "warning";
        allowZero = false;
        const gapList = [...missingInWindow, ...unpublishedInWindow].join(", ");
        summary = `PARTIAL UPLOAD GAP — ${row.name} is missing Police.uk data for ${gapList}. Temporal baselines exclude missing months to avoid distorting IRR.`;
        caveats.unshift(summary);
      } else if (backfilledInWindow.length > 0 || knownIssues.length > 0) {
        status = "OK_WITH_CAVEAT";
        severity = "warning";
        allowZero = true;
        const bfText =
          backfilledInWindow.length > 0
            ? ` ${backfilledInWindow.length} month(s) in window were backfilled late.`
            : "";
        summary = `${row.name} street-crime uploads are present with active data-quality caveats.${bfText}`;
      }

      return {
        force_id: row.id,
        force_name: row.name,
        jurisdiction: row.jurisdiction || norm?.jurisdiction || "England & Wales",
        target_month: targetMonth || null,
        checked_months: checkedMonths,
        status,
        severity,
        is_target_month_available: !targetMissing && !targetUnpublished && !unaudited.includes(targetMonth),
        allow_zero_crime_interpretation: allowZero,
        missing_months_in_window: missingInWindow,
        unpublished_months_in_window: unpublishedInWindow,
        unaudited_months_in_window: unaudited,
        backfilled_months_in_window: backfilledInWindow,
        missing_count_24m: missingCount24m,
        backfilled_count_24m: backfilledCount24m,
        latest_available_month: latestMonth,
        reporting_lag_days: lagDays,
        known_issues: knownIssues,
        caveats,
        summary_message: summary,
      };
    }

    // =========================================================================
    // SECTION B: Live Multi-Month Street-Crime & Outcomes Fetcher
    // =========================================================================

    /**
     * Construct an 8-vertex spherical octagon around (lat, lng) at radiusKm
     * formatted for Police.uk API poly=lat1,lng1:lat2,lng2:... parameter.
     */
    function buildOctagonPolygon(lat, lng, radiusKm = 1.0) {
      const la = Number(lat);
      const ln = Number(lng);
      const rKm = Math.max(0.1, Math.min(10.0, Number(radiusKm) || 1.0));
      const toRad = Math.PI / 180;
      const toDeg = 180 / Math.PI;
      const phi1 = la * toRad;
      const lam1 = ln * toRad;
      const angDist = rKm / EARTH_RADIUS_KM;

      const vertices = [];
      const geojsonRing = [];
      const parts = [];
      for (let k = 0; k < 8; k++) {
        const bearing = (2 * Math.PI * k) / 8;
        const sinPhi2 =
          Math.sin(phi1) * Math.cos(angDist) +
          Math.cos(phi1) * Math.sin(angDist) * Math.cos(bearing);
        const phi2 = Math.asin(Math.max(-1, Math.min(1, sinPhi2)));
        const y = Math.sin(bearing) * Math.sin(angDist) * Math.cos(phi1);
        const x = Math.cos(angDist) - Math.sin(phi1) * Math.sin(phi2);
        const lam2 = lam1 + Math.atan2(y, x);
        const vLat = roundTo(phi2 * toDeg, 6);
        const vLng = roundTo(lam2 * toDeg, 6);
        vertices.push({ lat: vLat, lng: vLng });
        geojsonRing.push([vLng, vLat]);
        parts.push(`${vLat.toFixed(6)},${vLng.toFixed(6)}`);
      }
      // Close GeoJSON ring
      geojsonRing.push(geojsonRing[0]);

      return {
        center: { lat: la, lng: ln },
        radius_km: rKm,
        area_km2: roundTo(2 * Math.SQRT2 * rKm * rKm, 6),
        vertices,
        geojsonRing,
        polyParam: parts.join(":"),
      };
    }

    function sleep(ms, signal) {
      return new Promise((resolve, reject) => {
        if (signal && signal.aborted) {
          const err = new Error("Aborted");
          err.name = "AbortError";
          return reject(err);
        }
        const timer = setTimeout(() => {
          if (signal) signal.removeEventListener("abort", onAbort);
          resolve();
        }, ms);
        function onAbort() {
          clearTimeout(timer);
          const err = new Error("Aborted");
          err.name = "AbortError";
          reject(err);
        }
        if (signal) signal.addEventListener("abort", onAbort, { once: true });
      });
    }

    function normalizePoliceUkIncident(raw, fallbackMonth) {
      if (!raw || typeof raw !== "object") return null;
      const loc = raw.location || {};
      const street = loc.street || {};
      const { lat, lng } = extractCoords(raw) || {};
      const hasCoords = lat !== undefined && lng !== undefined;
      return {
        id: raw.id ?? null,
        persistent_id: raw.persistent_id || "",
        category: raw.category || "unknown",
        month: raw.month || fallbackMonth || null,
        lat: hasCoords ? lat : null,
        lng: hasCoords ? lng : null,
        street_id: street.id ?? raw.street_id ?? null,
        street_name: street.name || raw.street_name || "Unknown location",
        location_type: raw.location_type || null,
        location_subtype: raw.location_subtype || null,
        outcome_status: raw.outcome_status || null,
        outcome_category: raw.outcome_status?.category || null,
        outcome_date: raw.outcome_status?.date || null,
        outcome_bucket: classifyPoliceUkOutcome(raw.outcome_status),
        context: raw.context || "",
        // Preserve raw location structure for interoperability
        location: raw.location || (hasCoords ? { latitude: String(lat), longitude: String(lng), street: { id: street.id ?? null, name: street.name || "Unknown location" } } : null),
      };
    }

    /**
     * Polite, throttled, AbortSignal-aware multi-month Police.uk street-crime fetcher.
     * Fetches target category + all-crime baseline across 3–12 months + locate-neighbourhood metadata.
     * Enforces maxConcurrent (<=3), spacingMs (>=150ms), and automatic 429 retry backoff.
     */
    async function fetchLocalCrimeWindow({
      lat,
      lng,
      category = "all-crime",
      months = [],
      targetMonth = null,
      numMonths = 6,
      radiusKm = null,
      signal = undefined,
      onProgress = null,
      fetchImpl = null,
      maxConcurrent = 3,
      spacingMs = 150,
      maxRetries = 3,
      includeAllCrime = true,
      includeNeighbourhood = true,
    } = {}) {
      const fetcher = fetchImpl || (typeof fetch === "function" ? fetch : null);
      if (!fetcher) {
        throw new Error("No fetch implementation available for fetchLocalCrimeWindow.");
      }

      const la = Number(lat);
      const ln = Number(lng);
      if (!Number.isFinite(la) || !Number.isFinite(ln)) {
        throw new Error("Valid numeric lat and lng are required.");
      }

      const monthList =
        Array.isArray(months) && months.length > 0
          ? [...new Set(months)].sort()
          : targetMonth
            ? generateMonthRange(targetMonth, numMonths)
            : [];

      if (!monthList.length || monthList.some(m => !parseYearMonth(m))) {
        throw new Error("Provide either a non-empty months[] array or targetMonth.");
      }

      const cleanCategory = String(category || "all-crime").toLowerCase().trim();
      if (!Object.hasOwn(POLICE_UK_CATEGORIES, cleanCategory)) throw new Error("Unknown Police.uk street category.");
      const usePoly = radiusKm !== null && radiusKm !== undefined && radiusKm !== "default" && Number(radiusKm) > 0;
      const polygon = usePoly ? buildOctagonPolygon(la, ln, Number(radiusKm)) : null;
      const queryAreaKm2 = usePoly
        ? polygon.area_km2
        : roundTo(Math.PI * DEFAULT_POLICE_UK_MILE_KM * DEFAULT_POLICE_UK_MILE_KM, 6);

      const baseQuery = usePoly
        ? `poly=${encodeURIComponent(polygon.polyParam)}`
        : `lat=${encodeURIComponent(la.toFixed(6))}&lng=${encodeURIComponent(ln.toFixed(6))}`;

      const jobs = [];
      if (includeNeighbourhood) {
        jobs.push({
          kind: "neighbourhood",
          month: null,
          category: null,
          url: `https://data.police.uk/api/locate-neighbourhood?q=${encodeURIComponent(la.toFixed(6))},${encodeURIComponent(ln.toFixed(6))}`,
        });
      }

      for (const m of monthList) {
        jobs.push({
          kind: "target",
          month: m,
          category: cleanCategory,
          url: `https://data.police.uk/api/crimes-street/${encodeURIComponent(cleanCategory)}?${baseQuery}&date=${encodeURIComponent(m)}`,
        });
      }

      if (includeAllCrime && cleanCategory !== "all-crime") {
        for (const m of monthList) {
          jobs.push({
            kind: "all_crime",
            month: m,
            category: "all-crime",
            url: `https://data.police.uk/api/crimes-street/all-crime?${baseQuery}&date=${encodeURIComponent(m)}`,
          });
        }
      }

      const concurrency = Math.max(1, Math.min(3, Math.round(maxConcurrent || 3)));
      const minSpacing = Math.max(0, Number(spacingMs ?? 150));
      const retries = Math.max(0, Math.min(5, Math.round(maxRetries ?? 3)));

      let lastLaunchAt = 0;
      let spacingChain = Promise.resolve();
      function acquireStartSlot() {
        spacingChain = spacingChain.then(async () => {
          if (signal && signal.aborted) {
            const err = new Error("Aborted");
            err.name = "AbortError";
            throw err;
          }
          const now = Date.now();
          const wait = Math.max(0, lastLaunchAt + minSpacing - now);
          if (wait > 0) await sleep(wait, signal);
          lastLaunchAt = Date.now();
        });
        return spacingChain;
      }

      async function executeJob(job) {
        let attempt = 0;
        while (true) {
          await acquireStartSlot();
          if (signal && signal.aborted) {
            const err = new Error("Aborted");
            err.name = "AbortError";
            throw err;
          }
          try {
            const res = await fetcher(job.url, {
              method: "GET",
              headers: { Accept: "application/json" },
              signal,
            });
            if (res.status === 429 && attempt < retries) {
              attempt += 1;
              const retryAfterHeader = res.headers && typeof res.headers.get === "function" ? res.headers.get("retry-after") : null;
              const retrySec = retryAfterHeader ? Number(retryAfterHeader) : NaN;
              const delayMs = Number.isFinite(retrySec) && retrySec > 0 ? retrySec * 1000 : 400 * Math.pow(2, attempt - 1);
              if (delayMs > 15000) return { ok: false, job, status: res.status, error: "Rate limited. Retry later.", data: null };
              await sleep(delayMs, signal);
              continue;
            }
            if ((res.status === 502 || res.status === 504) && attempt < retries) {
              attempt += 1;
              await sleep(300 * Math.pow(2, attempt - 1), signal);
              continue;
            }
            if (!res.ok) {
              const hint =
                res.status === 503
                  ? "HTTP 503 (Police.uk caps custom polygons at 10,000 crimes/month or temporary overload — try a smaller radius)."
                  : `HTTP ${res.status}`;
              return { ok: false, job, status: res.status, error: hint, data: null };
            }
            const data = await res.json();
            if (job.kind !== "neighbourhood" && (!Array.isArray(data) ||
              data.some(row => !row || row.month !== job.month || !row.category ||
                (job.category !== "all-crime" && row.category !== job.category)))) {
              return { ok: false, job, status: res.status, error: "Unexpected Police.uk payload, month or category", data: null };
            }
            return { ok: true, job, status: res.status, error: null, data };
          } catch (err) {
            if (err && err.name === "AbortError") throw err;
            if (attempt < retries) {
              attempt += 1;
              await sleep(300 * Math.pow(2, attempt - 1), signal);
              continue;
            }
            return {
              ok: false,
              job,
              status: null,
              error: err && err.message ? err.message : String(err),
              data: null,
            };
          }
        }
      }

      const results = new Array(jobs.length);
      let cursor = 0;
      let completed = 0;
      let failed = 0;

      async function worker() {
        while (true) {
          if (signal && signal.aborted) {
            const err = new Error("Aborted");
            err.name = "AbortError";
            throw err;
          }
          const idx = cursor++;
          if (idx >= jobs.length) return;
          const job = jobs[idx];
          const res = await executeJob(job);
          results[idx] = res;
          completed += 1;
          if (!res.ok) failed += 1;
          if (typeof onProgress === "function") {
            try {
              onProgress({
                completed,
                total: jobs.length,
                failed,
                kind: job.kind,
                month: job.month,
                category: job.category,
                ok: res.ok,
                status: res.status,
              });
            } catch (_e) {
              // Never fail fetch pipeline on progress callback error
            }
          }
        }
      }

      const workers = [];
      for (let w = 0; w < Math.min(concurrency, jobs.length); w++) {
        workers.push(worker());
      }
      await Promise.all(workers);

      let neighbourhood = null;
      const targetRaw = [];
      const allRaw = [];
      const targetSucceededMonths = [];
      const targetFailedMonths = [];
      const allCrimeSucceededMonths = [];
      const allCrimeFailedMonths = [];
      const failures = [];

      const dedupeAdd = (arr, seen, items, month) => {
        if (!Array.isArray(items)) return;
        for (const raw of items) {
          const norm = normalizePoliceUkIncident(raw, month);
          if (!norm) continue;
          const key = norm.persistent_id
            ? `pid:${norm.persistent_id}:${norm.month}`
            : norm.id !== null
              ? `id:${norm.id}:${norm.month}`
              : `anon:${norm.category}:${norm.month}:${norm.lat}:${norm.lng}:${arr.length}`;
          if (seen.has(key)) continue;
          seen.add(key);
          arr.push(norm);
        }
      };

      const targetSeen = new Set();
      const allSeen = new Set();

      for (const r of results) {
        if (!r) continue;
        if (r.job.kind === "neighbourhood") {
          if (r.ok && r.data) {
            neighbourhood = {
              force: r.data.force || null,
              neighbourhood: r.data.neighbourhood || null,
            };
          } else {
            failures.push({
              kind: "neighbourhood",
              month: null,
              category: null,
              status: r.status,
              error: r.error,
              url: r.job.url,
            });
          }
        } else if (r.job.kind === "target") {
          if (r.ok) {
            targetSucceededMonths.push(r.job.month);
            dedupeAdd(targetRaw, targetSeen, r.data, r.job.month);
          } else {
            targetFailedMonths.push(r.job.month);
            failures.push({
              kind: "target",
              month: r.job.month,
              category: r.job.category,
              status: r.status,
              error: r.error,
              url: r.job.url,
            });
          }
        } else if (r.job.kind === "all_crime") {
          if (r.ok) {
            allCrimeSucceededMonths.push(r.job.month);
            dedupeAdd(allRaw, allSeen, r.data, r.job.month);
          } else {
            allCrimeFailedMonths.push(r.job.month);
            failures.push({
              kind: "all_crime",
              month: r.job.month,
              category: "all-crime",
              status: r.status,
              error: r.error,
              url: r.job.url,
            });
          }
        }
      }

      const finalAllCrimes = cleanCategory === "all-crime" ? targetRaw : allRaw;

      return {
        query: {
          lat: la,
          lng: ln,
          category: cleanCategory,
          months: monthList,
          radius_km: usePoly ? Number(radiusKm) : DEFAULT_POLICE_UK_MILE_KM,
          query_mode: usePoly ? "custom_octagon_poly" : "default_1mile_point",
          study_area_km2: queryAreaKm2,
          polygon,
        },
        neighbourhood,
        target_incidents: targetRaw,
        all_incidents: finalAllCrimes,
        succeeded_months: targetSucceededMonths.sort(),
        failed_months: targetFailedMonths.sort(),
        all_crime_succeeded_months:
          cleanCategory === "all-crime" ? targetSucceededMonths.sort() : allCrimeSucceededMonths.sort(),
        all_crime_failed_months:
          cleanCategory === "all-crime" ? targetFailedMonths.sort() : allCrimeFailedMonths.sort(),
        failures,
        partial_failure: failures.length > 0,
        fetched_at_utc: new Date().toISOString(),
      };
    }

    // =========================================================================
    // SECTION C: Spatial Point-Process & Repeat-Location Concentration
    // =========================================================================

    function extractCoords(inc) {
      if (!inc) return null;
      const numeric = (v) => (typeof v === "number" || (typeof v === "string" && v.trim())) ? Number(v) : NaN;
      const lat = numeric(inc.lat ?? inc.location?.latitude);
      const lng = numeric(inc.lng ?? inc.location?.longitude);
      if (!Number.isFinite(lat) || !Number.isFinite(lng) || Math.abs(lat) > 90 || Math.abs(lng) > 180) return null;
      return { lat, lng };
    }

    function computeClarkEvansFromPoints(pts, studyAreaKm2) {
      const n = pts.length;
      if (n < 2 || !Number.isFinite(studyAreaKm2) || studyAreaKm2 <= 0) {
        return {
          n_points: n,
          study_area_km2: roundTo(studyAreaKm2, 4),
          r_obs_km: null,
          r_exp_km: null,
          R: null,
          se_km: null,
          z_score: null,
          p_value: null,
          interpretation: "Insufficient points (need >= 2 geolocated incidents).",
          zero_distance_ties_count: 0,
          zero_distance_ties_pct: null,
        };
      }

      // Compute exact nearest-neighbour Haversine distances.
      // For n <= 600 use direct O(n^2); for larger n use latitude-sorted sweep bound.
      let sumNN = 0;
      let zeroTies = 0;
      const degPerKmLat = 1 / 110.574;

      if (n <= 600) {
        for (let i = 0; i < n; i++) {
          let minD = Infinity;
          const aLat = pts[i].lat;
          const aLng = pts[i].lng;
          for (let j = 0; j < n; j++) {
            if (i === j) continue;
            const d = haversineKm(aLat, aLng, pts[j].lat, pts[j].lng);
            if (d < minD) {
              minD = d;
              if (minD === 0) break;
            }
          }
          if (minD <= 1e-9) zeroTies += 1;
          sumNN += minD;
        }
      } else {
        const sorted = pts.map((p, idx) => ({ lat: p.lat, lng: p.lng, idx })).sort((a, b) => a.lat - b.lat);
        for (let i = 0; i < n; i++) {
          let minD = Infinity;
          const aLat = sorted[i].lat;
          const aLng = sorted[i].lng;
          // Sweep upward and downward in latitude; stop as soon as deltaLat alone exceeds minD
          for (let j = i + 1; j < n; j++) {
            if ((sorted[j].lat - aLat) / degPerKmLat >= minD) break;
            const d = haversineKm(aLat, aLng, sorted[j].lat, sorted[j].lng);
            if (d < minD) {
              minD = d;
              if (minD === 0) break;
            }
          }
          if (minD > 0) {
            for (let j = i - 1; j >= 0; j--) {
              if ((aLat - sorted[j].lat) / degPerKmLat >= minD) break;
              const d = haversineKm(aLat, aLng, sorted[j].lat, sorted[j].lng);
              if (d < minD) {
                minD = d;
                if (minD === 0) break;
              }
            }
          }
          if (minD <= 1e-9) zeroTies += 1;
          sumNN += minD;
        }
      }

      const rObs = sumNN / n;
      const density = n / studyAreaKm2;
      const rExp = 0.5 / Math.sqrt(density);
      const R = rObs / rExp;
      // Anonymised locations occupy a discrete street network with an unknown
      // exposure surface. The continuous CSR standard error does not apply.
      return {
        n_points: n,
        study_area_km2: roundTo(studyAreaKm2, 4),
        density_per_km2: roundTo(density, 3),
        r_obs_km: roundTo(rObs, 5),
        r_obs_m: roundTo(rObs * 1000, 2),
        r_exp_km: roundTo(rExp, 5),
        r_exp_m: roundTo(rExp * 1000, 2),
        R: roundTo(R, 4),
        se_km: null,
        z_score: null,
        p_value: null,
        interpretation: DISCRETIZATION_CAVEAT,
        zero_distance_ties_count: zeroTies,
        zero_distance_ties_pct: roundTo((100 * zeroTies) / n, 2),
      };
    }

    /**
     * Exact Gini coefficient over non-negative counts array.
     */
    function computeGini(counts) {
      if (!Array.isArray(counts) || counts.length === 0) return null;
      const K = counts.length;
      if (K === 1) return 0;
      const sorted = [...counts].map((v) => Math.max(0, Number(v) || 0)).sort((a, b) => a - b);
      const total = sorted.reduce((acc, v) => acc + v, 0);
      if (total <= 0) return 0;
      let weightedSum = 0;
      for (let i = 0; i < K; i++) {
        weightedSum += (2 * (i + 1) - K - 1) * sorted[i];
      }
      return weightedSum / (K * total);
    }

    /**
     * Section C: Spatial Point-Process & Repeat-Location Concentration.
     */
    function analyzeSpatial(incidents, anchor, options = {}) {
      const list = Array.isArray(incidents) ? incidents : [];
      const {lat:aLat, lng:aLng} = extractCoords(anchor) || {};
      const hasAnchor = Number.isFinite(aLat) && Number.isFinite(aLng);

      let studyAreaKm2 = Number(options.studyAreaKm2);
      let areaBasis = "explicit_study_area";
      if (!Number.isFinite(studyAreaKm2) || studyAreaKm2 <= 0) {
        const rKm = Number(options.radiusKm);
        if (Number.isFinite(rKm) && rKm > 0) {
          if (options.queryMode === "custom_octagon_poly" || options.shape === "octagon") {
            studyAreaKm2 = 2 * Math.SQRT2 * rKm * rKm;
            areaBasis = `octagon_radius_${rKm}km`;
          } else {
            studyAreaKm2 = Math.PI * rKm * rKm;
            areaBasis = `circle_radius_${rKm}km`;
          }
        } else {
          studyAreaKm2 = Math.PI * DEFAULT_POLICE_UK_MILE_KM * DEFAULT_POLICE_UK_MILE_KM;
          areaBasis = "default_police_uk_1mile_circle";
        }
      }

      const bands = [
        { label: "0–250m", min_km: 0, max_km: 0.25, count: 0 },
        { label: "250–500m", min_km: 0.25, max_km: 0.5, count: 0 },
        { label: "500m–1km", min_km: 0.5, max_km: 1.0, count: 0 },
        { label: "1–1.6km", min_km: 1.0, max_km: 1.6, count: 0 },
        { label: ">1.6km", min_km: 1.6, max_km: null, count: 0 },
      ];

      const geolocated = [];
      const distancesKm = [];
      let missingCoords = 0;
      const streetMap = new Map();

      for (const raw of list) {
        const coords = extractCoords(raw);
        if (!coords) {
          missingCoords += 1;
          continue;
        }
        const distKm = hasAnchor ? haversineKm(aLat, aLng, coords.lat, coords.lng) : null;
        geolocated.push({ lat: coords.lat, lng: coords.lng, distKm, raw });

        if (distKm !== null && Number.isFinite(distKm)) {
          distancesKm.push(distKm);
          if (distKm < 0.25) bands[0].count += 1;
          else if (distKm < 0.5) bands[1].count += 1;
          else if (distKm < 1.0) bands[2].count += 1;
          else if (distKm < 1.6) bands[3].count += 1;
          else bands[4].count += 1;
        }

        const streetIdRaw = raw.street_id ?? raw.location?.street?.id ?? null;
        const streetName = raw.street_name || raw.location?.street?.name || "Unknown street";
        const streetKey =
          streetIdRaw !== null && streetIdRaw !== undefined && streetIdRaw !== ""
            ? `id:${streetIdRaw}`
            : `xy:${coords.lat.toFixed(5)},${coords.lng.toFixed(5)}`;

        let entry = streetMap.get(streetKey);
        if (!entry) {
          entry = {
            street_id: streetIdRaw,
            street_name: streetName,
            lat: coords.lat,
            lng: coords.lng,
            distance_km: distKm !== null ? roundTo(distKm, 4) : null,
            count: 0,
            no_suspect_count: 0,
            formal_count: 0,
            under_investigation_count: 0,
          };
          streetMap.set(streetKey, entry);
        }
        entry.count += 1;
        if (raw.category === "anti-social-behaviour") continue;
        entry.eligible_count = (entry.eligible_count || 0) + 1;
        const bucket = raw.outcome_bucket || classifyPoliceUkOutcome(raw.outcome_status);
        if (bucket === "No suspect identified") entry.no_suspect_count += 1;
        else if (bucket === "Awaiting court / Formal") entry.formal_count += 1;
        else if (bucket === "Under investigation") entry.under_investigation_count += 1;
      }

      const nGeo = geolocated.length;
      const sortedD = [...distancesKm].sort((a, b) => a - b);
      const meanD = sortedD.length > 0 ? sortedD.reduce((s, v) => s + v, 0) / sortedD.length : null;

      const distanceBands = bands.map((b) => ({
        ...b,
        share_pct: nGeo > 0 ? roundTo((100 * b.count) / nGeo, 2) : 0,
      }));

      // Raw Clark-Evans (all incidents) AND unique snap-point Clark-Evans (discretization sensitivity check)
      const clarkEvans = computeClarkEvansFromPoints(geolocated, studyAreaKm2);
      const uniquePoints = Array.from(streetMap.values()).map((s) => ({ lat: s.lat, lng: s.lng }));
      const clarkEvansUnique = computeClarkEvansFromPoints(uniquePoints, studyAreaKm2);

      // Repeat-location Pareto / Gini concentration
      const streetsArr = Array.from(streetMap.values());
      const streetCounts = streetsArr.map((s) => s.count);
      const gini = computeGini(streetCounts);
      const K = streetsArr.length;

      // Sort descending for Pareto & Top-8 hotspots
      streetsArr.sort((a, b) => {
        if (b.count !== a.count) return b.count - a.count;
        return String(a.street_id ?? a.street_name).localeCompare(String(b.street_id ?? b.street_name));
      });

      const top10StreetCount = K > 0 ? Math.max(1, Math.ceil(0.1 * K)) : 0;
      const top10Incidents = streetsArr.slice(0, top10StreetCount).reduce((s, x) => s + x.count, 0);
      const top10SharePct = nGeo > 0 ? roundTo((100 * top10Incidents) / nGeo, 2) : null;

      // Exact piecewise-linear Lorenz share at top 10% of streets
      let lorenzTop10Pct = null;
      if (K > 0 && nGeo > 0) {
        const targetStreets = 0.1 * K;
        const full = Math.floor(targetStreets);
        const frac = targetStreets - full;
        let acc = 0;
        for (let i = 0; i < full; i++) acc += streetsArr[i].count;
        if (frac > 0 && full < K) acc += frac * streetsArr[full].count;
        lorenzTop10Pct = roundTo((100 * acc) / nGeo, 2);
      }

      const topHotspots = streetsArr.slice(0, 8).map((s, idx) => ({
        rank: idx + 1,
        street_id: s.street_id,
        street_name: s.street_name,
        lat: roundTo(s.lat, 6),
        lng: roundTo(s.lng, 6),
        distance_km: s.distance_km,
        count: s.count,
        share_pct: nGeo > 0 ? roundTo((100 * s.count) / nGeo, 2) : 0,
        no_suspect_count: s.no_suspect_count,
        outcome_denominator: s.eligible_count || 0,
        no_suspect_rate_pct: s.eligible_count > 0 ? roundTo((100 * s.no_suspect_count) / s.eligible_count, 2) : null,
        formal_count: s.formal_count,
        under_investigation_count: s.under_investigation_count,
      }));

      return {
        n_total: list.length,
        n_geolocated: nGeo,
        n_missing_coords: missingCoords,
        study_area_km2: roundTo(studyAreaKm2, 4),
        area_basis: areaBasis,
        distance_summary: {
          min_km: sortedD.length > 0 ? roundTo(sortedD[0], 4) : null,
          median_km: sortedD.length > 0 ? roundTo(quantile(sortedD, 0.5), 4) : null,
          mean_km: meanD !== null ? roundTo(meanD, 4) : null,
          p90_km: sortedD.length > 0 ? roundTo(quantile(sortedD, 0.9), 4) : null,
          max_km: sortedD.length > 0 ? roundTo(sortedD[sortedD.length - 1], 4) : null,
        },
        distance_bands: distanceBands,
        clark_evans: {
          ...clarkEvans,
          unique_snapped_streets_R: clarkEvansUnique.R,
          unique_snapped_streets_z: clarkEvansUnique.z_score,
          unique_snapped_streets_p: clarkEvansUnique.p_value,
          discretization_caveat: DISCRETIZATION_CAVEAT,
        },
        concentration: {
          unique_streets: K,
          gini: gini !== null ? roundTo(gini, 4) : null,
          top_10pct_street_count: top10StreetCount,
          top_10pct_incidents: top10Incidents,
          top_10pct_streets_share_pct: top10SharePct,
          lorenz_top_10pct_share_pct: lorenzTop10Pct,
          repeat_streets_count: streetsArr.filter((s) => s.count >= 2).length,
          repeat_incidents_share_pct:
            nGeo > 0
              ? roundTo((100 * streetsArr.filter((s) => s.count >= 2).reduce((a, b) => a + b.count, 0)) / nGeo, 2)
              : null,
        },
        top_hotspots: topHotspots,
      };
    }

    // =========================================================================
    // SECTION D: Monthly counts and uncertainty
    // =========================================================================

    /**
     * Minimum detectable Incidence Rate Ratio (IRR > 1) at 80% power, alpha=0.05 two-sided,
     * comparing 1 target month against B baseline months with mean mu0 and dispersion phiEff.
     */
    function computeMinDetectableIRR(mu0, baselineMonths, phiEff = 1.0) {
      if (!Number.isFinite(mu0) || mu0 <= 0 || !Number.isFinite(baselineMonths) || baselineMonths <= 0) {
        return null;
      }
      const phi = Math.max(1, Number(phiEff) || 1);
      const B = baselineMonths;
      const rhs = (r) =>
        Z_95 * Math.sqrt(phi * mu0 * (1 + 1 / B)) +
        Z_80_ONE_SIDED * Math.sqrt(phi * mu0 * (r + 1 / B));
      const lhs = (r) => (r - 1) * mu0;
      let lo = 1.0;
      let hi = 2.0;
      while (lhs(hi) < rhs(hi) && hi < 1e6) hi *= 2;
      for (let i = 0; i < 60; i++) {
        const mid = 0.5 * (lo + hi);
        if (lhs(mid) < rhs(mid)) lo = mid;
        else hi = mid;
      }
      return 0.5 * (lo + hi);
    }

    /**
     * Section D: Temporal anomaly, overdispersion, NB2 CI, CUSUM drift & statistical power.
     * Accepts either an array of incident objects (with .month) OR an array of {month, count} objects.
     */
    function analyzeTemporal(incidentsOrSeries, months = null, targetMonth = null, options = {}) {
      const excludeMonths = new Set(options.excludeMissingMonths || []);
      const countMap = new Map();

      if (Array.isArray(incidentsOrSeries)) {
        for (const item of incidentsOrSeries) {
          if (!item || typeof item !== "object") continue;
          if (!parseYearMonth(item.month)) continue;
          if (Object.hasOwn(item, "count") && (!Number.isSafeInteger(item.count) || item.count < 0)) {
            excludeMonths.add(item.month);
          } else if (typeof item.count === "number") {
            countMap.set(item.month, (countMap.get(item.month) || 0) + item.count);
          } else if (typeof item.month === "string") {
            countMap.set(item.month, (countMap.get(item.month) || 0) + 1);
          }
        }
      }

      const requestedMonths =
        Array.isArray(months) && months.length > 0
          ? [...new Set(months)].sort()
          : Array.from(countMap.keys()).sort();

      const resolvedTarget = targetMonth || requestedMonths.at(-1) || null;
      const orderedMonths = requestedMonths.filter(m => parseYearMonth(m) && m <= resolvedTarget);
      const totalCount = orderedMonths.reduce((acc, m) => acc + (excludeMonths.has(m) ? 0 : countMap.get(m) || 0), 0);

      const series = orderedMonths.map((m) => {
        const missing = excludeMonths.has(m);
        const c = missing ? null : countMap.get(m) || 0;
        return {
          month: m,
          count: c,
          is_target: m === resolvedTarget,
          is_missing_upload: missing,
          share_pct: !missing && totalCount > 0 ? roundTo((100 * c) / totalCount, 2) : null,
        };
      });

      const targetEntry = series.find((s) => s.month === resolvedTarget);
      const targetCount = targetEntry && !targetEntry.is_missing_upload ? targetEntry.count : null;
      const baselineEntries = series.filter((s) => s.month !== resolvedTarget && !s.is_missing_upload && s.count !== null);
      const B = baselineEntries.length;
      const baselineCounts = baselineEntries.map((s) => s.count);
      const baselineSum = baselineCounts.reduce((a, b) => a + b, 0);
      const baselineMean = B > 0 ? baselineSum / B : null;

      let baselineVar = null;
      if (B >= 2) {
        baselineVar =
          baselineCounts.reduce((acc, v) => acc + Math.pow(v - baselineMean, 2), 0) / (B - 1);
      }

      const dispersionPhi =
        baselineVar !== null && baselineMean !== null && baselineMean > 0
          ? baselineVar / baselineMean
          : null;
      const phiEff = dispersionPhi !== null ? Math.max(1, dispersionPhi) : 1.0;
      const nb2Alpha =
        baselineVar !== null && baselineMean !== null && baselineMean > 0
          ? Math.max(0, (baselineVar - baselineMean) / (baselineMean * baselineMean))
          : 0;

      let irr = null;
      if (targetCount !== null && baselineMean !== null && baselineMean > 0) {
        irr = targetCount / baselineMean;
      }

      // Under the independent equal-rate Poisson model, condition on the
      // combined count. Transform the Clopper–Pearson interval for the target
      // share to an interval for the ratio, including uncertainty in BOTH counts.
      // https://stat.ethz.ch/R-manual/R-patched/library/stats/html/poisson.test.html
      const comparison = targetCount !== null && B > 0 && targetCount + baselineSum > 0
        ? exactBinomialTest(targetCount, targetCount + baselineSum, 1 / (B + 1))
        : null;
      const ratioBound = p => p == null || p >= 1 ? null : B * p / (1 - p);
      const poissonCiLow = ratioBound(comparison?.ci95_low);
      const poissonCiHigh = ratioBound(comparison?.ci95_high);
      const daysIn = m => {
        const { year, month } = parseYearMonth(m);
        return new Date(Date.UTC(year, month, 0)).getUTCDate();
      };
      const baselineDays = baselineEntries.reduce((n, s) => n + daysIn(s.month), 0);
      const dailyIrr = irr === null ? null : irr * baselineDays / (B * daysIn(resolvedTarget));

      // NB2 method-of-moments sensitivity is a plug-in approximation.
      // Do not invent a variance from a single month or log-transform a zero.
      let nb2CiLow = null;
      let nb2CiHigh = null;
      let nb2PValue = null;
      if (comparison && B >= 3 && baselineSum > 0) {
        if (nb2Alpha === 0) {
          nb2CiLow = poissonCiLow;
          nb2CiHigh = poissonCiHigh;
          nb2PValue = comparison.p_value;
        } else if (targetCount >= 5 && baselineSum >= 5) {
          const se = Math.sqrt(1 / targetCount + 1 / baselineSum + nb2Alpha * (1 + 1 / B));
          const logRatio = Math.log(irr);
          nb2CiLow = Math.exp(logRatio - Z_95 * se);
          nb2CiHigh = Math.exp(logRatio + Z_95 * se);
          nb2PValue = normalTwoSidedP(logRatio / se);
        }
      }

      // CUSUM drift z-score across non-missing ordered months (slack k = 0.5)
      // Uses Shewhart/von Neumann successive-difference scale floor-bounded by Poisson SD
      // so sustained step-changes do not self-mask via inflated total variance, while genuine
      // high-frequency overdispersion still widens the control denominator.
      // Only baseline observations determine the reference scale. A gap
      // interrupts the recurrence and cannot supply an adjacent difference.
      const validSeries = series.filter(s => s.count !== null);
      const refMean = baselineMean ?? 0;
      let sumSqDiff = 0;
      let pairs = 0;
      for (let i = 1; i < B; i++) {
        if (monthsBetween(baselineEntries[i-1].month, baselineEntries[i].month) !== 1) continue;
        sumSqDiff += (baselineCounts[i] - baselineCounts[i-1]) ** 2;
        pairs++;
      }
      const diffVar = pairs ? sumSqDiff / (2 * pairs) : 0;
      const refSigma = Math.sqrt(Math.max(refMean, diffVar));
      let cPos = 0;
      let cNeg = 0;
      let maxPos = 0;
      let maxNeg = 0;
      const cusumSeries = [];

      const cusumAvailable = pairs > 0 && B >= 3 && refSigma > 0 && targetCount !== null;
      let previous = null;
      for (const pt of cusumAvailable ? validSeries : []) {
        if (monthsBetween(previous, pt.month) !== 1) cPos = cNeg = 0;
        previous = pt.month;
        const zt = refSigma > 0 ? (pt.count - refMean) / refSigma : 0;
        cPos = Math.max(0, cPos + zt - 0.5);
        cNeg = Math.max(0, cNeg - zt - 0.5);
        if (cPos > maxPos) maxPos = cPos;
        if (cNeg > maxNeg) maxNeg = cNeg;
        cusumSeries.push({
          month: pt.month,
          count: pt.count,
          z: roundTo(zt, 3),
          cusum_upper: roundTo(cPos, 3),
          cusum_lower: roundTo(cNeg, 3),
        });
      }
      const cusumZ = !cusumAvailable ? null : maxPos >= maxNeg ? maxPos : -maxNeg;
      const cusumAlert = Math.abs(cusumZ) >= 4.0;

      // Small-n statistical power warning (minimum detectable IRR at 80% power)
      const mdirr80 = baselineMean !== null && baselineMean > 0 && B >= 3 && targetCount !== null
        ? computeMinDetectableIRR(baselineMean, B, phiEff)
        : null;

      const smallNWarning =
        targetCount === null ||
        baselineMean === null ||
        B < 3 || baselineMean < 10 ||
        targetCount < 10 ||
        (mdirr80 !== null && mdirr80 > 2.0);

      let powerWarningMessage = null;
      if (targetCount === null || baselineMean === null || baselineMean === 0 || B < 3) {
        powerWarningMessage = "The power estimate requires an observed target and three or more earlier observed months with a positive mean.";
      } else if (smallNWarning) {
        const mdirrTxt = mdirr80 !== null ? `${mdirr80.toFixed(2)}×` : "n/a";
        powerWarningMessage = `Small-n power warning: with baseline mean ${baselineMean.toFixed(1)}/month (B=${B}, φ=${dispersionPhi !== null ? dispersionPhi.toFixed(2) : "n/a"}), a normal approximation suggests an 80% power threshold near ${mdirrTxt}. Do not over-interpret noisy single-month spikes.`;
      }

      return {
        target_month: resolvedTarget,
        months_count: orderedMonths.length,
        baseline_months_count: B,
        total_count: totalCount,
        target_count: targetCount,
        baseline_sum: baselineSum,
        baseline_mean: baselineMean !== null ? roundTo(baselineMean, 3) : null,
        baseline_variance: baselineVar !== null ? roundTo(baselineVar, 3) : null,
        irr: irr !== null ? roundTo(irr, 4) : null,
        dispersion_phi: dispersionPhi !== null ? roundTo(dispersionPhi, 4) : null,
        phi_effective: roundTo(phiEff, 4),
        nb2_alpha: dispersionPhi === null ? null : roundTo(nb2Alpha, 5),
        overdispersed: dispersionPhi !== null && dispersionPhi > 1.0,
        daily_irr: roundTo(dailyIrr, 4),
        baseline_days: baselineDays,
        poisson_p_value: comparison?.p_value ?? null,
        poisson_ci95_upper_unbounded: Boolean(comparison && baselineSum === 0),
        caveat: "The ratio compares monthly counts. The daily ratio adjusts for calendar length. Exact Poisson limits assume independent equal-exposure months. NB2 limits are a plug-in sensitivity check. Seasonality, repeat reports and repeated searches can mimic changes.",

        poisson_ci95: [
          poissonCiLow !== null ? roundTo(poissonCiLow, 4) : null,
          poissonCiHigh !== null ? roundTo(poissonCiHigh, 4) : null,
        ],
        nb2_ci95: [
          nb2CiLow !== null ? roundTo(nb2CiLow, 4) : null,
          nb2CiHigh !== null ? roundTo(nb2CiHigh, 4) : null,
        ],
        nb2_p_value: nb2PValue,
        cusum: {
          cusum_z: roundTo(cusumZ, 3),
          cusum_upper_max: roundTo(maxPos, 3),
          cusum_lower_max: roundTo(maxNeg, 3),
          cusum_final_upper: roundTo(cPos, 3),
          cusum_final_lower: roundTo(cNeg, 3),
          threshold: 4.0,
          alert: cusumAlert,
          direction: !cusumAvailable ? null : maxPos === 0 && maxNeg === 0 ? "flat" : maxPos >= maxNeg ? "upward" : "downward",
          series: cusumSeries,
        },
        power: {
          method: "Normal approximation with plug-in baseline variance and equal monthly exposure",
          min_detectable_irr_80: mdirr80 !== null ? roundTo(mdirr80, 3) : null,
          small_n_warning: smallNWarning,
          warning_message: powerWarningMessage,
        },
        series,
      };
    }

    // =========================================================================
    // SECTION E: Local snapshot and other reported categories
    // =========================================================================

    /**
     * Map Police.uk outcome_status.category into 6 clean canonical buckets.
     */
    function classifyPoliceUkOutcome(outcomeStatus) {
      const raw =
        typeof outcomeStatus === "string"
          ? outcomeStatus
          : outcomeStatus && typeof outcomeStatus === "object"
            ? outcomeStatus.category
            : null;
      if (!raw || typeof raw !== "string" || !raw.trim()) {
        return "Other / No outcome recorded";
      }
      const s = raw.trim().toLowerCase();
      if (s.includes("no suspect identified")) {
        return "No suspect identified";
      }
      if (s.includes("unable to prosecute")) {
        return "Unable to prosecute";
      }
      if (s === "under investigation" || s.includes("under investigation")) {
        return "Under investigation";
      }
      if (
        s.includes("local resolution") ||
        s.includes("caution") ||
        s.includes("penalty notice") ||
        s.includes("drugs possession warning") ||
        s.includes("out-of-court")
      ) {
        return "Out-of-court disposal";
      }
      if (
        s.includes("awaiting court") ||
        s.includes("court result") ||
        s.includes("defendant") ||
        s.includes("sent to crown court") ||
        s.includes("prison") ||
        s.includes("community sentence") ||
        s.includes("fined") ||
        s.includes("conditional discharge") ||
        s.includes("absolute discharge") ||
        s.includes("compensation") ||
        s.includes("deprived of property") ||
        s.includes("charged") ||
        s.includes("court case unable to proceed")
      ) {
        return "Awaiting court / Formal";
      }
      return "Other / No outcome recorded";
    }

    function unknownOutcome(inc) {
      const label = typeof inc.outcome_status === "string" ? inc.outcome_status :
        inc.outcome_status?.category ?? inc.outcome_category;
      if (inc.outcome_bucket && inc.outcome_bucket !== "Other / No outcome recorded") return false;
      return typeof label !== "string" || !label.trim() || /status update unavailable|no outcome recorded/i.test(label);
    }

    function summarizeOutcomeBuckets(incidents) {
      const counts = {};
      for (const b of OUTCOME_BUCKETS) counts[b] = 0;
      let missingOutcomeObj = 0;

      for (const inc of incidents) {
        const bucket = inc.outcome_bucket || classifyPoliceUkOutcome(inc.outcome_status);
        counts[bucket] = (counts[bucket] || 0) + 1;
        if (unknownOutcome(inc)) {
          missingOutcomeObj += 1;
        }
      }

      const n = incidents.length;
      const openCount = counts["Under investigation"] + missingOutcomeObj;
      const resolvedN = Math.max(0, n - openCount);
      const buckets = OUTCOME_BUCKETS.map((label) => ({
        bucket: label,
        count: counts[label],
        share_pct: n > 0 ? roundTo((100 * counts[label]) / n, 2) : null,
      }));

      return {
        n,
        counts,
        buckets,
        no_suspect_count: counts["No suspect identified"],
        no_suspect_rate_pct: n > 0 ? roundTo((100 * counts["No suspect identified"]) / n, 2) : null,
        unable_to_prosecute_count: counts["Unable to prosecute"],
        unable_to_prosecute_rate_pct: n > 0 ? roundTo((100 * counts["Unable to prosecute"]) / n, 2) : null,
        under_investigation_count: counts["Under investigation"],
        under_investigation_rate_pct: n > 0 ? roundTo((100 * counts["Under investigation"]) / n, 2) : null,
        formal_count: counts["Awaiting court / Formal"],
        formal_rate_pct: n > 0 ? roundTo((100 * counts["Awaiting court / Formal"]) / n, 2) : null,
        oocd_count: counts["Out-of-court disposal"],
        oocd_rate_pct: n > 0 ? roundTo((100 * counts["Out-of-court disposal"]) / n, 2) : null,
        other_or_none_count: counts["Other / No outcome recorded"],
        other_or_none_rate_pct: n > 0 ? roundTo((100 * counts["Other / No outcome recorded"]) / n, 2) : null,
        unknown_status_count: missingOutcomeObj,
        unknown_status_pct: n ? roundTo(100 * missingOutcomeObj / n, 2) : null,
        // Worst-case range if every missing update or open investigation
        // eventually receives the no-suspect label, versus none of them.
        no_suspect_sensitivity_pct: n ? [
          roundTo(100 * counts["No suspect identified"] / n, 2),
          roundTo(100 * (counts["No suspect identified"] + openCount) / n, 2),
        ] : [null, null],
        open_or_unrecorded_count: openCount,
        resolved_denominator: resolvedN,
        resolved_no_suspect_rate_pct:
          resolvedN > 0 ? roundTo((100 * counts["No suspect identified"]) / resolvedN, 2) : null,
      };
    }

    /**
     * Flexible Home Office Force Benchmark lookup supporting v0.1 outcomes_bundle,
     * v0.2 all_crime_outcomes.json / bundle, or a direct pre-extracted benchmark object.
     */
    function lookupForceBenchmark(forceNameOrSlug, categoryOrOffence, bundle, period = "June 2026") {
      if (!bundle || typeof bundle !== "object") return null;

      // Direct pre-extracted benchmark object
      if (
        typeof bundle.no_suspect_pct === "number" ||
        typeof bundle.no_suspect_raw_pct === "number"
      ) {
        const rec = Number(bundle.recorded || 0) || null;
        return {
          force_name: bundle.force_name || bundle.force || String(forceNameOrSlug || ""),
          offence_name: bundle.offence_name || bundle.offence || String(categoryOrOffence || ""),
          period: bundle.period || period,
          recorded: rec,
          no_suspect_pct: bundle.no_suspect_pct ?? bundle.no_suspect_raw_pct ?? null,
          charge_pct: bundle.charge_pct ?? bundle.charge_raw_pct ?? null,
          oocd_pct: bundle.oocd_pct ?? (rec && bundle.oocd != null ? (100 * bundle.oocd) / rec : null),
          victim_nosupport_pct:
            bundle.victim_nosupport_pct ??
            bundle.evidential_victim_nosupport_pct ??
            (rec && bundle.evidential_victim_nosupport != null ? (100 * bundle.evidential_victim_nosupport) / rec : null),
          suspect_id_pct:
            bundle.suspect_id_pct ??
            bundle.evidential_suspect_id_pct ??
            (rec && bundle.evidential_suspect_id != null ? (100 * bundle.evidential_suspect_id) / rec : null),
          pending_pct: bundle.pending_pct ?? (rec && bundle.pending != null ? (100 * bundle.pending) / rec : null),
          qa_status: bundle.qa_status || bundle.qa || "OK",
        };
      }

      const normForce = normalizeForceRecord(forceNameOrSlug);
      const targetForceKeys = new Set(
        [forceNameOrSlug, normForce?.home_office_name, normForce?.display_name, normForce?.police_uk_id]
          .filter(Boolean)
          .map(normalizeKey)
      );

      const catMeta = POLICE_UK_CATEGORIES[String(categoryOrOffence || "").toLowerCase()];
      const offenceCandidates = catMeta
        ? [...catMeta.home_office_candidates]
        : [String(categoryOrOffence || "")];

      // Helper to extract standard metrics from a row (supports v0.1 & v0.2 field names)
      const parseRow = (row, offName, periodUsed) => {
        if (!row) return null;
        const rec = Number(row.recorded ?? row.n ?? 0);
        const pct = (pctField, countField) => {
          if (row[pctField] !== undefined && row[pctField] !== null) return Number(row[pctField]);
          if (rec > 0 && row[countField] !== undefined && row[countField] !== null) {
            return (100 * Number(row[countField])) / rec;
          }
          return null;
        };
        const nsPct =
          pct("no_suspect_raw_pct", "no_suspect") ??
          pct("no_suspect_pct", "no_suspect") ??
          pct("outcome_18_pct", "outcome_18");
        const chPct =
          pct("charge_raw_pct", "charge") ??
          pct("charge_pct", "charge") ??
          pct("outcome_1_pct", "outcome_1");
        const vicPct =
          pct("victim_nosupport_pct", "evidential_victim_nosupport") ??
          pct("evidential_victim_nosupport_pct", "evidential_victim_nosupport") ??
          pct("victim_attrition_pct", "victim_nosupport");
        const susPct =
          pct("suspect_id_pct", "evidential_suspect_id") ??
          pct("evidential_suspect_id_pct", "evidential_suspect_id");
        const oocdPct = pct("oocd_pct", "oocd");
        const pendPct = pct("pending_pct", "pending");

        return {
          force_name: row.force || row.force_name || normForce?.home_office_name || String(forceNameOrSlug),
          offence_name: offName || row.offence || row.offence_group || String(categoryOrOffence),
          period: periodUsed || row.period || period,
          recorded: rec || null,
          no_suspect_pct: nsPct !== null ? roundTo(nsPct, 2) : null,
          charge_pct: chPct !== null ? roundTo(chPct, 2) : null,
          oocd_pct: oocdPct !== null ? roundTo(oocdPct, 2) : null,
          victim_nosupport_pct: vicPct !== null ? roundTo(vicPct, 2) : null,
          suspect_id_pct: susPct !== null ? roundTo(susPct, 2) : null,
          pending_pct: pendPct !== null ? roundTo(pendPct, 2) : null,
          qa_status: row.qa_status || row.qa || "OK",
        };
      };

      // Pattern 1: bundle.periods[period][offenceName] = Array<row> (v0.1 outcomes_bundle)
      //            OR Map<forceName, Array<positional_values>> (v0.2 all_crime_outcomes.json with metadata.force_fields)
      //            OR Map<forceName, Object>
      if (bundle.periods && typeof bundle.periods === "object") {
        const periodBlock = bundle.periods[period];
        const periodUsed = period;
        const fieldNames = Array.isArray(bundle.metadata?.force_fields)
          ? bundle.metadata.force_fields
          : null;

        if (periodBlock && typeof periodBlock === "object") {
          if (catMeta?.slug === "violent-crime" || catMeta?.slug === "drugs") {
            // A broad street bucket spans multiple disjoint Home Office
            // groups. Pool original integer counts, never rounded percentages.
            const rows = offenceCandidates.map(name => {
              const entry = periodBlock[name];
              if (Array.isArray(entry)) return entry.find(r => targetForceKeys.has(normalizeKey(r.force)));
              const key = Object.keys(entry || {}).find(k => targetForceKeys.has(normalizeKey(k)));
              const values = entry?.[key];
              if (!values || !fieldNames || fieldNames.length !== values.length) return null;
              return {force: key, ...Object.fromEntries(fieldNames.map((k, i) => [k, values[i]]))};
            });
            // A missing comparison stratum prevents adjusted benchmarking
            // but has no effect on the raw pooled counts displayed here.
            if (rows.some(row => !row || !["OK", "No comparable stratum"].includes(row.qa ?? "OK"))) return null;
            const componentWarnings = offenceCandidates.filter((_, i) => rows[i].qa === "No comparable stratum");
            const total = { force: rows[0].force, qa: "OK" };
            for (const field of ["recorded", "no_suspect", "charge", "pending", "oocd",
              "evidential_victim_nosupport", "evidential_suspect_id"]) {
              if (rows.some(r => !Number.isSafeInteger(r[field]) || r[field] < 0)) return null;
              total[field] = rows.reduce((sum, r) => sum + r[field], 0);
            }
            const parsed = parseRow(total, catMeta.label + " (pooled context)", periodUsed);
            return {...parsed, component_groups: offenceCandidates, unadjusted_only_groups: componentWarnings};
          }
          for (const offName of offenceCandidates) {
            const offEntry = periodBlock[offName];
            if (!offEntry) continue;
            const list = Array.isArray(offEntry)
              ? offEntry
              : Array.isArray(offEntry.forces)
                ? offEntry.forces
                : Array.isArray(offEntry.no_suspect?.forces)
                  ? offEntry.no_suspect.forces
                  : null;
            if (list) {
              const hit = list.find((r) => targetForceKeys.has(normalizeKey(r.force || r.force_name)));
              if (hit) return parseRow(hit, offName, periodUsed);
              continue;
            }
            // v0.2 all_crime_outcomes.json map: { [forceName]: [recorded, pending, charge, ...] | { ... } }
            if (typeof offEntry === "object") {
              const entryMatch = Object.entries(offEntry).find(([k]) => targetForceKeys.has(normalizeKey(k)));
              if (entryMatch) {
                const [matchedForceName, val] = entryMatch;
                if (Array.isArray(val) && fieldNames && fieldNames.length === val.length) {
                  const rowObj = { force: matchedForceName };
                  for (let i = 0; i < fieldNames.length; i++) {
                    rowObj[fieldNames[i]] = val[i];
                  }
                  return parseRow(rowObj, offName, periodUsed);
                }
                if (val && typeof val === "object" && !Array.isArray(val)) {
                  return parseRow({ force: matchedForceName, ...val }, offName, periodUsed);
                }
              }
            }
          }
        }
      }

      // A partial proxy must not stand in for the full grouping.
      if (catMeta?.slug === "violent-crime" || catMeta?.slug === "drugs") return null;
      // Pattern 2: flat array bundle.records / bundle.rows / bundle.outcomes
      const flatList = Array.isArray(bundle.records)
        ? bundle.records
        : Array.isArray(bundle.rows)
          ? bundle.rows
          : Array.isArray(bundle.outcomes)
            ? bundle.outcomes
            : Array.isArray(bundle)
              ? bundle
              : null;
      if (flatList) {
        const periodMatches = flatList.filter((r) => !r.period || r.period === period);
        const searchPool = periodMatches;
        for (const offName of offenceCandidates) {
          const offKey = normalizeKey(offName);
          const hit = searchPool.find(
            (r) =>
              targetForceKeys.has(normalizeKey(r.force || r.force_name)) &&
              normalizeKey(r.offence || r.offence_group || r.offence_name) === offKey
          );
          if (hit) return parseRow(hit, offName, hit.period || period);
        }
      }

      // Pattern 3: bundle.by_force[forceName][offenceName]
      if (bundle.by_force && typeof bundle.by_force === "object") {
        const forceEntry = Object.entries(bundle.by_force).find(([k]) => targetForceKeys.has(normalizeKey(k)));
        if (forceEntry) {
          const forceObj = forceEntry[1];
          for (const offName of offenceCandidates) {
            if (forceObj[offName]) return parseRow(forceObj[offName], offName, period);
          }
        }
      }

      return null;
    }

    /**
     * Street records show a snapshot for each crime month. Force data have
     * different exposure windows, outcome definitions and ascertainment.
     */
    function analyzeOutcomes(targetIncidents, allIncidents = null, forceBenchmark = null, options = {}) {
      const raw = Array.isArray(targetIncidents) ? targetIncidents : [];
      const targetCategory = options.targetCategory || raw[0]?.category || "all-crime";
      const catMeta = POLICE_UK_CATEGORIES[targetCategory] || null;
      const targetList = raw.filter(i => i && i.category !== "anti-social-behaviour" &&
        (targetCategory === "all-crime" || i.category === targetCategory));
      const summary = summarizeOutcomeBuckets(targetList);
      summary.excluded_asb_count = raw.filter(i => i?.category === "anti-social-behaviour").length;

      // Retain the legacy key but never treat the force percentage as a known
      // null probability for an independent sample of local incidents.
      let benchmarkTest = null;
      if (catMeta?.outcome_eligible !== false && Number.isFinite(forceBenchmark?.no_suspect_pct)
        && (!forceBenchmark.qa_status || forceBenchmark.qa_status === "OK") && summary.n) {
        const ci = wilsonCI(summary.no_suspect_count, summary.n);
        benchmarkTest = {
          metric: "no_suspect",
          force_name: forceBenchmark.force_name || null,
          offence_name: forceBenchmark.offence_name || null,
          period: forceBenchmark.period || null,
          observed_k: summary.no_suspect_count,
          n: summary.n,
          observed_rate_pct: summary.no_suspect_rate_pct,
          benchmark_rate_pct: roundTo(forceBenchmark.no_suspect_pct, 2),
          diff_pp: null,
          ci95_low_pct: roundTo(ci.low * 100, 2),
          ci95_high_pct: roundTo(ci.high * 100, 2),
          p_value: null,
          significant_05: null,
          method: "descriptive_local_wilson",
          caveat: "The Wilson interval describes local sampling uncertainty under independence. The force rate supplies context only. Cohorts, coverage and outcome definitions differ.",
        };
      }

      // The second group is the local mix of other categories. No matching
      // or adjustment for case mix is implied by the legacy field name.
      let matchedControl = null;
      let otherSummaryForControl = null;
      let excludedAsbCount = 0;

      const shared = options.commonMonths ? new Set(options.commonMonths) : null;
      const comparisonTargets = shared ? targetList.filter(i => shared.has(i.month)) : targetList;
      const comparisonSummary = shared ? summarizeOutcomeBuckets(comparisonTargets) : summary;
      let standardised = null;
      if (Array.isArray(allIncidents) && allIncidents.length > 0 && targetCategory !== "all-crime") {
        const otherEligible = [];
        for (const inc of allIncidents) {
          if (!inc || (shared && !shared.has(inc.month))) continue;
          if (inc.category === targetCategory) continue;
          if (inc.category === "anti-social-behaviour") {
            excludedAsbCount += 1;
            continue;
          }
          otherEligible.push(inc);
        }
        otherSummaryForControl = summarizeOutcomeBuckets(otherEligible);
        // Fix the recording-month mix to the target distribution. A month
        // with no other-category reports lacks common support and is omitted.
        const byMonth = rows => {
          const map = new Map();
          for (const row of rows) {
            if (!parseYearMonth(row.month)) continue;
            if (!map.has(row.month)) map.set(row.month, []);
            map.get(row.month).push(row);
          }
          return map;
        };
        const controls = byMonth(otherEligible);
        let n = 0, observed = 0, expected = 0;
        const months = [];
        for (const [month, rows] of byMonth(comparisonTargets)) {
          if (!controls.has(month)) continue;
          const a = summarizeOutcomeBuckets(rows), b = summarizeOutcomeBuckets(controls.get(month));
          n += a.n;
          observed += a.no_suspect_count;
          expected += a.n * b.no_suspect_count / b.n;
          months.push(month);
        }
        if (n) standardised = {
          months: months.sort(), n, excluded_target_n: summary.n - n,
          target_rate_pct: roundTo(100 * observed / n, 2),
          control_rate_pct: roundTo(100 * expected / n, 2),
          diff_pp: roundTo(100 * (observed - expected) / n, 2)
        };
      } else if (
        options.otherOutcomesSummary &&
        typeof options.otherOutcomesSummary === "object" &&
        targetCategory !== "all-crime"
      ) {
        const rawMap =
          options.otherOutcomesSummary.other_crimes_outcomes_6m ||
          options.otherOutcomesSummary.outcomes_by_label ||
          options.otherOutcomesSummary;
        const catMix = options.otherOutcomesSummary.category_mix_6m || {};
        excludedAsbCount = Number(catMix["anti-social-behaviour"] || 0);
        const bucketCounts = {};
        for (const b of OUTCOME_BUCKETS) bucketCounts[b] = 0;
        let remainingAsbToSubtract = excludedAsbCount;

        for (const [label, cntRaw] of Object.entries(rawMap)) {
          let cnt = Number(cntRaw) || 0;
          if (cnt <= 0) continue;
          const isNoOutcomeLabel =
            label.toLowerCase() === "no outcome recorded" || label.trim() === "";
          if (isNoOutcomeLabel && remainingAsbToSubtract > 0) {
            const sub = Math.min(cnt, remainingAsbToSubtract);
            cnt -= sub;
            remainingAsbToSubtract -= sub;
          }
          if (cnt <= 0) continue;
          const b = classifyPoliceUkOutcome(isNoOutcomeLabel ? null : label);
          bucketCounts[b] = (bucketCounts[b] || 0) + cnt;
        }
        const controlN = Object.values(bucketCounts).reduce((a, b) => a + b, 0);
        if (remainingAsbToSubtract === 0) otherSummaryForControl = {
          n: controlN,
          no_suspect_count: bucketCounts["No suspect identified"],
          no_suspect_rate_pct: controlN > 0 ? roundTo((100 * bucketCounts["No suspect identified"]) / controlN, 2) : null,
          formal_count: bucketCounts["Awaiting court / Formal"],
          formal_rate_pct: controlN > 0 ? roundTo((100 * bucketCounts["Awaiting court / Formal"]) / controlN, 2) : null,
        };
      }

      if (comparisonSummary.n > 0 && otherSummaryForControl && otherSummaryForControl.n > 0) {
        const nsFisher = fisherExactTest2x2(
          comparisonSummary.no_suspect_count,
          comparisonSummary.n - comparisonSummary.no_suspect_count,
          otherSummaryForControl.no_suspect_count,
          otherSummaryForControl.n - otherSummaryForControl.no_suspect_count
        );
        const formalFisher = fisherExactTest2x2(
          comparisonSummary.formal_count,
          comparisonSummary.n - comparisonSummary.formal_count,
          otherSummaryForControl.formal_count,
          otherSummaryForControl.n - otherSummaryForControl.formal_count
        );
        matchedControl = {
          common_months: shared ? [...shared].sort() : null,
          month_standardised_no_suspect: standardised,
          caveat: "Other local categories have a different offence mix. Pooled comparisons assume independent reports. Treat these as exploratory.",
          target_category: targetCategory,
          target_n: comparisonSummary.n,
          control_n: otherSummaryForControl.n,
          excluded_asb_count: excludedAsbCount,
          no_suspect: {
            target_count: comparisonSummary.no_suspect_count,
            target_rate_pct: comparisonSummary.no_suspect_rate_pct,
            control_count: otherSummaryForControl.no_suspect_count,
            control_rate_pct: otherSummaryForControl.no_suspect_rate_pct,
            diff_pp: roundTo(nsFisher.diff_pp, 2),
            diff_ci95_pp: [roundTo(nsFisher.diff_ci95_low_pp, 2), roundTo(nsFisher.diff_ci95_high_pp, 2)],
            odds_ratio: nsFisher.odds_ratio !== null ? roundTo(nsFisher.odds_ratio, 3) : null,
            odds_ratio_smoothed: roundTo(nsFisher.odds_ratio_smoothed, 3),
            p_value: nsFisher.p_value,
            table: nsFisher.table,
            method: nsFisher.method,
          },
          formal: {
            target_count: comparisonSummary.formal_count,
            target_rate_pct: comparisonSummary.formal_rate_pct,
            control_count: otherSummaryForControl.formal_count,
            control_rate_pct: otherSummaryForControl.formal_rate_pct,
            diff_pp: roundTo(formalFisher.diff_pp, 2),
            diff_ci95_pp: [roundTo(formalFisher.diff_ci95_low_pp, 2), roundTo(formalFisher.diff_ci95_high_pp, 2)],
            odds_ratio: formalFisher.odds_ratio !== null ? roundTo(formalFisher.odds_ratio, 3) : null,
            odds_ratio_smoothed: roundTo(formalFisher.odds_ratio_smoothed, 3),
            p_value: formalFisher.p_value,
            table: formalFisher.table,
            method: formalFisher.method,
          },
        };
      }

      // 3. Latest published status by recording cohort, with unknowns kept separate.
      const monthsPresent = targetList
        .map((i) => i.month)
        .filter((m) => Boolean(parseYearMonth(m)))
        .sort();
      const referenceMonth = options.referenceMonth || monthsPresent[monthsPresent.length - 1] || null;
      const byAge = new Map();

      if (referenceMonth) {
        for (const inc of targetList) {
          if (!inc.month) continue;
          const diff = monthsBetween(inc.month, referenceMonth);
          if (diff === null || diff < 0) continue;
          const ageM = diff + 1; // One-based recording cohort age across the full query.
          let slot = byAge.get(ageM);
          if (!slot) {
            slot = {
              age_months: ageM,
              cohort_month: inc.month,
              n_cohort: 0,
              n_open: 0,
              n_under_investigation: 0,
              n_no_outcome_recorded: 0,
              n_no_suspect: 0,
              n_formal: 0,
            };
            byAge.set(ageM, slot);
          }
          slot.n_cohort += 1;
          const bucket = inc.outcome_bucket || classifyPoliceUkOutcome(inc.outcome_status);
          const hasOutcome = !unknownOutcome(inc);
          if (bucket === "Under investigation") {
            slot.n_open += 1;
            slot.n_under_investigation += 1;
          } else if (!hasOutcome) {
            slot.n_no_outcome_recorded += 1;
          } else if (bucket === "No suspect identified") {
            slot.n_no_suspect += 1;
          } else if (bucket === "Awaiting court / Formal") {
            slot.n_formal += 1;
          }
        }
      }

      const survivalCurve = Array.from(byAge.values())
        .sort((a, b) => a.age_months - b.age_months)
        .map((slot) => {
          const s = slot.n_cohort > 0 ? slot.n_open / slot.n_cohort : null;
          const ci = wilsonCI(slot.n_open, slot.n_cohort);
          return {
            ...slot,
            survival_rate: s !== null ? roundTo(s, 4) : null,
            survival_pct: s !== null ? roundTo(s * 100, 2) : null,
            ci95_low_pct: ci.low !== null ? roundTo(ci.low * 100, 2) : null,
            ci95_high_pct: ci.high !== null ? roundTo(ci.high * 100, 2) : null,
            under_investigation_pct: roundTo(s * 100, 2),
            status_unknown_pct: roundTo(100 * slot.n_no_outcome_recorded / slot.n_cohort, 2),
          };
        });

      const caveats = [COURT_BLACKOUT_CAVEAT];
      if (benchmarkTest) caveats.push(benchmarkTest.caveat);
      if (matchedControl) caveats.push(matchedControl.caveat);
      if (summary.unable_to_prosecute_count > 0) {
        caveats.push(
          "Police.uk merges Home Office Outcomes 14, 15, and 16 under a single 'Unable to prosecute suspect' label; use Force Home Office Outcomes to separate victim non-support (O14+16) from suspect-identified evidential gaps (O15)."
        );
      }
      if (catMeta?.mapping_caveat) caveats.push(catMeta.mapping_caveat);

      return {
        target_category: targetCategory,
        outcome_eligible: catMeta ? catMeta.outcome_eligible : true,
        summary,
        benchmark_test: benchmarkTest,
        matched_control: matchedControl,
        survival_curve: {
          reference_month: referenceMonth,
          basis: "Share explicitly under investigation among all eligible reports for each crime month. Unknown statuses are separate. These are different cohorts observed once. No closure times can be inferred.",
          points: survivalCurve,
        },
        caveats,
      };
    }

    // =========================================================================
    // SECTION F: Exploratory Spatio-Temporal Proximity & Specification-Curve Sensitivity
    // =========================================================================

    function buildDefaultSpecConfigs(options = {}) {
      if (Array.isArray(options.configs) && options.configs.length > 0) {
        return options.configs.map((c, idx) => ({
          id: c.id || `CFG-${String(idx + 1).padStart(2, "0")}`,
          sigma_d_km: Number(c.sigma_d_km ?? c.sigmaD),
          sigma_t_mo: Number(c.sigma_t_mo ?? c.sigmaT),
          w_street: Number(c.w_street ?? c.wStreet ?? 0),
        }));
      }
      const sigmaDs = options.sigmaD || [0.2, 0.5, 1.0];
      const sigmaTs = options.sigmaT || [1, 3, 6];
      const wStreets = options.wStreet || [0, 0.25];
      const configs = [];
      let idx = 0;
      for (const sd of sigmaDs) {
        for (const st of sigmaTs) {
          for (const ws of wStreets) {
            idx += 1;
            configs.push({
              id: `CFG-${String(idx).padStart(2, "0")}`,
              sigma_d_km: sd,
              sigma_t_mo: st,
              w_street: ws,
            });
          }
        }
      }
      return configs;
    }

    /**
     * Section F: Exploratory Spatio-Temporal Proximity & Specification-Curve Sensitivity.
     * Score(i | config) = exp(-d / sigma_d) * exp(-dt / sigma_t) + w_street * I[same street]
     * Default full-factorial grid: {0.2, 0.5, 1.0} km x {1, 3, 6} mo x {0, 0.25} = 18 configs
     * (callers may also pass custom options.configs / options.sigmaT for any 12-config or custom slice).
     */
    function analyzeProximityAndSensitivity(anchor, incidents, options = {}) {
      const {lat:aLat, lng:aLng} = extractCoords(anchor) || {};
      const aMonth = anchor?.month || anchor?.targetMonth || null;
      const aStreetId = anchor?.street_id ?? anchor?.location?.street?.id ?? null;
      const aStreetName = (anchor?.street_name || anchor?.location?.street?.name || "").trim().toLowerCase();
      const anchorId = anchor?.id ?? null;
      const anchorPid = anchor?.persistent_id || null;
      const topN = Math.max(1, Math.round(options.topN || 10));

      const configs = buildDefaultSpecConfigs(options);
      const nConfigs = configs.length;

      if (!Number.isFinite(aLat) || !Number.isFinite(aLng) || !parseYearMonth(aMonth)) {
        return {
          anchor: { lat: aLat, lng: aLng, month: aMonth, category: anchor?.category || null },
          n_candidates: 0,
          n_configs: nConfigs,
          configs,
          top_neighbours: [],
          stability_summary: { robust_top5_count: 0, full_agreement_top5_count: 0 },
          guardrail_notice: PROXIMITY_GUARDRAIL_NOTICE,
          error: "Valid anchor (lat, lng, YYYY-MM month) required.",
        };
      }

      const candidates = [];
      const list = Array.isArray(incidents) ? incidents : [];
      for (let i = 0; i < list.length; i++) {
        const inc = list[i];
        if (!inc) continue;
        if (anchor?.category && anchor.category !== "all-crime" && anchor.category !== inc.category) continue;
        if (inc === anchor) continue;
        // Exclude the exact anchor incident itself when anchoring on an incident
        if (anchorId !== null && inc.id !== null && String(inc.id) === String(anchorId)) continue;
        if (anchorPid && inc.persistent_id && inc.persistent_id === anchorPid) continue;

        const coords = extractCoords(inc);
        if (!coords) continue;
        const dt = parseYearMonth(inc.month) ? Math.abs(monthsBetween(aMonth, inc.month)) : null;
        if (dt === null || !Number.isFinite(dt)) continue;

        const dKm = haversineKm(aLat, aLng, coords.lat, coords.lng);
        const iStreetId = inc.street_id ?? inc.location?.street?.id ?? null;
        const iStreetName = (inc.street_name || inc.location?.street?.name || "").trim().toLowerCase();
        const sameStreet =
          aStreetId !== null && iStreetId !== null
            ? String(aStreetId) === String(iStreetId)
            : Boolean(aStreetName && iStreetName && aStreetName === iStreetName && dKm < 0.01);

        candidates.push({
          idx: i,
          id: inc.id ?? `cand-${i}`,
          persistent_id: inc.persistent_id || "",
          category: inc.category || "unknown",
          month: inc.month,
          lat: roundTo(coords.lat, 6),
          lng: roundTo(coords.lng, 6),
          street_id: iStreetId,
          street_name: inc.street_name || inc.location?.street?.name || "Unknown street",
          outcome_bucket: inc.outcome_bucket || classifyPoliceUkOutcome(inc.outcome_status),
          distance_km: dKm,
          delta_months: dt,
          same_street: sameStreet,
          ranks: [],
          top5Weight: 0,
          scores: [],
        });
      }

      if (candidates.length === 0) {
        return {
          anchor: {
            lat: roundTo(aLat, 6),
            lng: roundTo(aLng, 6),
            month: aMonth,
            category: anchor?.category || null,
            street_id: aStreetId,
          },
          n_candidates: 0,
          n_configs: nConfigs,
          configs,
          top_neighbours: [],
          stability_summary: { robust_top5_count: 0, full_agreement_top5_count: 0 },
          guardrail_notice: PROXIMITY_GUARDRAIL_NOTICE,
        };
      }

      // Baseline reference config index (sigma_d=0.5, sigma_t=3, w_street=0.25 if present, else middle)
      let baselineIdx = configs.findIndex(
        (c) => Math.abs(c.sigma_d_km - 0.5) < 1e-9 && Math.abs(c.sigma_t_mo - 3) < 1e-9 && Math.abs(c.w_street - 0.25) < 1e-9
      );
      if (baselineIdx < 0) baselineIdx = Math.floor(nConfigs / 2);

      for (let cIdx = 0; cIdx < nConfigs; cIdx++) {
        const cfg = configs[cIdx];
        const scored = candidates.map((cand, pos) => {
          const score =
            Math.exp(-cand.distance_km / cfg.sigma_d_km) *
              Math.exp(-cand.delta_months / cfg.sigma_t_mo) +
            (cand.same_street ? cfg.w_street : 0);
          return { pos, score, d: cand.distance_km, dt: cand.delta_months, id: String(cand.id) };
        });

        scored.sort((a, b) => b.score - a.score);
        // The common case of many reports at the same snapped location and
        // month must not award stability to whichever ID sorts first.
        for (let first = 0; first < scored.length;) {
          let end = first + 1;
          while (end < scored.length && scored[end].score === scored[first].score) end++;
          const midrank = (first + 1 + end) / 2;
          const weight = Math.max(0, Math.min(5, end) - first) / (end - first);
          for (let r = first; r < end; r++) {
            const cand = candidates[scored[r].pos];
            cand.ranks.push(midrank);
            cand.top5Weight += weight;
            cand.scores.push(scored[r].score);
          }
          first = end;
        }
      }

      const summarized = candidates.map((cand) => {
        const sortedRanks = [...cand.ranks].sort((a, b) => a - b);
        const top5Count = cand.top5Weight;
        const meanRank = cand.ranks.reduce((a, b) => a + b, 0) / nConfigs;
        const meanScore = cand.scores.reduce((a, b) => a + b, 0) / nConfigs;
        return {
          id: cand.id,
          persistent_id: cand.persistent_id,
          category: cand.category,
          month: cand.month,
          lat: cand.lat,
          lng: cand.lng,
          street_id: cand.street_id,
          street_name: cand.street_name,
          outcome_bucket: cand.outcome_bucket,
          distance_km: roundTo(cand.distance_km, 4),
          distance_m: roundTo(cand.distance_km * 1000, 1),
          delta_months: cand.delta_months,
          same_street: cand.same_street,
          baseline_score: roundTo(cand.scores[baselineIdx], 4),
          mean_score: roundTo(meanScore, 4),
          top5_count: top5Count,
          n_configs: nConfigs,
          top5_stability_frac: roundTo(top5Count / nConfigs, 4),
          top5_stability_pct: roundTo((100 * top5Count) / nConfigs, 1),
          top5_stability_label: `${roundTo(top5Count, 2)}/${nConfigs}`,
          median_rank: roundTo(quantile(sortedRanks, 0.5), 2),
          mean_rank: roundTo(meanRank, 2),
          min_rank: sortedRanks[0],
          max_rank: sortedRanks[sortedRanks.length - 1],
          rank_range: [sortedRanks[0], sortedRanks[sortedRanks.length - 1]],
        };
      });

      summarized.sort((a, b) => {
        if (b.top5_count !== a.top5_count) return b.top5_count - a.top5_count;
        if (a.median_rank !== b.median_rank) return a.median_rank - b.median_rank;
        if (a.mean_rank !== b.mean_rank) return a.mean_rank - b.mean_rank;
        return b.baseline_score - a.baseline_score;
      });

      const informative = candidates.length > 5;
      if (!informative) {
        for (const row of summarized) {
          row.top5_count = row.top5_stability_pct = row.top5_stability_frac = null;
          row.top5_stability_label = "Too few candidates";
        }
      }
      const topNeighbours = summarized.slice(0, topN);
      const robustCount = summarized.filter((x) => x.top5_count >= Math.ceil(nConfigs * 0.75)).length;
      const fullAgreeCount = summarized.filter((x) => x.top5_count === nConfigs).length;

      return {
        anchor: {
          id: anchorId,
          lat: roundTo(aLat, 6),
          lng: roundTo(aLng, 6),
          month: aMonth,
          category: anchor?.category || null,
          street_id: aStreetId,
          street_name: anchor?.street_name || anchor?.location?.street?.name || null,
        },
        n_candidates: candidates.length,
        n_configs: nConfigs,
        baseline_config: configs[baselineIdx],
        configs,
        top_neighbours: topNeighbours,
        stability_summary: {
          n_configs: nConfigs,
          informative, full_agreement_top5_count: fullAgreeCount,
          robust_ge75pct_top5_count: robustCount,
          any_top5_count: summarized.filter((x) => x.top5_count > 0).length,
        },
        guardrail_notice: PROXIMITY_GUARDRAIL_NOTICE,
      };
    }

    // =========================================================================
    // SECTION G: Aoristic Temporal Profile & Bayesian Value-of-Information (VoI)
    // =========================================================================

    const SHIFT_DEFS = [
      { id: "night", label: "00–06 Night", start_hour: 0, end_hour: 6 },
      { id: "morning", label: "06–12 Morning", start_hour: 6, end_hour: 12 },
      { id: "afternoon", label: "12–18 Afternoon", start_hour: 12, end_hour: 18 },
      { id: "evening", label: "18–24 Evening", start_hour: 18, end_hour: 24 },
    ];

    /**
     * Parse ISO timestamp to wall-clock epoch ms in UTC frame so local policing shift
     * calculations (e.g. HTML datetime-local "2026-10-15T22:00" or UTC "2026-10-15T22:00:00Z")
     * are 100% deterministic across all browser/Node host timezones.
     */
    function parseWallClockMs(input) {
      if (input instanceof Date) {
        const ms = input.getTime();
        return Number.isFinite(ms) ? ms : NaN;
      }
      if (typeof input === "number") return Number.isFinite(input) ? input : NaN;
      if (typeof input !== "string") return NaN;
      const s = input.trim();
      if (!s) return NaN;

      // Exact YYYY-MM-DDTHH:MM(:SS(.sss))? with optional Z or +/-HH:MM
      const rx =
        /^(\d{4})-(\d{2})-(\d{2})(?:[T\s](\d{2}):(\d{2})(?::(\d{2})(?:\.(\d{1,3}))?)?)?(Z|[+-]\d{2}:?\d{2})?$/i;
      const m = rx.exec(s);
      if (m) {
        const year = Number(m[1]);
        const month = Number(m[2]);
        const day = Number(m[3]);
        const hour = m[4] !== undefined ? Number(m[4]) : 0;
        const min = m[5] !== undefined ? Number(m[5]) : 0;
        const sec = m[6] !== undefined ? Number(m[6]) : 0;
        const ms = m[7] !== undefined ? Number(m[7].padEnd(3, "0")) : 0;
        if (month < 1 || month > 12 || day < 1 || day > 31 || hour > 23 || min > 59 || sec > 59) {
          return NaN;
        }
        // Validate real calendar date (reject e.g. 2026-02-30)
        const check = new Date(Date.UTC(year, month - 1, day, hour, min, sec, ms));
        if (
          (check.getUTCFullYear() !== year ||
            check.getUTCMonth() !== month - 1 ||
            check.getUTCDate() !== day)
        ) {
          return NaN;
        }
        return check.getTime();
      }
      return NaN;
    }

    /**
     * Section G1: Exact analytical Aoristic Temporal Profile across 4 UK policing shifts
     * (00–06 Night, 06–12 Morning, 12–18 Afternoon, 18–24 Evening) + weekday/weekend split.
     */
    function analyzeAoristic(startISO, endISO) {
      const t0 = parseWallClockMs(startISO);
      const t1 = parseWallClockMs(endISO);

      if (!Number.isFinite(t0) || !Number.isFinite(t1)) {
        return {
          valid: false,
          error: "Provide valid ISO-8601 startISO and endISO timestamps.",
          shifts: [],
        };
      }
      if (t1 < t0) {
        return {
          valid: false,
          error: "endISO must be greater than or equal to startISO.",
          shifts: [],
        };
      }

      const MS_HOUR = 3600 * 1000;
      const MS_6H = 6 * MS_HOUR;
      const MS_DAY = 24 * MS_HOUR;
      const MS_WEEK = 7 * MS_DAY;
      const totalMs = t1 - t0;

      const shiftMs = [0, 0, 0, 0];
      let weekdayMs = 0;
      let weekendMs = 0;

      if (totalMs === 0) {
        const d = new Date(t0);
        const h = d.getUTCHours();
        const dow = d.getUTCDay(); // 0=Sun, 6=Sat
        const sIdx = Math.min(3, Math.floor(h / 6));
        shiftMs[sIdx] = 1;
        if (dow === 0 || dow === 6) weekendMs = 1;
        else weekdayMs = 1;
      } else {
        // Decompose exact complete 7-day weeks in O(1) so even multi-year windows are instant
        const fullWeeks = Math.floor(totalMs / MS_WEEK);
        if (fullWeeks > 0) {
          const perShiftWeek = fullWeeks * 7 * MS_6H;
          for (let i = 0; i < 4; i++) shiftMs[i] += perShiftWeek;
          weekdayMs += fullWeeks * 5 * MS_DAY;
          weekendMs += fullWeeks * 2 * MS_DAY;
        }
        const remStart = t0 + fullWeeks * MS_WEEK;
        const remEnd = t1;

        // Walk exact 6-hour blocks covering [remStart, remEnd)
        let blockStart = Math.floor(remStart / MS_6H) * MS_6H;
        while (blockStart < remEnd) {
          const blockEnd = blockStart + MS_6H;
          const overlap = Math.min(remEnd, blockEnd) - Math.max(remStart, blockStart);
          if (overlap > 0) {
            const d = new Date(blockStart);
            const sIdx = Math.min(3, Math.floor(d.getUTCHours() / 6));
            const dow = d.getUTCDay();
            shiftMs[sIdx] += overlap;
            if (dow === 0 || dow === 6) weekendMs += overlap;
            else weekdayMs += overlap;
          }
          blockStart = blockEnd;
        }
      }

      const denom = totalMs === 0 ? 1 : totalMs;
      const shifts = SHIFT_DEFS.map((def, idx) => {
        const frac = shiftMs[idx] / denom;
        return {
          id: def.id,
          label: def.label,
          start_hour: def.start_hour,
          end_hour: def.end_hour,
          overlap_hours: totalMs === 0 ? 0 : roundTo(shiftMs[idx] / MS_HOUR, 4),
          fraction: roundTo(frac, 6),
          share_pct: roundTo(frac * 100, 2),
        };
      });

      const peaks = shifts.filter((_, i) => shiftMs[i] === Math.max(...shiftMs));
      const dominant = peaks.length === 1 ? peaks[0] : {label: "Tied windows", id: null};
      const durationHours = totalMs / MS_HOUR;
      let uncertaintyLevel = "exact_point";
      if (durationHours === 0) uncertaintyLevel = "exact_point";
      else if (durationHours <= 6) uncertaintyLevel = "narrow_<=6h";
      else if (durationHours <= 24) uncertaintyLevel = "moderate_<=24h";
      else if (durationHours <= 72) uncertaintyLevel = "wide_<=72h";
      else if (durationHours > 72) uncertaintyLevel = "very_wide_>72h";

      return {
        valid: true,
        start_iso: typeof startISO === "string" ? startISO : new Date(t0).toISOString(),
        end_iso: typeof endISO === "string" ? endISO : new Date(t1).toISOString(),
        is_point_estimate: totalMs === 0,
        duration_hours: roundTo(durationHours, 4),
        uncertainty_level: uncertaintyLevel,
        dominant_shift: dominant.label,
        dominant_shift_id: dominant.id,
        shifts,
        weekday_fraction: roundTo(weekdayMs / denom, 6),
        weekday_pct: roundTo((100 * weekdayMs) / denom, 2),
        weekend_fraction: roundTo(weekendMs / denom, 6),
        weekend_pct: roundTo((100 * weekendMs) / denom, 2),
        time_basis: "Wall-clock overlap in the supplied time frame. Offsets and daylight-saving changes are not applied.",
        retention_note: "The assumed uniform time window describes overlap only. Evidence availability is unknown.",
      };
    }

    // -------------------------------------------------------------------------
    // Section G2: Offence-Specific Bayesian Value-of-Information (VoI / EVSI)
    // -------------------------------------------------------------------------

    const VOI_LEVERS = [
      {
        id: "cctv_retention",
        name: "CCTV & Doorbell Footage Retention",
        action_window: "Availability depends on local retention policies",
        primary_bottleneck: "no_suspect_O18",
      },
      {
        id: "anpr_corridor",
        name: "ANPR & Vehicle Corridor Intelligence",
        action_window: "Authorised police systems only",
        primary_bottleneck: "no_suspect_O18",
      },
      {
        id: "forensics_dna",
        name: "Scene Forensics (DNA, Fingerprints & Footwear)",
        action_window: "Availability depends on scene conditions",
        primary_bottleneck: "no_suspect_O18",
      },
      {
        id: "victim_support_bwv",
        name: "Early Victim Support (ISVA/IDVA) & Body-Worn Video (BWV)",
        action_window: "Timing depends on individual circumstances",
        primary_bottleneck: "victim_attrition_O14_16",
      },
      {
        id: "imei_serial_tracking",
        name: "IMEI, Serial Number & Stolen-Property Tracking",
        action_window: "Where a property identifier exists",
        primary_bottleneck: "no_suspect_O18",
      },
      {
        id: "repeat_location_intel",
        name: "Repeat-Location & Hotspot Intelligence",
        action_window: "Review across several publication periods",
        primary_bottleneck: "multi_bottleneck",
      },
    ];

    /**
     * Illustrative offence-specific assumptions. These weights are not empirically calibrated.
     * For each offence family, maps lever -> diagnostic lift weights across the 3 attrition states:
     *   [w_no_suspect (O18), w_victim_attrition (O14+16), w_evidential_gap (O15)]
     * plus baseline prior bottleneck rates if force Home Office data is missing.
     */
    const OFFENCE_VOI_PROFILES = {
      burglary: {
        prior: { no_suspect: 0.72, victim_attrition: 0.05, suspect_id: 0.09 },
        levers: {
          cctv_retention: [0.92, 0.15, 0.58],
          forensics_dna: [0.88, 0.10, 0.72],
          anpr_corridor: [0.76, 0.05, 0.42],
          imei_serial_tracking: [0.58, 0.05, 0.50],
          repeat_location_intel: [0.55, 0.08, 0.30],
          victim_support_bwv: [0.15, 0.75, 0.35],
        },
      },
      shoplifting: {
        prior: { no_suspect: 0.51, victim_attrition: 0.08, suspect_id: 0.10 },
        levers: {
          cctv_retention: [0.95, 0.25, 0.78],
          repeat_location_intel: [0.86, 0.30, 0.65],
          anpr_corridor: [0.46, 0.05, 0.28],
          victim_support_bwv: [0.22, 0.78, 0.50],
          forensics_dna: [0.24, 0.05, 0.25],
          imei_serial_tracking: [0.28, 0.05, 0.22],
        },
      },
      "theft-from-the-person": {
        prior: { no_suspect: 0.84, victim_attrition: 0.04, suspect_id: 0.04 },
        levers: {
          imei_serial_tracking: [0.94, 0.12, 0.68],
          cctv_retention: [0.88, 0.12, 0.55],
          repeat_location_intel: [0.80, 0.10, 0.42],
          anpr_corridor: [0.35, 0.05, 0.22],
          victim_support_bwv: [0.16, 0.72, 0.32],
          forensics_dna: [0.18, 0.05, 0.20],
        },
      },
      robbery: {
        prior: { no_suspect: 0.51, victim_attrition: 0.18, suspect_id: 0.14 },
        levers: {
          cctv_retention: [0.90, 0.28, 0.72],
          imei_serial_tracking: [0.80, 0.12, 0.62],
          victim_support_bwv: [0.24, 0.92, 0.74],
          forensics_dna: [0.62, 0.10, 0.58],
          anpr_corridor: [0.55, 0.08, 0.40],
          repeat_location_intel: [0.60, 0.12, 0.38],
        },
      },
      "vehicle-crime": {
        prior: { no_suspect: 0.82, victim_attrition: 0.04, suspect_id: 0.05 },
        levers: {
          anpr_corridor: [0.95, 0.06, 0.68],
          imei_serial_tracking: [0.86, 0.06, 0.62],
          cctv_retention: [0.80, 0.10, 0.52],
          forensics_dna: [0.58, 0.05, 0.50],
          repeat_location_intel: [0.62, 0.08, 0.35],
          victim_support_bwv: [0.12, 0.65, 0.25],
        },
      },
      "bicycle-theft": {
        prior: { no_suspect: 0.86, victim_attrition: 0.03, suspect_id: 0.04 },
        levers: {
          imei_serial_tracking: [0.90, 0.08, 0.66],
          cctv_retention: [0.86, 0.10, 0.55],
          repeat_location_intel: [0.82, 0.08, 0.45],
          anpr_corridor: [0.32, 0.04, 0.20],
          forensics_dna: [0.24, 0.04, 0.22],
          victim_support_bwv: [0.12, 0.60, 0.25],
        },
      },
      "violent-crime": {
        prior: { no_suspect: 0.16, victim_attrition: 0.45, suspect_id: 0.20 },
        levers: {
          victim_support_bwv: [0.26, 0.96, 0.86],
          cctv_retention: [0.76, 0.44, 0.78],
          forensics_dna: [0.66, 0.32, 0.80],
          repeat_location_intel: [0.44, 0.35, 0.42],
          anpr_corridor: [0.32, 0.08, 0.26],
          imei_serial_tracking: [0.15, 0.06, 0.18],
        },
      },
      "criminal-damage-arson": {
        prior: { no_suspect: 0.64, victim_attrition: 0.13, suspect_id: 0.10 },
        levers: {
          cctv_retention: [0.92, 0.20, 0.68],
          repeat_location_intel: [0.72, 0.18, 0.42],
          forensics_dna: [0.64, 0.10, 0.62],
          victim_support_bwv: [0.18, 0.80, 0.48],
          anpr_corridor: [0.40, 0.06, 0.28],
          imei_serial_tracking: [0.12, 0.04, 0.12],
        },
      },
      drugs: {
        prior: { no_suspect: 0.08, victim_attrition: 0.04, suspect_id: 0.18 },
        levers: {
          anpr_corridor: [0.68, 0.08, 0.78],
          repeat_location_intel: [0.72, 0.10, 0.76],
          forensics_dna: [0.58, 0.06, 0.82],
          cctv_retention: [0.54, 0.08, 0.66],
          imei_serial_tracking: [0.46, 0.06, 0.60],
          victim_support_bwv: [0.18, 0.42, 0.45],
        },
      },
      "possession-of-weapons": {
        prior: { no_suspect: 0.12, victim_attrition: 0.08, suspect_id: 0.22 },
        levers: {
          victim_support_bwv: [0.28, 0.68, 0.86],
          cctv_retention: [0.74, 0.22, 0.82],
          forensics_dna: [0.66, 0.10, 0.80],
          repeat_location_intel: [0.60, 0.14, 0.56],
          anpr_corridor: [0.52, 0.06, 0.48],
          imei_serial_tracking: [0.22, 0.05, 0.24],
        },
      },
      "public-order": {
        prior: { no_suspect: 0.28, victim_attrition: 0.36, suspect_id: 0.18 },
        levers: {
          victim_support_bwv: [0.24, 0.92, 0.82],
          cctv_retention: [0.80, 0.36, 0.76],
          repeat_location_intel: [0.62, 0.24, 0.46],
          anpr_corridor: [0.26, 0.06, 0.22],
          forensics_dna: [0.20, 0.06, 0.24],
          imei_serial_tracking: [0.10, 0.04, 0.10],
        },
      },
      default: {
        prior: { no_suspect: 0.48, victim_attrition: 0.20, suspect_id: 0.14 },
        levers: {
          cctv_retention: [0.88, 0.24, 0.68],
          victim_support_bwv: [0.22, 0.90, 0.68],
          repeat_location_intel: [0.66, 0.20, 0.46],
          forensics_dna: [0.58, 0.14, 0.60],
          anpr_corridor: [0.54, 0.08, 0.42],
          imei_serial_tracking: [0.46, 0.08, 0.40],
        },
      },
    };

    function binaryEntropy(p) {
      if (p <= 0 || p >= 1) return 0;
      return -(p * Math.log2(p) + (1 - p) * Math.log2(1 - p));
    }

    /**
     * Exact Shannon Mutual Information I(State; Evidence) in bits for a binary evidential
     * channel with state prior pi[0..3] and true-positive probabilities q[0..3] = P(E=1 | S=s).
     */
    function computeMutualInformationBits(pi, q) {
      let pE1 = 0;
      for (let i = 0; i < pi.length; i++) pE1 += pi[i] * q[i];
      const hE = binaryEntropy(pE1);
      let hEgivenS = 0;
      for (let i = 0; i < pi.length; i++) hEgivenS += pi[i] * binaryEntropy(q[i]);
      return Math.max(0, hE - hEgivenS);
    }

    /**
     * Section G2: Offence-specific Bayesian VoI Advisor dynamically weighted by
     * that force's actual Home Office no_suspect (O18) vs victim_attrition (O14+16)
     * vs evidential_suspect_id (O15) attrition profile, plus optional Aoristic & spatial context.
     */
    function computeEvidentialVoI({
      category = "all-crime",
      forceBenchmark = null,
      aoristicProfile = null,
      spatialSummary = null,
    } = {}) {
      const catSlug = String(category || "all-crime").toLowerCase().trim();
      const profile = OFFENCE_VOI_PROFILES[catSlug] || OFFENCE_VOI_PROFILES.default;

      // Extract force bottleneck rates (falling back smoothly to offence-class priors when absent)
      let pNoSuspect =
        forceBenchmark && typeof forceBenchmark.no_suspect_pct === "number"
          ? forceBenchmark.no_suspect_pct / 100
          : profile.prior.no_suspect;
      let pVictimAttr =
        forceBenchmark && typeof forceBenchmark.victim_nosupport_pct === "number"
          ? forceBenchmark.victim_nosupport_pct / 100
          : profile.prior.victim_attrition;
      let pSuspectId =
        forceBenchmark && typeof forceBenchmark.suspect_id_pct === "number"
          ? forceBenchmark.suspect_id_pct / 100
          : profile.prior.suspect_id;

      // Clamp to valid simplex [0.01, 0.96]
      pNoSuspect = Math.max(0.01, Math.min(0.95, pNoSuspect));
      pVictimAttr = Math.max(0.01, Math.min(0.95, pVictimAttr));
      pSuspectId = Math.max(0.01, Math.min(0.95, pSuspectId));

      const attrSum = pNoSuspect + pVictimAttr + pSuspectId;
      if (attrSum > 0.96) {
        const scale = 0.96 / attrSum;
        pNoSuspect *= scale;
        pVictimAttr *= scale;
        pSuspectId *= scale;
      }
      const pResolved = Math.max(0.04, 1 - (pNoSuspect + pVictimAttr + pSuspectId));

      const priorVec = [pNoSuspect, pVictimAttr, pSuspectId, pResolved];
      const usedForceProfile = Boolean(
        forceBenchmark &&
          (typeof forceBenchmark.no_suspect_pct === "number" ||
            typeof forceBenchmark.victim_nosupport_pct === "number" ||
            typeof forceBenchmark.suspect_id_pct === "number")
      );

      // Contextual multipliers from Aoristic night share & spatial repeat-location concentration
      const nightShare =
        aoristicProfile && aoristicProfile.valid
          ? (aoristicProfile.shifts.find((s) => s.id === "night")?.fraction || 0)
          : 0;
      const gini = spatialSummary?.concentration?.gini ?? null;

      const dominantBottleneck =
        pNoSuspect >= pVictimAttr && pNoSuspect >= pSuspectId
          ? "no_suspect_O18"
          : pVictimAttr >= pSuspectId
            ? "victim_attrition_O14_16"
            : "evidential_gap_O15";

      const rawRankings = VOI_LEVERS.map((lever) => {
        const baseW = profile.levers[lever.id] || [0.5, 0.2, 0.4];
        let [wNS, wVA, wSI] = baseW;

        // Contextual adjustments (bounded, transparent)
        const contextNotes = [];
        if (nightShare >= 0.4 && (lever.id === "anpr_corridor" || lever.id === "cctv_retention")) {
          const boost = 1 + 0.15 * nightShare;
          wNS = Math.min(0.98, wNS * boost);
          contextNotes.push(`Night-shift Aoristic share (${(nightShare * 100).toFixed(0)}%) increases the assumed weight for automated capture.`);
        }
        if (gini !== null && gini >= 0.4 && lever.id === "repeat_location_intel") {
          const boost = 1 + 0.25 * Math.min(1, gini);
          wNS = Math.min(0.98, wNS * boost);
          wSI = Math.min(0.98, wSI * boost);
          contextNotes.push(`High repeat-street concentration (Gini ${gini.toFixed(2)}) raises the assumed weight for location patterns.`);
        }

        // Compute bottleneck-weighted expected actionable value & mutual information (bits)
        // Channel P(E=1 | S=s): high sensitivity on bottlenecks this lever resolves, baseline 0.12 on resolved state
        const evalLever = (mult) => {
          const s0 = Math.max(0.05, Math.min(0.97, wNS * mult));
          const s1 = Math.max(0.05, Math.min(0.97, wVA * mult));
          const s2 = Math.max(0.05, Math.min(0.97, wSI * mult));
          // Targeted utility-weighted information gain combining Shannon MI and actionable bottleneck coverage
          const coverage = pNoSuspect * s0 + pVictimAttr * s1 + pSuspectId * s2;
          const mi = computeMutualInformationBits(priorVec, [s0, s1, s2, 0.10]);
          // A unitless heuristic combining assumed coverage and information.
          return 0.55 * coverage + 0.45 * mi;
        };

        const voiBits = evalLever(1.0);
        const voiLow = evalLever(0.8);
        const voiHigh = evalLever(1.2);

        // Identify which bottleneck contributes most to this lever's score
        const cNS = pNoSuspect * wNS;
        const cVA = pVictimAttr * wVA;
        const cSI = pSuspectId * wSI;
        let primaryAddressed = lever.primary_bottleneck;
        if (cVA >= cNS && cVA >= cSI) primaryAddressed = "victim_attrition_O14_16";
        else if (cSI >= cNS && cSI >= cVA) primaryAddressed = "evidential_gap_O15";
        else primaryAddressed = "no_suspect_O18";

        const rationale =
          primaryAddressed === "victim_attrition_O14_16"
            ? `Prioritised by force victim-attrition profile (O14+16 ${(pVictimAttr * 100).toFixed(1)}%, O15 ${(pSuspectId * 100).toFixed(1)}%).`
            : primaryAddressed === "evidential_gap_O15"
              ? `Targets suspect-identified evidential gaps (O15 ${(pSuspectId * 100).toFixed(1)}%) to improve charging readiness.`
              : `Targets force no-suspect attrition (O18 ${(pNoSuspect * 100).toFixed(1)}%) where early suspect identification is a modelled constraint.`;

        return {
          id: lever.id,
          name: lever.name,
          scenario_score: roundTo(voiBits, 4),
          scenario_score_low: roundTo(Math.min(voiLow, voiHigh, voiBits), 4),
          scenario_score_high: roundTo(Math.max(voiLow, voiHigh, voiBits), 4),
          // Legacy property names. The composite score itself has no units.
          voi_bits: roundTo(voiBits, 4),
          voi_bits_low: roundTo(Math.min(voiLow, voiHigh), 4),
          voi_bits_high: roundTo(Math.max(voiLow, voiHigh), 4),
          primary_bottleneck_addressed: primaryAddressed,
          action_window: lever.action_window,
          assumed_weights: {no_suspect: wNS, victim_nosupport: wVA, suspect_identified: wSI},
          rationale: contextNotes.length > 0 ? `${rationale} ${contextNotes.join(" ")}` : rationale,
          _rawScore: voiBits,
        };
      });

      rawRankings.sort((a, b) => b._rawScore - a._rawScore);
      const maxScore = rawRankings[0]?._rawScore || 1;
      const rankings = rawRankings.map((item, idx) => {
        const { _rawScore, ...clean } = item;
        return {
          rank: idx + 1,
          ...clean,
          normalized_score_100: roundTo((100 * _rawScore) / maxScore, 1),
        };
      });

      return {
        category: catSlug,
        used_force_benchmark: usedForceProfile,
        dominant_force_bottleneck: dominantBottleneck,
        bottleneck_weights_pct: {
          no_suspect_o18: roundTo(pNoSuspect * 100, 1),
          victim_attrition_o14_16: roundTo(pVictimAttr * 100, 1),
          evidential_suspect_id_o15: roundTo(pSuspectId * 100, 1),
          resolved_or_other: roundTo(pResolved * 100, 1),
        },
        rankings,
        score_unit: "dimensionless",
        guardrail_notice: VOI_GUARDRAIL_NOTICE,
      };
    }

    // =========================================================================
    // SECTION H: Full Statistical Dossier Orchestrator & Markdown Exporter
    // =========================================================================

    function resolveRecommendedFOI(category, resolvedForce, foiCampaignsBundle = null) {
      const catSlug = String(category || "all-crime").toLowerCase().trim();
      const catMeta = POLICE_UK_CATEGORIES[catSlug] || POLICE_UK_CATEGORIES["all-crime"];
      const map = foiCampaignsBundle?.offence_to_campaign_map || null;

      let campaignId = null;
      let secondaryIds = [];
      let rationale = null;
      if (map && typeof map === "object") {
        // Support nested police_uk_categories / by_police_uk_category or flat slug map
        const direct =
          map.police_uk_categories?.[catSlug] ||
          map.by_police_uk_category?.[catSlug] ||
          map[catSlug] ||
          null;
        if (typeof direct === "string") {
          campaignId = direct;
        } else if (direct && typeof direct === "object") {
          campaignId = direct.primary_campaign_id || direct.campaign_id || direct.id || direct.primary || null;
          if (Array.isArray(direct.secondary_campaign_ids)) {
            secondaryIds = [...direct.secondary_campaign_ids];
          }
          if (typeof direct.rationale === "string") rationale = direct.rationale;
        }
      }
      if (!campaignId) campaignId = catMeta.default_campaign_id || "CAMP-04";

      const campaignsArr = Array.isArray(foiCampaignsBundle?.campaigns) ? foiCampaignsBundle.campaigns : [];
      const foundCamp = campaignsArr.find((c) => c && c.id === campaignId) || null;
      const jurisdiction = resolvedForce?.jurisdiction || "England & Wales";
      const statutoryRegime =
        jurisdiction === "Scotland" ? "FOISA 2002 (Scotland — £600 limit / OSIC)" : "FOIA 2000 (UK — £450 / 18h Section 12 limit / ICO)";

      return {
        campaign_id: campaignId,
        secondary_campaign_ids: secondaryIds,
        campaign_title: foundCamp?.title || FALLBACK_CAMPAIGN_TITLES[campaignId] || campaignId,
        rationale,
        authority_name: resolvedForce?.display_name || resolvedForce?.force_name || null,
        wdtk_slug: resolvedForce?.wdtk_slug || null,
        jurisdiction,
        statutory_regime: statutoryRegime,
      };
    }

    /**
     * Section H1: Orchestrate Sections A–G into one complete, JSON-serializable Statistical Dossier.
     */
    function buildStatisticalDossier({
      query = {},
      boundariesGeoJson = null,
      healthBundle = null,
      allCrimeOutcomesBundle = null,
      foiCampaignsBundle = null,
      targetIncidents = [],
      allIncidents = null,
      otherOutcomesSummary = null,
      neighbourhood = null,
      fetchMeta = null,
      forceBenchmark = null,
      areaCheck = null,
      resolvedForce = null,
      generatedAtISO = null,
    } = {}) {
      const lat = Number(query.lat);
      const lng = Number(query.lng);
      const category = String(query.category || "all-crime").toLowerCase().trim();
      const catMeta = POLICE_UK_CATEGORIES[category] || {
        slug: category,
        label: category,
        home_office_candidates: [],
        default_campaign_id: "CAMP-01",
        outcome_eligible: true,
        mapping_caveat: null,
      };

      const months =
        Array.isArray(query.months) && query.months.length > 0
          ? [...new Set(query.months)].filter(m => parseYearMonth(m) && (!query.targetMonth || m <= query.targetMonth)).sort()
          : query.targetMonth
            ? generateMonthRange(query.targetMonth, query.numMonths || 6)
            : Array.from(new Set((targetIncidents || []).map((i) => i.month).filter(Boolean))).sort();
      const targetMonth = query.targetMonth || months[months.length - 1] || null;
      const radiusKm =
        query.radiusKm !== undefined && query.radiusKm !== null && query.radiusKm !== "default"
          ? Number(query.radiusKm)
          : DEFAULT_POLICE_UK_MILE_KM;

      // A. Spatial force resolution
      let forceRes = resolvedForce;
      if (!forceRes && boundariesGeoJson && Number.isFinite(lat) && Number.isFinite(lng)) {
        forceRes = resolvePointToForce(lat, lng, boundariesGeoJson, {
          coastalFallbackKm: query.coastalFallbackKm || 0,
        });
      }
      if ((!forceRes || forceRes.matched === false) && neighbourhood?.force) {
        const nForce = normalizeForceRecord(neighbourhood.force);
        forceRes = {
          matched: true,
          match_method: "police_uk_locate_neighbourhood",
          force_name: nForce.home_office_name,
          home_office_name: nForce.home_office_name,
          display_name: nForce.display_name,
          police_uk_id: nForce.police_uk_id,
          wdtk_slug: nForce.wdtk_slug,
          jurisdiction: nForce.jurisdiction,
        };
      }

      // A2. Data-Health Gate
      const forceIdForGate = forceRes?.police_uk_id || forceRes?.force_name || neighbourhood?.force || null;
      const dataHealthGate = checkDataHealthGate(forceIdForGate, targetMonth, healthBundle, { months });

      const area = areaCheck?.({
        query: {lat, lng, radius_km: radiusKm, months, target_month: targetMonth, category},
        boundaries: boundariesGeoJson, health: healthBundle, neighbourhood, forceId: forceIdForGate,
      });

      // Prefer the complete Police.uk grouping to hand-picked showcase
      // proxies and withhold any benchmark with source quality warnings.
      const context = forceBenchmark ||
        (allCrimeOutcomesBundle && (forceRes?.home_office_name || forceRes?.force_name)
          ? lookupForceBenchmark(forceRes.home_office_name || forceRes.force_name,
              category, allCrimeOutcomesBundle, query.benchmarkPeriod || "June 2026")
          : null);
      const rejectedContext = context && context.qa_status && context.qa_status !== "OK";
      const benchmark = rejectedContext || catMeta.outcome_eligible === false ? null : context;

      // A successful empty API response does not prove that the force
      // uploaded. Use one coverage mask for every panel and both exports.
      const excluded = new Set([
        ...(dataHealthGate.missing_months_in_window || []),
        ...(dataHealthGate.unpublished_months_in_window || []),
        ...(dataHealthGate.unaudited_months_in_window || []),
        ...(area?.excluded || []),
        ...(fetchMeta?.failed_months || []),
      ]);
      if (Array.isArray(fetchMeta?.succeeded_months)) {
        for (const m of months) if (!fetchMeta.succeeded_months.includes(m)) excluded.add(m);
      }
      const available = new Set(months.filter(m => !excluded.has(m)));
      const shared = [...available].filter(m =>
        !fetchMeta?.all_crime_failed_months?.includes(m) &&
        (!Array.isArray(fetchMeta?.all_crime_succeeded_months) || fetchMeta.all_crime_succeeded_months.includes(m))
      );
      const coverage = {
        area: area || null,
        included_months: [...available],
        excluded_months: months.filter(m => excluded.has(m)),
        comparison_months: shared,
        unavailable: !available.size,
        target_available: available.has(targetMonth),
        audited_at: healthBundle?.police_uk?.checked_at || healthBundle?.metadata?.checked_at || null,
      };
      if (area?.excluded.length || fetchMeta?.failed_months?.length || (available.size < months.length && dataHealthGate.severity === "ok")) {
        dataHealthGate.status = area?.excluded.length
          ? (available.size ? "AREA_PARTIAL" : "AREA_UNAVAILABLE")
          : (!available.size ? "FETCH_UNAVAILABLE" : "FETCH_PARTIAL");
        dataHealthGate.severity = coverage.target_available ? "warning" : "critical";
        dataHealthGate.allow_zero_crime_interpretation = false;
        dataHealthGate.is_target_month_available = coverage.target_available;
        dataHealthGate.summary_message = "No usable local data for " + coverage.excluded_months.join(", ") +
          ". These months are excluded from all panels.";
      } else if (shared.length < available.size && dataHealthGate.severity !== "critical") {
        dataHealthGate.severity = "warning";
        dataHealthGate.status = "COMPARISON_PARTIAL";
        dataHealthGate.summary_message += " Other local categories are available for " + shared.length +
          " of " + available.size + " months. The comparison uses only the overlap.";
      }

      if (area?.warnings.length) {
        if (dataHealthGate.severity === "ok") dataHealthGate.severity = "warning";
        dataHealthGate.summary_message += " " + area.warnings.join(" ");
      }

      const normalise = rows => rows
        .filter(r => r && available.has(r.month))
        .map(r => r.outcome_bucket ? r : normalizePoliceUkIncident(r));
      const normTarget = normalise(Array.isArray(targetIncidents) ? targetIncidents : [])
        .filter(r => category === "all-crime" || category === r.category);
      const normAll = Array.isArray(allIncidents) ? normalise(allIncidents) : null;

      // C. Spatial point-process & concentration
      const spatial = analyzeSpatial(
        normTarget,
        { lat, lng },
        {
          radiusKm,
          studyAreaKm2: query.studyAreaKm2 || fetchMeta?.query?.study_area_km2,
          queryMode: query.queryMode || fetchMeta?.query?.query_mode,
        }
      );

      const temporal = analyzeTemporal(normTarget, months, targetMonth, {
        excludeMissingMonths: coverage.excluded_months,
      });

      const outcomes = analyzeOutcomes(normTarget, normAll, benchmark, {
        referenceMonth: targetMonth,
        targetCategory: category,
        commonMonths: shared,
        // Stored example controls are aggregate-only, so cannot be trimmed.
        otherOutcomesSummary: shared.length === months.length ? otherOutcomesSummary : null,
      });

      // F. Exploratory proximity & specification-curve sensitivity
      let anchorObj = {
        lat,
        lng,
        month: targetMonth,
        category,
        street_id: null,
        id: null,
      };
      if (query.anchorIncidentId !== undefined && query.anchorIncidentId !== null) {
        const found = normTarget.find((x) => String(x.id) === String(query.anchorIncidentId));
        if (!found) throw new Error("Selected record unavailable for this period or category. Choose a current record.");
        anchorObj = found;
      }
      const proximitySensitivity = analyzeProximityAndSensitivity(anchorObj, normTarget, {
        configs: query.specConfigs,
        topN: query.topN || 10,
      });

      // G1. Optional Aoristic temporal profile
      const aoristic =
        query.startISO && query.endISO ? analyzeAoristic(query.startISO, query.endISO) : null;

      // G2. Bayesian Evidential VoI advisor
      const evidentialVoI = coverage.unavailable || !catMeta.outcome_eligible || !benchmark
        ? {rankings: [], guardrail_notice: "Insufficient comparable evidence for a scenario."}
        : computeEvidentialVoI({
            category,
            forceBenchmark: benchmark,
            aoristicProfile: aoristic,
            spatialSummary: spatial,
          });

      // Recommended FOI campaign
      const recommendedFOI = resolveRecommendedFOI(category, forceRes, foiCampaignsBundle);

      // Consolidate all active caveats (deduplicated, ordered by severity)
      const caveatsSet = new Set();
      const addCaveat = (c) => {
        if (c && typeof c === "string" && c.trim()) caveatsSet.add(c.trim());
      };
      if (dataHealthGate && dataHealthGate.severity !== "ok") {
        addCaveat(dataHealthGate.summary_message);
      }
      if (dataHealthGate && Array.isArray(dataHealthGate.caveats)) {
        dataHealthGate.caveats.forEach(addCaveat);
      }
      if (context?.unadjusted_only_groups?.length) addCaveat("Raw pooled counts include groups without a comparable stratum — " + context.unadjusted_only_groups.join(", ") + ".");
      if (rejectedContext) addCaveat("The force benchmark is withheld. " + context.qa_status);
      addCaveat("The upload check applies to the anchor force. An anonymised search area can include records from neighbouring forces or transport police. The counts cover only published, geolocated reports.");
      addCaveat(temporal.caveat);
      if (fetchMeta?.partial_failure) {
        addCaveat(
          `Partial Police.uk API fetch failure: ${fetchMeta.failures?.length ?? 0} sub-request(s) failed (${(fetchMeta.failed_months || []).join(", ") || "see fetch_meta.failures"}).`
        );
      }
      if (temporal.power.small_n_warning && temporal.power.warning_message) {
        addCaveat(temporal.power.warning_message);
      }
      addCaveat(DISCRETIZATION_CAVEAT);
      addCaveat(PROXIMITY_GUARDRAIL_NOTICE);
      addCaveat(VOI_GUARDRAIL_NOTICE);
      if (catMeta.mapping_caveat) addCaveat(catMeta.mapping_caveat);
      (outcomes.caveats || []).forEach(addCaveat);

      return {
        schema_version: "0.2.0",
        engine_version: ENGINE_VERSION,
        generated_at_utc: generatedAtISO || new Date().toISOString(),
        query: {
          lat: Number.isFinite(lat) ? roundTo(lat, 6) : null,
          lng: Number.isFinite(lng) ? roundTo(lng, 6) : null,
          postcode: query.postcode || null,
          category,
          category_label: catMeta.label,
          target_month: targetMonth,
          months,
          radius_km: roundTo(radiusKm, 3),
          start_iso: query.startISO || null,
          end_iso: query.endISO || null,
        },
        jurisdiction_and_force: forceRes || null,
        neighbourhood: neighbourhood || null,
        data_health_gate: dataHealthGate,
        coverage,
        home_office_benchmark: benchmark,
        spatial,
        temporal,
        outcomes,
        proximity_sensitivity: proximitySensitivity,
        aoristic,
        evidential_voi: evidentialVoI,
        recommended_foi: recommendedFOI,
        fetch_meta: fetchMeta
          ? {
              partial_failure: Boolean(fetchMeta.partial_failure),
              succeeded_months: fetchMeta.succeeded_months || [],
              failed_months: fetchMeta.failed_months || [],
              all_crime_failed_months: fetchMeta.all_crime_failed_months || [],
              failures: (fetchMeta.failures || []).map(({kind, month, category, status}) => ({kind, month, category, status})),
            }
          : null,
        caveats: Array.from(caveatsSet),
        guardrails: {
          sharing_notice: "The export includes search coordinates and any supplied postcode or time window. Review before sharing.",
          licence: "Open Government Licence v3.0 (OGL v3.0)",
          proximity_notice: PROXIMITY_GUARDRAIL_NOTICE,
          voi_notice: VOI_GUARDRAIL_NOTICE,
        },
      };
    }

    /**
     * Section H2: Export a complete Statistical Dossier to publication-grade Markdown.
     */
    function dossierToMarkdown(dossier) {
      if (!dossier || typeof dossier !== "object") {
        return "# UK Crime Observatory Statistical Dossier\n\n*No dossier data provided.*\n";
      }
      const q = dossier.query || {};
      const f = dossier.jurisdiction_and_force || {};
      const gate = dossier.data_health_gate;
      const sp = dossier.spatial || {};
      const tp = dossier.temporal || {};
      const oc = dossier.outcomes || {};
      const pr = dossier.proximity_sensitivity || {};
      const aor = dossier.aoristic;
      const voi = dossier.evidential_voi || {};
      const foi = dossier.recommended_foi || {};

      const fmt = (v, suffix = "") => (v === null || v === undefined ? "—" : `${v}${suffix}`);
      const fmtP = (p) => {
        if (p === null || p === undefined) return "—";
        if (p < 0.0001) return "< 0.0001";
        return p.toFixed(4);
      };

      const lines = [];
      lines.push("# UK Crime & Justice Open Observatory — Local Statistical Interrogation Dossier");
      lines.push("");
      lines.push(`- **Generated (UTC):** \`${dossier.generated_at_utc || "n/a"}\` · **Engine:** \`v${dossier.engine_version || ENGINE_VERSION}\``);
      lines.push(
        `- **Anchor Location:** \`${fmt(q.lat)}, ${fmt(q.lng)}\`${q.postcode ? ` (Postcode: \`${q.postcode}\`)` : ""} · **Query Radius:** \`${fmt(q.radius_km, " km")}\``
      );
      lines.push(
        `- **Resolved Force & Jurisdiction:** **${f.display_name || f.force_name || "Unresolved"}** (${f.jurisdiction || "Unknown"}${f.police_uk_id ? `, \`${f.police_uk_id}\`` : ""})`
      );
      lines.push(
        `- **Offence Category:** **${q.category_label || q.category || "n/a"}** (\`${q.category || "n/a"}\`) · **Target Month:** \`${q.target_month || "n/a"}\` · **Window:** \`${(q.months || [])[0] || "n/a"}..${(q.months || [])[(q.months || []).length - 1] || "n/a"}\` (${(q.months || []).length} months)`
      );
      lines.push("");

      // Data-Health Gate Banner
      if (gate) {
        const badge = gate.severity === "critical" ? "CRITICAL DATA-HEALTH GATE" : gate.severity === "warning" ? "DATA-HEALTH CAVEAT" : "DATA-HEALTH GATE: OK";
        lines.push(`> **${badge} (\`${gate.status}\`):** ${gate.summary_message}`);
        lines.push("");
      }

      if (dossier.coverage) {
        lines.push("Included months — " + (dossier.coverage.included_months.join(", ") || "none"));
        lines.push("Excluded months — " + (dossier.coverage.excluded_months.join(", ") || "none"));
        lines.push("");
        if (dossier.coverage.unavailable) {
          lines.push("No audited local observations are available for this query. No rates or tests are reported.");
          lines.push("", PROXIMITY_GUARDRAIL_NOTICE);
          if (foi.campaign_id) lines.push("", "Related public information request — " + foi.campaign_id + " · " + foi.campaign_title);
          return lines.join("\n");
        }
      }

      // Section 1: Spatial
      lines.push("## 1. Spatial Point-Process & Repeat-Location Concentration");
      lines.push("");
      lines.push(
        `- **Sample Size:** \`n = ${fmt(sp.n_total)}\` total incidents (\`${fmt(sp.n_geolocated)}\` geolocated, \`${fmt(sp.n_missing_coords)}\` missing coordinates) · **Study Area:** \`${fmt(sp.study_area_km2, " km²")}\` (\`${sp.area_basis || "n/a"}\`)`
      );
      lines.push(
        `- **Anchor Distance:** median \`${fmt(sp.distance_summary?.median_km, " km")}\`, mean \`${fmt(sp.distance_summary?.mean_km, " km")}\`, p90 \`${fmt(sp.distance_summary?.p90_km, " km")}\``
      );
      lines.push(
        `- **Clark–Evans ratio** ${fmt(sp.clark_evans?.R)} · Unique locations ${fmt(sp.clark_evans?.unique_snapped_streets_R)} · Zero-distance ties ${fmt(sp.clark_evans?.zero_distance_ties_pct, "%")}`
      );
      lines.push(
        `- **Repeat-Location Concentration:** \`${fmt(sp.concentration?.unique_streets)}\` unique snapped streets · **Gini:** \`${fmt(sp.concentration?.gini)}\` · **Top 10% of streets (interpolated):** \`${fmt(sp.concentration?.lorenz_top_10pct_share_pct, "%")}\``
      );
      lines.push("");
      lines.push(`*Discretization caveat:* ${sp.clark_evans?.discretization_caveat || DISCRETIZATION_CAVEAT}`);
      lines.push("");

      if (Array.isArray(sp.distance_bands) && sp.distance_bands.length > 0) {
        lines.push("| Distance Band | Incidents | Share |");
        lines.push("|---|---:|---:|");
        for (const b of sp.distance_bands) {
          lines.push(`| ${b.label} | ${b.count} | ${fmt(b.share_pct, "%")} |`);
        }
        lines.push("");
      }

      if (Array.isArray(sp.top_hotspots) && sp.top_hotspots.length > 0) {
        lines.push("### Top Snapped-Street Hotspots");
        lines.push("");
        lines.push("| Rank | Street Snap-Point | Dist (km) | Count | Share | No-Suspect Rate |");
        lines.push("|---:|---|---:|---:|---:|---:|");
        for (const h of sp.top_hotspots) {
          lines.push(
            `| ${h.rank} | ${h.street_name} | ${fmt(h.distance_km)} | ${h.count} | ${fmt(h.share_pct, "%")} | ${fmt(h.no_suspect_rate_pct, "%")} |`
          );
        }
        lines.push("");
      }

      // Section 2: Temporal
      lines.push("## 2. Monthly counts and uncertainty");
      lines.push("");
      lines.push(
        `- **Target Month (\`${tp.target_month || "n/a"}\`) Count:** \`${fmt(tp.target_count)}\` vs Baseline Mean \`${fmt(tp.baseline_mean)}\`/mo (\`B = ${fmt(tp.baseline_months_count)}\` months)`
      );
      lines.push(
        `- **Monthly count ratio** ${fmt(tp.irr, "×")} · **Daily rate ratio** ${fmt(tp.daily_irr, "×")} · **Variance / mean** ${fmt(tp.dispersion_phi)}`
      );
      lines.push(
        `- **Conditional Poisson 95% interval** [${fmt(tp.poisson_ci95?.[0])}, ${tp.poisson_ci95_upper_unbounded ? "∞" : fmt(tp.poisson_ci95?.[1])}] · Two-sided p = ${fmtP(tp.poisson_p_value)}`
      );
      lines.push(
        `- **NB2 sensitivity interval** [${fmt(tp.nb2_ci95?.[0])}, ${fmt(tp.nb2_ci95?.[1])}] · **CUSUM score** ${fmt(tp.cusum?.cusum_z)} · **Approximate 80% power threshold** ${fmt(tp.power?.min_detectable_irr_80, "×")}`
      );
      lines.push("");
      if (tp.power?.warning_message) {
        lines.push(`> **Power Caution:** ${tp.power.warning_message}`);
        lines.push("");
      }

      // Section 3: Outcomes
      lines.push("## 3. Local snapshot and other reported categories");
      lines.push("");
      if (Array.isArray(oc.summary?.buckets)) {
        lines.push("| Outcome Bucket | Count | Share |");
        lines.push("|---|---:|---:|");
        for (const b of oc.summary.buckets) {
          lines.push(`| ${b.bucket} | ${b.count} | ${fmt(b.share_pct, "%")} |`);
        }
        lines.push("");
      }
      lines.push(`Outcome-eligible reports ${fmt(oc.summary?.n)} · ASB excluded ${fmt(oc.summary?.excluded_asb_count)} · Unknown status ${fmt(oc.summary?.unknown_status_count)}.`);
      if (oc.summary?.n) {
        const bounds = oc.summary.no_suspect_sensitivity_pct;
        lines.push(`If none or all of the under-investigation and unknown statuses become no-suspect, the share ranges from ${bounds[0]}% to ${bounds[1]}%.`);
      }
      if (oc.benchmark_test) {
        const bt = oc.benchmark_test;
        lines.push(
          `- **No suspect identified** ${bt.observed_k}/${bt.n} (${bt.observed_rate_pct}%, 95% Wilson interval ${bt.ci95_low_pct}% to ${bt.ci95_high_pct}%). Force context only — ${bt.force_name}, ${bt.offence_name}, ${bt.period}, ${bt.benchmark_rate_pct}%.`
        );
      }
      if (oc.matched_control) {
        const mc = oc.matched_control;
        const std = mc.month_standardised_no_suspect;
        if (std) lines.push(`Reweighting the other categories to the target crime-month mix gives a no-suspect difference of ${std.diff_pp} percentage points over ${std.months.length} months (${std.n} target reports in common months).`);
        lines.push(
          `- **Other local categories, unadjusted (\`n_target=${mc.target_n}\`, \`n_control=${mc.control_n}\`, excl. \`${mc.excluded_asb_count}\` ASB):**`
        );
        lines.push(
          `  - *No-suspect:* \`${mc.no_suspect.target_rate_pct}%\` vs \`${mc.no_suspect.control_rate_pct}%\` (\`${mc.no_suspect.diff_pp >= 0 ? "+" : ""}${mc.no_suspect.diff_pp} pp\`, exploratory \`p = ${fmtP(mc.no_suspect.p_value)}\`)`
        );
        lines.push(
          `  - *Awaiting court / Formal:* \`${mc.formal.target_rate_pct}%\` vs \`${mc.formal.control_rate_pct}%\` (\`${mc.formal.diff_pp >= 0 ? "+" : ""}${mc.formal.diff_pp} pp\`, exploratory \`p = ${fmtP(mc.formal.p_value)}\`)`
        );
      }
      lines.push("");
      if (Array.isArray(oc.survival_curve?.points) && oc.survival_curve.points.length > 0) {
        lines.push("### Published status by crime month");
        lines.push(oc.survival_curve.basis);
        lines.push("");
        lines.push("| Crime month | n | Unknown | Under investigation | Share | 95% Wilson interval |");
        lines.push("|---|---:|---:|---:|---:|---|");
        for (const pt of oc.survival_curve.points) {
          lines.push(
            `| ${pt.cohort_month} | ${pt.n_cohort} | ${pt.n_no_outcome_recorded} | ${pt.n_under_investigation} | ${fmt(pt.under_investigation_pct, "%")} | [${fmt(pt.ci95_low_pct, "%")}, ${fmt(pt.ci95_high_pct, "%")}] |`
          );
        }
        lines.push("");
      }

      // Section 4: Proximity & Specification Curve
      lines.push("## 4. Exploratory Spatio-Temporal Proximity & Specification-Curve Sensitivity");
      lines.push("");
      lines.push(`> **MANDATORY GUARDRAIL:** ${pr.guardrail_notice || PROXIMITY_GUARDRAIL_NOTICE}`);
      lines.push("");
      if (Array.isArray(pr.top_neighbours) && pr.top_neighbours.length > 0) {
        lines.push(
          `Evaluated across **${pr.n_configs} specification-curve configurations** (\`σ_d × σ_t × w_street\`) over \`${pr.n_candidates}\` candidate incidents:`
        );
        lines.push("");
        lines.push("| Street | Month | Dist (m) | Δt (mo) | Top-5 Stability | Median Rank | Rank Range |");
        lines.push("|---|---|---:|---:|---:|---:|---|");
        for (const nb of pr.top_neighbours.slice(0, 8)) {
          lines.push(
            `| ${nb.street_name} | ${nb.month} | ${fmt(nb.distance_m)} | ${nb.delta_months} | ${nb.top5_stability_pct == null ? "Too few candidates" : nb.top5_stability_label+" ("+nb.top5_stability_pct+"%)"} | ${nb.median_rank} | [${nb.rank_range[0]}, ${nb.rank_range[1]}] |`
          );
        }
        lines.push("");
      }

      // Section 5: Aoristic & Bayesian VoI
      lines.push("## 5. Time-window overlap and illustrative evidence scenarios");
      lines.push("");
      if (aor && aor.valid) {
        lines.push(
          `- **Uncertainty Window:** \`${aor.start_iso}\` → \`${aor.end_iso}\` (\`${aor.duration_hours} h\`, dominant shift: **${aor.dominant_shift}**, weekday \`${aor.weekday_pct}%\` / weekend \`${aor.weekend_pct}%\`)`
        );
        lines.push("");
        lines.push("| Policing Shift | Overlap (h) | Fractional Share |");
        lines.push("|---|---:|---:|");
        for (const s of aor.shifts) {
          lines.push(`| ${s.label} | ${s.overlap_hours} | ${s.share_pct}% |`);
        }
        lines.push("");
      } else {
        lines.push("*No incident uncertainty window supplied; provide `[startISO, endISO]` to compute shift-level Aoristic overlap.*");
        lines.push("");
      }

      if (Array.isArray(voi.rankings) && voi.rankings.length > 0) {
        lines.push(
          `**Scenario weights** No Suspect (O18) \`${voi.bottleneck_weights_pct?.no_suspect_o18}%\` · Victim Attrition (O14+16) \`${voi.bottleneck_weights_pct?.victim_attrition_o14_16}%\` · Evidential Suspect-ID (O15) \`${voi.bottleneck_weights_pct?.evidential_suspect_id_o15}%\``
        );
        lines.push("");
        lines.push("| Rank | Evidential Lever | Scenario score | ±20% Sensitivity | Primary Bottleneck | Action Window |");
        lines.push("|---:|---|---:|---|---|---|");
        for (const r of voi.rankings) {
          lines.push(
            `| ${r.rank} | ${r.name} | ${r.scenario_score} | [${r.scenario_score_low}, ${r.scenario_score_high}] | \`${r.primary_bottleneck_addressed}\` | ${r.action_window} |`
          );
        }
        lines.push("");
      }

      // Section 6: Recommended FOI
      lines.push("## 6. Recommended Citizen FOI Campaign");
      lines.push("");
      lines.push(
        `- **Campaign:** **${foi.campaign_id || "CAMP-01"}** — ${foi.campaign_title || "n/a"}`
      );
      lines.push(
        `- **Target Authority:** ${foi.authority_name || "n/a"}${foi.wdtk_slug ? ` (\`wdtk_slug: ${foi.wdtk_slug}\`)` : ""} · **Statutory Regime:** ${foi.statutory_regime || "FOIA 2000"}`
      );
      lines.push("");

      // Section 7: Caveats
      lines.push("## 7. Methodological Caveats & Statistical Guardrails");
      lines.push("");
      for (let i = 0; i < (dossier.caveats || []).length; i++) {
        lines.push(`${i + 1}. ${dossier.caveats[i]}`);
      }
      lines.push("");
      lines.push("---");
      lines.push(
        "*Contains public sector information licensed under the Open Government Licence v3.0 (OGL v3.0). Review coordinates, postcodes and time windows before sharing. Source agencies do not endorse derived calculations.*"
      );
      lines.push("");
      return lines.join("\n");
    }

    /**
     * Convenience wrapper to interrogate any 1-click fixture from
     * data/interrogate_showcase_fixtures.json with zero live network calls.
     */
    function runShowcaseFixture(fixture, bundles = {}, options = {}) {
      if (!fixture || typeof fixture !== "object") {
        throw new Error("A valid showcase fixture object is required.");
      }
      return buildStatisticalDossier({
        query: {
          lat: fixture.lat,
          lng: fixture.lng,
          postcode: fixture.postcode || null,
          category: fixture.police_uk_category || "all-crime",
          homeOfficeOffence: fixture.home_office_offence || null,
          targetMonth: fixture.target_month || null,
          months: fixture.window_months || [],
          radiusKm: options.radiusKm ?? DEFAULT_POLICE_UK_MILE_KM,
          startISO: options.startISO || null,
          endISO: options.endISO || null,
          anchorIncidentId: options.anchorIncidentId ?? null,
          specConfigs: options.specConfigs,
          topN: options.topN || 10,
          benchmarkPeriod: options.benchmarkPeriod || "June 2026",
        },
        areaCheck: bundles.areaCheck,
        boundariesGeoJson: bundles.boundariesGeoJson || null,
        healthBundle: bundles.healthBundle || null,
        allCrimeOutcomesBundle: bundles.allCrimeOutcomesBundle || null,
        foiCampaignsBundle: bundles.foiCampaignsBundle || null,
        targetIncidents: fixture.target_incidents || [],
        allIncidents: null,
        otherOutcomesSummary: fixture.summary || null,
        neighbourhood: fixture.neighbourhood || null,
        generatedAtISO: options.generatedAtISO || fixture.fetched_at_utc || null,
      });
    }

    // =========================================================================
    // Exported Public API
    // =========================================================================

    return {
      ENGINE_VERSION,
      PROXIMITY_GUARDRAIL_NOTICE,
      DISCRETIZATION_CAVEAT,
      COURT_BLACKOUT_CAVEAT,
      VOI_GUARDRAIL_NOTICE,
      OUTCOME_BUCKETS,
      POLICE_UK_CATEGORIES,
      UK_FORCE_CROSSWALK,
      // Math primitives
      lgamma,
      erfc,
      normalTwoSidedP,
      betainc,
      clopperPearsonCI,
      wilsonCI,
      exactBinomialTest,
      exactOneSamplePoissonP,
      fisherExactTest2x2,
      computeGini,
      generateMonthRange,
      monthsBetween,
      normalizeForceRecord,
      // Section A
      haversineKm,
      haversineMeters,
      pointInRing,
      pointInPolygon,
      resolvePointToForce,
      validatePostcode,
      lookupPostcode,
      checkDataHealthGate,
      // Section B
      buildOctagonPolygon,
      normalizePoliceUkIncident,
      fetchLocalCrimeWindow,
      // Section C
      analyzeSpatial,
      // Section D
      computeMinDetectableIRR,
      analyzeTemporal,
      // Section E
      classifyPoliceUkOutcome,
      lookupForceBenchmark,
      analyzeOutcomes,
      // Section F
      analyzeProximityAndSensitivity,
      // Section G
      analyzeAoristic,
      computeEvidentialVoI,
      // Section H
      resolveRecommendedFOI,
      buildStatisticalDossier,
      runShowcaseFixture,
      dossierToMarkdown,
    };
  }
);

// Static named-export bindings for Node ESM `import { ... } from './interrogate_engine.js'`
if (typeof exports === "object" && typeof module === "object" && module.exports) {
  exports.ENGINE_VERSION = module.exports.ENGINE_VERSION;
  exports.PROXIMITY_GUARDRAIL_NOTICE = module.exports.PROXIMITY_GUARDRAIL_NOTICE;
  exports.DISCRETIZATION_CAVEAT = module.exports.DISCRETIZATION_CAVEAT;
  exports.COURT_BLACKOUT_CAVEAT = module.exports.COURT_BLACKOUT_CAVEAT;
  exports.VOI_GUARDRAIL_NOTICE = module.exports.VOI_GUARDRAIL_NOTICE;
  exports.OUTCOME_BUCKETS = module.exports.OUTCOME_BUCKETS;
  exports.POLICE_UK_CATEGORIES = module.exports.POLICE_UK_CATEGORIES;
  exports.UK_FORCE_CROSSWALK = module.exports.UK_FORCE_CROSSWALK;
  exports.lgamma = module.exports.lgamma;
  exports.erfc = module.exports.erfc;
  exports.normalTwoSidedP = module.exports.normalTwoSidedP;
  exports.betainc = module.exports.betainc;
  exports.clopperPearsonCI = module.exports.clopperPearsonCI;
  exports.wilsonCI = module.exports.wilsonCI;
  exports.exactBinomialTest = module.exports.exactBinomialTest;
  exports.exactOneSamplePoissonP = module.exports.exactOneSamplePoissonP;
  exports.fisherExactTest2x2 = module.exports.fisherExactTest2x2;
  exports.computeGini = module.exports.computeGini;
  exports.generateMonthRange = module.exports.generateMonthRange;
  exports.monthsBetween = module.exports.monthsBetween;
  exports.normalizeForceRecord = module.exports.normalizeForceRecord;
  exports.haversineKm = module.exports.haversineKm;
  exports.haversineMeters = module.exports.haversineMeters;
  exports.pointInRing = module.exports.pointInRing;
  exports.pointInPolygon = module.exports.pointInPolygon;
  exports.resolvePointToForce = module.exports.resolvePointToForce;
  exports.validatePostcode = module.exports.validatePostcode;
  exports.lookupPostcode = module.exports.lookupPostcode;
  exports.checkDataHealthGate = module.exports.checkDataHealthGate;
  exports.buildOctagonPolygon = module.exports.buildOctagonPolygon;
  exports.normalizePoliceUkIncident = module.exports.normalizePoliceUkIncident;
  exports.fetchLocalCrimeWindow = module.exports.fetchLocalCrimeWindow;
  exports.analyzeSpatial = module.exports.analyzeSpatial;
  exports.computeMinDetectableIRR = module.exports.computeMinDetectableIRR;
  exports.analyzeTemporal = module.exports.analyzeTemporal;
  exports.classifyPoliceUkOutcome = module.exports.classifyPoliceUkOutcome;
  exports.lookupForceBenchmark = module.exports.lookupForceBenchmark;
  exports.analyzeOutcomes = module.exports.analyzeOutcomes;
  exports.analyzeProximityAndSensitivity = module.exports.analyzeProximityAndSensitivity;
  exports.analyzeAoristic = module.exports.analyzeAoristic;
  exports.computeEvidentialVoI = module.exports.computeEvidentialVoI;
  exports.resolveRecommendedFOI = module.exports.resolveRecommendedFOI;
  exports.buildStatisticalDossier = module.exports.buildStatisticalDossier;
  exports.runShowcaseFixture = module.exports.runShowcaseFixture;
  exports.dossierToMarkdown = module.exports.dossierToMarkdown;
}
