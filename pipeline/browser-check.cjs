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
  const tabs=["map","outcomes","health","foi","accountability","architecture"];
  for(const t of tabs){
    await p.click("#tab-btn-"+t);
    assert(await p.isVisible("#panel-"+t));
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1),width+"px | "+t);
  }
  await p.click("#tab-btn-map");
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
  assert.deepEqual(errors,[]);
  console.log(width+"px passed map, code, navigation, six snapshots, complete and missing local feed");
  await p.close();
}
(async()=>{
  const browser=await chromium.launch({channel:process.env.OBS_BROWSER||"chrome"});
  try{for(const width of [1440,390,320])await verify(browser,width);}
  finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
