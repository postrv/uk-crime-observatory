// Read-only public page checks using Playwright and Chrome. All input is fictional.
const assert=require('node:assert/strict');
const {chromium}=require('playwright');
const base=new URL(process.argv[2]||'http://127.0.0.1:8794/');
const {join}=require('node:path');
const fs=require('node:fs');
const run=async(browser,width)=>{
  const ctx=await browser.newContext({viewport:{width,height:970},acceptDownloads:true});
  const p=await ctx.newPage();
  p.setDefaultTimeout(15000);
  const errors=[],requests=[];
  p.on("pageerror",err=>errors.push(err.message));
  p.on("request",r=>requests.push([r.method(),r.url()]));
  const fit=async()=>assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"Viewport overflow");
  const shot=async name=>{if(process.env.OBS_SCREEN_DIR)await p.screenshot({path:join(process.env.OBS_SCREEN_DIR,name+width+".jpg"),quality:72})};
  const includes=async(sel,needle)=>assert.ok((await p.innerText(sel)).includes(needle),sel+" missing "+needle);
  const click=async id=>p.locator(id).first().click();
  try{
    await p.goto(new URL("find/",base).href);
    await p.waitForSelector("#example");
    await fit();await shot("start");
    await click("#example");await p.waitForSelector(".entry");
    await includes("#results","Poole");await includes("#results","pressure washer");
    await click(".entry input");await p.waitForSelector("#note");
    assert.match(await p.inputValue("#note"),/EXAMPLE ONLY/);
    await p.fill("#story","A pressure washer was taken after a window was smashed. PRIVATE-DEMO-777");
    assert.ok(await p.isHidden("#handoff"));assert.equal(await p.inputValue("#note"),"");
    await p.locator('#suggestions input[value="pressure washer"]').check();
    await click("#search");await click(".entry input");await fit();
    const note=await p.inputValue("#note");
    assert.match(note,/news.dorset.police.uk/);assert.ok(!note.includes("PRIVATE-DEMO"));
    const exported=p.waitForEvent('download');await click('#save');
    assert.equal(fs.readFileSync(await (await exported).path(),'utf8'),note);
    await click("#remember");
    const calendar=p.waitForEvent("download");await click("#calendar");
    const ics=fs.readFileSync(await (await calendar).path(),"utf8");
    assert.match(ics,/RRULE:FREQ=MONTHLY/);assert.doesNotMatch(ics,/pressure|dorset|20261212|PRIVATE-DEMO/i);
    assert.doesNotMatch(await p.evaluate(()=>JSON.stringify(localStorage)),/PRIVATE-DEMO/);
    await p.reload();await p.waitForSelector(".entry");
    await includes("#returning","reapplied");await fit();await shot("matches");
    await p.fill("#start","2026-09-15");await p.fill("#end","2026-09-15");
    await click("#load");await p.waitForSelector("#district");
    await p.selectOption("#district","Bournemouth, Christchurch and Poole");
    await click("#search");await includes("#results","withheld");await fit();
    await click("#clear");assert.equal(await p.inputValue("#story"),"");assert.equal(await p.inputValue("#note"),"");
    assert.equal(await p.evaluate(()=>localStorage.length),0);
    for(const [method,url] of requests){
      const parsed=new URL(url);assert.equal(method,"GET");
      assert.equal(parsed.origin,base.origin);assert.equal(parsed.search,"");
      assert.ok(/^\/(find\/(index\.html|compare\.js|workspace\.(js|css))?|appeals\.js|data\/(appeals\.json|context\/(dorset\.bin|index\.json))|favicon.ico)$/.test(parsed.pathname),parsed.pathname);
    }
    await p.goto(base.href);await p.waitForSelector("#read-map summary");
    await fit();await shot("map");
    await click("#tab-btn-outcomes");
    for(const [sel,val] of [["force","Dorset"],["offence","all_burglary"],["metric","no_suspect"],["view","raw"]])await p.selectOption("#sel-"+sel,val);
    await click("#read-outcomes summary");
    await includes("#read-outcomes","74.4%");await includes("#read-outcomes","1,736");await includes("#read-outcomes","80.0%");
    await p.fill("#read-outcomes input","How has it changed?");await p.press("#read-outcomes input","Enter");
    await includes("#read-outcomes","June 2025");await fit();await shot("explain");
    await click("#tab-btn-nations");
    await p.waitForSelector("#nat-area");await fit();await shot("nations");
    for(const id of ["recorded","detected","psni","annual","providers","districts","gmp"]){
      await click('#nations-root [data-source="'+id+'"]');
      await p.waitForFunction(id=>document.querySelector('[data-source="'+id+'"]').getAttribute("aria-pressed")==="true"&&!!document.querySelector("#nat-export"),id);
      await fit();
    }
    await click("#tab-btn-research");await p.waitForSelector("#r6-size");await p.selectOption("#r6-size","1");
    await p.selectOption("#r6-lag","2");await fit();await shot("research");
    await click("[data-r6-view=forecast]");await p.waitForSelector("#r6-output");await fit();
    for(const tab of ["evaluation","experiments","interventions","health","foi","architecture","accountability","map"]){
      await click("#tab-btn-"+tab);
      assert.ok(await p.locator("#panel-"+tab).isVisible(),tab);
    }
    const firstMapRequest=requests.length;
    await p.goto(new URL("?mode=interrogate&lat=50.70001&lng=-2.00001#map",base).href);
    await p.waitForSelector("#map-controls-interrogate");
    assert.equal(new URL(p.url()).search,"?mode=interrogate");
    assert.ok(!requests.slice(firstMapRequest).some(([,url])=>url.includes("/crimes-street/")||url.includes("api.postcodes.io/")));
    await click(".showcase-pill");
    await p.waitForSelector("#btn-dos-json");await includes("#interrogate-dossier","Browse all");
    await click("#map-controls-interrogate details summary");await click("#btn-int-clear-window");assert.equal(await p.locator("#btn-dos-json").count(),0);
    assert.deepEqual(errors,[]);console.log(width,"passed");
  }catch(e){await shot("error");console.error(errors, p.url(),(await p.innerText('body')).slice(0,390));throw e}
  finally{await ctx.close()}
};
(async()=>{
 const b=await chromium.launch({channel:"chrome"});
 try{for(const w of [1370,375])await run(b,w)}finally{await b.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
