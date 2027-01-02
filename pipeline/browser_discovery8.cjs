// Check the live directory and its independent survey. With --fixture, serve
// checked-in assets in memory and block all outgoing requests.
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const path=require("node:path");
const fixture=process.argv[2]==="--fixture";
const origin=fixture?"http://127.0.0.1:8796":new URL(process.argv[2]||"http://127.0.0.1:8797").origin;
const site=path.join(__dirname,"../site");
async function check(browser,width){
  const p=await browser.newPage({viewport:{width,height:1000}});
  const errors=[],requests=[];
  p.on("pageerror",x=>errors.push(x.message));
  p.on("request",r=>requests.push(r));
  p.setDefaultTimeout(8000);
  if(fixture){
    const register=require("../site/data/appeal-sources.json");
    const forces=register.forces.map(r=>({...r,state:r.enabled?"ok":"manual",
      queue:0,active:0,pages:0,categories:[],due_pages:0}));
    await p.route("**/*",r=>{
      const url=new URL(r.request().url());
      if(url.origin!==origin)return r.abort();
      if(url.pathname==="/v1/appeal-sources")
        return r.fulfill({json:{forces,as_of:register.checked}});
      if(!/^\/(?:sources\/(?:status\.(?:js|css))?|data\/discovery8\.json|nav\.css)$/.test(url.pathname))
        return r.abort();
      return r.fulfill({path:path.join(site,url.pathname==="/sources/"?"sources/index.html":url.pathname)});
    });
  }
  await p.goto(origin+"/sources/");
  await p.waitForSelector("#survey");
  const fit=async()=>assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await fit();
  assert.equal(await p.locator("#rows details").count(),48);
  assert.equal(await p.locator(".directorylink").count(),48);
  assert.match(await p.innerText("#summary"),/499 local police messages across 35 portals/);
  if(process.env.OBS_SCREEN_DIR)await p.screenshot({path:path.join(process.env.OBS_SCREEN_DIR,"routes8-"+width+".png")});
  for(const [route,count] of Object.entries({existing:3,observed:34,documented:3,shared:2,manual:5,general:1})){
    await p.click('[data-route="'+route+'"]');
    assert.equal(await p.locator("#rows details").count(),count);
    await p.locator("#rows summary").first().click();
    await fit();
  }
  await p.click("#reset");
  await p.fill("#term","Dorset Alert");
  assert.equal(await p.locator("#rows details").count(),1);
  await p.click("[data-slug='dorset'] summary");
  assert.match(await p.innerText(".directorylink"),/8 messages on www\.dorsetalert\.co\.uk/);
  await fit();
  await p.click("#reset");await p.selectOption("#scope","enabled");
  assert.equal(await p.locator("#rows details").count(),3);
  await p.route("**/data/discovery8.json",r=>r.fulfill({status:503,body:"offline"}));
  await p.reload();await p.waitForSelector("#view");
  await p.click("#reset");
  assert.ok(await p.isHidden("#survey"));
  assert.equal(await p.locator("#rows details").count(),48);
  for(const request of requests){
    assert.equal(request.method(),"GET");
    const u=new URL(request.url());
    assert.equal(u.origin,origin);assert.equal(u.search,"");
    assert.match(u.pathname,/^\/(?:sources\/(?:status\.(?:js|css))?|v1\/appeal-sources|data\/discovery8\.json|nav\.css|favicon\.ico)$/);
  }
  assert.deepEqual(errors,[]);
  await p.close();
  console.log(width,"discovery routes passed");
}
(async()=>{
  const browser=await chromium.launch({channel:"chrome",headless:true});
  try{for(const width of [1280,375,320])await check(browser,width)}
  finally{await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1});
