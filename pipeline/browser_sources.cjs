const {chromium}=require('playwright'),assert=require('node:assert/strict'),path=require('node:path');
(async()=>{
 const b=await chromium.launch({channel:"chrome",headless:true});
 try{
  for(const width of [1280,390,320]){
   const p=await b.newPage({viewport:{width,height:1000}});
   const errors=[];p.on('pageerror',e=>errors.push(e.message));p.setDefaultTimeout(4000);
   const origin=new URL(process.argv[2]||"http://localhost:8797/").origin;
   await p.goto(origin+"/sources/");
   await p.waitForSelector("#view");
   const fit=async()=>assert(await p.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1));
   await fit();
   assert.equal(await p.locator("#rows details").count(),48);
   await p.selectOption("#area","Wales");
   assert.equal(await p.locator("#rows details").count(),4);
   await p.click("#reset");await p.selectOption("#scope","enabled");
   assert.equal(await p.locator("#rows details").count(),3);
   await p.fill("#term","west yorkshire");
   assert.equal(await p.locator("#rows details").count(),1);
   await p.click("summary");await fit();
   assert.match(await p.innerText("#rows"),/West Yorkshire/);
   if(process.env.OBS_SCREEN_DIR)await p.screenshot({path:path.join(process.env.OBS_SCREEN_DIR,"coverage"+width+".png")});
   await p.goto(origin+"/evidence/");
   await p.waitForSelector("#panels");
   assert.match(await p.innerText("#dates"),/33/);await p.selectOption("#offset","7");
   await p.selectOption("#margin","7");assert.match(await p.innerText("#dates"),/45/);
   await p.selectOption("#days","31");await p.selectOption("#area","place");
   await p.selectOption("#scenario","absent");assert.equal(await p.inputValue("#measure"),"none");
   assert(!/NaN|null|undefined/.test(await p.innerText("#graph")));
   await p.selectOption("#scenario","missing");await p.selectOption("#measure","cost");
   await p.click('#auditTitle');
   assert(await p.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1));
   assert.deepEqual(errors,[]);console.log("Passed",width);
   await p.close();
  }
 }finally{await b.close()}
})();
