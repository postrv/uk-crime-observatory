// Read-only finder smoke test. No remote submissions or personal data.
const {chromium}=require("playwright"),assert=require("node:assert/strict");
const origin=new URL(process.argv[2]||"http://127.0.0.1:8798").origin;
async function check(browser,width){
  const p=await browser.newPage({viewport:{width,height:915}});
  p.setDefaultTimeout(8000);
  const loads=[],errors=[],requests=[];
  p.on("pageerror",err=>errors.push(err.message));
  p.on("request",r=>{
    const url=new URL(r.url());
    requests.push([r.method(),url]);
    if(url.pathname.endsWith(".bin"))loads.push(url.pathname.split("/").at(-1));
  });
  const fill=t=>p.fill("#story",t);
  const chip=(name,where="suggestions")=>p.locator("#"+where+' input[value="'+name+'"]');
  const force=id=>p.selectOption("#force",id);
  const status=()=>p.innerText("#loadStatus");
  const fit=async()=>assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  const story="They cut the padlock on the garage. They got in through a rear window. They stole medals and a watch. Perhaps a laptop too. PRIVATE-STORY-029";
  await p.goto(origin+"/find/");
  await p.waitForSelector("#grid");
  await p.click("#example");await fill("A phone was stolen");
  assert.equal(await p.inputValue("#force"),"");
  assert.equal(await chip("pressure washer").count(),0);
  await p.uncheck("#autoLoad");
  await force("dorset");await p.fill("#start","2026-09-12");await fill(story);
  for(const t of ["lock damage","garage","window entry","rear entry","medals","watches"])assert.ok(await chip(t).isChecked(),t);
  assert.ok(!await chip("laptop","review").isChecked());
  await chip("rear entry").uncheck();await p.click('[data-confirm="medals"]');
  await p.click("#differences summary");await chip("phone","absent").check();await p.click("#differences summary");
  await fill(story+" Mobile phone taken.");
  assert.ok(!await chip("phone").isChecked());assert.ok(!await chip("rear entry").isChecked());
  assert.ok((await p.innerText("#selectedCount")).includes("1 confirmed"));
  await fit();await p.waitForTimeout(350);assert.deepEqual(loads,[]);
  if(process.env.OBS_SCREEN_DIR){
    await p.locator("#story").evaluate(el=>el.scrollIntoView({block:"center"}));
    await p.screenshot({path:process.env.OBS_SCREEN_DIR+"/auto"+width+".png"});
  }
  await p.click("#search");await p.click("#remember");
  const saved=await p.evaluate(()=>JSON.parse(localStorage.getItem("observatory.public-filter.v6")));
  assert.deepEqual(saved.q.confirmed,["medals"]);
  assert.ok(!JSON.stringify(saved).includes("PRIVATE-STORY"));
  await p.reload();await p.waitForSelector("#grid");assert.ok(!await p.isChecked("#autoLoad"));
  assert.equal(await p.inputValue("#story"),"");assert.ok(await chip("medals").isChecked());
  assert.ok((await p.innerText("#selectedCount")).includes("1 confirmed"));
  await p.click("#clear");await p.check("#autoLoad");
  await force("dorset");await p.fill("#start","2022-07-01");
  await p.waitForTimeout(400);assert.deepEqual(loads,[]);
  let release;
  const gate=new Promise(resolve=>{release=resolve});
  await p.route("**/data/context/dorset.bin",async route=>{await gate;await route.continue().catch(()=>{})});
  const pending=p.waitForRequest("**/data/context/dorset.bin");
  await p.fill("#start","2026-09-12");await pending;
  await force("kent");await p.waitForFunction(()=>document.querySelector("#loadStatus").textContent.includes("✓"));
  release();await p.waitForTimeout(150);assert.match(await status(),/Kent file checked/);
  await p.unroute("**/data/context/dorset.bin");
  await force("dorset");await fill(story);await p.click("#search");
  await p.waitForFunction(()=>document.querySelector("#areaResult")?.textContent.includes("withheld"));
  assert.match(await status(),/Dorset file checked/);await fit();
  assert.deepEqual(loads,["dorset.bin","kent.bin","dorset.bin"]);
  await p.click("#monthly summary");await p.fill("#street","PRIVATE-STREET-927");
  await p.click("#search");await p.click("#remember");
  assert.ok(!(await p.evaluate(()=>JSON.stringify(localStorage))).includes("PRIVATE-"));
  await force("kent");await p.waitForTimeout(400);
  assert.equal(loads.length,3);
  await p.route("**/data/context/surrey.bin",route=>route.fulfill({status:200,body:"invalid file"}));
  await force("surrey");await p.waitForFunction(()=>document.querySelector("#loadStatus").textContent.includes("unavailable"));
  assert.ok(await p.isEnabled("#load"));assert.ok(await p.isEnabled("#search"));
  await p.unroute("**/data/context/surrey.bin");await p.click("#load");
  await p.waitForFunction(()=>document.querySelector("#loadStatus").textContent.includes("✓"));
  await p.click("#clear");assert.equal(await p.evaluate(()=>localStorage.length),0);
  const fake={force:"wiltshire",category:"burglary",place:"Test",id:"SIM-2",start:"2026-12-04",end:"2026-12-04",
    checked:"2026-12-27",expires:"2027-01-25",ref:"FICTITIOUS-002",refType:"Example",summary:"Fictional example",
    tags:["medals","window entry"],url:"https://example.police.uk/news/fixture-2"};
  await p.clock.setFixedTime(new Date("2026-12-27T12:00:00Z"));
  await p.route("**/v1/appeals",route=>route.fulfill({json:{items:[fake],checked:fake.checked,expires:fake.expires}}));
  await p.reload();await p.waitForSelector("#grid");
  await p.uncheck("#autoLoad");await force("dorset");await p.fill("#start","2026-12-15");await fill("Entry through a window. Medals stolen.");
  await p.click("#search");await p.click(".options summary");
  assert.match(await p.locator('#results a[href*="dorset"]').getAttribute("href"),/^https:\/\//);
  await p.click('[data-extend="neighbours"]');await p.waitForSelector(".entry");
  assert.match(await p.innerText(".entry"),/FICTITIOUS-002/);
  await fit();
  for(const [method,url] of requests){
    assert.equal(method,"GET");assert.equal(url.origin,origin);assert.equal(url.search,"");
    assert.match(url.pathname,/^\/(?:find\/(?:index\.html|workspace\.(?:css|js)|detect\.js|background\.js|related\.js|compare\.js)?|appeals\.js|nav\.css|data\/(?:find-borders\.json|appeal-sources\.json|context\/(?:index\.json|(?:dorset|kent|surrey)\.bin))|v1\/appeals|favicon\.ico)$/);
  }
  assert.deepEqual(errors,[]);console.log(width,"passed",requests.length,"requests");
  await p.close();
}
(async()=>{const browser=await chromium.launch({channel:"chrome",headless:true});
  try{for(const width of [1370,375])await check(browser,width)}finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
