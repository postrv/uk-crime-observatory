"use strict";
const {test}=require("node:test");
const assert=require("node:assert/strict");
const V=require("./prospective8.cjs");
const index=require("../site/data/appeals.json");
const clone=structuredClone;

test("Exact tail for the best score matches every injective allocation with ties",()=>{
  function enumerate(values,weights,threshold){
    let hits=0,total=0;
    function visit(pool,i,maximum){
      if(i===weights.length){total++;hits+=Number(maximum>=threshold);return}
      for(let j=0;j<pool.length;j++){
        visit(pool.filter((_,k)=>j!==k),i+1,Math.max(maximum,Math.round(pool[j]*weights[i]*1e6)));
      }
    }
    visit(values,0,0);
    return hits/total;
  }
  for(const pool of [[0,1,1,3],[1,1,1,1],[0,1,2,3,4,5]]){
    for(const w of [[1],[0.5,2,1],[0.1,0.5,0.5,0.3]]){
      for(const threshold of [0,500000,1000000,1500000,2000000,4000000,12000000]){
        const value=V.maxTail(pool,w,threshold);
        assert.ok(Math.abs(value-enumerate(pool,w,threshold))<1e-10);
      }
    }
  }
  assert.equal(V.maxTail([],[],0),null);
  assert.equal(V.maxTail([0],[0.1,0.4],1),null);
  assert.throws(()=>V.maxTail([NaN],[1],1));
});

test("Leave-source-out replay counts coverage only and refuses stale snapshots",()=>{
  const r=V.replay(index,index.checked);
  assert.equal(r.queries,index.items.length);
  assert.equal(r.counts.selfReturn,0);assert.ok(r.categoryGroups<r.queries);
  assert.equal(r.topThreeRecovery,null);
  assert.equal(V.replay(index,"2099-01-01").queries,0);
  assert.throws(()=>V.replay({...index,stale:true},index.checked));
  assert.deepEqual(V.replay({...index,items:index.items.slice().reverse()},index.checked),r);
  assert.doesNotMatch(JSON.stringify(r),/police\.uk|dorset|reference|summary/i);
});

test("Smoothing shrinks sparse local terms and caps evidence per family",()=>{
  const e={force:"dorset",category:"burglary",query:{tags:["medals","watches","roof entry","home"]}};
  const training=Array.from({length:80},(_,i)=>({force:i<60?"dorset":"kent",category:"burglary",tags:i<60?["watches"]:["medals"]}));
  const empty=V.makeScorer(e,[]),score=V.makeScorer(e,training);
  assert.equal(score(["home"]),0);
  assert.equal(score(["watches","medals"]),score(["medals"]));
  assert.ok(score(["medals","roof entry"])>score(["medals"]));
  assert.ok(score(["watches"])<empty(["watches"]));
  assert.ok(score(["medals"])>empty(["medals"]));
});

test("Follow-up, calendar holdouts, identity masking and seals fail closed",()=>{
  for(const change of [
    p=>p.calibrationStart=p.study.start,
    p=>p.background[0].approved=p.study.start,
    p=>p.background[59].published="2026-08-01",
    p=>p.background[0].reference=p.study.episodes[0].reference,
    p=>p.background[0].family=p.study.episodes[0].versions[0].family,
    p=>p.background[0].group=p.background[59].group,
    p=>p.background[0].tags=["unknown"],
    p=>p.background[0].url="forbidden",
    p=>p.study.episodes[0].force="invalid",
    p=>p.study.episodes[0].versions[0].observed="2027-01-31",
    p=>p.study.episodes.push({...p.study.episodes[0],key:"Q1111"})
  ]){
    const {plan}=V.example();change(plan);assert.throws(()=>V.freeze(plan));
  }
  const {plan,labels,cutoff}=V.example(),f=V.freeze(plan),seal=V.digest(f);
  assert.equal(f.fit,24);assert.equal(f.donors,36);
  assert.throws(()=>V.score(f,seal,labels,"2027-01-25"),/Follow-up/);
  assert.throws(()=>V.score(f,seal,[{...labels[0],observed:cutoff}],cutoff),/after follow-up/);
  assert.throws(()=>V.score(f,seal,[{...labels[0],group:plan.background[0].group}],cutoff));
  f.trial.episodes[0].scores.calibrated[0]+=1;
  assert.throws(()=>V.packet(f,seal),/digest/);
  assert.throws(()=>V.score(f,seal,labels,cutoff),/digest/);
});

test("Unjudged remains unknown, restricted calibration abstains and missed targets count",()=>{
  const {plan,labels,cutoff}=V.example();
  plan.background=[];
  const f=V.freeze(plan),seal=V.digest(f);
  const no=V.score(f,seal,[],cutoff);
  assert.equal(no.unjudged,1);assert.equal(no.allJudged.reviewed.three,null);
  assert.equal(no.controls.calibratable,0);assert.equal(no.controls.meanRandomPoolOverlap,null);
  const yes=V.score(f,seal,labels,cutoff);
  assert.equal(yes.allJudged.reviewed.three,1);assert.equal(yes.allJudged.calibrated.abstain,1);
  assert.equal(yes.allJudged.reviewed.pairedAgainstV7,null);
  assert.equal(yes.cohorts[0].month,"2027-01");
  labels[0].targets[0].family="F1112";
  const missed=V.score(f,seal,labels,cutoff);
  assert.equal(missed.allJudged.reviewed.three,0);assert.equal(missed.eligibleOnly.reviewed.three,null);
});

test("Multiple directions within one investigation share its first calendar cohort",()=>{
  const {plan,labels,cutoff}=V.example();
  const e=plan.study.episodes[0];
  plan.study.episodes.push({...e,key:"Q0002",anchor:"F0300",reference:"R0300",asOf:"2027-02-01"});
  labels.push({...clone(labels[0]),key:"Q0002",statement:"F0098",published:"2027-02-02",observed:"2027-02-04"});
  const f=V.freeze(plan),seal=V.digest(f);
  const result=V.score(f,seal,labels,"2027-03-20");
  assert.equal(result.cohorts.length,1);
  assert.equal(result.cohorts[0].groups,1);assert.equal(result.cohorts[0].queries,2);
  labels[1].group="G2222";
  assert.throws(()=>V.score(f,seal,labels,"2027-03-20"),/Split/);
});

test("Review keeps all boundary ties blind, audits the remaining set and blocks disagreement",()=>{
  const {plan}=V.example(),episode=plan.study.episodes[0],v=episode.versions[0];
  for(let i=1;i<=8;i++){
    const dt="2027-01-0"+i;
    episode.versions.push({...v,family:"F040"+i,reference:"R040"+i,published:dt,observed:dt,approved:dt,
      facts:{...v.facts,start:dt,end:dt,tags:["watches"]}});
  }
  const f=V.freeze(plan),seal=V.digest(f),packet=V.packet(f,seal);
  assert.doesNotMatch(JSON.stringify(packet),/F0022|R0022|scores|reviewed|dorset|control/);
  const left=packet.map(x=>({...x,useful:true,possibleDuplicate:false,seconds:8})),right=clone(left);
  const r=V.agree(f,seal,left,right);
  assert.equal(r.methods.reviewed.usefulPerOpening,1);assert.equal(r.estimatedEligibleUsefulShare,1);
  assert.equal(r.subsampledRows,1);
  right[0].possibleDuplicate=true;assert.equal(V.agree(f,seal,left,right).methods,null);
  right[0].name="extra";assert.throws(()=>V.agree(f,seal,left,right));
});
