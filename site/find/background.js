/* Counts in reviewed appeal groups only. No network or persistent state. */
(function(root, factory){
  "use strict";
  if(typeof module==="object"&&module.exports)module.exports=factory(require("../appeals.js"));
  else root.FinderBackground=factory(root.Appeals);
})(globalThis,function(A){
  "use strict";
  // Probability of at least one success in n draws from a fixed urn of N
  // groups, of which K qualify. Exact finite-population model, no fitted rate.
  function draw(N,K,n){
    if(![N,K,n].every(Number.isSafeInteger)||N<0||n<0||n>N||K<0||K>N)return null;
    if(!K||!n)return 0;
    if(n>N-K)return 1;
    let logMiss=0;
    for(let i=0;i<n;i++)logMiss+=Math.log1p(-K/(N-i));
    return -Math.expm1(logMiss);
  }
  const distinct=xs=>new Set(xs).size;
  function tally(groups){
    return {
      groups:groups.length,
      forces:distinct(groups.map(g=>g.force)),
      any:groups.filter(g=>g.any).length,
      main:groups.filter(g=>g.main).length,
      all:groups.filter(g=>g.all).length
    };
  }
  function benchmark(pool,n,metric){
    const t=tally(pool),K=t[metric];
    // Descriptive display safeguards only, not claims of adequate power.
    if(!n||n>t.groups||t.groups<30||t.forces<5||K<5||t.groups-K<5)return null;
    return draw(t.groups,K,n);
  }
  function percent(x){
    if(x<0.005)return "under 1%";
    if(x>=0.995)return "over 99%";
    return `about ${Math.round(100*x)}%`;
  }
  function assess(index,q,asOf=new Date().toISOString().slice(0,10)){
    const empty={local:tally([]),external:tally([]),chance:null,held:0,sensitivity:null};
    if(!Array.isArray(index?.items)||index.stale||index.error||!q?.force||!q.category){
      return {...empty,summary:"No current index to compare.",detail:"Check the selected force and the index status."};
    }
    const clean=xs=>Array.isArray(xs)?xs.filter(t=>A.tags.includes(t)):[];
    const wanted=new Set(clean(q.tags).filter(t=>A.kind(t)!=="setting"));
    if(!wanted.size)return {...empty,summary:"Choose an item or method to check how often it appears.",
      detail:"A setting such as a home or shop cannot qualify on its own."};
    const absent=clean(q.absent).filter(t=>!q.tags.includes(t));
    const confirmed=new Set(clean(q.confirmed).filter(t=>wanted.has(t)));
    const selected=new Set([q.force,...(Array.isArray(q.forces)?q.forces:[])]);
    const allForces=new Set(index.items.map(r=>r?.force).filter(x=>typeof x==="string"&&x));
    const groups=new Map(),held=new Set();
    // Reuse the live freshness, date overlap, transitive reference and URL
    // checks. Observe every in-window group, including zero-overlap groups.
    A.search(index,{...q,tags:[],forces:[...allForces],place:""},asOf,(r,key,hold)=>{
      if(!allForces.has(r.force))return;
      const inside=selected.has(r.force);
      const shown=inside&&(r.force!==q.force||!q.place||q.preferPlace||q.place===r.place);
      if(hold){if(shown)held.add(key);return}
      if(!groups.has(key))groups.set(key,{forces:new Set(),rows:[]});
      const group=groups.get(key);
      group.forces.add(r.force);
      if(!inside||shown)group.rows.push(r);
    });
    const local=[],external=[];
    for(const {forces,rows} of groups.values()){
      const inside=[...forces].some(f=>selected.has(f));
      // Shared pages spanning scopes are never used as outside controls.
      if(!inside&&forces.size!==1)continue;
      const eligible=rows.filter(r=>selected.has(r.force)===inside);
      if(!eligible.length)continue;
      const group={force:eligible[0].force,any:false,main:false,all:false};
      for(const r of eligible){
        if(absent.some(t=>r.tags.includes(t)))continue;
        const hit=[...wanted].filter(t=>r.tags.includes(t));
        if(!hit.length)continue;
        group.any=true;
        if(hit.length===wanted.size)group.all=true;
        if(distinct(hit.map(A.kind))>=2&&hit.some(t=>!A.commonTag(t))&&
            (!confirmed.size||hit.some(t=>confirmed.has(t))))group.main=true;
      }
      (inside?local:external).push(group);
    }
    const a=tally(local),b=tally(external),metric=q.strict?"main":"any";
    const chance=benchmark(external,a.groups,metric);
    let sensitivity=null;
    if(chance!==null){
      const remove=[...new Set(external.map(x=>x.force))].map(f=>benchmark(external.filter(g=>g.force!==f),a.groups,metric));
      if(!remove.includes(null))sensitivity=[Math.min(...remove),Math.max(...remove)];
    }
    const groupsLabel=n=>n===1?"group":"groups";
    const summary=!a.groups?"No independent appeal group in this search window.":
      `${a.any} of ${a.groups} appeal ${groupsLabel(a.groups)} shared an item or method`;
    const rules="We exclude known conflicts and possible own reports. ";
    const complete=wanted.size>1&&a.any?`${a.all} ${groupsLabel(a.all)} had all the ticked items and methods in a single entry. `:"";
    const other=b.groups?`Outside the selected area, ${b.any} of ${b.groups} ${groupsLabel(b.groups)} across ${b.forces} other ${b.forces===1?"force":"forces"} shared at least one item or method under the same rule.`:
      "No comparison groups were available outside the selected forces.";
    let comparison;
    if(!a.groups)comparison="A gap in the index cannot rule out similar incidents.";
    else if(chance===null)comparison="The comparison pool is too limited for a chance estimate.";
    else{
      const event=q.strict?"a main-list overlap":"an overlap on at least one detail";
      comparison=`Random samples of ${a.groups} ${groupsLabel(a.groups)} from those other forces would include ${event} ${percent(chance)} of the time.`;
      if(sensitivity&&percent(sensitivity[0])!==percent(sensitivity[1]))comparison+=` Leaving out one force at a time gives ${percent(sensitivity[0])} to ${percent(sensitivity[1])}.`;
    }
    const main=q.strict?`For the stricter main list, ${a.main} qualify here and ${b.main} elsewhere. `:"";
    const detail=`${rules}${complete}${other} ${main}${comparison} These counts use the same offence and date window. Published appeals are selective and can omit details. They cannot establish a connection.`;
    return {summary,detail,local:a,external:b,held:held.size,chance,sensitivity};
  }
  return Object.freeze({assess,draw});
});
