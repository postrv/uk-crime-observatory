// Synthetic only. All inputs in this experiment are distinct bulletins. Do
// not interpret retrieval of the planted row as an investigative hit rate.
const V=require("./evaluation7.cjs"),B=require("./appeals_benchmark.cjs");
const A=require("../site/appeals.js"),D=require("./frozen_detector8.cjs"),current=require("../site/find/detect.js");
const assert=require("node:assert/strict");
const data=require("./finder8_blind.json");
function evaluate(detect){
  return data.map(({text,expected})=>{
    const tags=detect(text),fp=tags.filter(x=>!expected.includes(x)).length;
    const tp=tags.length-fp,fn=expected.length-tp;
    return {tp,fp,fn,complete:Number(!fp&&!fn)};
  });
}
const sum=(rows,k)=>rows.reduce((n,r)=>n+r[k],0);
function micro(rows){
  const tp=sum(rows,"tp"),fp=sum(rows,"fp"),fn=sum(rows,"fn");
  return {descriptions:rows.length,tp,fp,fn,exact:sum(rows,"complete"),
    precision:V.round(tp/(tp+fp)),recall:V.round(tp/(tp+fn))};
}
const old=evaluate(A.suggest),draft=evaluate(t=>D.detect(t).auto);
const output={version:"0.8.0",synthetic:true,postReviewRegression:micro(evaluate(t=>current.detect(t).auto)),extraction:{v7Suggestions:micro(old),auto:micro(draft),
  differenceInExact:V.pairedBootstrap(draft.map((r,i)=>r.complete-old[i].complete))}};
const start=8000,draws=2048;
const choices=[["jewellery","cash","tools","watches","copper","drill","safe","trading cards","pressure washer"],
  ["window damage","window entry","forced entry","rear entry","patio door","side door"]];
function score(matches,target){
  const scores=matches.map(x=>1+matches.length-x.tie);
  return {top3:!target?null:B.credit(scores,matches.map(x=>x.id===target),3),
    any:Number(matches.length>0),count:matches.length};
}
function compare(i,scenario){
  const {rows,q,asOf,target}=V.synthetic(i,scenario==="absent"?"absent":"normal");
  const bad=scenario==="wrongItem"?0:scenario==="wrongAccess"?1:-1;
  q.preferPlace=true;
  if(bad>=0){
    const other=choices[bad].filter(t=>t!==q.tags[bad]);
    q.tags[bad]=other[Math.floor(V.rng(parseInt(V.sha("wrong"+bad+"|"+i).slice(0,8),16))()*other.length)];
  }
  const confirmed=bad>=0?[q.tags[1-bad]]:[];
  const rank=opts=>A.search({items:rows},{...q,...opts},asOf).matches;
  const baseline=rank({}), strict=rank({strict:true});
  const all=rank({ranking:"reviewed",confirmed});
  const primary=all.filter(m=>m.priority);
  assert.deepEqual(primary.map(m=>m.id),rank({ranking:"reviewed",confirmed,strict:true}).map(m=>m.id));
  return Object.fromEntries(Object.entries({baseline,strict,all,primary}).map(([k,items])=>[k,score(items,target)]));
}
output.experiment={start,draws,background:24};
for(const scenario of ["normal","wrongAccess","wrongItem","absent"]){
  const samples=Array.from({length:draws},(_,j)=>compare(start+j,scenario));
  const policies={};
  for(const k of ["baseline","strict","all","primary"]){
    policies[k]=Object.fromEntries(["top3","any","count"].map(m=>[m,samples[0][k][m]===null?null:V.round(V.avg(samples.map(x=>x[k][m])))]));
  }
  if(scenario!=="absent")policies.fullMinusBaseline=V.pairedBootstrap(samples.map(s=>s.all.top3-s.baseline.top3));
  output.experiment[scenario]=policies;
}
const bytes=JSON.stringify(output,null,2)+"\n";
if(process.argv.includes("--check")){
  assert.equal(bytes,require("node:fs").readFileSync(require("node:path").resolve(__dirname,"../site/data/evaluation8.json"),"utf8"));
  console.log("Finder v0.8 extraction and 8,192 simulated searches reproduced.");
}else process.stdout.write(bytes);
