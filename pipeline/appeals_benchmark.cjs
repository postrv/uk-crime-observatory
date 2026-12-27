/* Fixed retrospective test of fact retrieval over the reviewed register.
   All metadata stays outside rank(). See docs/APPEALS.md before using results. */
"use strict";
const assert=require("node:assert/strict");
const {readFileSync, writeFileSync}=require("node:fs");
const path=require("node:path");
const {createHash}=require("node:crypto");
const Appeals=require("../site/appeals.js");
const dir=path.join(__dirname,"../site/data");
const file=path.join(dir,"appeals-benchmark.json");

// The sources explicitly describe a belief in a connection. Avoid shared prose,
// report numbers, dates, labels identifying people or any geographic clues.
// Brief paraphrases exercise accented spelling, aliases and plain terms.
const groups=[
  [
    ["A109","Jewellery missing. Entry was forced."],
    ["A110","Jewelry and money after forced entry."],
  ], [
    ["A113","Jewellery taken from a house through an upstairs window."],
    ["A114","Through a window of a home. Watches and jewels."],
    ["A115","Home, window entry and jewellery."],
  ], [
    ["A146","A smashed window. Someone entered the house through a window and took jewellery boxes."],
    ["A147","A patio door forced open at a house. Rings and watches."],
  ]
];

const words=s=>s.toLowerCase().match(/[a-z]+/g)||[];
function rank(query, documents, semantic) {
  // Inputs are only paraphrased terms and de-identified property concepts.
  const q = new Set(semantic ? Appeals.suggest(query) : words(query));
  const docs = documents.map(tags => semantic ? tags : words(tags.join(" ")));
  const n = docs.length;
  const avg = docs.reduce((s,d)=>s+d.length,0)/n;
  const idf = new Map();
  for (const word of q) {
    const count=docs.filter(d=>d.includes(word)).length;
    idf.set(word, Math.log(1+(n-count+.5)/(count+.5)));
  }
  return docs.map(d=>{
    let score = 0;
    for (const word of q) {
      const tf=d.filter(v=>v===word).length;
      score+=idf.get(word)*tf*2.2/(tf+1.2*(.25+.75*d.length/avg));
    }
    return Math.round(score*1e8)/1e8;
  });
}

function credit(scores, siblings, k) {
  // Exact expected recovery over the uniformly ordered boundary tie.
  const best=Math.max(...scores.filter((_,i)=>siblings[i]));
  if (!(best>0)) return 0;
  const ahead=scores.filter(v=>v>best).length;
  const tied=scores.filter(v=>v===best).length;
  const trueTied=scores.filter((v,i)=>v===best && siblings[i]).length;
  let miss=1;
  for(let j=0; j<Math.min(tied,k-ahead); j++) {
    if (j>=tied-trueTied) return 1;
    miss*=(tied-trueTied-j)/(tied-j);
  }
  return 1-miss;
}

function benchmark() {
  const blob=readFileSync(path.join(dir,"appeals.json"));
  const data=JSON.parse(blob);
  const corpus=data.items.filter(x=>x.category==="burglary" && x.expires>=data.checked);
  const tests=[];
  for(const group of groups) {
    const ids=group.map(x=>x[0]);
    const rows=corpus.filter(d=>ids.includes(d.id));
    // When a source is withdrawn, remove its entire test group before
    // re-computing. A partial series must never silently become a negative.
    if (!rows.length) continue;
    assert.equal(rows.length, group.length);
    assert.equal(new Set(rows.map(r=>r.url)).size,1);
    for (const [id, query] of group) {
      const candidates=corpus.filter(d=>d.id!==id);
      const direct=candidates.map(c=>c.tags);
      const positive=candidates.map(c=>ids.includes(c.id));
      const test={id, group:tests.length, candidates:candidates.length};
      for(const semantic of [false,true]) {
        const scores=rank(query,direct,semantic);
        assert.deepEqual(rank(query,[...direct].reverse(),semantic).reverse(),scores);
        test[semantic?"concepts":"literal"]=[1,3,5].map(k=>credit(scores,positive,k));
      }
      tests.push(test);
    }
  }
  const fixed=x=>Number(x.toFixed(6));
  const evaluated=groups.filter(g=>tests.some(t=>t.id===g[0][0]));
  const rows=evaluated.map(g=>{
    const ids=g.map(x=>x[0]);
    const actual=tests.filter(t=>ids.includes(t.id));
    const row={entries:ids,queries:actual.length};
    for(const method of ["literal","concepts"]){
      row[method]=[0,1,2].map(i=>fixed(actual.reduce((s,t)=>s+t[method][i],0)/actual.length));
    }
    return row;
  });
  const result={
    schema:1, source_sha256:createHash("sha256").update(blob).digest("hex"),
    checked:data.checked,
    estimand:"Fraction of held-out descriptions retrieving another entry from the same police grouping in the first k positive-scoring entries, averaging over uniform ties.",
    scope:"Retrospective, hand-coded, same-article test. No dates, location, source references or shared prose enter ranking. Unknown pairs remain unlabelled.",
    limitation:"A force-stated belief may be mistaken. Small, selected and dependent groups cannot estimate real case linkage or prospective performance.",
    methods:["Literal token BM25","Controlled concept BM25"], k:[1,3,5],queries:tests.length,
    burglary_entries:corpus.length,groups:rows,
  };
  for(const method of ["literal","concepts"]){
    result[method]=[0,1,2].map(i=>tests.length?fixed(tests.reduce((s,t)=>s+t[method][i],0)/tests.length):null);
  }
  return result;
}

if (require.main===module) {
  const actual=JSON.stringify(benchmark(),null,2)+"\n";
  if (process.argv[2]==="--check") assert.equal(actual,readFileSync(file,"utf8"));
  else if (process.argv[2]==="--write") writeFileSync(file,actual);
  else throw Error("Specify --write or --check");
  console.log("Masked public group retrieval benchmark verified");
}
module.exports={benchmark,credit,rank};
