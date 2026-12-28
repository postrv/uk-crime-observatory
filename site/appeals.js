/* Local property-appeal retrieval. No I/O. See docs/MATCHING7.md for scope and limitations. */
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
    "helmet": [], "home": ["house", "my flat", "our flat", "the flat", "a flat", "bungalow", "apartment", "residential property", "dwelling"],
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
  // Confirmation chips always use canonical English labels. These aliases cover
  // a limited subset of Welsh and English, not general translation.
  Object.assign(phrases,{
    "phone":["mobile","mobile phone","phones","mobiles","smartphone","smartphones","iphone","iphones","ffôn","ffonau","ffôn symudol"],
    "tablet":["tablets","ipad","ipads","llechen"], "laptop":["laptops","notebook computer","gliniadur","gliniaduron"],
    "computer":["computers","desktop computer","cyfrifiadur"], "camera":["cameras","camera digidol"],
    "purse":["purses","pwrs"], "wallet":["wallets","waled"], "bag":["bags","handbag","handbags","backpack","rucksack","bag llaw"],
    "passport":["passports","pasbort"],"headphones":["earbuds","earphones","clustffonau"],
    "catalytic converter":["catalytic converters"], "number plates":["number plate","registration plate","registration plates"],
    "scooter":["scooters","electric scooter","e scooter"], "lock damage":["lock cut","cut the lock","broken lock","lock broken","snapped lock","torri'r clo"],
    "roof entry":["through the roof"], "rear door":["back door","drws cefn"]
  });
  for(const [tag,words] of Object.entries({
    "jewellery":["ring","wedding band","gemwaith","modrwy","modrwyau"],
    "watches":["oriawr","oriawr arddwrn","oriawr law"], "medals":["medalau","medal filwrol"],
    "cash":["arian parod","arian"], "cash machine":["peiriant arian"], "bicycle":["beic","beiciau","feic","feiciau","meic","meiciau"],
    "electric bicycle":["beic trydan","feic trydan","electric bikes"], "tools":["offer gwaith","offer pŵer"],
    "home":["tŷ","fy nhŷ","cartref","fflat"], "shop":["siop"],"car":["ceir"],"car keys":["allweddi car"],
    "window damage":["ffenestr wedi torri","torri ffenestr","ffenestr wedi'i thorri"],
    "window entry":["drwy ffenestr","trwy ffenestr"], "forced entry":["mynediad drwy rym","gorfodi mynediad"],
    "front door":["drws ffrynt"],"shed":["garden shed","sied ardd","sied"],"gold":["aur"],"silver":["arian sterling"]
  })) (phrases[tag]??=[]).push(...words);
  const tags=Object.freeze(Object.keys(phrases).sort());
  const normal=s=>String(s??"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().replace(/[^a-z0-9]+/g," ").trim();
  const aliases=new Map(tags.flatMap(tag=>[tag,...phrases[tag]].map(s=>[normal(s),tag])));
  const maxWords=Math.max(...Array.from(aliases.keys(),key=>key.split(" ").length));
  const allowed=new Set(tags);
  const unique=list=>Array.from(new Set(Array.isArray(list)?list.filter(x=>allowed.has(x)):[]));

  function vocabulary(description,literal){
    const out=new Set();
    const negated=/\b(no|nobody|no one|not|without|never|neither|nor|nothing|wasn t|weren t|didn t|dim|heb|ni chafodd|ni ddwynwyd|ni wnaeth|doedd|ddim)\b/;
    for(const clause of String(description??"").slice(0,2000).split(/[.!?,;:\n]|\b(?:but|however|ond|serch hynny)\b/i)){
      const terms=normal(clause).split(" ");
      for(let i=0;i<terms.length;){
        let n=Math.min(maxWords,terms.length-i),tag;
        while(n&&!(tag=aliases.get(terms.slice(i,i+n).join(" ")))) n--;
        if(!n){i++;continue}
        const prefix=terms.slice(Math.max(0,i-7),i).join(" ").split(/\b(?:and|ac|a) (?:they |someone )?(?:stole|took|removed|broke|dwyn)\b/).pop();
        const after=terms.slice(i+n,i+n+9).join(" ");
        const tail=after.split(/\b(?:and|or|ac|a) (?:the |my |a |an |our |fy |y |yr )/)[0];
        const spared=/\b(left behind|not taken|not stolen|was not|were not|untouched|wasn t|weren t|still there|not missing|was safe|left alone|heb ei|heb eu|yn ddiogel|ddim)\b/.test(tail);
        const idiom=(tag==="safe"&&/^(?:place|spot|location|to|way)\b/.test(after))||
          (tag==="home"&&/flat$/.test(terms.slice(i,i+n).join(" "))&&/^(?:tyre|tire|battery|screen)\b/.test(after))||
          (tag==="watches"&&/\b(?:to|please|kept|neighbourhood|neighborhood)$/.test(prefix))||
          (tag==="jewellery"&&terms[i]==="ring"&&/^(?:doorbell|the|me|us|back)\b/.test(after));
        if((literal||(!negated.test(prefix)&&!spared))&&!idiom)out.add(tag);
        i+=n;
      }
    }
    return [...out];
  }

  const suggest=s=>vocabulary(s,false),mentions=s=>vocabulary(s,true);

  function iso(s) {
    return typeof s === "string" && /^\d{4}-\d{2}-\d{2}$/.test(s)
      && Number.isFinite(Date.parse(s)) && new Date(s).toISOString().startsWith(s);
  }
  const validLink = url => typeof url === "string" && /^https:\/\/(?:[a-z0-9-]+\.)+police\.uk\/[a-z0-9._/-]+$/i.test(url);
  const day = s => Date.parse(s) / 86400000;
  const gap = (q,r) => Math.max(0, day(q.start)-day(r.end), day(r.start)-day(q.end));

  const family=new Map();
  for(const [name,terms] of Object.entries({
    setting:["home","business","shop","office","hotel","bank","farm","garage","shed","construction site","car park"],
    access:["forced entry","rear entry","rear door","side door","front door","glass door","patio door","shutter","window entry","window damage","lock damage","roof entry"],
    valuables:["jewellery","jewellery box","gold","silver","watches","medals","antiques"],
    money:["cash","cash box","till","cash machine","collection box","safe","wallet","purse"],
    vehicles:["car","car keys","motorbike","bicycle","electric bicycle","van","trailer","number plates","catalytic converter","scooter","helmet"],
    tools:["tools","drill","pressure washer","lawnmower"],
    electronics:["phone","tablet","computer","laptop","headphones","camera"],
    personal:["bag","documents","passport","clothing"]
  }))for(const tag of terms)family.set(tag,name);
  const common=new Set(["cash","car","jewellery","forced entry","phone","tools","bicycle"]);
  const kind=t=>family.get(t)||"other";
  // Connected components make updates, translations and shared references
  // indivisible for ranking. Never pool tags across their individual incidents.
  function groups(rows){
    const parent=new Map(),refs=new Map();
    const find=id=>{
      let root=id;
      while(parent.has(root))root=parent.get(root);
      if(root!==id)parent.set(id,root);
      return root;
    };
    for(const r of rows){
      const ref=r.ref.trim().replace(/\s+/g," ").toLowerCase();
      const type=r.refType.replace(/^Shared /i,"").toLowerCase();
      // Full occurrence numbers can span New Year. Retain year for shorter logs.
      const year=type==="occurrence number"&&/^\d{9,}$/.test(ref)?"":r.start.slice(0,4);
      const k=JSON.stringify([r.force,year,type,ref]);
      if(refs.has(k)){
        const a=find(refs.get(k)),b=find(r.url);
        if(a!==b)parent.set(b,a);
      }
      refs.set(k,r.url);
    }
    return r=>find(r.url);
  }
  // Estimate frequency within the category at query time, counting each
  // component once and excluding all of the possible own-report components.
  function weights(rows,key){
    const docs=new Map(),counts=new Map();
    for(const r of rows){
      const id=key(r);
      if(!docs.has(id))docs.set(id,new Set());
      for(const t of r.tags)docs.get(id).add(t);
    }
    for(const set of docs.values())for(const t of set)counts.set(t,(counts.get(t)||0)+1);
    return t=>Math.log((docs.size+8)/((counts.get(t)||0)+4));
  }
  function search(data,query,asOf=new Date().toISOString().slice(0,10),observe){
    const out={matches:[],near:[],held:0,expired:0,eligible:0,covered:0,inWindow:0};
    const q=query||{},days=Number(q.days??90),margin=Number(q.margin??1);
    const wanted=unique(q.tags),absent=unique(q.absent).filter(t=>!wanted.includes(t));
    if(!iso(asOf)||!iso(q.start)||!iso(q.end)||q.start>q.end||q.end>asOf||
       !q.force||!q.category||!Number.isInteger(days)||days<1||(days>365&&days!==400)||![0,1,3,7].includes(margin)||
       !Array.isArray(data?.items))return out;
    const valid=data.items.filter(r=>r&&r.category===q.category&&iso(r.start)&&iso(r.end)&&
      r.start<=r.end&&iso(r.checked)&&r.end<=r.checked&&r.checked<=asOf&&iso(r.expires)&&
      (!r.published||(iso(r.published)&&r.published<=r.checked&&r.end<=r.published))&&
      (!r.firstSeen||(typeof r.firstSeen==="string"&&iso(r.firstSeen.slice(0,10))&&r.firstSeen.slice(0,10)<=asOf))&&!r.withdrawn&&validLink(r.url)&&
      typeof r.ref==="string"&&r.ref.trim()&&typeof r.refType==="string"&&r.refType.trim()&&Array.isArray(r.tags));
    const current=valid.filter(r=>r.expires>=asOf);
    const extra=new Set(Array.isArray(q.forces)?q.forces:[]);
    const scope=r=>r.force===q.force?(!q.place||q.preferPlace||r.place===q.place):extra.has(r.force);
    out.expired=valid.filter(r=>scope(r)&&r.expires<asOf).length;
    const key=groups(current);
    const ambiguous=new Set(current.filter(r=>gap(q,r)<=margin).map(key));
    const rarity=weights(current.filter(r=>!ambiguous.has(key(r))),key);
    // v0.8. Count user-reviewed evidence before unconfirmed suggestions.
    // Preserve the released policy for reproducible v0.7 comparisons.
    const preview=q.ranking==="reviewed";
    const confirmed=new Set(unique(q.confirmed).filter(t=>wanted.includes(t)&&kind(t)!=="setting"));
    const ranked=[];
    for(const r of current.filter(scope)){
      out.covered++;
      const apart=gap(q,r),group=key(r),held=ambiguous.has(group);
      if(apart>days)continue;
      out.inWindow++;
      if(held)out.held++;else out.eligible++;
      if(typeof observe==="function")observe(r,group,held);
      const shared=wanted.filter(t=>r.tags.includes(t)).sort();
      const specifics=shared.filter(t=>kind(t)!=="setting");
      if(!specifics.length)continue;
      const families=new Map();
      for(const t of specifics){
        const k=kind(t),value=rarity(t)*(common.has(t)?0.5:1);
        families.set(k,Math.max(families.get(k)||0,value));
      }
      const conflicts=absent.filter(t=>r.tags.includes(t));
      const place=Boolean(q.place&&r.force===q.force&&r.place===q.place);
      const item={...r,days:apart,shared,missing:wanted.filter(t=>!shared.includes(t)),
        extra:r.tags.filter(t=>!shared.includes(t)&&!conflicts.includes(t)),conflicts,
        weak:specifics.every(t=>common.has(t))&&families.size===1,dimensions:families.size,
        outside:r.force!==q.force,placeMatch:place};
      if(preview){
        item.weak=specifics.every(t=>common.has(t));
        item.reviewedKinds=new Set(specifics.filter(t=>confirmed.has(t)).map(kind)).size;
        item.specifics=specifics.length;
        item.draft=shared.filter(t=>!confirmed.has(t)&&kind(t)!=="setting");
        item.priority=!item.conflicts.length&&!item.weak&&item.dimensions>=2&&(!confirmed.size||item.reviewedKinds>0);
        if(q.strict&&!item.priority)continue;
      }else if(q.strict&&(item.weak||item.dimensions<2))continue;
      const score=Math.round(1e6*[...families.values()].reduce((a,b)=>a+b,0));
      ranked.push({item,group,held,score});
    }
    const order=(a,b)=>a.item.conflicts.length-b.item.conflicts.length||
      (preview&&(Number(b.item.priority)-Number(a.item.priority)||b.item.reviewedKinds-a.item.reviewedKinds||b.item.dimensions-a.item.dimensions||Number(a.item.weak)-Number(b.item.weak)||b.item.specifics-a.item.specifics))||
      Number(a.item.weak)-Number(b.item.weak)||b.score-a.score||
      Number(b.item.placeMatch)-Number(a.item.placeMatch)||Number(a.item.outside)-Number(b.item.outside)||a.item.days-b.item.days;
    ranked.sort(order);
    const seen=new Map(),last=[null,null];
    for(const row of ranked){
      if(seen.has(row.group)){seen.get(row.group).others.push(row.item);continue}
      const list=row.held?out.near:out.matches,j=Number(row.held);
      const tie=(list.at(-1)?.tie||0)+Number(!last[j]||order(row,last[j])!==0);
      const item={...row.item,tie,others:[]};
      seen.set(row.group,item);last[j]=row;list.push(item);
    }
    return out;
  }
  return Object.freeze({tags,suggest,mentions,search,kind,commonTag:t=>common.has(t)});
});
