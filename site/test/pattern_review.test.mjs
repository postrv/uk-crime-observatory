import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import engine from "../interrogate_engine.js";
import recurrence from "../recurrence.js";
import eventStudy from "../event_study.js";
import area from "../area_coverage.js";
import review from "../pattern_review.js";

const data = name => JSON.parse(readFileSync(new URL("../data/"+name, import.meta.url)));
const months = engine.generateMonthRange("2026-10", 24);
const query = { months, category:"burglary", target_month:"2026-10", radius_km:0.5, lat:53.795378, lng:-1.545118 };
const health = data("health_bundle.json");
const boundaries = data("uk_pfa_boundaries.geojson");
const coverage = area.check({query,boundaries,health,engine});
function row(month, north=0, extra={}) {
  return {month, category:query.category, lat:query.lat+north, lng:query.lng, location_type:"Force",
    street_id:40350932, persistent_id:"NEVER-PUBLISH", ...extra};
}
function prepare(incidents, extra={}) {
  return review.prepare({query, incidents, engine, recurrence, coverage, succeeded:months, source:"Test",
    audit:health.police_uk.checked_at, captured:"2026-10-01", ...extra});
}
test("a gap, an observed empty month, transport and invalid locations stay distinct",()=>{
  const r = prepare([row(months[0]),row(months[0],.003),row(months[0],0,{location_type:"BTP"}),
    row(months[1]),row(months[2]),row(months[4],0,{lng:null}),row(months[5],.02),
    row(months[6],0,{category:"other-crime"})],{
      coverage:{...coverage,included:months.filter(m=>m!==months[2])},succeeded:months.filter(m=>m!==months[1])
    });
  assert.equal(r.transport,1);
  assert.deepEqual(r.series.slice(0,7).map(m=>[m.focus,m.comparison]),
    [[1,1],[null,null],[null,null],[0,0],[null,null],[null,null],[0,0]]);
  assert.deepEqual(r.missing,months.slice(1,3));
  const lines = review.csv(r).trim().split("\r\n");
  assert.equal(lines.length,25);
  assert.equal(lines[2],months[1]+",,,");
  assert.equal(lines[4],months[3]+",0,0,");
  assert.match(review.brief(r),/invalid or out-of-area/);
});
test("aggregate exports retain matched months and gaps and omit search and record identifiers",()=>{
  const incidents = [];
  for (const m of months) for(let i=0;i<30;i++) incidents.push(row(m,i%3?.003:0,{
    street_id:40350932+i%6, persistent_id:"NEVER-PUBLISH"+i, street_name:"Private test street"
  }));
  const r=prepare(incidents);
  r.study=eventStudy.analyse({series:r.series,eventMonth:"2026-04"});
  assert.equal(r.study.seasonal.n,6);
  assert.equal(r.study.seasonal.ratio,1);
  assert.equal(r.recurrence.used,720);
  assert.equal(review.csv(r).trim().split("\r\n")[18],"2026-04,10,20,1");
  const md=review.brief(r);
  assert.match(md,/2025-05 → 2026-05/);
  assert.match(md,/common offender/);
  assert.doesNotMatch([md,review.csv(r),JSON.stringify(r)].join(" "), /40350932|NEVER-PUBLISH|Private test street|53\.795|1\.545|undefined|NaN|Infinity/);
});
test("area gaps mask every local analysis, including monthly ratio and outcomes",()=>{
  const d=engine.buildStatisticalDossier({
    query:{...query,lat:53.3042,lng:-1.2002,radiusKm:1,targetMonth:months.at(-1),months:months.slice(-6)},
    boundariesGeoJson:boundaries,healthBundle:health,areaCheck:input=>area.check({...input,engine}),
    targetIncidents:months.map(m=>row(m,0,{lat:53.3042,lng:-1.2002})),
  });
  assert.deepEqual(d.coverage.excluded_months,["2026-10"]);
  assert.equal(d.coverage.target_available,false);
  assert.equal(d.data_health_gate.allow_zero_crime_interpretation,false);
  assert.equal(d.spatial.n_total,5);
  assert.equal(d.temporal.irr,null);
  assert.equal(d.outcomes.summary.n,5);
  assert.match(d.data_health_gate.summary_message,/Nottinghamshire/);
  assert.match(engine.dossierToMarkdown(d),/2026-10/);
});
test("the engine retains more than one year of recording cohorts",()=>{
  const o=engine.analyzeOutcomes(months.map(m=>row(m)),null,null,{referenceMonth:"2026-10"});
  assert.equal(o.summary.n,24);
  assert.equal(o.survival_curve.points.length,24);
});


test("archive coverage excludes flagged partial uploads and preserves the current matrix on overlap",()=>{
  const history=data("historical_summary.json");
  const pm=history.police_uk_monthly;
  const augmented=review.buildExtendedHealth(health,history,engine);
  const row=augmented.police_uk.force_rows.find(f=>f.id==="dyfed-powys");
  const query=engine.generateMonthRange("2026-10",36);
  const gate=engine.checkDataHealthGate(row.id,"2026-10",augmented,{months:query});
  assert.deepEqual(gate.unaudited_months_in_window,["2024-02","2024-03","2024-04"]);
  assert.equal(row.by_month["2024-01"].s,"available");
  for (const f of augmented.police_uk.force_rows) {
    const daily=health.police_uk.force_rows.find(x=>x.id===f.id);
    for(const m of health.police_uk.months)assert.deepEqual(f.by_month[m],daily.by_month[m]);
  }
  assert.equal(pm.coverage.forces.length,45);
  for(const f of pm.coverage.forces){
    assert.equal(f.present_months+f.missing_months_count,108);
    assert.equal(pm.forces_all_crime[f.name].filter(x=>x!=null).length,f.present_months);
  }
});
