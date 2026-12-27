"use strict";
const {test}=require("node:test"),assert=require("node:assert/strict");
const e=require("./evaluation7.cjs"),p=require("./prospective7.cjs"),r=require("./review7.cjs");
const current=require("../site/appeals.js"),former=require("./legacy7.cjs");
const corpus=require("../site/data/appeals.json");

test("Exact incident and one-day ambiguity replay both engines on the frozen inputs",()=>{
  const before=e.realReplay(corpus,former,{offset:1});
  const after=e.realReplay(corpus,current,{offset:1});
  assert.equal(after.queries,before.queries);
  assert.equal(after.own,0);assert.equal(after.ownTop,0);
  if(corpus.checked==="2026-12-27"&&corpus.items.length===53)assert.equal(before.own,33);
  assert.equal(e.realReplay(corpus,current,{offset:-1}).own,0);
  assert.equal(e.realReplay(corpus,current,{offset:7,margin:7}).own,0);
});
test("All ranking comparators share the same candidate universe and are invariant to ordering",()=>{
  for(const kind of ["normal","common","remote","missing","absent"]){
    const {rows,q,asOf,target}=e.synthetic(106,kind);
    assert.equal(rows.length,target===null?24:25);
    assert(rows.every(x=>e.gap(q,x)>1&&e.gap(q,x)<=90));
    const a=e.rankAll(rows,q,asOf),b=e.rankAll([...rows].reverse(),q,asOf);
    for(const m of e.methods){
      assert.equal(a[m].length,rows.length);assert.deepEqual(a[m],b[m].reverse());
      assert(a[m].every(x=>Number.isFinite(x)&&x>=0));
    }
    if(kind==="common"||kind==="missing")assert(a.strict.every(x=>x===0));
    assert.throws(()=>e.rankAll([...rows,rows[0]],q,asOf));
  }
});
test("No companion has no recovery denominator, zero bootstrap spread isn't accuracy",()=>{
  const x=e.scenario("absent");
  assert.equal(x.table.current.three,null);
  assert(x.table.current.none<x.table.strict.none);
  assert.equal(e.pairedBootstrap([1,1]),null);
  assert.deepEqual(e.pairedBootstrap(Array(10).fill(1)),{delta:1,lower:1,upper:1});
});
test("Prospective trial separates labels, stages and missing candidates",()=>{
  const {plan,labels}=p.demo(),f=p.freeze(plan),d=p.digest(f);
  let scored=p.score(f,d,labels);
  assert.equal(scored.allJudged.current.one,1);
  assert.deepEqual(scored.stages,{available:1,captured:1,reviewed:1,eligible:1});
  scored=p.score(f,d,[]);
  assert.equal(scored.unjudged,1);assert.equal(scored.allJudged.current.one,null);
  labels[0].targets[0]={family:"F0029",published:"2027-01-06"};
  scored=p.score(f,d,labels);
  assert.deepEqual(scored.stages,{available:1,captured:0,reviewed:0,eligible:0});
  assert.equal(scored.allJudged.current.three,0);
  assert.equal(scored.conditional.current.three,null);
  labels[0].targets[0].published="2027-01-20";
  assert.equal(p.score(f,d,labels).stages.available,0);
});
test("An updated, withdrawn or expired bulletin cannot revive older evidence",()=>{
  for(const update of [
    {observed:"2027-01-10",withdrawn:true,approved:null,expires:null,facts:null},
    {observed:"2027-01-10",approved:null,expires:null,facts:null},
    {observed:"2027-01-10",approved:"2027-01-12",expires:"2027-01-14"}]){
    const {plan,labels}=p.demo(),e=plan.episodes[0];
    e.versions.unshift({...e.versions[0],...update});
    const f=p.freeze(plan),out=p.score(f,p.digest(f),labels);
    assert.deepEqual(out.stages,{available:1,captured:1,reviewed:0,eligible:0});
    assert.equal(out.conditional.current.one,null);
  }
});
test("Rejects later editions, repeated families, identifying extra fields and development overlap",()=>{
  for(const modify of [
    (e,v)=>v.observed="2027-01-19",
    (e,v)=>v.approved="2027-01-19",
    (e,v)=>v.family=e.anchor,
    (e,v)=>v.reference=e.reference,
    (e,v)=>e.versions.push({...v,family:"F9929"}),
    (e,v)=>v.facts.url="forbidden",
    (e,v)=>v.facts.tags=["arbitrary text"],
    (e,v)=>e.query.place="unmasked",
    (e,v,plan)=>plan.trainingFamilies.push(v.family),
    (e,v)=>e.versions.push({...v})
  ]){
    const {plan}=p.demo(),x=plan.episodes[0];
    modify(x,x.versions[0],plan);
    assert.throws(()=>p.freeze(plan));
  }
});
test("Rejects unsealed, circular, unsubstantiated and backdated labels",()=>{
  for(const mod of [
    (l,f)=>f.episodes[0].scores.bm25[0]++,
    (l,f)=>l.explicit=false,
    (l,f)=>l.statement=f.episodes[0].anchor,
    (l,f)=>l.targets[0].family=f.episodes[0].anchor,
    (l,f)=>l.published=f.episodes[0].asOf,
    (l,f)=>l.targets[0].published="2027-01-12",
    (l,f)=>l.group="G0007"
  ]){
    const {plan,labels}=p.demo();plan.trainingGroups=["G0007"];
    const f=p.freeze(plan),d=p.digest(f);
    mod(labels[0],f);
    assert.throws(()=>p.score(f,d,labels));
  }
});
test("Blinded review hides identities, includes ties, blocks scoring on disagreement",()=>{
  const {plan}=p.demo(),x=plan.episodes[0];
  for(let i=0;i<4;i++)x.versions.push({...x.versions[0],reference:"R003"+i,family:"F003"+i});
  const f=p.freeze(plan),d=p.digest(f),{packet}=p.pool(f);
  assert.equal(packet.length,5);assert.doesNotMatch(JSON.stringify(packet),/F0022|R0022|scores|bm25|dorset/);
  const a=packet.map(x=>({...x,useful:true,possibleDuplicate:false,seconds:15}));
  const b=structuredClone(a);
  const good=p.adjudicate(f,d,a,b);
  assert.equal(good.perQuery.current.useful,3);
  b[0].possibleDuplicate=true;
  assert.equal(p.adjudicate(f,d,a,b).perQuery,null);
  b[0].candidate.tags=[];
  assert.throws(()=>p.adjudicate(f,d,a,b));
});
test("Sampling calendar includes a weekday and weekend per week and separates unobserved days",()=>{
  const calendar=r.schedule();
  assert.equal(calendar.length%8,0);
  for(let i=0;i<calendar.length;i+=2){
    assert.equal(calendar[i].force,calendar[i+1].force);
    assert([1,2,3,4,5].includes(new Date(calendar[i].day).getUTCDay()));
    assert([0,6].includes(new Date(calendar[i+1].day).getUTCDay()));
  }
  const sheet=r.blank(calendar);
  assert.equal(r.discovery(sheet).captured24,null);
  sheet[0]={...sheet[0],status:"observed",eligible:3,within24:1,within72:2,minutes:3,duplicates:0,stale:0};
  sheet[1].status="unobservable";
  const audit=r.discovery(sheet);
  assert.equal(audit.observed,1);assert.equal(audit.unobservable,1);assert.equal(audit.captured72,2/3);
  sheet[0].within24=3;assert.throws(()=>r.discovery(sheet));
});
test("Fact errors, unsupported claims, disagreements and reference omissions remain distinct",()=>{
  const exact={...r.form("T0001"),hasReference:true,returned:true,forceExact:true,typeExact:true,referenceExact:true,
    incidentExact:true,datesExact:true,placeExact:true,tagsExact:true,unsupported:false,seconds:45};
  const sheet=[exact,{...exact,id:"T0002",referenceExact:false},{...exact,id:"T0003",returned:false}];
  const good=r.factReview(sheet,sheet);
  assert.equal(good.wrong,1);assert.equal(good.omitted,1);assert.equal(good.jointPrecision,.5);assert.equal(good.releaseBlocked,true);
  assert.equal(r.factReview([exact],[{...exact,forceExact:false}]).jointPrecision,null);
  assert.throws(()=>r.factReview([exact],[r.form("T0001")]));
});
