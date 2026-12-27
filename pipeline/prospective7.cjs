/* Fixed-rule public appeal evaluation. Dated bulletin facts in, anonymised evaluation out.
   An independently recorded digest is required at scoring. See docs/EVALUATION7.md. */
"use strict";
const fs=require("node:fs"),path=require("node:path");
const {sha,shift,avg,round,gap,rng,rankAll,methods,pairedBootstrap}=require("./evaluation7.cjs");
const {credit}=require("./appeals_benchmark.cjs");
const {tags}=require("../site/appeals.js");
const supported=new Set(tags);
const categories=new Set(["burglary","bicycle-theft","other-theft","vehicle-crime","theft-from-the-person","shoplifting","criminal-damage-arson"]);
const version=()=>sha(["../site/appeals.js","./evaluation7.cjs","./legacy7.cjs","./prospective7.cjs","./appeals_benchmark.cjs"].map(p=>fs.readFileSync(path.join(__dirname,p),"utf8")).join("\n"));
const unique=xs=>new Set(xs).size;
function requireThat(value,reason){if(!value)throw Error(reason)}
function exact(obj,keys){
  requireThat(obj&&typeof obj==="object"&&!Array.isArray(obj)&&Object.keys(obj).sort().join(" ")===keys.split(" ").sort().join(" "),"Unexpected fields. Supply only the allowlisted structured fields.");
}
function iso(value){
  requireThat(typeof value==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(value)&&Number.isFinite(Date.parse(value))&&shift(value,0)===value,"Invalid UTC day.");
  return value;
}
function code(s){requireThat(typeof s==="string"&&/^[A-Z][0-9]{4,10}$/.test(s),"Use study codes only.");return s}
function coding(x,asOf) {
  exact(x,"start end place tags");
  requireThat(iso(x.start)<=iso(x.end)&&x.end<=asOf,"Invalid occurrence interval.");
  code(x.place);
  requireThat(Array.isArray(x.tags)&&x.tags.length>0&&x.tags.length<=10&&unique(x.tags)===x.tags.length&&x.tags.every(t=>supported.has(t)),"Unsupported concept.");
  return {...x,tags:x.tags.slice().sort()};
}
function validateEpisode(e,plan){
  exact(e,"key asOf force category anchor reference published observed query versions");
  [e.key,e.anchor,e.reference].forEach(code);
  requireThat(typeof e.force==="string"&&/^[a-z]+(?:-[a-z]+)*$/.test(e.force)&&categories.has(e.category),"Invalid force or category.");
  const q=coding(e.query,e.asOf);
  requireThat(plan.start<=iso(e.asOf)&&q.end<=iso(e.published)&&e.published<=iso(e.observed)&&e.observed<=e.asOf,"Anchor was unknown or the trial had not begun.");
  requireThat(Array.isArray(e.versions),"Expected an array of versions.");
  const latest=new Map(),pageTimes=new Set(),pub=new Map();
  for(const v of e.versions){
    exact(v,"family reference published observed approved expires withdrawn facts");
    code(v.family);code(v.reference);
    requireThat(v.family!==e.anchor&&v.reference!==e.reference,"Potential duplicate of anchor.");
    requireThat(iso(v.published)<=iso(v.observed)&&v.observed<=e.asOf&&typeof v.withdrawn==="boolean","Future or invalid edition.");
    if(v.approved!==null)requireThat(v.observed<=iso(v.approved)&&v.approved<=e.asOf&&iso(v.expires)>=v.approved,"Future or invalid review.");
    else requireThat(v.expires===null,"Unreviewed material has an expiry.");
    if(v.approved&&!v.withdrawn){
      const facts=coding(v.facts,e.asOf);
      requireThat(facts.end<=v.published,"Incident after publication.");
    } else requireThat(v.facts===null,"Unreviewed or withdrawn versions must have no facts.");
    const k=v.family+"/"+v.observed;
    requireThat(!pageTimes.has(k),"Ambiguous edition time.");
    pageTimes.add(k);
    requireThat(!pub.has(v.family)||pub.get(v.family)===v.published,"Inconsistent first publication.");
    pub.set(v.family,v.published);
    if(!latest.has(v.family)||latest.get(v.family).observed<v.observed)latest.set(v.family,v);
  }
  const rows=[...latest.values()].sort((a,b)=>a.family<b.family?-1:1);
  requireThat(unique(rows.map(r=>r.reference))===rows.length,"Merge repeated reference families before evaluation.");
  const usable=rows.filter(v=>!v.withdrawn&&v.approved&&v.expires>=e.asOf);
  const q1={...q,category:e.category,force:e.force,days:90};
  const pool=usable.filter(v=>gap(q,v.facts)>1&&gap(q,v.facts)<=90);
  // One reviewed incident per independent family. Identity is replaced before scoring.
  const encoded=pool.map((v,i)=>({id:"A"+(100+i),force:e.force,category:e.category,...coding(v.facts,e.asOf),
    ref:String(900+i),refType:"Police reference",url:"https://news.dorset.police.uk/news-article/benchmark-"+i,
    published:v.published,checked:v.approved,expires:v.expires}));
  const scores=rankAll(encoded,q1,e.asOf);
  return {key:e.key,asOf:e.asOf,force:e.force,category:e.category,anchor:e.anchor,query:q,
    publication:Object.fromEntries(rows.map(v=>[v.family,v.published])),observed:rows.map(v=>v.family),approved:usable.map(v=>v.family),eligible:pool.map(v=>v.family),
    descriptions:pool.map(v=>coding(v.facts,e.asOf)),scores};
}
function freeze(plan){
  exact(plan,"start trainingFamilies trainingGroups episodes");
  iso(plan.start);requireThat(Array.isArray(plan.episodes)&&plan.episodes.length,"No queries.");
  for(const p of [plan.trainingFamilies,plan.trainingGroups]){
    requireThat(Array.isArray(p)&&unique(p)===p.length,"Invalid training register.");p.forEach(code);
  }
  const episodes=plan.episodes.map(e=>validateEpisode(e,plan));
  requireThat(unique(episodes.map(e=>e.key))===episodes.length,"Duplicate query.");
  requireThat(episodes.every(e=>![e.anchor,...e.observed].some(k=>plan.trainingFamilies.includes(k))),"Development publication in held-out data.");
  return {start:plan.start,model:version(),input:sha(JSON.stringify(plan)),trainingGroups:plan.trainingGroups,trainingFamilies:plan.trainingFamilies,episodes};
}
function digest(frozen){return sha(JSON.stringify(frozen))}

function score(frozen,expected,labels){
  requireThat(/^[a-f0-9]{64}$/.test(expected)&&digest(frozen)===expected,"Sealed rankings differ from the pre-label digest.");
  requireThat(frozen.model===version(),"Replay under the same code revision used at freeze.");
  requireThat(Array.isArray(labels)&&unique(labels.map(l=>l.key))===labels.length,"Duplicate or invalid labels.");
  const roster=new Map(frozen.episodes.map(e=>[e.key,e]));
  const allFamilies=new Set(frozen.episodes.flatMap(e=>[e.anchor,...e.observed]));
  const groupOf=new Map(), statementGroup=new Map(),output=[];
  for(const l of labels){
    exact(l,"key group statement published observed explicit targets");
    [l.key,l.group,l.statement].forEach(code);
    const e=roster.get(l.key);
    requireThat(e&&e.asOf<iso(l.published)&&l.published<=iso(l.observed)&&l.explicit===true,"Label must be an explicit, later statement about a frozen query.");
    requireThat(!allFamilies.has(l.statement)&&!frozen.trainingFamilies.includes(l.statement)&&!frozen.trainingGroups.includes(l.group),"Statement leakage or development investigation.");
    requireThat(!statementGroup.has(l.statement)||statementGroup.get(l.statement)===l.group,"Split statement group.");
    statementGroup.set(l.statement,l.group);
    requireThat(Array.isArray(l.targets)&&l.targets.length&&unique(l.targets.map(t=>t.family))===l.targets.length,"Expected distinct targets.");
    const eligibleFamilies=new Set();
    for(const t of l.targets){
      exact(t,"family published");
      code(t.family);
      requireThat(t.family!==e.anchor&&t.family!==l.statement&&iso(t.published)<l.published,"Repeated, contemporaneous or invalid family.");
      requireThat(!frozen.trainingFamilies.includes(t.family)&&(!e.publication[t.family]||t.published===e.publication[t.family]),"Development target or contradictory publication date.");
      if(t.published<=e.asOf)eligibleFamilies.add(t.family);
      else requireThat(!e.observed.includes(t.family),"Label contradicts frozen capture.");
    }
    for(const family of [e.anchor,...l.targets.map(t=>t.family)]){
      requireThat(!groupOf.has(family)||groupOf.get(family)===l.group,"Split investigation family.");
      groupOf.set(family,l.group);
    }
    const truth=e.eligible.map(x=>eligibleFamilies.has(x));
    output.push({force:e.force,group:l.group,available:eligibleFamilies.size>0,captured:e.observed.some(x=>eligibleFamilies.has(x)),
      reviewed:e.approved.some(x=>eligibleFamilies.has(x)),eligible:truth.some(Boolean),
      methods:Object.fromEntries(methods.map(m=>[m,{
        one:credit(e.scores[m],truth,1),three:credit(e.scores[m],truth,3),none:+!e.scores[m].some(s=>s>0)}]))});
  }
  for(const family of groupOf.keys())requireThat(!statementGroup.has(family),"A later statement appeared as a target family.");
  const retained=output.filter(r=>r.eligible);
  const means=xs=>Object.fromEntries(methods.map(m=>[m,Object.fromEntries(["one","three","none"].map(k=>[k,round(avg(xs.map(x=>x.methods[m][k])))]))]));
  const grouped=new Map();
  for(const row of output){
    if(!grouped.has(row.group))grouped.set(row.group,[]);
    grouped.get(row.group).push(row.methods.current.three-row.methods.former.three);
  }
  const delta=[...grouped.values()].map(avg);
  const forces=[...new Set(output.map(r=>r.force))];
  const drop=forces.map(f=>avg(output.filter(r=>r.force!==f).map(r=>r.methods.current.three-r.methods.former.three)));
  return {queries:roster.size,unjudged:roster.size-output.length,judged:output.length,investigations:grouped.size,
    stages:Object.fromEntries(["available","captured","reviewed","eligible"].map(k=>[k,output.filter(x=>x[k]).length])),
    allJudged:means(output),conditional:means(retained),
    pairedByInvestigation:pairedBootstrap(delta),
    leaveOneForceOutDelta:forces.length<2?null:[round(Math.min(...drop)),round(Math.max(...drop))]};
}

// Blind ranking and identity. Pool every top-three boundary tie, sample one other row per query.
function pool(frozen,seed=705){
  const random=rng(seed),packet=[],mapping=[];
  for(const e of frozen.episodes){
    const top=new Set();
    for(const scores of Object.values(e.scores)){
      const cutoff=scores.filter(x=>x>0).sort((a,b)=>b-a)[2]??0;
      scores.forEach((s,i)=>{if(s>0&&s>=cutoff)top.add(i)});
    }
    const lower=e.eligible.map((_,i)=>i).filter(i=>!top.has(i));
    const sample=lower[Math.floor(random()*lower.length)];
    for(const i of [...top,...(sample===undefined?[]:[sample])]){
      const key=sha(seed+"|"+e.key+"|"+i).slice(0,16);
      packet.push({key,query:e.query,candidate:e.descriptions[i],useful:null,possibleDuplicate:null,seconds:null});
      mapping.push({key,episode:e.key,index:i,probability:top.has(i)?1:1/lower.length});
    }
  }
  packet.sort((a,b)=>a.key<b.key?-1:1);
  return {packet,mapping};
}
function adjudicate(frozen,expected,left,right){
  requireThat(digest(frozen)===expected,"Ranking digest changed.");
  const {mapping,packet}=pool(frozen);
  const validate=answers=>{
    requireThat(Array.isArray(answers)&&answers.length===packet.length,"Incomplete packet.");
    const rows=new Map(answers.map(a=>[a.key,a]));
    return packet.map(p=>{
      const a=rows.get(p.key);exact(a,"key query candidate useful possibleDuplicate seconds");
      requireThat(JSON.stringify([a.query,a.candidate])===JSON.stringify([p.query,p.candidate])&&
        [a.useful,a.possibleDuplicate].every(v=>typeof v==="boolean")&&Number.isFinite(a.seconds)&&a.seconds>0,"Changed or incomplete review.");
      return a;
    });
  };
  const l=validate(left),r=validate(right),decisions=new Map();
  let disagreement=0;
  for(let i=0;i<l.length;i++){
    if(l[i].useful!==r[i].useful||l[i].possibleDuplicate!==r[i].possibleDuplicate)disagreement++;
    decisions.set(l[i].key,l[i]);
  }
  const result={items:packet.length,disagreements:disagreement,reviewSeconds:l.concat(r).reduce((s,x)=>s+x.seconds,0),perQuery:null};
  if(disagreement)return result;
  const mapped=new Map(mapping.map(m=>[m.episode+"|"+m.index,decisions.get(m.key)]));
  result.perQuery=Object.fromEntries(methods.map(method=>{
    const list=frozen.episodes.map(e=>{
      const scores=e.scores[method];
      const out={openings:0,useful:0,duplicates:0};
      for(let i=0;i<scores.length;i++){
        const score=scores[i];
        if(score<=0)continue;
        const proportion=Math.min(1,Math.max(0,3-scores.filter(s=>s>score).length)/scores.filter(s=>s===score).length);
        if(!proportion)continue;
        const rating=mapped.get(e.key+"|"+i);
        out.openings+=proportion;out.useful+=proportion*Number(rating.useful&&!rating.possibleDuplicate);
        out.duplicates+=proportion*Number(rating.possibleDuplicate);
      }
      return out;
    });
    return [method,Object.fromEntries(["openings","useful","duplicates"].map(k=>[k,round(avg(list.map(x=>x[k])))]))];
  }));
  return result;
}
function demo(){
  const facts={start:"2027-01-15",end:"2027-01-15",place:"P0001",tags:["drill","rear entry"]};
  const v={family:"F0022",reference:"R0022",published:"2027-01-06",observed:"2027-01-07",approved:"2027-01-08",
    expires:"2027-02-02",withdrawn:false,facts:{...facts,start:"2027-01-02",end:"2027-01-02"}};
  const e={key:"Q0001",asOf:"2027-01-18",force:"dorset",category:"burglary",anchor:"F0011",reference:"R0011",
    published:"2027-01-16",observed:"2027-01-17",query:facts,versions:[v]};
  return {plan:{start:"2027-01-01",trainingFamilies:[],trainingGroups:[],episodes:[e]},
    labels:[{key:e.key,group:"G0001",statement:"F0099",published:"2027-01-23",observed:"2027-01-24",explicit:true,targets:[{family:v.family,published:v.published}]}]};
}
const read=p=>JSON.parse(fs.readFileSync(p));
if(require.main===module){
  const [op,...args]=process.argv.slice(2);
  let result;
  if(op==="example")result=demo();
  else if(op==="freeze"){
    const frozen=freeze(read(args[0])),seal=digest(frozen);
    fs.writeFileSync(args[1],JSON.stringify(frozen,null,2)+"\n",{flag:"wx",mode:0o600});
    result={digest:seal,queries:frozen.episodes.length};
  }
  else if(op==="score")result=score(read(args[0]),args[1],read(args[2]));
  else if(op==="packet")result=pool(read(args[0])).packet;
  else if(op==="agree")result=adjudicate(read(args[0]),args[1],read(args[2]),read(args[3]));
  else throw Error("Use example, freeze, score, packet or agree.");
  console.log(JSON.stringify(result,null,2));
}
module.exports={freeze,digest,score,pool,adjudicate,demo};
