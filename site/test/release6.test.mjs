import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import charts from '../reading.js';
import monthly from '../find/compare.js';
import engine from '../interrogate_engine.js';

test('Explain all recorded and assigned shares from the original release integers, respecting disclosure and source checks',()=>{
  const dataset=JSON.parse(readFileSync(new URL('../data/all_crime_outcomes.json',import.meta.url)));
  let tested=0, withheld=0;
  for(const [period,groups] of Object.entries(dataset.periods)){
    for(const [offence,forces] of Object.entries(groups)){
      for(const [area,r] of Object.entries(forces)){
        const raw={n:r[0],counts:[2,3,4,5,6,7,1].map(i=>r[i]),ok:!r.at(-1).startsWith('Negative')};
        for(const [i,metric] of ['charge','oocd','victim_attrition','evidential_suspect_id','no_suspect','other','pending'].entries()){
          const c=raw.counts[i];
          const result=charts.facts({area,period,offence,raw,metric,i,value:100*c/raw.n});
          assert.ok(result.selection.includes(area)&&result.selection.includes(period));
          assert.doesNotMatch(JSON.stringify(result),/undefined|NaN|Infinity/);
          if(raw.n<20||!raw.ok){
            assert.ok(result.headline.includes('withheld'));withheld++;
          }else{
            assert.ok(result.headline.includes(c.toLocaleString('en-GB')));
            assert.ok(result.headline.includes((100*c/raw.n).toFixed(1)+'%'));
            if(i!==6&&raw.n>r[1])assert.ok(result.basis.includes((100*c/(raw.n-r[1])).toFixed(1)+'%'));
          }
          tested++;
        }
      }
    }
  }
  assert.equal(tested,4*43*28*7);assert.ok(withheld>0);
});
test('Local question routing declines unsupported tasks and flags causal questions',()=>{
  assert.equal(charts.intent("What if we exclude pending cases?"),"basis");
  assert.equal(charts.intent("What caused the change?"),"limits");
  assert.equal(charts.intent("Who did this?"),"limits");
  assert.equal(charts.intent("What is my address?"),null);
});
test('Local comparison uses calendar periods and exact categories, withholds a possible own month, preserves ties and CSV positions',()=>{
  const q={start:"2026-01-30",end:"2026-02-01",category:"burglary",days:31,district:"A",street:" BAKER "};
  const rows=[["2025-12","A","burglary","Baker Rd",[4,5]],["2026-01","A","burglary","Baker Rd",[22]],
   ["2026-02","A","burglary","Baker Rd",[1,2]],["2026-03","A","burglary","Baker St",[7]],
   ["2025-12","B","burglary","Baker Rd",[4]],["2026-03","A","shoplifting","Baker St",[5]]];
  const coverage=Object.fromEntries(monthly.bounds(q).map(m=>[m,{total:100}]));
  const compared=monthly.compare(rows,q,coverage);
  assert.equal(compared.all,6);assert.equal(compared.held,3);
  assert.deepEqual(compared.groups.map(x=>x.gap),[1,1]);
  assert.deepEqual(compared.groups.map(x=>x.lines),[[4,5],[7]]);
  delete coverage["2025-12"];
  assert.deepEqual(monthly.compare(rows,q,coverage).missing,["2025-12"]);
  assert.throws(()=>monthly.bounds({...q,start:"2025-02-29"}));
  assert.throws(()=>monthly.bounds({...q,days:0}));
});
test('Proximity refuses missing coordinates, excludes self by public ID and avoids spurious top five stability',()=>{
  const anchor={lat:51,lng:-2,id:null,persistent_id:"a".repeat(64),month:'2026-01',category:'burglary'};
  const second={...anchor,persistent_id:"b".repeat(64)};
  const mixed={...anchor,category:'shoplifting',persistent_id:"c".repeat(64)};
  const rank=engine.analyzeProximityAndSensitivity;
  assert.ok(rank({...anchor,lat:null,lng:null},[second]).error);
  const out=rank(anchor,[{...anchor},second,mixed]);
  assert.equal(out.n_candidates,1);
  assert.equal(out.stability_summary.informative,false);
  assert.equal(out.top_neighbours[0].top5_stability_pct,null);
  assert.equal(out.stability_summary.full_agreement_top5_count,0);
});
