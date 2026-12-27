/* Offline arithmetic for two independent audits. Keep completed review sheets local. */
"use strict";
const fs=require("node:fs");
const {createHash}=require("node:crypto");
const directory=require("../site/data/appeal-sources.json");
const hash=s=>createHash("sha256").update(s).digest("hex");
function check(x){if(!x)throw Error("Invalid or incomplete review sheet. Use the exact template and record missing checks explicitly.")}
function schedule(start="2026-12-28",forces=directory.forces.filter(x=>x.enabled).map(x=>x.slug)){
  const date=new Date(start);
  check(typeof start==="string"&&Number.isFinite(+date)&&date.getUTCDay()===1&&date.toISOString().slice(0,10)===start);
  check(forces.length>0&&new Set(forces).size===forces.length&&forces.every(f=>directory.forces.some(x=>x.slug===f&&x.enabled)));
  const schedule=[];
  for(const force of forces.slice().sort())for(let w=0;w<4;w++)for(const type of ["weekday","weekend"]){
    const draw=parseInt(hash([start,force,w,type].join("|")).slice(0,8),16);
    const offset=type==="weekday"?draw%5:5+draw%2;
    schedule.push({force,day:new Date(+date+86400000*(w*7+offset)).toISOString().slice(0,10),type});
  }
  return schedule;
}
function blank(plan=schedule()){
  return plan.map(row=>({...row,status:"pending",eligible:null,within24:null,within72:null,duplicates:null,stale:null,minutes:null}));
}
function discovery(sheet,plan=schedule()){
  check(Array.isArray(sheet)&&sheet.length===plan.length);
  const counts={scheduled:sheet.length,observed:0,quiet:0,unobservable:0,pending:0,eligible:0,within24:0,within72:0,duplicates:0,stale:0,minutes:0};
  const fields=["eligible","within24","within72","duplicates","stale","minutes"];
  for(let i=0;i<sheet.length;i++){
    const row=sheet[i];
    check(row&&Object.keys(row).length===10&&row.day===plan[i].day&&row.force===plan[i].force&&row.type===plan[i].type&&["pending","unobservable","observed"].includes(row.status));
    counts[row.status]++;
    if(row.status==="observed"){
      check(fields.every(k=>Number.isSafeInteger(row[k])&&row[k]>=0)&&row.within24<=row.within72&&row.within72<=row.eligible);
      for(const k of fields)counts[k]+=row[k];
      if(row.eligible===0)counts.quiet++;
    }else check(fields.every(k=>row[k]===null));
  }
  return {...counts,captured24:counts.eligible?counts.within24/counts.eligible:null,captured72:counts.eligible?counts.within72/counts.eligible:null};
}
const keys=["hasReference","returned","forceExact","typeExact","referenceExact","incidentExact","datesExact","placeExact","tagsExact","unsupported"];
function form(id){return {id,...Object.fromEntries(keys.map(x=>[x,null])),seconds:null}}
function factReview(first,second){
  check(Array.isArray(first)&&Array.isArray(second)&&first.length===second.length&&new Set(first.map(r=>r.id)).size===first.length);
  const lookup=new Map(second.map(r=>[r.id,r]));
  const totals={pairs:first.length,disagreements:0,seconds:0,hasReference:0,returned:0,abstained:0,omitted:0,wrong:0,jointExact:0,unsupported:0,datesExact:0,placeExact:0,tagsExact:0};
  for(const left of first){
    check(/^[A-Z]\d{4,10}$/.test(left.id));
    const right=lookup.get(left.id);
    for(const row of [left,right]){
      check(row&&Object.keys(row).length===keys.length+2&&Number.isFinite(row.seconds)&&row.seconds>0&&
        keys.every(k=>typeof row[k]==="boolean"));
      totals.seconds+=row.seconds;
    }
    if(keys.some(k=>left[k]!==right[k])){totals.disagreements++;continue}
    for(const k of ["hasReference","returned","unsupported","datesExact","placeExact","tagsExact"])totals[k]+=Number(left[k]);
    if(left.returned){
      const ok=left.hasReference&&left.forceExact&&left.typeExact&&left.referenceExact&&left.incidentExact;
      totals[ok?"jointExact":"wrong"]++;
    }else{totals.abstained++;if(left.hasReference)totals.omitted++}
  }
  return {...totals,agreed:first.length-totals.disagreements,releaseBlocked:!totals.returned||!!(totals.disagreements||totals.wrong||totals.unsupported),
    jointPrecision:!totals.disagreements&&totals.returned?totals.jointExact/totals.returned:null,
    omissionFraction:!totals.disagreements&&totals.hasReference?totals.omitted/totals.hasReference:null};
}
if(require.main===module){
  const [mode,...args]=process.argv.slice(2);
  const read=f=>JSON.parse(fs.readFileSync(f));
  const plan=a=>schedule(a[0],a.length>1?a.slice(1):undefined);
  let result;
  if(mode==="plan")result=blank(plan(args));
  else if(mode==="discovery")result=discovery(read(args[0]),plan(args.slice(1)));
  else if(mode==="form")result=(args.length?args:["X0001"]).map(id=>{check(/^[A-Z]\d{4,10}$/.test(id));return form(id)});
  else if(mode==="facts")result=factReview(read(args[0]),read(args[1]));
  else throw Error("Use plan, discovery, form or facts.");
  console.log(JSON.stringify(result,null,2));
}
module.exports={schedule,blank,discovery,form,factReview};
