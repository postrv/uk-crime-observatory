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
   const csp=[];
   p.on('console',m=>{if(m.type()==='error'&&/Content Security Policy/i.test(m.text()))csp.push(m.text())});
   await p.goto(origin+"/evidence/");
   await p.waitForSelector("#panels");
   const bars=await p.locator("#graph .bar").evaluateAll(list=>list.map(b=>Math.round(b.getBoundingClientRect().width)));
   assert(bars.length>1&&bars.every(w=>w>0)&&new Set(bars).size>1,"Chart bars should have differing widths: "+bars);
   assert.match(await p.innerText("#dates"),/33/);await p.selectOption("#offset","7");
   await p.selectOption("#margin","7");assert.match(await p.innerText("#dates"),/45/);
   await p.selectOption("#days","31");await p.selectOption("#area","place");
   await p.selectOption("#scenario","absent");assert.equal(await p.inputValue("#measure"),"none");
   assert(!/NaN|null|undefined/.test(await p.innerText("#graph")));
   await p.selectOption("#scenario","missing");await p.selectOption("#measure","cost");
   await p.click('#auditTitle');
   assert(await p.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1));
   assert.deepEqual(csp,[]);
   assert.deepEqual(errors,[]);console.log("Passed",width);
   await p.close();
  }
 }finally{await b.close()}
})();
