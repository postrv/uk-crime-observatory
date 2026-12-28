import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import Finder from "../find/detect.js";
import A from "../appeals.js";
import M from "../find/compare.js";
const json=path=>JSON.parse(readFileSync(new URL(path,import.meta.url),"utf8"));

test("Precomputed neighbouring areas reproduce the supplied geometry",()=>{
  assert.deepEqual(json("../data/find-borders.json"),M.borders(json("../data/uk_pfa_boundaries.geojson")));
});

test("Controlled terms, including held details, never leak free text",()=>{
  const x=Finder.detect("PRIVATE-ZX-512. They may have taken my phone. They cut a padlock and stole a drill.");
  assert.deepEqual(x.auto.sort(),["drill","lock damage"]);
  assert.deepEqual(x.review,["phone"]);
  assert.deepEqual(x.info,["cut padlock"]);
  assert.ok(!JSON.stringify(x).includes("PRIVATE"));
});

test("Distinct entry and damage evidence, negatives, things left alone and uncertainty",()=>{
  const cases=[
    ["They came in through a rear window",["window entry","rear entry"]],
    ["They smashed my back window",["window damage"]],
    ["They couldn’t enter through the window",[]],
    ["I think they entered via the roof",[]],
    ["They saw us through the window",[]],
    ["Via the unlocked back door",["rear entry","rear door"]],
    ["We found a flat tyre, please watch the CCTV",[]],
    ["Neither my watch nor my phone is missing.",[]],
    ["My tablet and phone are safe.",[]],
    ["Not stolen:\n- cash\n- phone\n- watches",[]],
    ["My laptop was stolen and they left my wallet behind.",["laptop"]],
    ["They forced open a safe",["safe"]],
    ["They entered through an open window without breaking it",["window entry"]],
    ["They used a drill to get inside. No forced entry.",[]],
    ["The lock was drilled and a watch was stolen.",["lock damage","watches"]],
    ["The side door was prised open.",["side door","forced entry"]]
  ];
  for(const [text,expected] of cases)assert.deepEqual(Finder.detect(text).auto.sort(),expected.sort(),text);
  assert.deepEqual(Finder.detect("Possibly stolen: cash, a watch and phone").review.sort(),["cash","phone","watches"]);
});

test("Explicit choices survive typing, conflicting facts need review and saved auto tags keep provenance",()=>{
  const s=Finder.selections();
  s.change("phone",true,false);s.change("gold",true,true);s.change("laptop",false,true);
  const q=s.resolve("A laptop, phone, a watch and a necklace");
  assert.deepEqual([...q.chosen].sort(),["gold","jewellery","watches"]);assert.deepEqual([...q.absent],["laptop"]);
  assert.deepEqual([...s.resolve("").chosen],["gold"]);
  s.change("watches",true,true);
  for(const phrase of ["My watch is still there","My watch was safe","My watch was left alone", "Unsure if my watch is missing"]){
    assert.ok(s.resolve(phrase).review.includes("watches"),phrase);
    assert.ok(!s.resolve(phrase).chosen.has("watches"));
    s.resolve("My watch is missing");s.change("watches",true,true);
  }
  s.restoreDraft(["watches"]);
  assert.ok(!s.resolve("").manual.has("watches"));
  assert.ok(s.resolve("").chosen.has("watches"));
  s.reset();assert.equal(s.resolve("").chosen.size,0);
  assert.deepEqual([...s.resolve("Phone").chosen],["phone"]);
});

test("All 84 development cases remain regression checks, not estimates of general accuracy",()=>{
  for(const file of ["finder8_cases","finder8_holdout"]){
    for(const {text,expected} of json("../../pipeline/"+file+".json")){
      assert.deepEqual(Finder.detect(text).auto.sort(),expected.sort(),text);
    }
  }
});

const q={ranking:"reviewed",force:"dorset",category:"burglary",start:"2026-12-15",end:"2026-12-15",
  days:90,tags:["cash","jewellery","watches","window entry","rear entry","lock damage"]};
const row=(id,tags,source=id)=>({id,force:q.force,category:q.category,place:"Fictional",tags,
  start:"2026-12-01",end:"2026-12-01",ref:id,refType:"Example",url:"https://example.police.uk/news/"+source,
  checked:"2026-12-23",expires:"2027-01-10"});
const pick=(items,fields={})=>A.search({items},{...q,...fields},"2026-12-24").matches;
test("Two common terms and three access tags alone never qualify for primary results",()=>{
  const rows=[row("a",["cash","jewellery"]),row("b",["window entry","lock damage","rear entry"])];
  assert.equal(pick(rows).length,2);
  assert.equal(pick(rows,{strict:true}).length,0);
});
test("Grouped bulletins cannot fabricate evidence or conceal a qualifying incident",()=>{
  const rows=[row("a",["cash"],"A"),row("b",["watches","window entry"],"A"),row("c",["cash"],"B"),row("d",["window entry"],"B")];
  const main=pick(rows).filter(m=>m.priority);
  assert.deepEqual(main.map(x=>x.id),pick(rows,{strict:true}).map(x=>x.id));
  assert.deepEqual(main.map(x=>x.id),["b"]);assert.deepEqual(main[0].shared,["watches","window entry"]);
  assert.equal(pick(rows,{confirmed:["cash"],strict:true}).length,0);
  assert.equal(pick(rows,{confirmed:["cash"]})[0].id,"a");
});
test("User-confirmed facts rank first within limited evidence and conflicts disqualify",()=>{
  const rows=[row("a",["watches","window entry","van"]),row("b",["cash"]),row("c",["lock damage"])];
  const result=pick(rows,{confirmed:["cash"],absent:["van"]});
  assert.deepEqual(result.map(x=>x.id),["b","c","a"]);
  assert.equal(result.filter(m=>m.priority).length,0);
});
