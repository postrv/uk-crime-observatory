// Offline editor companion. No network, write path, ingestion rights or approval authority.
"use strict";
const fs=require("node:fs");
const {localModel}=require("./assist7.cjs");
const A=require("../site/appeals.js");
const {detect}=require("../site/find/detect.js");
const vocabulary=new Set(A.tags);
const role=t=>t==="window damage"||t==="lock damage"?"damage":
  A.kind(t)==="access"?"access":A.kind(t)==="setting"?"setting":"property";
const roles=["access","damage","setting","property"];

function ensure(ok){if(!ok)throw new Error("Invalid review input");}
function facts(row){
  ensure(Array.isArray(row?.tags)&&row.tags.length&&row.tags.every(t=>vocabulary.has(t)));
  ensure(new Set(row.tags).size===row.tags.length);
  return new Set(row.tags);
}
function ratio(a,b){return b?Number((a/b).toFixed(4)):null;}

// No assumptions about the publication date or retention period. Supply a current projection.
function audit(index){
  ensure(Array.isArray(index?.items)&&!index.stale&&!index.error);
  const rows=index.items,pages=new Map(),ids=new Set();
  const perTerm=Object.fromEntries(A.tags.map(t=>[t,0]));
  const coverage=Object.fromEntries(roles.map(k=>[k,{entries:0,pages:0}]));
  let method=0;
  for(const row of rows){
    ensure(/^A\d{3,7}$/.test(row.id)&&!ids.has(row.id)&&!row.withdrawn);
    ensure(typeof row.url==="string"&&/^https:\/\/[a-z0-9.-]+\.police\.uk\//i.test(row.url));
    ids.add(row.id);
    const tags=facts(row),kinds=new Set([...tags].map(role));
    if(kinds.has("damage")||kinds.has("access"))method++;
    for(const k of kinds)coverage[k].entries++;
    if(!pages.has(row.url))pages.set(row.url,new Set());
    for(const t of tags)pages.get(row.url).add(t);
  }
  for(const tags of pages.values()){
    for(const k of new Set([...tags].map(role)))coverage[k].pages++;
    for(const t of tags)perTerm[t]++;
  }
  return {entries:rows.length,pages:pages.size,accessOrDamageEntries:method,coverage,
    supportedTerms:A.tags.filter(t=>perTerm[t]>0).length,totalTerms:A.tags.length,pagesByTerm:perTerm};
}

// Positive-label overlap avoids hundreds of shared absent tags dominating agreement.
// Rows are pairs of independently coded checklists for the same blinded event.
function agreement(pairs){
  ensure(Array.isArray(pairs)&&pairs.length>0);
  const result=Object.fromEntries(roles.map(k=>[k,{both:0,onlyLeft:0,onlyRight:0}]));
  const ids=new Set();
  let exact=0;
  for(const row of pairs){
    ensure(typeof row.key==="string"&&row.key.length>0&&!ids.has(row.key));
    ids.add(row.key);
    function labels(list){
      ensure(Array.isArray(list));
      return list.length?facts({tags:list}):new Set();
    }
    const left=labels(row.left),right=labels(row.right);
    if(left.size===right.size&&[...left].every(t=>right.has(t)))exact++;
    for(const t of new Set([...left,...right])){
      result[role(t)][left.has(t)?right.has(t)?"both":"onlyLeft":"onlyRight"]++;
    }
  }
  for(const c of Object.values(result)){
    c.positiveOverlap=ratio(c.both,c.both+c.onlyLeft+c.onlyRight);
  }
  return {events:pairs.length,exact,byRole:result};
}

const caution=/\b(believ\w*|suspect\w*|(?:may|might|could) have|thought to|possibly|reported to have|apparently|attempt\w*|ceisio|efallai)\b/i;
const contextual=/\b(advice|please|witness(?:es)?|prevention|nearby|CCTV|urging|appealing|avoid|remind\w*|remember|police ask|anyone|other incident|another property|several addresses|multiple homes|second burglary|series of|separate incident|advised|should|cyngor)\b/i;
const storage=new Set(["safe","cash machine","till","cash box","jewellery box","collection box","bag","purse","wallet"]);
const use=/\b(used|using|with (?:an? |the )?(?:power |cordless )?(?:drill|hammer|tools?)|fled|driving|drove|loaded|seen|carrying|arrived|carried|smashed with)\b/i;

// Only pre-redacted evidence for a single incident. Split bulletins before use.
// Offsets are JavaScript UTF-16 positions in the supplied text. Never echo a sentence.
function suggest(text,choose){
  ensure(typeof text==="string"&&text.trim()&&text.length<=2500);
  ensure(!/@|https?:|\d{4}|\b(?:street|road|avenue|lane|postcode)\b/i.test(text));
  const options=[];
  for(const match of text.matchAll(/[^.!?\n]+[.!?]?/gu)){
    const sentence=match[0],start=match.index;
    const d=detect(sentence);
    ensure(sentence.length<=700);
    for(const tag of new Set([...d.auto,...d.review,...d.veto,...A.mentions(sentence)])){
      ensure(vocabulary.has(tag));
      const type=role(tag);
      const container=storage.has(tag)&&/\b(?:taken|removed|stolen|took|stole|cash|money|jewellery)\b.*\b(?:from|inside|out of)\b/i.test(sentence);
      const reason=contextual.test(sentence)?"context or group":
        d.veto.includes(tag)?"negative wording":
        caution.test(sentence)||d.review.includes(tag)?"uncertain or attempted":
        type==="property"&&(container||use.test(sentence))?"check item role":
        d.auto.includes(tag)?"check evidence":"check wording";
      options.push({id:options.length+1,tag,role:type,start,end:start+sentence.length,reason,sentence});
    }
  }
  ensure(options.length<=25);
  const possible=options.filter(o=>o.reason==="check evidence");
  const prompt=JSON.stringify(possible.map(({id,role,tag,sentence})=>({id,role,value:tag,sentence})));
  ensure(Buffer.byteLength(prompt)<12500);
  const modelUsed=Boolean(choose&&possible.length);
  const selected=modelUsed?choose(prompt):possible.map(o=>o.id);
  ensure(Array.isArray(selected)&&selected.every(id=>possible.some(o=>o.id===id)));
  const listed=new Set(selected);
  return {status:"editor review only",modelUsed,
    cues:options.map(({id,tag,role,start,end,reason})=>({id,tag,role,start,end,
      reason:reason==="check evidence"&&!listed.has(id)?"model withheld":reason}))};
}
module.exports={audit,agreement,suggest};
if(require.main===module){
  const [mode,extra,...other]=process.argv.slice(2);
  try{
    ensure(!other.length&&(extra===undefined||extra==="--model"&&["--demo","--approved-redacted-stdin"].includes(mode)));
    let output;
    if(mode==="--demo")output=suggest("A rear window was damaged. Two watches were stolen. The wallet was left behind.",extra?localModel:null);
    else{
      const input=fs.readFileSync(0,"utf8");
      if(mode==="--approved-redacted-stdin")output=suggest(input,extra?localModel:null);
      else if(mode==="--audit")output=audit(JSON.parse(input));
      else if(mode==="--agreement")output=agreement(JSON.parse(input));
      else throw new Error();
    }
    console.log(JSON.stringify(output,null,2));
  }catch{
    console.error("No output. Check review input, redaction and optional local model. Try --demo.");
    process.exitCode=1;
  }
}
