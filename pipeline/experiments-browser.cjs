/* Test local preview, live release or the extracted offline kit. */
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const base=process.env.OBS_URL||"http://localhost:8794/";
const offline=base.startsWith("file:");
const origin=new URL(base).origin;
async function test(b,width){
 const p=await b.newPage({viewport:{width,height:925},offline});
 const errors=[];
 p.on("pageerror",e=>errors.push(e.message));
 p.setDefaultTimeout(10000);
 if(!offline)await p.route("**/*",r=>{
   if(new URL(r.request().url()).origin===origin)return r.continue();
   return r.abort();
 });
 const route=offline?base:base+"?study=monthly#experiments";
 await p.goto(route,{waitUntil:"domcontentloaded"});
 await p.waitForSelector("#xp-result");
 const choose=(key,value)=>p.selectOption("#xp-"+key,value);
 const text=()=>p.innerText("#xp-result");
 const check=async()=>{
   assert.doesNotMatch(await text(),/NaN|undefined|Infinity/);
   const dims=await p.evaluate(()=>[innerWidth,document.documentElement.scrollWidth]);
   assert(dims[1]<=dims[0]+1,JSON.stringify(dims));
   assert.deepEqual(errors,[]);
 };
 const click=async key=>{
   await p.click("#xp-btn-"+key);
   if(!offline)assert.equal(new URL(p.url()).searchParams.get("study"),key);
   await check();
   if(process.env.OBS_SCREEN)await p.screenshot({path:process.env.OBS_SCREEN+'/'+key+width+'.png'});
 };
 await check();assert.match(await text(),/\+2\.92 pp/);
 await click("monthly");
 await choose('ties','mean');assert.match(await text(),/\+2\.50 pp/);
 await choose('sample','burglary');assert.match(await text(),/\+1\.55 pp/);
 await choose('release','1');await check();
 await click("spatial");assert.match(await text(),/1,187/);
 await choose("spread","4");await choose("radius","m150");assert.match(await text(),/648 of 720/);
 await choose('budget','8');await check();
 await click("temporal");assert.match(await text(),/3,106/);
 await choose('shock','reporting_delay');assert.match(await text(),/6\.25%/);
 await choose("population","sparse");await check();
 await click('vintages');assert.match(await text(),/2 \/ 130/);
 await choose("archive","2026-07");assert.match(await text(),/2 area–offence comparisons withheld/);
 await click("capacity");assert.match(await text(),/25 \/ 39/);
 await choose("context","rural");assert.match(await text(),/no eligible comparison/);
 await choose("missing","clustered");await check();
 await p.emulateMedia({media:"print"});
 assert(await p.isVisible('#xp-title'));
 if(width===1440)assert((await p.pdf({format:'A4',printBackground:true})).length>7000);
 await p.emulateMedia({media:'screen'});
 const n=await p.evaluate(()=>{
   let total=0;
   for(const button of document.querySelectorAll('.xp-nav button')){
     button.click();
     const selector=id=>document.getElementById('xp-'+id);
     let list=[...document.querySelectorAll('.xp-controls select')];
     function cycle(i){
       if(i===list.length){
         list[0].dispatchEvent(new Event('change'));
         if(/undefined|NaN|Infinity/.test(selector('result').textContent)||document.documentElement.scrollWidth>innerWidth+1)throw Error(button.id);
         total++;return;
       }
       for(const option of list[i].options){list[i].value=option.value;cycle(i+1);}
     }
     cycle(0);
   }
   return total;
 });
 assert(n>400);await check();
 if(!offline){
   await p.goto(base+'?study=temporal#experiments');
   await p.waitForSelector('#xp-population');
   await check();
 }
 console.log(width+'px passed '+n+' states'+(offline?' offline':''));
 await p.close();
}
(async()=>{
 const b=await chromium.launch({channel:process.env.OBS_BROWSER||'chrome'});
 try{for(const w of [1440,1190,390,320])await test(b,w);}
 finally{await b.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
