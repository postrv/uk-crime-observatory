import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import Appeals from "../appeals.js";
import diagnostics from "../../pipeline/appeals_benchmark.cjs";

const data=JSON.parse(readFileSync(new URL("../data/appeals.json",import.meta.url),"utf8"));
const today=data.checked;
const standard={force:"dorset",category:"burglary",place:"Poole",start:"2026-12-12",end:"2026-12-12",
  tags:["window damage","pressure washer"],days:90};
const query=(q={},registry=data,date=today)=>Appeals.search(registry,{...standard,...q},date);
const item=(id,overrides={})=>({
  id,force:"dorset",category:"burglary",place:"Poole",start:"2026-12-03",end:"2026-12-04",
  published:"2026-12-05",checked:"2026-12-27",expires:"2027-01-25",
  ref:id,refType:"Fictional",url:"https://www.example.police.uk/news/"+id,
  tags:["home","window damage","pressure washer","copper"],...overrides,
});
const fixture={checked:"2026-12-27",expires:"2027-01-25",items:[item("one")]};

test("Date and source type checks fail closed",()=>{
  for (const q of [{start:"2026-02-29"},{start:"",end:""},{start:"2026-12-13"},{start:null},
      {end:"2027-12-13"},{days:-1},{days:366},{days:1.3},{category:"vehicle-crime"},{place:"Wareham"},{force:""}])
    assert.equal(query(q,fixture).matches.length,0);
  for (const r of [{ref:""},{url:"https://www.dorset.police.uk.example.org/"},
       {published:"2026-10-02"},{url:"https://www.dorset.police.uk/page?a=b"},
       {end:"2026-12-02"},{checked:"2026-12-30"}])
    assert.equal(query({}, {...fixture,items:[item("one",r)]}).matches.length,0);
  assert.equal(query({},fixture,"2027-01-25").matches.length,1);
  assert.equal(query({},fixture,"2027-01-26").matches.length,0);
  assert.equal(query({},fixture,"2027-01-26").expired,1);
});

test("Suggested words are local and never count before confirmation",()=>{
  assert.deepEqual(Appeals.suggest("A window was damaged. Power washer missing."),standard.tags);
  assert.deepEqual(Appeals.suggest("Jewelry box, cashpoint, e-bike and vehicle keys."),
                   ["jewellery box","cash machine","electric bicycle","car keys"]);
  assert.deepEqual(Appeals.suggest("A bike was left behind. No money or gold. Tools were not taken."),[]);
  assert.deepEqual(Appeals.suggest("a person at 12345 @ tel. 01234 example.com"),[]);
  assert.equal(query({tags:[],description:"pressure washer"},fixture).matches.length,0);
  assert.equal(query({tags:["home","invalid tag"]},fixture).matches.length,0);
  const pick=query({tags:["pressure washer","pressure washer","tools"]},fixture).matches[0];
  assert.deepEqual(pick.shared,["pressure washer"]);
  assert.deepEqual(pick.extra,["home","window damage","copper"]);
  assert.deepEqual(pick.missing,["tools"]);
  assert.equal(pick.days,8);
  assert.equal(query({days:7},fixture).matches.length,0);
});

test("Search uses inclusive occurrence intervals and excludes shared references for possible self-reports",()=>{
  const overlap={start:"2026-12-04",end:"2026-12-12"};
  const ix={...fixture,items:[item("other",{start:"2026-11-01",end:"2026-11-04",ref:"one",url:fixture.items[0].url}),...fixture.items]};
  assert.equal(query(overlap,ix).held,2);
  assert.equal(query(overlap,ix).matches.length,0);
  const after=query({start:"2026-12-01",end:"2026-12-02"},fixture);
  assert.equal(after.matches[0].days,1);
});

test("Equal evidence stays tied in both orders. No arbitrary top-three truncation",()=>{
  const items=Array.from({length:6},(_,i)=>item("t"+i));
  const results=query({}, {...fixture,items}).matches;
  assert.equal(results.length,6);
  assert.deepEqual(results.map(x=>x.tie),[1,1,1,1,1,1]);
  assert.deepEqual(results.map(x=>x.ref),query({}, {...fixture,items:[...items].reverse()}).matches.reverse().map(x=>x.ref));
});

test("Published vocabulary aligns with the reviewed records and no unexpected sites are used",()=>{
  for(const r of data.items){
    assert.ok(r.tags.every(t=>Appeals.tags.includes(t)),r.id);
    assert.ok(new URL(r.url).hostname.endsWith(".police.uk"));
    assert.ok(r.start<=r.end && r.end<=r.checked && r.checked<=r.expires);
    assert.ok(r.ref && r.refType);
    assert.ok(r.published===null || (r.end<=r.published && r.published<=r.checked));
  }
  assert.equal(new Set(data.items.map(x=>x.id)).size,data.items.length);
});

test("Retrieval controls preserve anonymous tie credit and replay the frozen article mask",()=>{
  assert.equal(diagnostics.credit([1,2,3],[false,true,false],1),0);
  assert.equal(diagnostics.credit([0,0],[true,false],2),0);
  assert.ok(Math.abs(diagnostics.credit([1,1,1],[true,true,false],1)-2/3)<1e-12);
  assert.equal(diagnostics.credit([1,1,1],[true,true,false],2),1);
  assert.deepEqual(diagnostics.benchmark(),JSON.parse(readFileSync(new URL("../data/appeals-benchmark.json",import.meta.url),"utf8")));
});
