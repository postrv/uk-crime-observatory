const test=require("node:test"),assert=require("node:assert/strict");
const {draft,fixture}=require("./assist7.cjs");
test("Model can only discard vocabulary candidates and cannot invent evidence",()=>{
  const all=draft(fixture);
  assert.deepEqual(all.facts.map(x=>x.value),["laptop","phone","2026-12-01","TEST-071"]);
  const none=draft(fixture,x=>{assert(JSON.parse(x).every(t=>t.role==="property or method"));return []});
  assert.deepEqual(none.facts.map(x=>x.value),["2026-12-01","TEST-071"]);
  assert.throws(()=>draft(fixture,()=>[999]));
  assert.throws(()=>draft(fixture,()=>["phone"]));
  assert.throws(()=>draft("https://example.org"));
  for(const f of none.facts)assert.equal(fixture.slice(f.start,f.end),f.value);
});
test("Missing dates and reference stay missing",()=>{
  const d=draft("A phone was stolen. Reported on 2026-12-12.");
  assert.deepEqual(d.missing,["occurrence date","reference"]);
});
