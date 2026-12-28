import {test} from "node:test";
import assert from "node:assert/strict";
import Editor from "../../pipeline/enrich8.cjs";

const item=(id,tags,page="one")=>({id,url:"https://example.police.uk/news/"+page,tags});
test("Inventory keeps page, incident, access and damage counts separate",()=>{
  const items=[
    item("A501",["window damage","home","cash"]),
    item("A502",["window entry","cash"]),
    item("A503",["rear entry","lock damage"],"two")
  ];
  const r=Editor.audit({items});
  assert.equal(r.pages,2);assert.equal(r.entries,3);
  assert.equal(r.pagesByTerm.cash,1);
  assert.equal(r.pagesByTerm.watches,0);
  assert.equal(r.coverage.damage.entries,2);
  assert.equal(r.coverage.access.entries,2);
  assert.equal(r.accessOrDamageEntries,3);
  assert.doesNotMatch(JSON.stringify(r),/A501|example\.police/);
  for(const value of [{items,stale:true},{items:[...items,items[0]]},{items:[item("A600",["unknown"])]},
    {items:[{...items[0],withdrawn:true}]}])assert.throws(()=>Editor.audit(value));
});

test("Positive overlap omits shared absences and keeps estimates undefined without positive labels",()=>{
  const pairs=[
    {key:"first",left:["window entry","watches"],right:["window damage","watches"]},
    {key:"second",left:["cash"],right:[]}
  ];
  const a=Editor.agreement(pairs);
  assert.equal(a.exact,0);
  assert.equal(a.byRole.property.positiveOverlap,0.5);
  assert.equal(a.byRole.access.positiveOverlap,0);
  assert.equal(a.byRole.damage.positiveOverlap,0);
  assert.equal(a.byRole.setting.positiveOverlap,null);
  assert.throws(()=>Editor.agreement([...pairs,pairs[0]]));
  assert.throws(()=>Editor.agreement([{key:"one",left:["wallet","wallet"],right:[]}]));
});

test("Sentence spans distinguish damage, uncertainty, negative statements and contextual objects",()=>{
  const text="A padlock was cut. The drill was left alone. They may have entered through a window. A van was seen nearby.";
  const result=Editor.suggest(text);
  assert.deepEqual(result.cues.map(t=>[t.tag,t.role,t.reason]),[
    ["lock damage","damage","check evidence"],["drill","property","negative wording"],
    ["window entry","access","uncertain or attempted"],["van","property","context or group"]
  ]);
  assert.equal(text.slice(result.cues[0].start,result.cues[0].end),"A padlock was cut.");
  assert.doesNotMatch(JSON.stringify(result),/padlock was cut|van was seen/);
  const cues=Editor.suggest("They used a drill. Cash was stolen from a safe. They took a phone.").cues;
  assert.deepEqual(cues.map(x=>[x.tag,x.reason]),[
    ["drill","check item role"],["cash","check evidence"],["safe","check item role"],["phone","check evidence"]
  ]);
});

test("Negated English and Welsh labels bypass the local model",()=>{
  const text="The phone was not stolen. No cash or jewellery was taken. Ni chafodd y gliniadur ei ddwyn.";
  const d=Editor.suggest(text,()=>{throw Error("Unexpected model invocation")});
  assert.equal(d.modelUsed,false);
  assert.equal(d.cues.length,4);
  assert.ok(d.cues.every(x=>x.reason==="negative wording"));
});

test("Optional selection can withhold only eligible local evidence, never add new facts",()=>{
  const text="A window was broken. A camera was stolen. No phone was taken.";
  const result=Editor.suggest(text,raw=>{
    const candidates=JSON.parse(raw);
    assert.deepEqual(candidates.map(v=>v.value),["window damage","camera"]);
    return [2];
  });
  assert.deepEqual(result.cues.map(x=>x.reason),["model withheld","check evidence","negative wording"]);
  for(const selection of [[3],[0],["1"],{},[1.2]])assert.throws(()=>Editor.suggest(text,()=>selection));
  for(const raw of ["", "Info at https://example.invalid", "Call 123456", "Test Street", "a".repeat(701)])
    assert.throws(()=>Editor.suggest(raw));
});
