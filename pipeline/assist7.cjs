/* Local editorial aid. Only a human can approve separate, reviewed documents. */
"use strict";
const fs=require("node:fs"),path=require("node:path"),{spawnSync}=require("node:child_process");
const {suggest}=require("../site/appeals.js");
const fixture="A laptop and a phone were stolen on 2026-12-01. No cash was stolen. Police reference TEST-071. Reported on 2026-12-03.";
function candidates(text) {
  if(!text.trim() || text.length>2500 || /@|https?:|(?:\+44|07)\d{9}/i.test(text))throw Error("Use a short redacted extract.");
  const out=[];
  for(const m of text.matchAll(/[^.!?\n]+[.!?]?/gu)){
    const sentence=m[0],start=m.index;
    function offer(role,value,offset,length){
      out.push({id:out.length+1,role,value,start:start+offset,end:start+offset+length,sentence});
    }
    for(const concept of suggest(sentence))offer("property or method",concept,0,sentence.length);
    if(!/\b(reported|published|recorded|updated)\b/i.test(sentence)){
      for(const d of sentence.matchAll(/\b20\d\d-\d\d-\d\d\b/g)){
        if(Number.isFinite(Date.parse(d[0]))&&new Date(d[0]).toISOString().startsWith(d[0]))
          offer("occurrence date",d[0],d.index,d[0].length);
      }
    }
    for(const r of sentence.matchAll(/\b(?:ref(?:erence)?|incident number|crime number|log number)\s*[:#]?\s*([A-Z0-9][A-Z0-9/*-]{2,40})\b/gi)){
      if(/\d/.test(r[1]))offer("reference",r[1],r.index+r[0].length-r[1].length,r[1].length);
    }
  }
  if(out.length>25)throw Error("Split the extract by event.");
  return out;
}
function draft(text,choose) {
  const options=candidates(text);
  const properties=options.filter(x=>x.role==="property or method");
  const prompt=JSON.stringify(properties);
  if(Buffer.byteLength(prompt)>12500) throw Error("Use shorter sentences.");
  const retained=choose&&properties.length?choose(prompt):options.map(x=>x.id);
  if(!Array.isArray(retained)||retained.some(i=>!Number.isSafeInteger(i)||i<1||i>options.length))throw Error("Invalid selection.");
  const facts=options.filter(x=>x.role!=="property or method"||retained.includes(x.id)).map(({role,value,start,end})=>({role,value,start,end}));
  return {status:"review only",model:choose?"Apple Foundation Models, local":"rules only",facts,
    missing:["occurrence date","reference","property or method"].filter(k=>!facts.some(f=>f.role===k))};
}
function localModel(prompt) {
  const run=spawnSync(path.join(__dirname,"../build/appeals/assist7"),[],{input:prompt,encoding:"utf8",timeout:45000,maxBuffer:8192});
  if(run.status!==0)throw Error("Local model unavailable. Omit --model for rules only.");
  return JSON.parse(run.stdout);
}
module.exports={candidates,draft,fixture,localModel};
if(require.main===module){
  const args=process.argv.slice(2);
  const demo=args.includes("--demo");
  if(!demo&&!args.includes("--approved-redacted-stdin"))throw Error("Use --demo or --approved-redacted-stdin");
  try{
    const input=demo?fixture:fs.readFileSync(0,"utf8");
    console.log(JSON.stringify(draft(input,args.includes("--model")?localModel:null),null,2));
  }catch{
    console.error("No draft. Check redaction, length, model availability and output. Use --demo without --model to try the offline rules.");
    process.exitCode=1;
  }
}
