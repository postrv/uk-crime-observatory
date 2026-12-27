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
  assert.equal(after.matches.length,0);
  assert.equal(after.near[0].days,1);
  assert.equal(query({start:"2026-12-01",end:"2026-12-02",margin:0},fixture).matches[0].days,1);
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

test("Known negations, ambiguities and limited Welsh and English aliases",()=>{
  for (const [text,expected] of [
    ["They stole a bike and the cash was untouched.",["bicycle"]],
    ["My window was smashed. Nobody entered through the window.",["window damage"]],
    ["The tyre was flat. A safe place to leave parcels.",["parcels"]],
    ["A ring and my laptop, tablet and phone were stolen.",["jewellery","laptop","tablet","phone"]],
    ["Cafodd fy meic a ffôn symudol eu dwyn.",["bicycle","phone"]],
    ["Dim arian parod. Drwy ffenestr. Gemwaith a gliniadur.",["window entry","jewellery","laptop"]],
    ["A shed, electric bike, patio doors and an iPhone.",["shed","electric bicycle","patio door","phone"]],
    ["Someone stole a wallet. No purse was taken.",["wallet"]]
  ])assert.deepEqual(Appeals.suggest(text),expected,text);
});

test("Different force requires explicit opt-in and has its own reference namespace",()=>{
  const rows=[item("aa"),item("bb",{force:"hampshire",place:"Other town",ref:"aa"})];
  const ix={items:rows};
  assert.equal(query({},ix).matches.length,1);
  const both=query({forces:["hampshire"]},ix);
  assert.equal(both.matches.length,2);
  assert.deepEqual(both.matches.map(x=>x.outside),[false,true]);
  assert.equal(query({place:"Other town",preferPlace:true},ix).matches.length,1);
  assert.equal(query({place:"Other town"},ix).matches.length,0);
});

test("Updated and translated publications remain one group and share an own-report hold",()=>{
  const rows=[item("a"),item("b",{ref:"A"}),item("c",{url:item("b").url})];
  const group=query({}, {items:rows});
  assert.equal(group.matches.length,1);
  assert.equal(group.matches[0].others.length,2);
  const close=query({}, {items:rows.concat(item("d",{ref:"c",start:"2026-12-12",end:"2026-12-12",published:null}))});
  assert.equal(close.matches.length,0);
  assert.equal(close.near.length,1);
  assert.equal(close.held,4);
  const different=query({}, {items:rows.concat(item("other",{ref:"A",refType:"Incident number"}))});
  assert.equal(different.matches.length,2);
});

test("Date margins never extend the search window or include withdrawn versions",()=>{
  for(const margin of [0,1,3,7]){
    const date={start:"2026-12-07",end:"2026-12-07",margin};
    const result=query(date,fixture);
    assert.equal(result.near.length,margin>=3?1:0);
    assert.equal(result.matches.length,margin>=3?0:1);
    assert.equal(result.inWindow,result.eligible+result.held);
    assert.equal(query({...date,days:2},fixture).inWindow,0);
  }
  assert.equal(query({margin:-1},fixture).covered,0);
  const result=query({}, {items:[item("one"),item("withdrawn",{withdrawn:true}),item("future",{firstSeen:"2027-01-01"}),item("expired",{expires:"2026-12-26"})]});
  assert.deepEqual(result.matches.map(r=>r.id),["one"]);
  assert.equal(result.expired,1);
});

test("Correlated details count as one kind, strict mode needs two and never merges separate incidents",()=>{
  const ix={items:[item("one",{tags:["jewellery","gold","home"]}),item("two",{tags:["cash"]}),
    item("three",{tags:["gold","window entry"]}),item("four",{tags:["window entry"],url:item("one").url})]};
  const tags=["gold","jewellery","cash","window entry","home"];
  const all=query({tags},ix).matches;
  assert.equal(all.length,3);
  assert.equal(all[0].id,"three");
  assert.equal(all.find(x=>x.id==="two").weak,true);
  const strict=query({tags,strict:true},ix).matches;
  assert.deepEqual(strict.map(x=>x.id),["three"]);
  assert.equal(strict[0].dimensions,2);
  assert.equal(query({tags:["home"]},ix).matches.length,0);
});

test("Explicit disagreements are distinct from omissions and rank later",()=>{
  const a=item("a",{tags:["window entry","gold","cash"]}),b=item("b",{tags:["gold"]});
  const result=query({tags:["gold","window entry"],absent:["cash"]},{items:[a,b]});
  assert.deepEqual(result.matches.map(x=>x.id),["b","a"]);
  assert.deepEqual(result.matches[0].missing,["window entry"]);
  assert.deepEqual(result.matches[0].conflicts,[]);
  assert.deepEqual(result.matches[1].conflicts,["cash"]);
});

test("Border suggestions use the local generalised boundaries and are symmetric",async()=>{
  const {default:monthly}=await import('../find/compare.js');
  const geo=JSON.parse(readFileSync(new URL("../data/uk_pfa_boundaries.geojson",import.meta.url)));
  const graph=monthly.borders(geo);
  assert.equal(Object.keys(graph).length,45);
  assert.deepEqual(graph.dorset,["avon-and-somerset","devon-and-cornwall","hampshire","wiltshire"]);
  assert.deepEqual(graph.scotland,["cumbria","northumbria"]);
  assert.deepEqual(graph["city-of-london"],["metropolitan"]);
  for(const [a,list] of Object.entries(graph))for(const b of list){
    assert.notEqual(a,b);assert.ok(graph[b].includes(a));
  }
});
