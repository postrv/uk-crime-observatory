import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {DatabaseSync} from "node:sqlite";
import worker from "../src/index.js";
import {activeRegister,expireReviews} from "../src/active.js";

function setup(t){
  const db=new DatabaseSync(":memory:");
  for(const file of ["intake","appeals"])db.exec(readFileSync(new URL("../../"+file+".sql",import.meta.url),"utf8"));
  t.after(()=>db.close());
  const DB={prepare(sql){
    const stmt=db.prepare(sql);
    let args=[];
    return {bind(...values){args=values;return this},all(){return {results:stmt.all(...args)}},run(){return stmt.run(...args)}};
  }};
  const day=n=>new Date(Date.now()+n*86400000).toISOString().slice(0,10);
  function insert(id,checked,expires){
    const item={id,force:"dorset",nation:"England",place:"Test",category:"burglary",
      start:checked,end:checked,published:null,checked,expires,ref:"TEST-001",refType:"Police reference",
      url:"https://news.dorset.police.uk/news-article/test",tags:["phone"],summary:"Fictional test.",internalMarker:"skip"};
    db.prepare("INSERT INTO appeals_public(source_key,slug,checked,expires,state,document) VALUES(?,'dorset',?,?,'active',?)")
      .run(id.padStart(64,"0"),checked,expires,JSON.stringify([item]));
  }
  const ASSETS={fetch(request) {
    const path=new URL(request.url).pathname;
    assert.equal(path,"/data/dossiers_bundle.json");
    return new Response(readFileSync(new URL("../../../site"+path,import.meta.url)));
  }};
  const get=(path,options)=>worker.fetch(new Request("https://test.invalid"+path,options),{DB,ASSETS});
  return {db,DB,day,insert,get};
}
test("Download and API serve only current projections, never the fixture",async t=>{
  const {get,day,insert,db}=setup(t);
  insert("A101",day(-1),day(0));insert("A102",day(-2),day(-1));insert("A103",day(1),day(10));
  const r=await get("/v1/appeals"),etag=r.headers.get("etag");
  assert.equal(r.headers.get("cache-control"),"no-store");
  const doc=await r.json();
  assert.deepEqual(doc.items.map(x=>x.id),["A101"]);
  assert(!JSON.stringify(doc).includes("internalMarker"));
  assert.deepEqual(doc,await (await get("/data/appeals.json")).json());
  const ifSame={headers:{"If-None-Match":etag}};
  assert.equal((await get("/v1/appeals",ifSame)).status,304);
  const before=await (await get("/v1/appeal-sources")).json();
  assert.equal(before.forces.length,48);
  assert.equal(before.forces.find(f=>f.slug==="dorset").due_pages,1);
  db.exec("UPDATE appeals_public SET state='withdrawn',document=NULL,revision=revision+1");
  for(const path of ["/v1/appeals","/data/appeals.json"]){
    const current=await get(path,ifSame);
    assert.equal(current.status,200);
    assert.deepEqual((await current.json()).items,[]);
    assert.equal((await get(path+"?id=A101")).status,400);
    assert.equal((await get(path,{method:"POST"})).status,405);
  }
});
test("Expiry blocks access before cleanup, cleanup erases facts but retains the decision", async t=>{
  const {db,DB,insert}=setup(t);
  insert("A111","2026-12-27","2027-01-25");
  assert.equal((await activeRegister(DB,"2027-01-25")).data.items.length,1);
  assert.equal((await activeRegister(DB,"2027-01-26")).data.items.length,0);
  await expireReviews(DB,"2027-01-26");
  assert.equal(db.prepare("SELECT count(*) n FROM appeals_public WHERE state='expired' AND document IS NULL").get().n,1);
  assert.equal(db.prepare("SELECT count(*) n FROM appeals_history").get().n,2);
});
test("Database failure cannot fall through to static content",async t=>{
  const {get,db}=setup(t);
  db.exec("DROP TABLE appeals_public");
  const r=await get("/data/appeals.json");
  assert.equal(r.status,503);
  assert.equal(r.headers.get("cache-control"),"no-store");
});

test("A force dossier respects the active register even after the last page is withdrawn",async t=>{
  const {get,day,insert,db}=setup(t);
  insert("A201",day(-2),day(0));
  const path="/v1/dossier?force=dorset";
  const before=await get(path);
  assert.equal((await before.json()).active_appeals.count,1);
  db.exec("UPDATE appeals_public SET state='withdrawn',document=NULL,revision=revision+1");
  const after=await get(path,{headers:{"If-None-Match":before.headers.get("etag")}});
  assert.equal(after.status,200);
  assert.equal(after.headers.get("cache-control"),"no-store");
  assert.deepEqual((await after.json()).active_appeals,
    {source:"d1_active_register",count:0,checked:null,categories:[]});
});
