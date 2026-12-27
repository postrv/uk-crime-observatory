/* Reproducible aggregate-only checks of the two shipped search engines.
   No requests, visitor data or external libraries. See docs/EVALUATION7.md. */
"use strict";
const fs=require("node:fs"), path=require("node:path"), assert=require("node:assert/strict");
const {createHash}=require("node:crypto");
const former=require("./legacy7.cjs"), current=require("../site/appeals.js");
const vocab=require("./appeals_benchmark.cjs");
const {schedule}=require("./review7.cjs");
const dir=path.join(__dirname,"../site/data");
const file=path.join(dir,"evaluation7.json");
const sha=x=>createHash("sha256").update(x).digest("hex");
const unique=list=>[...new Set(list)];
const n=list=>unique(list).length;
const avg=list=>list.length?list.reduce((a,b)=>a+b,0)/list.length:null;
const round=value=>value===null?null:+value.toFixed(6);
const shift=(date,num)=>new Date(Date.parse(date)+num*86400000).toISOString().slice(0,10);
const gap=(a,b)=>Math.max(0,Date.parse(a.start)-Date.parse(b.end),Date.parse(b.start)-Date.parse(a.end))/86400000;
const canonical=(m)=>[m,...(m.others||[])];
const asQuery=(row,days=90,offset=0)=>({start:shift(row.start,offset),end:shift(row.end,offset),force:row.force,category:row.category,tags:row.tags,days,place:""});

function realReplay(data,engine,{offset=0,days=90,margin=1,place=false}={}){
  const out={offset,days,margin:engine===former?0:margin,place,queries:0,eligible:0,any:0,otherPage:0,multiplePages:0,own:0,ownTop:0,near:0};
  for(const anchor of data.items){
    const q={...asQuery(anchor,days,offset),place:place?anchor.place:"",margin};
    if(q.end>data.checked)continue;
    const r=engine.search(data,q,data.checked), rows=r.matches.flatMap(canonical);
    out.queries++;out.eligible+=+(r.eligible>0);out.any+=+(rows.length>0);
    out.otherPage+=+rows.some(x=>x.url!==anchor.url);
    out.multiplePages+=+(n(r.matches.map(x=>x.url))>=2);
    out.own+=+rows.some(x=>x.id===anchor.id);
    out.ownTop+=+r.matches.filter(x=>x.tie===1).flatMap(canonical).some(x=>x.id===anchor.id);
    out.near+=+!!r.near?.length;
  }
  return out;
}
function groupReplay(data,groups){
  const out={queries:0,independent:0,held:0,returned:0};
  for(const {entries} of groups){
    const rows=data.items.filter(r=>entries.includes(r.id));
    for(const r of rows){
      const other=rows.filter(c=>c.id!==r.id);
      out.queries++;
      if(other.some(c=>c.url!==r.url))out.independent++;
      if(other.every(c=>gap(r,c)===0||(r.force===c.force && r.url===c.url && r.ref===c.ref)))out.held++;
      const results=current.search(data,asQuery(r),data.checked).matches.flatMap(canonical);
      if(results.some(m=>other.some(x=>x.id===m.id)))out.returned++;
    }
  }
  return out;
}
function rng(seed){
  let state=seed>>>0;
  return ()=>((state=(Math.imul(1664525,state)+1013904223)>>>0)/4294967296);
}
function quantile(a,p){return a[Math.floor((a.length-1)*p)]}
function pairedBootstrap(diffs,seed=307,samples=2000){
  if(diffs.length<10)return null;
  const random=rng(seed), draws=[];
  for(let i=0;i<samples;i++){
    let sum=0;
    for(let j=0;j<diffs.length;j++)sum+=diffs[Math.floor(random()*diffs.length)];
    draws.push(sum/diffs.length);
  }
  draws.sort((a,b)=>a-b);
  return {delta:round(avg(diffs)),lower:round(quantile(draws,.025)),upper:round(quantile(draws,.975))};
}
function bm25(query,rows){
  // Binary controlled concepts. No text, geography, date or identifiers in this score.
  const len=avg(rows.map(r=>r.tags.length))||1;
  const weights=new Map(unique(query.tags).map(tag=>[tag,Math.log((rows.length+1)/(.5+rows.filter(x=>x.tags.includes(tag)).length))]));
  return rows.map(r=>Math.round(1e8*r.tags.reduce((s,t)=>s+(weights.get(t)||0),0)*2.2/(1+1.2*(.25+.75*r.tags.length/len))));
}
function engineScores(engine,rows,q,asOf){
  const list=engine.search({items:rows},q,asOf).matches;
  const scores=new Map(list.map(m=>[m.id,1+list.length-m.tie]));
  return rows.map(x=>scores.get(x.id)||0);
}
const methods=["date","area","bm25","former","newScore","current","strict"];
function rankAll(rows,q,asOf){
  // Each input is a single, distinct, already-eligible bulletin.
  assert.equal(n(rows.map(x=>x.url)),rows.length);
  const broad={...q,place:""};
  return {
    date:rows.map(x=>1/(1+gap(q,x))),
    area:rows.map(x=>Number(q.place!==""&&q.place===x.place)+1/(1+gap(q,x))),
    bm25:bm25(q,rows),
    former:engineScores(former,rows,broad,asOf),
    newScore:engineScores(current,rows,broad,asOf),
    current:engineScores(current,rows,{...q,preferPlace:true},asOf),
    strict:engineScores(current,rows,{...q,preferPlace:true,strict:true},asOf)
  };
}
const kinds=["normal","missing","common","remote","absent"];
const labels={normal:"Two details may recur",missing:"Only the item is known",common:"Only cash is known",remote:"Companion in a different town",absent:"No companion exists"};
const seed=70351, draws=256, neighbours=24;
function synthetic(index,kind){
  const random=rng(parseInt(sha(seed+"|"+index).slice(0,8),16)),pick=a=>a[Math.floor(random()*a.length)];
  const goods=["jewellery","jewellery","jewellery","cash","cash","cash","tools","watches","copper","drill","safe","trading cards","pressure washer"];
  const methods=["window damage","window entry","forced entry","forced entry","rear entry","patio door","side door"];
  const places=["North","South","East","West","Central","Quay"];
  const asOf="2026-12-27",date="2026-11-30";
  const item=pick(goods), method=pick(methods),town=pick(places);
  const q={start:date,end:date,category:"burglary",force:"dorset",days:90,place:town,
    tags:kind==="common"?["cash"]:kind==="missing"?[item]:[item,method]};
  const rows=[];
  const homeTitles=["home","shop","office"];
  function add(place,gap,tags){
    const k=rows.length+1, occurrence=shift(date,-gap);
    rows.push({id:"A"+(100+k),ref:String(500+k),refType:"Police reference",url:"https://news.dorset.police.uk/news-article/simulation-"+k,
      force:q.force,category:q.category,place,start:occurrence,end:occurrence,published:shift(occurrence,1),checked:asOf,expires:shift(asOf,20),tags});
  }
  for(let i=0;i<neighbours;i++)add(pick(places),2+Math.floor(random()*89),[pick(goods),pick(methods),pick(homeTitles)]);
  const sameItem=random()<.75, sameMethod=random()<.60, samePlace=random()<.5;
  const alt=pick(places.filter(t=>t!==town));
  const lag=2+Math.floor(random()*41),otherItem=pick(goods),otherMethod=pick(methods),home=pick(homeTitles);
  if(kind!=="absent")add(kind!=="remote"&&samePlace?town:alt,lag,[sameItem?(kind==="common"?"cash":item):otherItem,sameMethod?method:otherMethod,home]);
  const target=kind==="absent"?null:rows.at(-1).id;
  // Remove position as a clue to the target.
  for(let i=rows.length-1;i>0;i--){
    const j=Math.floor(random()*(i+1));
    [rows[i],rows[j]]=[rows[j],rows[i]];
  }
  return {rows,q,asOf,target};
}
function scenario(kind){
  const samples=[];
  for(let i=0;i<draws;i++){
    const {rows,q,asOf,target}=synthetic(i,kind);
    const scores=rankAll(rows,q,asOf), truth=rows.map(x=>x.id===target);
    samples.push(Object.fromEntries(methods.map(m=>{
      const width=scores[m].filter(x=>x>0).length;
      return [m,{first:target?vocab.credit(scores[m],truth,1):null,three:target?vocab.credit(scores[m],truth,3):null,none:Number(width===0),cost:Math.min(3,width)}];
    })));
  }
  const table=Object.fromEntries(methods.map(m=>[m,Object.fromEntries(["first","three","none","cost"].map(k=>[k,samples[0][m][k]===null?null:round(avg(samples.map(x=>x[m][k])))]))]));
  const change=kind==="absent"?"none":"three";
  return {kind,name:labels[kind],draws,companions:kind==="absent"?0:draws,table,change,paired:Object.fromEntries(["newScore","current","strict"].map(m=>[m,pairedBootstrap(samples.map(x=>x[m][change]-x.former[change]))]))};
}
function main(){
  const bytes=fs.readFileSync(path.join(dir,"appeals.json"));
  const data=JSON.parse(bytes),b=vocab.benchmark();
  assert.equal(b.source_sha256,sha(bytes));
  const replay=[];
  for(const days of [31,90,180])for(const place of [false,true]){
    const q={days,place};
    replay.push({former:realReplay(data,former,q),current:realReplay(data,current,q)});
  }
  const dates=[];
  for(const offset of [-7,-1,0,1,7]){
    dates.push({offset,former:realReplay(data,former,{offset}),current:[0,1,3,7].map(margin=>realReplay(data,current,{offset,margin}))});
  }
  return {schema:1,version:"0.7.0",snapshot:data.checked,sha256:sha(bytes),
    register:{pages:n(data.items.map(x=>x.url)),entries:data.items.length,forces:n(data.items.map(x=>x.force))},
    replay,dates,vocabulary:{...groupReplay(data,b.groups),groups:b.groups.length,first:b.concepts[0],three:b.concepts[1]},
    synthetic:{seed,neighbours,draws,methods,scenarios:kinds.map(scenario)},prospective:{groups:0,queries:0,first:null,three:null},audit:schedule(),
    scope:"Frozen register replays count available suggestions and known self-returns. Only simulated searches have planted targets. Other public bulletins are unjudged.",
    limitation:"No personal data submitted. These tests cannot measure common offending or outcomes of real investigations."};
}
if(require.main===module){
  const json=JSON.stringify(main(),null,2)+"\n";
  if(process.argv[2]==="--check")assert.equal(json,fs.readFileSync(file,"utf8"),"Refresh the reviewed evaluation after inspecting differences.");
  else if(process.argv[2]==="--write")fs.writeFileSync(file,json);
  else throw Error("Specify --write or --check");
  console.log("Verified frozen appeal replays and paired synthetic controls.");
}
module.exports={sha,shift,gap,avg,round,pairedBootstrap,rng,rankAll,methods,bm25,realReplay,synthetic,scenario,main};
