/* Local property-appeal retrieval. No I/O. See docs/APPEALS.md for scope and limitations. */
(function (host, factory) {
  "use strict";
  const lib = factory();
  if (typeof module === "object" && module.exports) module.exports = lib;
  else host.Appeals = lib;
})(globalThis, function () {
  "use strict";

  // Explicit semantic equivalents. A query can confirm any vocabulary entry
  // regardless of whether the current, deliberately small corpus contains it.
  const phrases = {
    "alcohol": ["wine", "spirits", "beer"],
    "antiques": ["antique"],
    "bank": [], "bicycle": ["bike", "cycles", "bicycles", "bikes"],
    "business": ["commercial premises", "business premises"],
    "car": ["cars", "motor car"],
    "car keys": ["car key", "keys to my car", "keys to the car", "vehicle keys"],
    "car park": ["parking lot"],
    "cash": ["money", "banknotes", "notes and coins"],
    "cash box": ["cashbox"], "cash machine": ["cashpoint", "cash point", "atm"],
    "clothing": ["clothes"],
    "collection box": ["collection pot", "charity box", "donation tin"],
    "construction site": ["building site"],
    "container": ["shipping container"], "copper": ["copper pipe", "copper wire", "copper wiring"],
    "documents": ["papers"], "drill": ["drills", "cordless drill", "power drill"],
    "electric bicycle": ["e bike", "e bikes", "ebike", "ebikes", "electric bike", "electric cargo bicycle", "electric cargo bike", "battery powered bike"],
    "farm": ["farmland", "farm shop", "farmyard"],
    "forced entry": ["forced access", "forced open", "prised open", "kicked in", "forced their way in", "entry was forced", "jemmied open"],
    "front door": [], "garage": ["garages"], "glass door": [], "gold": [],
    "helmet": [], "home": ["house", "flat", "bungalow", "apartment", "residential property", "dwelling"],
    "hotel": [], "jewellery": ["jewelry", "jewels", "necklace", "necklaces", "bracelet", "bracelets", "earrings", "rings"],
    "jewellery box": ["jewellery boxes", "jewelry box", "jewelry boxes"],
    "lawnmower": ["mower", "mowers", "lawn mower", "lawnmowers"],
    "meat": [], "medals": ["medal", "military decorations"],
    "motorbike": ["motorcycle", "motorcycles", "motor bike", "motor cycle"],
    "office": ["offices"], "parcels": ["parcel", "packages"],
    "patio door": ["patio doors"], "pressure washer": ["pressure washers", "jet wash", "jet washer", "power washer"],
    "rear entry": ["through the back", "through a back door", "entered from the rear", "entry from the rear", "rear access"],
    "safe": ["safes"], "shed": ["sheds"], "sheep": [],
    "shop": ["store", "retail premises"], "shutter": ["shutters", "roller shutter"],
    "side door": [], "silver": [], "till": ["cash register"],
    "tools": ["toolbox", "tool box", "power tools", "hand tools"], "trailer": ["trailers"],
    "trading cards": ["collectible cards", "collectable cards", "trading card"],
    "van": ["vans", "panel van"], "watches": ["watch", "wristwatch", "wristwatches"],
    "window damage": ["broken window", "damaged window", "smashed window", "shattered window", "window smashed", "window broken", "window was smashed", "window was broken", "smashed a window", "broke a window", "smashed the window", "window was damaged", "window damaged", "windows smashed"],
    "window entry": ["through a window", "through the window", "through an upstairs window", "climbed in through a window"]
  };
  const tags = Object.freeze(Object.keys(phrases).sort());
  const generic = new Set(["home", "business", "shop", "office", "hotel", "bank"]);
  const normal = s => String(s ?? "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  const aliases = new Map(tags.flatMap(tag => [tag, ...phrases[tag]].map(s => [s, tag])));
  const maxWords = Math.max(...Array.from(aliases.keys(), key => key.split(" ").length));
  const allowed = new Set(tags);
  const unique = list => Array.from(new Set(Array.isArray(list) ? list.filter(x => allowed.has(x)) : []));

  function suggest(description) {
    // These are unconfirmed suggestions only. Never pass free text to search.
    const out = new Set();
    for (const clause of String(description ?? "").slice(0, 2000).split(/[.!?,;:\n]|\b(?:but|however)\b/i)) {
      const terms = normal(clause).split(" ");
      for (let i = 0; i < terms.length;) {
        let n = Math.min(maxWords, terms.length - i);
        let tag;
        while (n && !(tag = aliases.get(terms.slice(i, i+n).join(" ")))) n--;
        if (!n) { i++; continue; }
        const prefix = terms.slice(Math.max(0,i-4),i).join(" ");
        const tail = terms.slice(i+n,i+n+5).join(" ");
        if (!/\b(no|not|without|never|neither|nor|nothing|wasn t|weren t|didn t)\b/.test(prefix)
          && !/\b(left behind|not taken|not stolen|was not|were not|untouched|wasn t|weren t|still there)\b/.test(tail)) out.add(tag);
        i += n;
      }
    }
    return [...out];
  }

  function iso(s) {
    return typeof s === "string" && /^\d{4}-\d{2}-\d{2}$/.test(s)
      && Number.isFinite(Date.parse(s)) && new Date(s).toISOString().startsWith(s);
  }
  const validLink = url => typeof url === "string" && /^https:\/\/(?:[a-z0-9-]+\.)+police\.uk\/[a-z0-9._/-]+$/i.test(url);
  const day = s => Date.parse(s) / 86400000;
  const gap = (q,r) => Math.max(0, day(q.start)-day(r.end), day(r.start)-day(q.end));

  // Count source articles, not extracted incidents, for document frequency.
  function weights(rows) {
    const docs = new Map();
    for (const row of rows) {
      if (!docs.has(row.url)) docs.set(row.url, new Set());
      for (const tag of row.tags) docs.get(row.url).add(tag);
    }
    const occurrence = new Map();
    for (const terms of docs.values()) {
      for (const tag of terms) occurrence.set(tag, (occurrence.get(tag)||0) + 1);
    }
    // Add-four smoothing limits the influence of small and unique cells.
    return terms => Math.round(1e6*terms.reduce((s,t)=>s+Math.log((docs.size+8)/((occurrence.get(t)||0)+4)),0));
  }

  function search(data, query, asOf = new Date().toISOString().slice(0,10)) {
    const out = {matches:[], held:0, expired:0, eligible:0, covered:0};
    const q = query || {};
    const days = Number(q.days ?? 90);
    const wanted = unique(q.tags);
    if (!iso(asOf) || !iso(q.start) || !iso(q.end) || q.start > q.end || q.end > asOf ||
        !q.force || !q.category || !Number.isInteger(days) || days < 1 || days > 365 ||
        !Array.isArray(data?.items)) return out;
    const valid = data.items.filter(r => r && r.category === q.category && iso(r.start) && iso(r.end) &&
      r.start<=r.end && iso(r.checked) && r.end <= r.checked && r.checked <= asOf && iso(r.expires) &&
      (!r.published || (iso(r.published) && r.published <= r.checked && r.end<=r.published)) &&
      validLink(r.url) && r.ref && r.refType && Array.isArray(r.tags));
    const current = valid.filter(r=>r.expires>=asOf);
    const scope = r => r.force===q.force && (!q.place || r.place===q.place);
    out.expired = valid.filter(r=>scope(r) && r.expires<asOf).length;
    const weight = weights(current);
    const key = r => [r.force,r.url,r.ref].join("|");
    const ambiguous = new Set(current.filter(r=>gap(q,r)===0).map(key));
    const ranked = [];
    for (const row of current.filter(scope)) {
      out.covered++;
      const apart = gap(q,row);
      if (apart > days) continue;
      if (ambiguous.has(key(row))) { out.held++; continue; }
      out.eligible++;
      const shared = wanted.filter(t=>row.tags.includes(t)).sort();
      if (!shared.some(t=>!generic.has(t))) continue;
      const item = {...row, days:apart, shared, missing:wanted.filter(t=>!shared.includes(t)),
                    extra:row.tags.filter(t=>!shared.includes(t))};
      ranked.push({item, rarity:weight(shared)});
    }
    const order = (a,b)=>b.item.shared.length-a.item.shared.length || b.rarity-a.rarity || a.item.days-b.item.days;
    ranked.sort(order);
    let tie=0;
    out.matches=ranked.map((r,i)=>{
      if (i===0 || order(r,ranked[i-1])!==0) tie++;
      return {...r.item,tie};
    });
    return out;
  }
  return Object.freeze({tags, suggest, search});
});
