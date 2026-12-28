/* Pure comparison of published month/place groups. No network or browser state. */
(function(root){
  "use strict";
  const iso = d => d.toISOString().slice(0,10);
  const addDays=(date,days)=>iso(new Date(Date.parse(date)+days*86400000));
  const clean=s=>String(s).normalize("NFKC").trim().toLowerCase().replace(/\s+/g," ");
  function bounds({start,end,days}){
    if(!/^\d{4}-\d{2}-\d{2}$/.test(start)||!/^\d{4}-\d{2}-\d{2}$/.test(end)||end<start||
       !Number.isFinite(Date.parse(start))||!Number.isFinite(Date.parse(end))||
       iso(new Date(start))!==start||iso(new Date(end))!==end||start<"2000-01-01"||end>"2099-12-31"||
       ![31,90,180,400].includes(days))throw Error("Check both dates and the search window.");
    const min=addDays(start,-days).slice(0,7),max=addDays(end,days).slice(0,7),months=[];
    for(let d=new Date(min+"-01");iso(d).slice(0,7)<=max;d.setUTCMonth(d.getUTCMonth()+1))months.push(iso(d).slice(0,7));
    return months;
  }
  function compare(rows,q,coverage){
    const months=bounds(q), street=clean(q.street||""),first=q.start.slice(0,7),last=q.end.slice(0,7);
    const available=months.filter(m=>coverage[m]?.total>0);
    const result={groups:[],available,missing:months.filter(m=>!available.includes(m)),held:0,all:0};
    for(const [month,district,category,location,lines] of rows){
      if(!available.includes(month)||district!==q.district||category!==q.category)continue;
      result.all+=lines.length;
      if(street&&!clean(location).includes(street))continue;
      if(first<=month&&month<=last){result.held+=lines.length;continue}
      const gap=Math.abs(months.indexOf(month)-months.indexOf(month<first?first:last));
      result.groups.push({month,district,category,location,lines,gap});
    }
    result.groups.sort((a,b)=>a.gap-b.gap||a.location.localeCompare(b.location,"en-GB")||a.month.localeCompare(b.month));
    return result;
  }
  // Shared vertices in the supplied generalised force boundary file give
  // indicative neighbours only. London's internal City boundary was omitted
  // in the simplified outer force geometry. Rail and special forces have no polygon.
  function borders(geo){
    const neighbours={},seen=new Map();
    function connect(a,b){neighbours[a].add(b);neighbours[b].add(a)}
    for(const feature of geo.features){
      const k=feature.properties.police_uk_id||"scotland";
      neighbours[k]=new Set();
      function visit(x){
        if(Array.isArray(x[0])){x.forEach(visit);return}
        const key=x.join(",");
        if(!seen.has(key))seen.set(key,new Set());
        const owners=seen.get(key);
        for(const other of owners)if(other!==k)connect(k,other);
        owners.add(k);
      }
      visit(feature.geometry.coordinates);
    }
    if(neighbours.metropolitan&&neighbours["city-of-london"])connect("metropolitan","city-of-london");
    return Object.fromEntries(Object.entries(neighbours).map(([k,v])=>[k,[...v].sort()]));
  }
  const api={bounds,compare,borders};
  if(typeof module==="object")module.exports=api;
  else root.MonthlyContext=api;
})(globalThis);
