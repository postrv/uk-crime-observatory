/* Offline prospective comparison using independently coded public appeal groups.
 * No requests, free text, visitor logs or police case files. See docs/STATISTICS8.md.
 */
"use strict";
const fs=require("node:fs"),path=require("node:path");
const A=require("../site/appeals.js");
const B=require("../site/find/background.js");
const P=require("./prospective7.cjs");
const {sha,round,avg,gap,shift,pairedBootstrap}=require("./evaluation7.cjs");
const {credit}=require("./appeals_benchmark.cjs");
const forces=new Set(require("../site/data/appeal-sources.json").forces.map(r=>r.slug));
const categories=new Set(["burglary","vehicle-crime","bicycle-theft","other-theft","shoplifting","theft-from-the-person","criminal-damage-arson"]);
const policies=["current","strict","reviewed","primary","shrunk","dated","calibrated"];
const build=()=>sha([__filename,path.join(__dirname,"../site/find/background.js")].map(f=>fs.readFileSync(f,"utf8")).join("\n"));
const code=x=>typeof x==="string"&&/^[A-Z]\d{4,10}$/.test(x);
const unique=xs=>new Set(xs).size===xs.length;
function check(ok,why){if(!ok)throw Error(why)}
function exact(x,fields){
  check(x&&typeof x==="object"&&!Array.isArray(x)&&
    Object.keys(x).sort().join("|")===fields.split(" ").sort().join("|"),"Unexpected study fields.");
}
function day(x){
  check(typeof x==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(x)&&Number.isFinite(Date.parse(x))&&shift(x,0)===x,"Invalid UTC day.");
  return x;
}
const max=xs=>xs.reduce((v,x)=>Math.max(v,x),0);
const sum=xs=>xs.reduce((v,x)=>v+x,0);
const quantize=x=>Math.round(x*1e6);

// Uniformly inject whole donor reports into fixed date/place slots. The
// acceptable donors for the hardest slot are a subset of those for later
// slots. Count the all-below-threshold allocation exactly.
function maxTail(values,multipliers,threshold){
  if(!values.length||!multipliers.length||multipliers.length>values.length)return null;
  check([...values,...multipliers,threshold].every(x=>Number.isFinite(x)&&x>=0),"Invalid overlap score.");
  if(threshold===0)return 1;
  const sorted=values.slice().sort((a,b)=>a-b);
  let logMiss=0,i=0,count=0;
  for(const weight of multipliers.slice().sort((a,b)=>b-a)){
    while(count<sorted.length&&quantize(weight*sorted[count])<threshold)count++;
    if(count<=i)return 1;
    logMiss+=Math.log1p(-(sorted.length-count)/(sorted.length-i));
    i++;
  }
  return logMiss===0?0:-Math.expm1(logMiss);
}

// Estimate tag frequencies only in the separate, earlier fitting archive.
function makeScorer(e,fit){
  const pool=fit.filter(r=>r.category===e.category);
  const local=pool.filter(r=>r.force===e.force),other=pool.filter(r=>r.force!==e.force);
  const df=(rows,t)=>rows.reduce((n,r)=>n+Number(r.tags.includes(t)),0);
  const weights=new Map();
  for(const t of e.query.tags){
    if(A.kind(t)==="setting")continue;
    const external=(1+df(other,t))/(2+other.length);
    const p=(df(local,t)+12*external)/(local.length+12);
    weights.set(t,Math.min(3,-Math.log(p))*(A.commonTag(t)?0.5:1));
  }
  return tags=>{
    const families=new Map();
    for(const t of tags)if(weights.has(t)){
      const k=A.kind(t);
      families.set(k,Math.max(families.get(k)||0,weights.get(t)));
    }
    return sum([...families.values()]);
  };
}

function rank(e,fit,donors){
  const q={...e.query,force:e.force,category:e.category,ranking:"reviewed",confirmed:e.query.tags,preferPlace:true};
  const items=e.descriptions.map((d,i)=>({...d,id:i,force:e.force,category:e.category,
    url:"https://example.police.uk/benchmark/"+i,ref:String(i),refType:"Study",
    checked:e.asOf,expires:e.asOf}));
  const hits=A.search({items},q,e.asOf).matches;
  const byIndex=new Map(hits.map(m=>[m.id,m]));
  function ranked(i,main){
    const x=byIndex.get(i);
    return x&&(!main||x.priority)?1+hits.length-x.tie:0;
  }
  const score=makeScorer(e,fit);
  const weights=items.map(x=>(x.place===q.place?1.3:1)*Math.pow(2,-gap(q,x)/45));
  const raw=items.map(x=>score(x.tags)),dated=raw.map((v,i)=>quantize(v*weights[i]));
  const bg=donors.filter(v=>v.force===e.force&&v.category===e.category).map(v=>score(v.tags));
  const tail=bg.length>=30?maxTail(bg,weights,max(dated)):null;
  const any=bg.length>=30&&items.length?B.draw(bg.length,bg.filter(v=>v>0).length,items.length):null;
  // A query-level abstention experiment, not a claim about individual links.
  const extra={
    reviewed:items.map((_,i)=>ranked(i,false)),
    primary:items.map((_,i)=>ranked(i,true)),
    shrunk:raw.map(quantize),
    dated,calibrated:dated.map(s=>tail!==null&&tail<=0.10?s:0)
  };
  return {scores:{...e.scores,...extra},control:{donors:bg.length,tail,any}};
}

function freeze(plan){
  exact(plan,"study calibrationStart followUpDays background");
  exact(plan.study,"start trainingFamilies trainingGroups episodes");
  const {study,calibrationStart,background,followUpDays}=plan;
  check(Array.isArray(study.trainingGroups)&&Array.isArray(study.trainingFamilies),"Missing training register.");
  check(day(calibrationStart)<day(study.start)&&Array.isArray(background),"Invalid training calendar.");
  check(Number.isSafeInteger(followUpDays)&&followUpDays>=1&&followUpDays<=365,"Invalid follow-up.");
  const fit=[],donors=[],sets=new Map();
  for(const row of background){
    exact(row,"family reference group force category observed approved published tags");
    check([row.family,row.reference,row.group].every(code)&&forces.has(row.force)&&categories.has(row.category),"Invalid masked background row.");
    check(Array.isArray(row.tags)&&row.tags.length>0&&row.tags.every(t=>A.tags.includes(t))&&unique(row.tags),"Unsupported background tags.");
    check(day(row.published)<=day(row.observed)&&row.observed<=day(row.approved)&&row.approved<study.start,"Future background evidence.");
    const fold=row.approved<calibrationStart?fit:donors;
    // Keep corrections to earlier material out of the later control window.
    if(fold===donors)check(row.published>=calibrationStart,"Straddling calibration cutoff.");
    check(!sets.has(row.group),"Supply only one background family per investigation.");
    sets.set(row.group,fold);
    fold.push(row);
  }
  const used=background.map(r=>r.family),refs=background.map(r=>r.reference);
  check(unique(used)&&unique(refs),"Repeated background family or reference.");
  const combined={...study,trainingFamilies:[...study.trainingFamilies,...used],
    trainingGroups:[...study.trainingGroups,...sets.keys()]};
  const trial=P.freeze(combined);
  for(const [i,e] of trial.episodes.entries())e.anchorPublication=study.episodes[i].published;
  check(unique(trial.episodes.map(e=>e.anchor)),"Repeated query family.");
  const fact=new Map(),families=new Map(),refToFamily=new Map();
  for(const e of study.episodes){
    check(forces.has(e.force),"Unknown force.");
    for(const v of [{family:e.anchor,...e},...e.versions]){
      check(!refs.includes(v.reference),"Training reference overlap.");
      check(!refToFamily.has(v.reference)||refToFamily.get(v.reference)===v.family,"Split reference across queries.");
      refToFamily.set(v.reference,v.family);
      const signature=JSON.stringify([v.reference,v.published]);
      check(!families.has(v.family)||families.get(v.family)===signature,"Inconsistent family identity.");
      families.set(v.family,signature);
    }
    for(const v of e.versions){
      const k=v.family+"|"+v.observed;
      const sig=JSON.stringify([v.withdrawn,v.facts&&[v.facts.start,v.facts.end,v.facts.place,v.facts.tags.slice().sort()]]);
      // Approval may arrive later, but the same approved edition must not change facts.
      if(v.approved||v.withdrawn){
        check(!fact.has(k)||fact.get(k)===sig,"Changed edition without a new observation.");
        fact.set(k,sig);
      }
    }
  }
  for(const e of trial.episodes)Object.assign(e,rank(e,fit,donors));
  return {version:8,model:build(),input:P.digest(plan),calibrationStart,followUpDays,fit:fit.length,donors:donors.length,trial};
}
function verify(frozen,seal){
  check(P.digest(frozen)===seal&&frozen.version===8&&frozen.model===build(),"Wrong digest or model. Use the original sealed study.");
  const f=frozen.trial;
  P.score(f,P.digest(f),[]); // Verify v0.7 dependency versions as well.
  return f;
}
function controlSummary(episodes){
  const valid=episodes.filter(e=>e.control.tail!==null);
  return {queries:episodes.length,calibratable:valid.length,
    meanRandomPoolOverlap:round(avg(valid.map(e=>e.control.any))),
    pass:valid.filter(e=>e.control.tail<=0.10).length,
    seenOverlap:valid.filter(e=>e.scores.dated.some(v=>v>0)).length};
}
function packet(frozen,seal){return P.pool(verify(frozen,seal)).packet}
function score(frozen,seal,labels,cutoff){
  const f=verify(frozen,seal);
  check(f.episodes.every(e=>shift(e.asOf,frozen.followUpDays)<=day(cutoff)),"Follow-up incomplete.");
  const base=P.score(f,P.digest(f),labels);
  const roster=new Map(f.episodes.map(e=>[e.key,e])),judged=[];
  const calendar=new Map(),known=new Map();
  for(const e of f.episodes){
    for(const [k,pub] of Object.entries(e.publication))known.set(k,pub);
    known.set(e.anchor,e.anchorPublication);
  }
  for(const l of labels){
    const e=roster.get(l.key);
    check(l.observed<=shift(e.asOf,frozen.followUpDays),"Observation after follow-up.");
    check(!known.has(l.statement)||known.get(l.statement)===l.published,"Changed statement date.");
    known.set(l.statement,l.published);
    for(const t of l.targets){
      check(!known.has(t.family)||known.get(t.family)===t.published,"Contradictory target date across episodes.");
      known.set(t.family,t.published);
    }
    const truth=e.eligible.map(k=>l.targets.some(t=>t.family===k&&t.published<=e.asOf));
    const month=e.asOf.slice(0,7);
    if(!calendar.has(l.group)||month<calendar.get(l.group))calendar.set(l.group,month);
    const rows={};
    for(const m of policies){
      const s=e.scores[m],positive=s.filter(n=>n>0).length;
      rows[m]={one:credit(s,truth,1),three:credit(s,truth,3),abstain:+!positive,openings:Math.min(3,positive)};
    }
    judged.push({group:l.group,rows,eligible:truth.some(Boolean)});
  }
  function report(xs){
    const out={};
    for(const m of policies){
      const summary={};
      for(const k of ["one","three","abstain","openings"])summary[k]=round(avg(xs.map(x=>x.rows[m][k])));
      const groups=new Map();
      for(const x of xs){
        if(!groups.has(x.group))groups.set(x.group,[]);
        groups.get(x.group).push(x.rows[m].three-x.rows.current.three);
      }
      summary.pairedAgainstV7=pairedBootstrap([...groups.values()].map(avg));
      out[m]=summary;
    }
    return out;
  }
  const cohorts=[...new Set(calendar.values())].sort().map(month=>{
    const ys=judged.filter(x=>calendar.get(x.group)===month);
    return {month,queries:ys.length,groups:new Set(ys.map(x=>x.group)).size,metrics:report(ys)};
  });
  return {queries:base.queries,unjudged:base.unjudged,judged:base.judged,investigations:base.investigations,
    stages:base.stages,controls:controlSummary(f.episodes),allJudged:report(judged),
    eligibleOnly:report(judged.filter(x=>x.eligible)),cohorts};
}

// Independent utility labels on a union of top-three pages and a random audit row.
// Weight the audit draw by its inverse selection probability outside the top pool.
function agree(frozen,seal,left,right){
  const f=verify(frozen,seal),result=P.adjudicate(f,P.digest(f),left,right);
  const {packet,mapping}=P.pool(f);
  const out={pairs:packet.length,disagreements:result.disagreements,seconds:result.reviewSeconds,methods:null};
  if(result.disagreements)return out;
  const decisions=new Map(left.map(x=>[x.key,x]));
  const ranked=new Map(mapping.map(m=>[m.episode+"|"+m.index,decisions.get(m.key)]));
  let total=0,sampled=0;
  for(const m of mapping){
    const d=decisions.get(m.key);
    total+=Number(d.useful&&!d.possibleDuplicate)/m.probability;
    if(m.probability<1)sampled++;
  }
  const eligible=sum(f.episodes.map(e=>e.eligible.length));
  out.estimatedEligibleUsefulShare=eligible?round(total/eligible):null;
  out.subsampledRows=sampled;
  out.methods={};
  for(const m of policies){
    let opened=0,useful=0,dup=0;
    for(const e of f.episodes){
      const s=e.scores[m];
      for(let i=0;i<s.length;i++){
        if(s[i]<=0)continue;
        const inclusion=Math.max(0,Math.min(1,(3-s.filter(x=>x>s[i]).length)/s.filter(x=>x===s[i]).length));
        if(!inclusion)continue;
        const d=ranked.get(e.key+"|"+i);
        opened+=inclusion;
        useful+=inclusion*Number(d.useful&&!d.possibleDuplicate);
        dup+=inclusion*Number(d.possibleDuplicate);
      }
    }
    out.methods[m]={meanOpenings:round(opened/f.episodes.length),meanUseful:round(useful/f.episodes.length),
      usefulPerOpening:opened?round(useful/opened):null,duplicatePerOpening:opened?round(dup/opened):null};
  }
  return out;
}
// Leave each anchor's entire source/reference component out. Report only
// support and opportunity. We do not know which other publications are useful.
function replay(index,asOf){
  day(asOf);
  check(Array.isArray(index?.items)&&!index.error&&!index.stale,"Current reviewed index required.");
  const clusters=new Map();
  for(const anchor of index.items){
    if(!forces.has(anchor?.force)||!categories.has(anchor.category)||!Array.isArray(anchor.tags))continue;
    const q={force:anchor.force,category:anchor.category,tags:anchor.tags,start:anchor.start,end:anchor.end,
      confirmed:anchor.tags,days:90,margin:1,ranking:"reviewed",place:anchor.place,preferPlace:true};
    let own;
    const local=A.search(index,q,asOf,(r,key,held)=>{if(r===anchor&&held)own=key});
    if(!own)continue;
    const id=anchor.category+"|"+own;
    if(!clusters.has(id))clusters.set(id,[]);
    const background=B.assess(index,q,asOf);
    clusters.get(id).push({
      eligible:+(local.eligible>0),overlap:+(local.matches.length>0),
      primary:+local.matches.some(m=>m.priority),
      access:+anchor.tags.some(t=>A.kind(t)==="access"),
      hasDate:+!!anchor.published,benchmarkAvailable:+(background.chance!==null),
      selfReturn:+local.matches.some(m=>[m,...m.others].some(x=>x.id===anchor.id))
    });
  }
  const groups=[...clusters.values()],rows=groups.flat();
  const fields=Object.keys(rows[0]||{});
  return {asOf,queries:rows.length,categoryGroups:groups.length,
    counts:Object.fromEntries(fields.map(k=>[k,sum(rows.map(x=>x[k]))])),
    meanAcrossGroups:Object.fromEntries(fields.map(k=>[k,round(avg(groups.map(xs=>avg(xs.map(x=>x[k])))))])),
    independentLabels:0,topThreeRecovery:null};
}


function example(){
  const {plan:study,labels}=P.demo();
  const background=Array.from({length:60},(_,i)=>{
    const when=i<24?"2026-08-01":"2026-11-01";
    return {family:"F"+(1000+i),reference:"R"+(1000+i),group:"G"+(1000+i),
      force:i<12?"kent":"dorset",category:"burglary",observed:when,published:when,approved:when,
      tags:i%3?["cash","home"]:["drill","window damage"]};
  });
  return {plan:{study,calibrationStart:"2026-10-01",followUpDays:30,background},labels,cutoff:"2027-03-01"};
}
if(require.main===module){
  const [op,...args]=process.argv.slice(2),read=p=>JSON.parse(fs.readFileSync(p,"utf8"));
  let result;
  if(op==="example")result=example();
  else if(op==="replay")result=replay(read(args[0]),args[1]);
  else if(op==="freeze"){
    const f=freeze(read(args[0]));
    fs.writeFileSync(args[1],JSON.stringify(f,null,2)+"\n",{flag:"wx",mode:0o600});
    result={digest:P.digest(f),queries:f.trial.episodes.length,controls:controlSummary(f.trial.episodes)};
  }else if(op==="score")result=score(read(args[0]),args[1],read(args[2]),args[3]);
  else if(op==="packet")result=packet(read(args[0]),args[1]);
  else if(op==="agree")result=agree(read(args[0]),args[1],read(args[2]),read(args[3]));
  else throw Error("Use example, replay, freeze, packet, agree or score.");
  console.log(JSON.stringify(result,null,2));
}
module.exports={replay,maxTail,makeScorer,freeze,packet,score,agree,example,digest:P.digest};
