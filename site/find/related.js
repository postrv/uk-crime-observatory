/* Secondary reading lists. These never contribute to the direct comparison or note. */
(function(root,factory){
  "use strict";
  if(typeof module==="object"&&module.exports)module.exports=factory(require("../appeals.js"));
  else root.FinderRelated=factory(root.Appeals);
})(globalThis,function(A){
  "use strict";
  const labels={valuables:"valuables",electronics:"electronics",tools:"tools",money:"money or its storage",
    vehicles:"vehicles and accessories",personal:"personal belongings"};
  function compare(index,q,asOf=new Date().toISOString().slice(0,10)){
    const out={past:[],similar:[]};
    if(!Array.isArray(index?.items)||index.stale||index.error||!Array.isArray(q?.tags)||
      ![31,90,180,400].includes(q.days))return out;
    const wanted=[...new Set(q.tags.filter(t=>A.tags.includes(t)&&A.kind(t)!=="setting"))];
    const settings=q.tags.filter(t=>A.kind(t)==="setting");
    if(!wanted.length)return out;
    // Use the same source components before applying a different relationship.
    // Reject the whole component for own-report dates. A same-bulletin
    // jewellery incident must never be added to a watch incident as corroboration.
    const exact=new Set(),groups=new Map();
    A.search(index,{...q,strict:false},asOf,(r,key,held)=>{
      if(held)return;
      if(r.tags.some(t=>wanted.includes(t)))exact.add(key);
      if(q.strict||r.tags.some(t=>q.absent?.includes(t)))return;
      if(settings.length&&!settings.some(t=>r.tags.includes(t)))return;
      const broader=r.tags.filter(t=>Object.hasOwn(labels,A.kind(t))&&
        wanted.some(w=>A.kind(w)===A.kind(t))&&!wanted.includes(t));
      if(!broader.length)return;
      const gap=Math.round(Math.max(Date.parse(q.start)-Date.parse(r.end),Date.parse(r.start)-Date.parse(q.end))/86400000);
      const record={...r,broader,days:gap,families:[...new Set(broader.map(t=>labels[A.kind(t)]))]};
      if(!groups.has(key)||gap<groups.get(key).days)groups.set(key,record);
    });
    out.similar=[...groups].filter(([key])=>!exact.has(key)).map(([,r])=>r)
      .sort((a,b)=>a.days-b.days||a.id.localeCompare(b.id)).slice(0,4);
    if(q.days<400){
      const larger=A.search(index,{...q,days:400},asOf);
      for(const group of larger.matches){
        const rows=[group,...group.others];
        if(rows.some(x=>x.days<=q.days))continue;
        const older=rows.find(x=>!x.conflicts.length&&x.end<q.start);
        if(older)out.past.push(older);
      }
    }
    return out;
  }
  return {compare};
});
