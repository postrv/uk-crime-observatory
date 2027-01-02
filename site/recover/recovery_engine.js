/* UK Crime & Justice Open Observatory — Zero-Network Stolen Property Recovery & Watch Engine
 * Pure zero-dependency UMD module (Browser window.RecoveryEngine + Node CJS/ESM)
 * Version: 0.10.0 · 100% client-side · Zero outbound API calls · Zero PII stored
 */
(function (root, factory) {
  "use strict";
  const api = factory();
  if (root && typeof root === "object") {
    root.RecoveryEngine = api;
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

    const VERSION = "0.10.0";
    const MAX_QUERY_LEN = 160;

    const SAFETY_NOTICE =
      "Never contact or confront a suspected seller. Capture full-page screenshots, the listing URL, item ID, seller username and date/time, and pass them directly to the police force handling your crime reference.";

    const PRIVACY_NOTICE =
      "The kit builds links locally, with zero network requests while you type. Opening a search sends its keywords to the chosen website and may save them in your history. Keep this sheet private.";

    const EPISTEMIC_CAVEAT =
      "This is a suggested routine. The Observatory has no evidence about when or where a stolen item will be listed. You can search all sites now. A similar listing alone does not establish ownership or wrongdoing.";

    // Strict allowlist of trusted HTTPS hosts for every generated outbound link
    const ALLOWED_OUTBOUND_HOSTS = new Set([
      "www.ebay.co.uk",
      "www.chrono24.co.uk",
      "www.vinted.co.uk",
      "www.gumtree.com",
      "www.the-saleroom.com",
      "noonans.co.uk",
      "www.spink.com",
      "www.bonhams.com",
      "www.cashconverters.co.uk",
      "www.immobilise.com",
      "www.bikeregister.com",
      "www.thewatchregister.com",
      "www.artloss.com",
      "www.checkmend.com",
      "www.police.uk",
      "crimestoppers-uk.org",
    ]);

    const MARKETPLACE_CHANNELS = {
      ebay_uk_active: {
        id: "ebay_uk_active",
        name: "eBay UK (Active listings)",
        horizon: "short_term",
        note: "UK-located active listings; save search alerts inside eBay if you have an account.",
        buildUrl: (q) => `https://www.ebay.co.uk/sch/i.html?_nkw=${encodeURIComponent(q)}&LH_PrefLoc=1`,
      },
      ebay_uk_sold: {
        id: "ebay_uk_sold",
        name: "eBay UK (Sold & completed)",
        horizon: "short_term",
        note: "Checks recently ended and sold listings that active searches miss.",
        buildUrl: (q) =>
          `https://www.ebay.co.uk/sch/i.html?_nkw=${encodeURIComponent(q)}&LH_Sold=1&LH_Complete=1&LH_PrefLoc=1`,
      },
      chrono24: {
        id: "chrono24",
        name: "Chrono24 UK",
        horizon: "short_term",
        note: "Specialist secondary watch marketplace (private and dealer listings).",
        buildUrl: (q) => `https://www.chrono24.co.uk/search/index.htm?query=${encodeURIComponent(q)}&dosearch=true`,
      },
      vinted: {
        id: "vinted",
        name: "Vinted UK",
        horizon: "immediate",
        note: "Fast-turnover peer-to-peer marketplace for accessories, jewellery and small electronics.",
        buildUrl: (q) => `https://www.vinted.co.uk/catalog?search_text=${encodeURIComponent(q)}`,
      },
      gumtree: {
        id: "gumtree",
        name: "Gumtree UK",
        horizon: "immediate",
        note: "Local classifieds for bikes, tools, electronics and parts.",
        buildUrl: (q) => `https://www.gumtree.com/search?search_category=all&q=${encodeURIComponent(q)}`,
      },
      cash_converters: {
        id: "cash_converters",
        name: "Cash Converters UK",
        horizon: "immediate",
        note: "UK high-street pawn and second-hand webshop inventory.",
        buildUrl: (q) => `https://www.cashconverters.co.uk/search-results?query=${encodeURIComponent(q)}`,
      },
      the_saleroom: {
        id: "the_saleroom",
        name: "The Saleroom",
        horizon: "medium_long",
        note: "Aggregates hundreds of UK regional auction houses for jewellery, watches, militaria and tools.",
        buildUrl: (q) => `https://www.the-saleroom.com/en-gb/search-results?searchterm=${encodeURIComponent(q)}`,
      },
      noonans: {
        id: "noonans",
        name: "Noonans Mayfair lot archive",
        manual: true,
        horizon: "medium_long",
        note: "Enter your keywords manually to search past sales of medals and coins.",
        buildUrl: () => "https://noonans.co.uk/archive/lot-archive/results/",
      },
      spink: {
        id: "spink",
        name: "Spink London",
        horizon: "medium_long",
        note: "Specialist auctioneer for war medals, militaria, horology and numismatics.",
        buildUrl: (q) => `https://www.spink.com/search/index?keyword=${encodeURIComponent(q)}`,
      },
      bonhams: {
        id: "bonhams",
        name: "Bonhams",
        horizon: "medium_long",
        note: "Fine watch, jewellery and militaria specialist auctions.",
        buildUrl: (q) => `https://www.bonhams.com/search/?q=${encodeURIComponent(q)}`,
      },
    };

    const OFFICIAL_REGISTRIES = {
      immobilise: {
        id: "immobilise",
        name: "Immobilise (UK National Property Register)",
        url: "https://www.immobilise.com/",
        role: "Property registration service for serial numbers.",
      },
      bikeregister: {
        id: "bikeregister",
        name: "BikeRegister",
        url: "https://www.bikeregister.com/",
        role: "Cycle registration database for frame numbers.",
      },
      watch_register: {
        id: "watch_register",
        name: "The Watch Register",
        url: "https://www.thewatchregister.com/",
        role: "International lost and stolen watch serial database checked by dealers and auctioneers.",
      },
      art_loss_register: {
        id: "art_loss_register",
        name: "Art Loss Register",
        url: "https://www.artloss.com/",
        role: "International stolen property database covering fine jewellery, watches and militaria.",
      },
      checkmend: {
        id: "checkmend",
        name: "CheckMEND UK",
        url: "https://www.checkmend.com/uk/",
        role: "UK provenance and stolen-status check database for IMEIs and serialised electronics.",
      },
      police_uk_update: {
        id: "police_uk_update",
        name: "Police.uk — Report or Update a Crime",
        url: "https://www.police.uk/pu/contact-us/",
        role: "Official route to add serial numbers, photos or online listing sightings to your crime reference.",
      },
      crimestoppers: {
        id: "crimestoppers",
        name: "Crimestoppers (Anonymous UK Intelligence)",
        url: "https://crimestoppers-uk.org/give-information/forms/give-information-anonymously",
        role: "Independent charity for anonymous tips. Victims should report their own crime directly to police.",
      },
    };

    const RESURFACING_HORIZONS = [
      {
        id: "immediate",
        window: "First steps",
        title: "Record and report",
        action_cadence: "Report the theft to police promptly and retain original photographs and receipts.",
      },
      {
        id: "short_term",
        window: "Search",
        title: "Try different descriptions",
        action_cadence: "Search broadly first, then add distinctive features. Check sold listings as well as current ones.",
      },
      {
        id: "medium_long",
        window: "Follow up",
        title: "Revisit saved searches",
        action_cadence: "Review any alerts you set up on other sites. Update police with relevant details.",
      },
    ];

    /**
     * 7 UK Forensic Property Profiles generalised from the founding recovery study.
     */
    const PROFILES = [
      {
        id: "watches",
        name: "Watches & Horology",
        short_label: "Watches",
        summary: "Luxury, vintage and sentimental timepieces where reference, caseback engraving and dial/bezel marks distinguish individual pieces.",
        placeholder_brand: "e.g. Omega, Rolex, Seiko, Tudor",
        placeholder_model: "e.g. Seamaster 300M, Submariner 16610",
        placeholder_features: "e.g. blue wave dial, steel bracelet, engraved back",
        key_identifiers: [
          "Reference / model number (from warranty card, receipt or between lugs)",
          "Caseback engraving, presentation inscription or personal initials",
          "Serial number and movement calibre number (keep full serial offline/for police & registry)",
          "Distinctive dial, bezel, crystal, lug or bracelet scratch/patina marks",
          "Whether original box, warranty card, spare links or service receipts remain in your possession",
        ],
        checklist: [
          "Photograph warranty cards, service invoices, spare links and wrist shots showing distinctive wear.",
          "Submit exact serial/reference numbers to police under your crime reference and register on The Watch Register & Immobilise.",
          "Search without overly narrow adjectives first (sellers often misspell models or omit sub-references).",
          "Check both active AND sold/completed eBay UK listings alongside Chrono24 and regional auction aggregators.",
        ],
        horizon_notes: {
          immediate: "Record the caseback engraving and retain any box, papers and service history.",
          short_term: "Compare dial, bezel and bracelet details on eBay UK and Chrono24.",
          medium_long: "Check specialist watch sales and regional auctions.",
        },
        marketplace_ids: [
          "ebay_uk_active",
          "ebay_uk_sold",
          "chrono24",
          "the_saleroom",
          "bonhams",
          "cash_converters",
          "gumtree",
        ],
        registry_ids: ["watch_register", "immobilise", "art_loss_register", "police_uk_update", "crimestoppers"],
      },
      {
        id: "medals",
        name: "War Medals & Militaria",
        short_label: "Medals",
        summary: "Campaign medals, gallantry awards and framed militaria — uniquely identifiable via rim naming, clasp combinations and mounting.",
        placeholder_brand: "e.g. British War Medal, GSM, Iraq Medal",
        placeholder_model: "e.g. 1939-45 Star, Burma Star, Queen's Jubilee",
        placeholder_features: "e.g. court mounted, Northern Ireland clasp, miniature pair",
        key_identifiers: [
          "Exact naming impressed or engraved on the medal rim or reverse (rank, initials, surname, service number)",
          "Exact cypher, bar and clasp combination (e.g. specific campaign clasps or rosettes)",
          "Court-mounted vs swing-mounted configuration, pin brooch type and backing cloth",
          "Ribbon fading, fraying, stitching quirks or edge knocks",
          "Award certificate, London Gazette citation, presentation box or accompanying miniatures",
        ],
        checklist: [
          "Transcribe exact rim naming (initials, surname, regiment/corps) and photograph any surviving boxes, certificates or wearing photos.",
          "Keep personal details and service numbers out of public search terms.",
          "Give police the exact rim inscription. Check eligibility and fees before using a property register.",
          "Check specialist auction catalogues including Noonans, Spink and The Saleroom.",
        ],
        horizon_notes: {
          immediate: "Keep rim inscriptions and service numbers private for the police.",
          short_term: "Search by medal, campaign or clasp. Try both single medals and groups.",
          medium_long: "Check specialist sales at Noonans, Spink and The Saleroom.",
        },
        marketplace_ids: [
          "ebay_uk_active",
          "ebay_uk_sold",
          "noonans",
          "spink",
          "the_saleroom",
          "bonhams",
        ],
        registry_ids: ["immobilise", "art_loss_register", "police_uk_update", "crimestoppers"],
      },
      {
        id: "jewellery",
        name: "Jewellery & Precious Metals",
        short_label: "Jewellery",
        summary: "Rings, chains, brooches and heirloom pieces identifiable through UK Assay hallmarks, carat weight, stone settings and inscriptions.",
        placeholder_brand: "e.g. 18ct gold, Tiffany, Cartier, Victorian",
        placeholder_model: "e.g. solitaire ring, signet ring, curb chain",
        placeholder_features: "e.g. Birmingham hallmark, emerald cut, engraved inside",
        key_identifiers: [
          "UK Assay Office hallmark (town mark: London/Birmingham/Sheffield/Edinburgh, fineness, date letter, sponsor mark)",
          "Metal type, carat fineness (9ct/18ct/22ct/950 platinum) and weight in grams",
          "Gemstone type, cut, setting style (claw/bezel/rubover) and certificate number (GIA/IGI)",
          "Interior band inscription, crest engraving or historical sizing/solder join marks",
          "Insurance valuation schedule and close-up worn or flat-lay photographs",
        ],
        checklist: [
          "Gather insurance valuations, gemological certificates and macro photographs showing settings, hallmarks and unique wear.",
          "Give the police photographs and exact descriptions promptly.",
          "Register high-value distinctive items on Immobilise and Art Loss Register.",
          "Search regional auction catalogues (The Saleroom, Bonhams) as well as Cash Converters, eBay UK (active + sold) and Vinted.",
        ],
        horizon_notes: {
          immediate: "Share hallmark and setting photographs with the investigating force.",
          short_term: "Try stone, metal and era terms together, such as '18ct sapphire cluster ring'.",
          medium_long: "Include regional estate and jewellery auction catalogues.",
        },
        marketplace_ids: [
          "ebay_uk_active",
          "ebay_uk_sold",
          "the_saleroom",
          "bonhams",
          "cash_converters",
          "vinted",
          "gumtree",
        ],
        registry_ids: ["immobilise", "art_loss_register", "police_uk_update", "crimestoppers"],
      },
      {
        id: "bicycles",
        name: "Bicycles & E-Bikes",
        short_label: "Bicycles",
        summary: "Road, mountain, gravel and electric bikes uniquely identified by frame serial numbers, BikeRegister IDs and aftermarket components.",
        placeholder_brand: "e.g. Brompton, Specialized, Trek, Cube",
        placeholder_model: "e.g. Allez Sprint, C Line Explore, Stereo Hybrid",
        placeholder_features: "e.g. size 56, Shimano 105, yellow bottle cage",
        key_identifiers: [
          "Manufacturer frame number (usually stamped under the bottom bracket shell)",
          "BikeRegister or Immobilise security marking ID",
          "Non-standard upgrades (groupset, fork, wheels, tyres, pedals, saddle, handlebar tape)",
          "E-bike battery serial number, motor serial and charger/key ownership proof",
          "Distinctive frame scratches, cable rub, stickers or bike-shop decals",
        ],
        checklist: [
          "Mark the bike as 'Stolen' on BikeRegister and Immobilise immediately so police and second-hand buyers see the alert.",
          "Keep your e-bike battery charger and frame keys as supporting evidence.",
          "Search Gumtree, eBay UK (active + sold) and Cash Converters using brand + model, AND search for high-value parts (wheels, fork, groupset) separately.",
          "Include full-bike and detail photos of scratches/upgrades when updating your police report.",
        ],
        horizon_notes: {
          immediate: "Record the frame number and report any security markings.",
          short_term: "Try a wider search area, and check for distinctive parts as well as the complete bike.",
          medium_long: "Keep registration and contact details up to date.",
        },
        marketplace_ids: [
          "ebay_uk_active",
          "ebay_uk_sold",
          "gumtree",
          "cash_converters",
          "vinted",
        ],
        registry_ids: ["bikeregister", "immobilise", "police_uk_update", "crimestoppers"],
      },
      {
        id: "electronics",
        name: "Mobile Phones, Laptops & Cameras",
        short_label: "Electronics",
        summary: "IMEI-bearing phones, laptops, tablets and camera kits where Activation Lock, network blocking and serialised lenses matter most.",
        placeholder_brand: "e.g. Apple, Sony, Canon, Lenovo",
        placeholder_model: "e.g. iPhone 15 Pro, MacBook Air M3, Alpha A7 IV",
        placeholder_features: "e.g. 256GB titanium, 24-70mm lens, corner dent",
        key_identifiers: [
          "15-digit IMEI number (original box, carrier bill or Apple/Google account device list)",
          "Manufacturer serial number (phone, laptop chassis, camera body AND each separate lens)",
          "Apple Activation Lock / Find My Lost Mode or Google Find My Device lock status",
          "Network SIM/eSIM freeze and UK carrier IMEI blacklist confirmation reference",
          "CheckMEND / Immobilise stolen registration plus cosmetic scratches or case stickers",
        ],
        checklist: [
          "Follow the manufacturer’s guidance for securing a missing device. Use remote lock or Lost Mode where available. Ignore unsolicited messages asking for login details.",
          "Contact your mobile provider promptly about blocking your SIM and device. Contact your bank if payment details may be at risk.",
          "Consider recording your IMEI or serial number with a property register.",
          "Pass any Find My / location ping screenshots to police — NEVER attend an address yourself.",
        ],
        horizon_notes: {
          immediate: "Contact your provider, secure your accounts and record device identifiers.",
          short_term: "Check listings for parts as well as complete devices. Search separately for any lenses.",
          medium_long: "Retain serials and reference numbers in case police need to check a device.",
        },
        marketplace_ids: [
          "ebay_uk_active",
          "ebay_uk_sold",
          "cash_converters",
          "gumtree",
          "vinted",
        ],
        registry_ids: ["checkmend", "immobilise", "police_uk_update", "crimestoppers"],
      },
      {
        id: "tools_rural",
        name: "Power Tools, Plant & Rural/Farm GPS",
        short_label: "Tools & Rural",
        summary: "Trade power tools, construction plant, quad bikes and precision agricultural GPS domes/screens targeted in van and rural thefts.",
        placeholder_brand: "e.g. Makita, DeWalt, Stihl, John Deere",
        placeholder_model: "e.g. 18V LXT combi, MS 261 chainsaw, StarFire 6000",
        placeholder_features: "e.g. green paint mark, TSTAK box, CESAR tagged",
        key_identifiers: [
          "Brand, model code and battery platform (e.g. 18V LXT, FlexVolt, M18)",
          "Tool/chassis serial numbers and CESAR / Datatag security registration ID",
          "Forensic liquid marking (SmartWater / SelectaDNA) or UV pen marks",
          "Engraved initials, spray-paint colour marks or distinctive carry-case damage",
          "Agricultural GPS receiver dome, display terminal and activation licence serials",
        ],
        checklist: [
          "Compile a single serial-number schedule from invoices, manufacturer warranty registrations (Makita/DeWalt/Milwaukee/Stihl) and CESAR/Datatag certificates.",
          "Register all serials on Immobilise and notify your force's Rural Crime Team if farm GPS/plant was taken.",
          "Search Gumtree, Cash Converters and eBay UK (active + sold) for both individual bare tools ('body only') and job-lot bundles.",
          "Check regional plant and machinery auctions via The Saleroom.",
        ],
        horizon_notes: {
          immediate: "Keep photographs of your markings and record serial numbers.",
          short_term: "Look for individual tools, job lots and separately listed accessories.",
          medium_long: "Check regional plant, machinery and farm equipment auctions.",
        },
        marketplace_ids: [
          "ebay_uk_active",
          "ebay_uk_sold",
          "gumtree",
          "cash_converters",
          "the_saleroom",
        ],
        registry_ids: ["immobilise", "police_uk_update", "crimestoppers"],
      },
      {
        id: "vehicles",
        name: "Vehicles, Motorbikes & Parts",
        short_label: "Vehicles & Parts",
        summary: "Cars, vans, motorcycles and high-value stripped parts (catalytic converters, alloys, exhausts) with registration details and distinctive part markings.",
        placeholder_brand: "e.g. Ford, Range Rover, Yamaha, Triumph",
        placeholder_model: "e.g. Transit Custom, MT-07, Defender 110",
        placeholder_features: "e.g. Akrapovic exhaust, black alloys, roof rack",
        key_identifiers: [
          "17-character Vehicle Identification Number (VIN) and UK registration mark (VRM)",
          "Distinctive aftermarket or OEM parts (alloy wheels, exhaust, catalytic converter, seats, fairings)",
          "Security markings (Datatag, AlphaDot, catalytic converter etching ID)",
          "Active tracker / telematics provider alert reference and dashcam / doorbell / CCTV clips",
          "V5C logbook details and spare keys for your insurer and police",
        ],
        checklist: [
          "Give police the registration, VIN, make, model and colour promptly.",
          "Preserve any footage you control promptly and tell police about other cameras nearby.",
          "If a tracker is fitted, notify the tracker monitoring centre immediately so they liaise directly with police (never self-recover).",
          "Monitor eBay UK (active + sold) and Gumtree for stripped high-value parts (alloys, headlights, motorbike fairings, exhausts) matching your exact trim/year.",
        ],
        horizon_notes: {
          immediate: "Give police your vehicle and tracker details. Do not attempt recovery yourself.",
          short_term: "Search for distinctive parts using model year, trim and colour.",
          medium_long: "Keep police and your insurer informed of relevant new information.",
        },
        marketplace_ids: [
          "ebay_uk_active",
          "ebay_uk_sold",
          "gumtree",
        ],
        registry_ids: ["immobilise", "police_uk_update", "crimestoppers"],
      },
    ];

    const PROFILE_BY_ID = new Map(PROFILES.map((p) => [p.id, p]));

    // =========================================================================
    // Sanitization, Privacy Hygiene & Safe URL Builder
    // =========================================================================

    function sanitizeKeywords(raw, maxLen = MAX_QUERY_LEN) {
      if (raw === null || raw === undefined) return "";
      let s = String(raw);
      // Strip ASCII control characters, angle brackets, quotes & dangerous protocol tokens
      s = s
        .replace(/[\u0000-\u001F\u007F]/g, " ")
        .replace(/[<>`]/g, " ")
        .replace(/\b(?:javascript|vbscript|data|file)\s*:/gi, " ")
        .replace(/\s+/g, " ")
        .trim();
      if (s.length > maxLen) s = s.slice(0, maxLen).trim();
      // Avoid malformed URLs when a pasted emoji straddles the length limit.
      s = s.replace(/[\uD800-\uDFFF]/gu, "").trim();
      return s;
    }

    /**
     * Local privacy hygiene detector: gently warns if a user accidentally enters
     * a UK postcode, email address, or UK phone number into public search boxes.
     */
    // Inward codes never use C, I, K, M, O or V.
    const POSTCODE_RE = /\b(?:GIR\s?0AA|([A-PR-UWYZ][A-HK-Y]?)\d[A-Z\d]?(\s*)\d([ABD-HJLNP-UW-Z]{2}))\b/gi;
    // These valid endings are also battery and storage sizes. They pass only after a
    // model-like code: one letter ("M18 5Ah", "M2 8GB") or no real postcode area ("PS5 1TB").
    const SPEC_UNITS = new Set(["ah", "wh", "gb", "tb"]);
    const POSTCODE_AREAS = new Set(("AB AL BA BB BD BF BH BL BN BR BS BT CA CB CF CH CM CO CR CT CV CW DA DD DE DG DH DL DN DT DY " +
      "EC EH EN EX FK FY GL GU GY HA HD HG HP HR HS HU HX IG IM IP IV JE KA KT KW KY LA LD LE LL LN LS LU ME MK ML NE NG NN NP NR NW " +
      "OL OX PA PE PH PL PO PR RG RH RM SA SE SG SK SL SM SN SO SP SR SS ST SW SY TA TD TF TN TQ TR TS TW UB WA WC WD WF WN WR WS WV YO ZE").split(" "));

    const DAY = "(?:0?[1-9]|[12]\\d|3[01])";
    const NUMERIC_DATE = `${DAY}\\/(?:0?[1-9]|1[0-2])\\/(?:20)?\\d{2}`;
    const WEEKDAY = "(?:(?:mon|tues?|wed(?:nes)?|thu(?:rs?)?|fri|sat(?:ur)?|sun)(?:day)?,?\\s+)?";
    const MONTH = "(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)";
    const CRIME_REF_RES = [
      // Force/serial/year, e.g. 20/443858/26, and year*serial, e.g. 26*672972.
      /\b\d{2}\s?\/\s?\d{3,8}\s?\/\s?(?:20)?\d{2}\b/,
      /\b\d{2}\*\d{4,8}\b/,
      // Incident number with its date, e.g. "480 07/12/26", "123 of 10/12/26", "830 of 21 November".
      new RegExp(`\\b\\d{3,5}\\s+${NUMERIC_DATE}\\b`),
      new RegExp(`\\b\\d{1,5}\\s+of\\s+${WEEKDAY}${NUMERIC_DATE}\\b`, "i"),
      new RegExp(`\\b\\d{2,5}\\s+of\\s+${WEEKDAY}${DAY}(?:st|nd|rd|th)?\\s+(?:of\\s+)?${MONTH}\\b`, "i"),
      // Explicitly labelled references. A bare "ref" is left alone for watch and model references.
      /\b(?:(?:crime|incident|occurrence|police|cad)\s+(?:ref(?:erence)?|no|num(?:ber)?)|crn)\b\.?\s*[:#]?\s*[a-z]{0,3}\d[\d/*-]{2,}/i,
    ];

    function hasPostcode(s) {
      for (const m of s.matchAll(POSTCODE_RE)) {
        const spec = m[3] && m[2] && SPEC_UNITS.has(m[3].toLowerCase()) && !POSTCODE_AREAS.has(m[1].toUpperCase());
        if (!spec) return true;
      }
      return false;
    }

    // 17 characters without I, O or Q, mixing letters and digits.
    function hasVin(s) {
      return (s.match(/\b[A-HJ-NPR-Z0-9]{17}\b/gi) || []).some(
        (v) => (v.match(/\d/g) || []).length >= 4 && (v.match(/[a-z]/gi) || []).length >= 2
      );
    }

    // 15 digits split by one kind of separator, e.g. 35-209900-176148-1.
    function hasSeparatedImei(s) {
      for (const sep of ["-", "/", ".", " "]) {
        const run = new RegExp(`(?<![\\d.])\\d+(?:\\${sep}\\d+)+(?!\\d)`, "g");
        for (const [seq] of s.matchAll(run)) {
          const groups = seq.split(sep);
          for (let i = 0; i < groups.length; i++) {
            let digits = 0;
            let longest = 0;
            for (let j = i; j < groups.length && j < i + 5; j++) {
              digits += groups[j].length;
              longest = Math.max(longest, groups[j].length);
              if (digits >= 15) {
                // Space-separated runs may sit beside other numbers, so ask for a long group.
                const whole = i === 0 && j === groups.length - 1;
                if (digits === 15 && j > i && (sep === " " ? longest >= 5 : whole || longest >= 5)) return true;
                break;
              }
            }
          }
        }
      }
      return false;
    }

    function detectPrivacyRisk(text) {
      const s = String(text || "");
      const flags = [];
      if (/\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/.test(s)) {
        flags.push("Possible email address detected — remove personal contact details before searching or sharing.");
      }
      if (hasPostcode(s)) {
        flags.push("Possible UK postcode detected — omit home addresses from marketplace searches and public sheets.");
      }
      if (/(?:\+44[\s.-]?(?:\(0\))?|\b0)[127](?:[\s.-]?\d){9}\b/.test(s)) {
        flags.push("Possible UK phone number detected — remove personal contact numbers.");
      }
      if (/\b\d{10,17}\b/.test(s) || hasSeparatedImei(s) || hasVin(s)) {
        flags.push("Possible private reference or device number. Keep the full number out of searches.");
      }
      if (CRIME_REF_RES.some((re) => re.test(s))) {
        flags.push("Possible crime or incident reference detected — keep it for your private sheet and out of searches.");
      }
      return {
        hasRisk: flags.length > 0,
        flags,
      };
    }

    function isAllowedHttpsUrl(url) {
      if (typeof url !== "string" || !url.startsWith("https://")) return false;
      try {
        const parsed = new URL(url);
        if (parsed.protocol !== "https:" || parsed.username || parsed.password || parsed.port) return false;
        return ALLOWED_OUTBOUND_HOSTS.has(parsed.hostname.toLowerCase());
      } catch (_e) {
        return false;
      }
    }

    function getProfile(profileId) {
      const key = String(profileId || "").trim().toLowerCase();
      return PROFILE_BY_ID.get(key) || null;
    }

    function listProfiles() {
      return PROFILES.map((p) => ({
        id: p.id,
        name: p.name,
        short_label: p.short_label,
        summary: p.summary,
      }));
    }

    function buildQueryVariants({ brand = "", model = "", keywords = "" } = {}) {
      const b = sanitizeKeywords(brand, 60);
      const m = sanitizeKeywords(model, 70);
      const k = sanitizeKeywords(keywords, 90);

      const broadParts = [b, m].filter(Boolean);
      const narrowParts = [b, m, k].filter(Boolean);

      const broadQuery = sanitizeKeywords(broadParts.join(" "), MAX_QUERY_LEN);
      const narrowQuery = sanitizeKeywords(narrowParts.join(" "), MAX_QUERY_LEN);
      const primaryQuery = narrowQuery || broadQuery;

      const privacy = detectPrivacyRisk([b, m, k].join(" "));

      return {
        brand: b,
        model: m,
        keywords: k,
        broadQuery: broadQuery || primaryQuery,
        narrowQuery,
        primaryQuery,
        hasQuery: primaryQuery.length > 0,
        hasDistinctBroadAndNarrow: Boolean(broadQuery && narrowQuery && broadQuery !== narrowQuery),
        privacy,
      };
    }

    /**
     * Build verified, URL-encoded UK marketplace search links & official registry links
     * for a selected profile and non-PII user keywords.
     */
    function buildWatchLinks({ profileId, brand = "", model = "", keywords = "" } = {}) {
      const profile = getProfile(profileId) || PROFILES[0];
      const queries = buildQueryVariants({ brand, model, keywords });

      const marketplaceLinks = [];
      for (const chId of profile.marketplace_ids) {
        const ch = MARKETPLACE_CHANNELS[chId];
        if (!ch) continue;
        if (!queries.hasQuery || queries.privacy.hasRisk) {
          marketplaceLinks.push({
            channel_id: ch.id,
            name: ch.name,
            horizon: ch.horizon,
            note: ch.note,
            query: "",
            broad_query: "",
            url: null,
            broad_url: null,
            ready: false,
          });
          continue;
        }
        const primaryUrl = ch.buildUrl(queries.primaryQuery);
        const broadUrl = !ch.manual && queries.hasDistinctBroadAndNarrow ? ch.buildUrl(queries.broadQuery) : null;
        if (!isAllowedHttpsUrl(primaryUrl)) {
          throw new Error(`Blocked unsafe URL generated for channel ${ch.id}`);
        }
        if (broadUrl && !isAllowedHttpsUrl(broadUrl)) {
          throw new Error(`Blocked unsafe broad URL generated for channel ${ch.id}`);
        }
        marketplaceLinks.push({
          channel_id: ch.id,
          name: ch.name,
          horizon: ch.horizon,
          note: ch.note,
          manual: Boolean(ch.manual),
          query: ch.manual ? null : queries.primaryQuery,
          broad_query: broadUrl ? queries.broadQuery : null,
          url: primaryUrl,
          broad_url: broadUrl,
          ready: true,
        });
      }

      const officialPortals = profile.registry_ids
        .map((rid) => OFFICIAL_REGISTRIES[rid])
        .filter((reg) => reg && isAllowedHttpsUrl(reg.url))
        .map((reg) => ({ ...reg }));

      return {
        profile_id: profile.id,
        profile_name: profile.name,
        queries,
        marketplace_links: marketplaceLinks,
        official_portals: officialPortals,
        safety_notice: SAFETY_NOTICE,
        privacy_notice: PRIVACY_NOTICE,
      };
    }

    function getResurfacingGuide(profileId) {
      const profile = getProfile(profileId) || PROFILES[0];
      return {
        profile_id: profile.id,
        profile_name: profile.name,
        horizons: RESURFACING_HORIZONS.map((h) => ({
          ...h,
          profile_note: profile.horizon_notes[h.id] || h.channels_summary,
        })),
        epistemic_caveat: EPISTEMIC_CAVEAT,
        safety_notice: SAFETY_NOTICE,
      };
    }

    /**
     * Generate a clean plain-text (.txt) & print-ready Forensic Property Evidence Sheet.
     * Strictly client-side; reminds the user to keep personal addresses private if shared.
     */
    function generateEvidenceSheet({
      profileId,
      brand = "",
      model = "",
      keywords = "",
      incidentDate = "",
      forceName = "",
      crimeRefPlaceholder = "",
      additionalNotes = "",
      generatedDate = "",
      checkedIdentifiers = [],
      checkedSteps = [],
    } = {}) {
      const profile = getProfile(profileId) || PROFILES[0];
      const watch = buildWatchLinks({ profileId: profile.id, brand, model, keywords });
      const guide = getResurfacingGuide(profile.id);

      const cleanDate = sanitizeKeywords(incidentDate, 40);
      const cleanForce = sanitizeKeywords(forceName, 80);
      const cleanRef = sanitizeKeywords(crimeRefPlaceholder, 60);
      const cleanNotes = sanitizeKeywords(additionalNotes, 400);
      const stamp = sanitizeKeywords(generatedDate, 32) || new Date().toISOString().slice(0, 10);

      const lines = [];
      lines.push("UK CRIME & JUSTICE OPEN OBSERVATORY — FORENSIC PROPERTY EVIDENCE & WATCH SHEET");
      lines.push("==============================================================================");
      lines.push(`Prepared locally: ${stamp}  |  Tool version: v${VERSION} (Zero-network browser kit)`);
      lines.push("");
      lines.push("PRIVACY & SAFETY REMINDER");
      lines.push("-------------------------");
      lines.push(`- ${PRIVACY_NOTICE}`);
      lines.push(`- ${SAFETY_NOTICE}`);
      lines.push("- Omit your personal home address from searches. Submit full");
      lines.push("  serial numbers, crime reference and photos directly via official police channels.");
      lines.push("");
      lines.push("1. PROPERTY SUMMARY (KEEP PRIVATE)");
      lines.push("-----------------------------------------");
      lines.push(`Property profile : ${profile.name} (${profile.id})`);
      lines.push(`Brand / maker    : ${watch.queries.brand || "[add brand or maker]"}`);
      lines.push(`Model / type     : ${watch.queries.model || "[add model, reference or type]"}`);
      lines.push(`Distinctive marks: ${watch.queries.keywords || "[add scratches, engraving, hallmark, upgrades]"}`);
      lines.push(`Incident date    : ${cleanDate || "[add date or range]"}`);
      lines.push(`Police force     : ${cleanForce || "[add police force]"}`);
      lines.push(`Crime reference  : ${cleanRef || "[add privately before submitting to police/insurer]"}`);
      lines.push("Serial / IMEI / Frame / VIN / Hallmark : [add privately before submitting to police/insurer]");
      if (cleanNotes) {
        lines.push(`Additional notes : ${cleanNotes}`);
      }
      lines.push("");
      lines.push("2. KEY FORENSIC IDENTIFIERS TO RECORD FOR POLICE & INSURER");
      lines.push("----------------------------------------------------------");
      for (const [i, item] of profile.key_identifiers.entries()) {
        lines.push(`[${checkedIdentifiers[i] ? "x" : " "}] ${item}`);
      }
      lines.push("");
      lines.push("3. EVIDENCE PRESERVATION CHECKLIST");
      lines.push("----------------------------------");
      for (const [i, step] of profile.checklist.entries()) {
        lines.push(`[${checkedSteps[i] ? "x" : " "}] ${step}`);
      }
      lines.push("");
      lines.push("4. SUGGESTED SEARCH ROUTINE");
      lines.push("----------------------------------------------");
      lines.push(`Note: ${guide.epistemic_caveat}`);
      for (const h of guide.horizons) {
        lines.push(`- ${h.window} — ${h.title}`);
        lines.push(`  Profile focus: ${h.profile_note}`);
        lines.push(`  Cadence      : ${h.action_cadence}`);
      }
      lines.push("");
      lines.push("5. MARKETPLACE & AUCTION WATCH LINKS");
      lines.push("------------------------------------");
      if (watch.queries.privacy.hasRisk) {
        lines.push("Search links withheld. Remove possible private data from the search fields first.");
      } else if (watch.queries.hasQuery) {
        lines.push(`Primary query : ${watch.queries.primaryQuery}`);
        if (watch.queries.hasDistinctBroadAndNarrow) {
          lines.push(`Broad query   : ${watch.queries.broadQuery}`);
        }
        lines.push("");
        for (const link of watch.marketplace_links) {
          lines.push(`- ${link.name}: ${link.url}`);
          if (link.broad_url) {
            lines.push(`  Broad search : ${link.broad_url}`);
          }
        }
      } else {
        lines.push("No brand/model keywords entered yet. Enter public item terms in the watch kit");
        lines.push("to generate targeted UK marketplace and auction search URLs.");
      }
      lines.push("");
      lines.push("6. PROPERTY REGISTERS AND POLICE REPORTING");
      lines.push("------------------------------------------------------------");
      for (const reg of watch.official_portals) {
        lines.push(`- ${reg.name}`);
        lines.push(`  ${reg.url}`);
        lines.push(`  ${reg.role}`);
      }
      lines.push("");
      lines.push("7. IF YOU SPOT A SUSPECTED LISTING");
      lines.push("----------------------------------");
      lines.push("[ ] Capture full-page screenshots showing date/time, seller username and description");
      lines.push("[ ] Copy the exact listing URL and platform item/lot ID");
      lines.push("[ ] Do NOT message, bid on or confront the seller");
      lines.push("[ ] Submit evidence directly to police under your crime reference via Police.uk or 101");
      lines.push("");

      return {
        filename: `uk-property-evidence-sheet-${profile.id}.txt`,
        profile_id: profile.id,
        profile_name: profile.name,
        text: lines.join("\n"),
        privacy: watch.queries.privacy,
      };
    }

    return {
      VERSION,
      MAX_QUERY_LEN,
      SAFETY_NOTICE,
      PRIVACY_NOTICE,
      EPISTEMIC_CAVEAT,
      ALLOWED_OUTBOUND_HOSTS: Array.from(ALLOWED_OUTBOUND_HOSTS),
      MARKETPLACE_CHANNELS,
      OFFICIAL_REGISTRIES,
      RESURFACING_HORIZONS,
      PROFILES,
      getProfile,
      listProfiles,
      sanitizeKeywords,
      detectPrivacyRisk,
      isAllowedHttpsUrl,
      buildQueryVariants,
      buildWatchLinks,
      getResurfacingGuide,
      generateEvidenceSheet,
    };
  }
);

if (typeof exports === "object" && typeof module === "object" && module.exports) {
  exports.VERSION = module.exports.VERSION;
  exports.MAX_QUERY_LEN = module.exports.MAX_QUERY_LEN;
  exports.SAFETY_NOTICE = module.exports.SAFETY_NOTICE;
  exports.PRIVACY_NOTICE = module.exports.PRIVACY_NOTICE;
  exports.EPISTEMIC_CAVEAT = module.exports.EPISTEMIC_CAVEAT;
  exports.ALLOWED_OUTBOUND_HOSTS = module.exports.ALLOWED_OUTBOUND_HOSTS;
  exports.MARKETPLACE_CHANNELS = module.exports.MARKETPLACE_CHANNELS;
  exports.OFFICIAL_REGISTRIES = module.exports.OFFICIAL_REGISTRIES;
  exports.RESURFACING_HORIZONS = module.exports.RESURFACING_HORIZONS;
  exports.PROFILES = module.exports.PROFILES;
  exports.getProfile = module.exports.getProfile;
  exports.listProfiles = module.exports.listProfiles;
  exports.sanitizeKeywords = module.exports.sanitizeKeywords;
  exports.detectPrivacyRisk = module.exports.detectPrivacyRisk;
  exports.isAllowedHttpsUrl = module.exports.isAllowedHttpsUrl;
  exports.buildQueryVariants = module.exports.buildQueryVariants;
  exports.buildWatchLinks = module.exports.buildWatchLinks;
  exports.getResurfacingGuide = module.exports.getResurfacingGuide;
  exports.generateEvidenceSheet = module.exports.generateEvidenceSheet;
}
