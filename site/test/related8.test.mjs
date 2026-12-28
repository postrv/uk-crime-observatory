import {test} from "node:test";
import assert from "node:assert/strict";
import A from "../appeals.js";
import R from "../find/related.js";
import M from "../find/compare.js";
const day="2026-12-28",q={force:"fictional",category:"burglary",start:"2026-12-22",end:"2026-12-22",
  tags:["home","watches","medals"],absent:[],confirmed:[],days:90,ranking:"reviewed"};
const item=(id,start,tags,props={})=>({id,category:q.category,force:q.force,ref:id,refType:"Test",url:"https://example.police.uk/news/"+id,
  start,end:start,checked:day,expires:"2027-01-21",tags:["home",...tags],...props});
const rows=[item("a","2026-10-01",["watches"]),item("b","2026-09-23",["watches"]),
  item("c","2025-12-14",["watches","medals"],{ref:"00000000001",refType:"Occurrence number"}),item("d","2026-11-01",["jewellery"]),item("e","2026-12-01",["jewellery"],{ref:"a"})];
const ids=list=>list.map(r=>r.id);
test("Historical comparisons keep the 90-day endpoint inclusive and remain outside current matches",()=>{
  const data={items:rows};
  assert.deepEqual(ids(A.search(data,q,day).matches),["a","b"]);
  assert.deepEqual(ids(R.compare(data,q,day).past),["c"]);
  assert.deepEqual(ids(R.compare(data,q,day).similar),["d"]);
  const expanded={...q,days:400};
  assert.deepEqual(ids(A.search(data,expanded,day).matches),["c","a","b"]);
  assert.ok(M.bounds(expanded).includes("2025-12"));
  assert.equal(R.compare(data,expanded,day).past.length,0);
  assert.equal(A.search(data,{...expanded,strict:true},day).matches.length,0);
});
test("No contextual leakage from held groups, expired or contradictory facts, settings, or off-scope records",()=>{
  const data={items:[...rows,item("f",q.start,["watches"],{ref:"00000000001",refType:"Occurrence number"}),item("g",q.end,[],{ref:"d"}),
    item("h","2026-09-02",["watches"],{expires:"2026-12-26",checked:"2026-12-03"}),
    item("i","2026-10-03",["gold"],{withdrawn:true}),item("j","2026-11-01",["jewellery"],{force:"different"}),
    item("k","2026-10-03",["gold"],{tags:["shop","gold"]}),item("l","2026-11-01",["jewellery","cash"])]};
  assert.deepEqual(R.compare(data,{...q,absent:["cash"]},day),{past:[],similar:[]});
  assert.deepEqual(R.compare({items:rows,stale:true},q,day),{past:[],similar:[]});
  assert.deepEqual(R.compare(data,{...q,strict:true},day),{past:[],similar:[]});
});
test("No pooling between homes in a single publication",()=>{
  const data={items:[item("one","2026-11-02",["watches"]),item("two","2026-11-09",["cash","safe"],{ref:"one"})]};
  const r=A.search(data,{...q,tags:["watches","safe"]},day);
  assert.equal(r.matches.length,1);assert.equal(r.matches[0].others.length,1);
  assert.ok([r.matches[0],...r.matches[0].others].every(x=>x.dimensions===1&&!x.priority));
});
