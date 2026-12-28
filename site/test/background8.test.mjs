import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import B from "../find/background.js";
import A from "../appeals.js";
const day="2026-12-28", date="2026-12-22";
const base={force:"dorset",start:date,end:date,category:"burglary",tags:["watches","medals","window entry"],ranking:"reviewed",days:90};
function row(n,tags,fields={}){
  return {force:"dorset",id:"T"+n,category:"burglary",place:"P1",ref:"R"+n,refType:"Test",
    url:"https://example.police.uk/p/"+n,start:"2026-12-06",end:"2026-12-07",checked:day,
    published:"2026-12-08",expires:"2027-01-24",tags,...fields};
}
const assess=(items,q={})=>B.assess({items},{...base,...q},day);
test("Finite population draw is exact at boundaries and with multiple comparisons",()=>{
  assert.equal(B.draw(10,2,0),0);assert.equal(B.draw(10,0,10),0);assert.equal(B.draw(10,2,9),1);
  assert.equal(B.draw(10,2,11),null);assert.equal(B.draw(10,11,2),null);
  assert.equal(B.draw(10,2.5,1),null);assert.equal(B.draw(10,-1,1),null);
  assert(Math.abs(B.draw(10,2,3)-(1-56/120))<1e-12);
});
test("Unmatched groups stay in the denominator, a shared source cannot merge incident facts",()=>{
  const items=[row(1,["watches"]),row(2,["medals","window entry"],{ref:"R1"}),
    row(3,["garage"]),row(4,["watches","medals","window entry","tools"]),row(5,["medals","window entry"])];
  const x=assess(items,{absent:["tools"]});
  assert.deepEqual(x.local,{groups:4,any:2,all:0,main:2,forces:1});
  assert.equal(x.chance,null);
  const y=assess([items[0],row(2,["window entry"],{ref:"R1"})]);
  assert.equal(y.local.main,0);assert.equal(y.local.any,1);
  assert.deepEqual(x,assess(items.reverse(),{absent:["tools"]}));
});
test("Whole own-report components, expired records, out of scope places and unreviewed editions stay out",()=>{
  const own=row(4,["medals"],{start:date,end:date,published:day});
  const items=[own,row(1,["medals"],{ref:"R4"}),row(2,["medals"],{expires:"2026-12-26"}),
    row(3,["cash"],{place:"P2"}),row(5,["window entry"],{force:"other"}),
    row(6,["watches"],{force:"third",withdrawn:true}),row(7,["medals"],{firstSeen:"2027-01-01"}),
    row(8,["medals"],{force:"fourth",category:"other-theft"})];
  const x=assess(items,{place:"P1",preferPlace:false});
  assert.equal(x.held,1);assert.equal(x.local.groups,0);assert.equal(x.external.groups,1);
  assert.equal(x.chance,null);assert.match(x.summary,/No independent/);
  const y=assess(items,{place:"P1",preferPlace:true,forces:["other"]});
  assert.equal(y.local.groups,2);assert.equal(y.external.groups,0);
});
test("Sparse cohorts only display counts, larger cohorts give explicit and held-out estimates",()=>{
  const local=[row(1,["watches"]),row(2,["tools"])];
  const elsewhere=Array.from({length:60},(_,i)=>row(i+3,i<20?["watches","window entry"]:["tools"],{force:"other"+i%6}));
  assert.equal(assess([...local,...elsewhere.slice(0,20)]).chance,null);
  const x=assess([...local,...elsewhere],{strict:true});
  assert.equal(x.local.main,0);assert.equal(x.external.main,20);
  assert.equal(x.chance,B.draw(60,20,2));assert.equal(x.sensitivity.length,2);
  assert.equal(assess([...local,...elsewhere],{strict:true,confirmed:["medals"]}).chance,null);
  assert.equal(assess([...local,...elsewhere],{tags:["home"]}).chance,null);
  assert.equal(assess([...local,...elsewhere],{forces:["other0","other1"]}).chance,null);
});
test("Grouped primary count agrees with the production filter across the historical benchmark",()=>{
  const index=JSON.parse(readFileSync(new URL("../data/appeals.json",import.meta.url),"utf8"));
  for(const r of index.items){
    const q={...base,force:r.force,category:r.category,start:r.start,end:r.end,strict:true,tags:r.tags,confirmed:r.tags};
    const x=B.assess(index,q,index.checked),list=A.search(index,q,index.checked).matches;
    assert.equal(x.local.main,list.length,r.id);
    assert(!JSON.stringify(x).includes("https:"));
  }
});
test("No caller text, IDs or source links appear in the counts or narrative",()=>{
  const x=assess([row(1,["watches"],{place:"PRIVATE",ref:"PRIVATE",id:"PRIVATE"})],{story:"PRIVATE",tags:["PRIVATE","watches"]});
  assert(!JSON.stringify(x).includes("PRIVATE"));
  assert.equal(B.assess({items:[],stale:true},base,day).chance,null);
});
