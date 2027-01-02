// Run against the static preview or local Wrangler. Uses only local fixtures.
const {chromium} = require("playwright");
const assert = require("node:assert/strict");
const base = process.env.OBS_URL || "http://127.0.0.1:8794/";
const groups = require("../site/data/all_crime_bundle.json");
const raw = require("../site/data/all_crime_outcomes.json");

async function verify(browser,width){
  const p=await browser.newPage({viewport:{width,height:900}});
  const errors=[];
  p.on("pageerror",e=>errors.push(e.message));
  p.setDefaultTimeout(7000);
  const select=(id,value)=>p.selectOption("#"+id,value);
  const text=()=>p.innerText("#map-force-drawer");
  let uploadFailed=false;
  // Intercept all off-site calls. Feed format mirrors the official API.
  await p.route("**/*",async r=>{
    const u=new URL(r.request().url());
    if(u.origin===new URL(base).origin)return r.continue();
    if(u.host==="api.postcodes.io")return r.fulfill({json:{status:200,result:{
      postcode:"LS1 5DL",latitude:53.795378,longitude:-1.545118}}});
    if(u.host==="data.police.uk"){
      if(u.pathname.includes("locate-neighbourhood"))return r.fulfill({json:{force:"west-yorkshire",neighbourhood:"TEST"}});
      const month=u.searchParams.get("date");
      if(uploadFailed&&month==="2026-10")return r.fulfill({status:400,json:{error:"no data"}});
      const row={id:Number(month.replace("-","")),category:"shoplifting",month,
        location:{latitude:"53.7952",longitude:"-1.5451",street:{id:400,name:"On or near sample street"}},outcome_status:null};
      return r.fulfill({json:[row]});
    }
    if(u.host==="tile.openstreetmap.org")return r.fulfill({status:200,contentType:"image/svg+xml",body:'<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"/>'});
    return r.abort();
  });
  await p.goto(base);
  await p.waitForSelector("#quarters .quarter");
  assert.match(await text(),/5,152,584/);
  assert.equal(await p.locator("#screen-results tr").count(),5);
  assert.equal(await p.locator("#screen-results tr").filter({hasText:"Same direction both years"}).count(),3);
  assert.match(await text(),/221,467/);
  assert.equal(await p.locator("#quarters .in-year").count(),4);
  assert.match(await p.innerText("#map-key"),/14.3%/);
  const tabs=["map","outcomes","evaluation","health","foi","accountability","interventions","architecture"];
  for(const t of tabs){
    await p.click("#tab-btn-"+t);
    assert(await p.isVisible("#panel-"+t));
    if(t==="evaluation"){
      await p.waitForSelector("#ev-group");
      assert.match(await p.innerText("#ev-summary"),/1,100/);
      assert.equal(await p.locator("#ev-summary .ev-rail").count(),5);
      await select("ev-method","seasonal");
      assert.match(await p.innerText("#ev-summary"),/-2.99 pp/);
      await select("ev-budget","5");
      await select("ev-group","by_area/leeds_centre");
      assert.match(await p.innerText("#ev-summary"),/interval unavailable/);
      if(width===1440){
        const choices=await p.locator("#ev-group option").evaluateAll(nodes=>nodes.map(o=>o.value));
        assert(choices.length>=40);
        for(const id of choices){
          await select("ev-group",id);
          assert.doesNotMatch(await p.innerText("#ev-summary"),/undefined|NaN|Infinity/);
          assert.equal(await p.locator("#ev-summary .ev-rail").count(),5);
        }
      }
      await p.click("#ev-btn-future");
      for(const id of ["0","1","2"]){
        await select("ev-study",id);
        assert.equal(await p.locator("#ev-years tr").count(),4);
        assert.doesNotMatch(await p.innerText("#ev-page-future"),/undefined|NaN|Infinity/);
        if(id==="1") assert.match(await p.innerText("#ev-study-details"),/cannot flag/);
      }
      await p.click("#ev-btn-pilot");
      assert.equal(await p.locator("#ev-page-pilot [href*='observatory-analyst-kit.zip']").count(),1);
      assert.equal(await p.locator("#panel-evaluation input[type=file]").count(),0);
      await p.click("#ev-btn-sources");
      assert.equal(await p.locator("#ev-page-sources tbody tr").count(),12);
      await p.click("#ev-btn-benchmark");
      await p.emulateMedia({media:"print"});
      assert(!await p.isVisible("#ev-print"));
      assert(await p.isVisible("#ev-print-title"));
      await p.emulateMedia({media:"screen"});
    }
    if(t==="interventions"){
      await p.waitForSelector("#causal-svg-wrap svg");
      await p.waitForSelector("#val-dca-svg-wrap svg");
      assert.match(await p.innerText("#causal-verdict-badge"),/Null/i);
      if(width>1000){
        const register = require("../site/data/intervention_register.json").interventions;
        const choices = await p.locator("#int-causal-select option").evaluateAll(options => options.map(o => o.value));
        assert.deepEqual(choices.sort(), register.map(item => item.id).sort());
        for (const item of register.filter(entry => entry.public_data_eligible)) {
          await select("int-causal-select",item.id);
          assert.equal(await p.inputValue("#int-causal-select"),item.id);
          assert(await p.isVisible("#causal-svg-wrap svg"),item.id);
          assert((await p.innerText("#causal-verdict-badge")).trim(),item.id);
        }
        await select("int-causal-select","INT-COHORT-LARGE-SITES");
        await p.waitForSelector("#causal-svg-wrap svg");
        assert.match(await p.innerText("#causal-scorecard-wrap"),/Joint Pre-Trend Sup-t/i);
        await select("int-causal-select","INT-2024-SDS40");
        await p.waitForSelector("#causal-svg-wrap svg");
        assert.match(await p.innerText("#causal-scorecard-wrap"),/Level Shift/i);
        await select("int-causal-select","INT-OFFLINE-CUSTODY");
        await p.waitForSelector("#offline-custody-card");
        assert(await p.isDisabled("#int-causal-panel"));
        assert.match(await p.innerText("#offline-custody-card"),/Article 10/i);
        await select("int-causal-select","INT-2023-WETHERSFIELD");
        await p.waitForSelector("#causal-svg-wrap svg");
        const nbBefore=await p.innerText("#val-sim-nb-rec");
        const minsBefore=await p.innerText("#val-sim-mins-rec");
        await p.$eval("#val-sim-threshold", el => { el.value = "0.2"; el.dispatchEvent(new Event("input", { bubbles: true })); });
        await p.$eval("#val-sim-minutes", el => { el.value = "60"; el.dispatchEvent(new Event("input", { bubbles: true })); });
        assert.notEqual(await p.innerText("#val-sim-nb-rec"),nbBefore);
        assert.notEqual(await p.innerText("#val-sim-mins-rec"),minsBefore);
      }
    }
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1),width+"px | "+t);
  }
  await p.click("#tab-btn-map");
  await p.waitForSelector("#force-hist-details");
  await select("map-force-jump","Cheshire");
  await select("map-offence","shoplifting");
  assert.match(await text(),/36.7%/);
  if(width>1000){
    for(const year of Object.keys(groups.periods)){
      for(const t of groups.taxonomy){
        await select("map-period",year);
        await select("map-offence",t.id);
        const record=raw.periods[year][t.name].Cheshire;
        const expected=record[0].toLocaleString("en-GB");
        assert.equal(await p.innerText(".measure-pair strong:first-of-type >> nth=0"),expected,year+" "+t.name);
        assert.equal(await p.locator(".split-row").count(),7);
      }
    }
  }
  await select("map-offence","all_recorded_crime");
  await select("map-period","March 2026");
  await select("map-metric","pending");
  const counts=raw.periods["March 2026"]["All recorded crime (excl. fraud)"].Cheshire;
  assert.equal(await p.innerText(".measure-pair>div+div strong"),(100*counts[1]/counts[0]).toFixed(1)+"%");
  await select("map-metric","rate_per_100k");
  const rate=Number((1e5*counts[0]/groups.force_profiles.Cheshire.pop).toFixed(1)).toLocaleString("en-GB");
  assert.equal(await p.innerText(".measure-pair>div+div strong"),rate);
  await select("map-metric","charge");
  await select("map-period","June 2026");
  await p.fill("#code-query","46");
  await p.waitForSelector("#code-results button");
  await p.press("#code-query","Enter");
  assert.match(await text(),/Shoplifting/i);
  assert.match(await text(),/36.7%/);
  assert.match(p.url(),/code=46/);
  await p.reload();
  await p.waitForSelector("#code-note button");
  assert.match(await text(),/36.7%/);
  await p.click("#code-note button");
  await p.click("#btn-drawer-open-outcomes");
  assert.equal(await p.inputValue("#sel-offence"),"shoplifting");
  assert.equal(await p.inputValue("#sel-force"),"Cheshire");
  await select("sel-offence","homicide");
  await select("sel-metric","victim_attrition");
  await select("sel-view","shrunken");
  assert.match(await p.innerText("#funnel-title"),/withheld/);
  await p.click("#tab-btn-map");
  await p.click("#btn-mode-interrogate");
  const demos=await p.locator("[data-fixture]").evaluateAll(bs=>bs.map(b=>b.dataset.fixture));
  assert.equal(demos.length,6);
  for(const fx of demos){
    await p.click('[data-fixture="'+fx+'"]');
    await p.waitForFunction(()=>document.querySelector("#map-progress").hidden);
    if(fx.includes("manchester_piccadilly")){
      assert.match(await text(),/Coverage unavailable/i);
      assert(!await p.isVisible("#interrogate-dossier"));
    }else{
      assert.match(await text(),/Saved example/i);
      assert(await p.isVisible("#interrogate-dossier"));
      assert(await p.isVisible("#review-date"));
      if (fx.includes("birmingham")) {
        assert.match(await p.innerText("#pattern-review"),/262\.23/);
        await select("review-date","2026-07");
        assert.match(await p.innerText("#pattern-review"),/too little information/);
      }
      assert(!/undefined|NaN|Infinity/.test(await p.innerText("#interrogate-dossier")),fx);
    }
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1),width+" "+fx);
  }
  await p.fill("#int-postcode","LS1 5DL");
  await select("int-category","shoplifting");
  await select("int-month","2026-10");
  for(const missing of [false,true]){
    uploadFailed=missing;
    await p.click("#btn-int-go");
    await p.waitForFunction(()=>document.querySelector("#map-progress").hidden);
    assert.match(await text(),missing?/5 incidents/:/6 incidents/);
    assert.match(await text(),missing?/5 of 6 months/:/6 of 6 months/);
    assert.match(await p.innerText("#interrogate-dossier"),/unknown status/i);
  }
  // Only the chosen feed enters the extended history. Keep the failed last
  // month as a gap in both zones and in the machine-readable brief.
  await p.click("#review-extend");
  await p.waitForFunction(()=>document.querySelector("#review-extend").textContent==="Back to original period",
    null,{timeout:14000});
  await select("review-date","2026-04");
  assert.match(await p.innerText("#pattern-review"),/23 of 24 available/);
  assert.match(await p.innerText("#pattern-review"),/too little information/);
  const download=async id=>{
    const waiting=p.waitForEvent("download");
    await p.click("#"+id);
    const dl=await waiting;
    const data=require("node:fs").readFileSync(await dl.path(),"utf8");
    await dl.delete();
    return data;
  };
  const brief=await download("review-brief");
  assert.match(brief,/2026-04 excluded/);
  assert.doesNotMatch(brief,/LS1|53\.795|sample street|1\.545/i);
  const csv=await download("review-csv");
  assert.match(csv,/2026-04,1,0,1/);
  assert.match(csv,/2026-10,,,0/);
  p.once("dialog",d=>d.accept());
  const payload=JSON.parse(await download("btn-dos-json"));
  assert.equal(payload.query.months.length,6);
  assert.equal(payload.pattern_review.series.length,24);
  assert.equal(payload.pattern_review.study.seasonal.n,5);
  assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await p.click("#review-extend");
  assert.match(await p.innerText("#pattern-review"),/5 of 6 available/);
  assert.equal(await p.inputValue("#review-date"),"");
  assert(await p.isVisible("#review-extend-36"));
  if(width>1000){
    await p.click("#review-extend-36");
    await p.waitForFunction(()=>document.querySelector("#review-extend-36").textContent==="Back to original period",
      null,{timeout:18000});
    assert.match(await p.innerText("#pattern-review"),/35 of 36 available/);
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    await p.click("#review-extend-36");
    assert.match(await p.innerText("#pattern-review"),/5 of 6 available/);
  }
  assert.deepEqual(errors,[]);
  console.log(width+"px passed map, code, navigation, evaluation and print, causal & validation lab, 14yr sparkline, six snapshots, 24m/36m local feed, event study and exports");
  await p.close();
}
(async()=>{
  const browser=await chromium.launch({channel:process.env.OBS_BROWSER||"chrome"});
  try{for(const width of (process.env.OBS_WIDTHS||"1440,390,320").split(",").map(Number))await verify(browser,width);}
  finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
