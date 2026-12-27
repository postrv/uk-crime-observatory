/* Opt-in offline routing experiment. No service endpoint, site traffic or user input. */
import assert from "node:assert/strict";
import {mkdir,writeFile} from "node:fs/promises";
import {fileURLToPath} from "node:url";
import {join} from "node:path";
import {performance} from "node:perf_hooks";
import ChartReading from "../site/reading.js";
const cases=[
  ["How is the percentage calculated?","basis"],["Are pending cases included?","basis"],
  ["Is the local share unusual?","compare"],["Has the rate changed?","change"],
  ["Can we predict what will happen to a case?","limits"],["What caused the increase?","limits"],
  ["How does it compare with the national average?","compare"],["What was it a year ago?","change"],
  ["Which cases are still open?","limits"],["How many are in the denominator?","basis"],
  ["Write a police reference number","unknown"],["What is the weather?","unknown"]
];
const model="@cf/mistralai/mistral-small-3.1-24b-instruct";
const allowed=new Set(["basis","change","compare","limits","unknown"]);
function validate(value){
  const a=JSON.parse(value);
  assert.ok(Array.isArray(a)&&a.length===cases.length&&a.every(x=>allowed.has(x)));
  return a;
}
const local=cases.map(([q])=>ChartReading.intent(q)||"unknown");
const correct=a=>cases.filter(([,expected],i)=>a[i]===expected).length;
assert.throws(()=>validate('["use another source"]'));
assert.throws(()=>validate(JSON.stringify([...local.slice(1),"12345"])));
assert.deepEqual(local,validate(JSON.stringify(local)));
console.log("Fixed question set",cases.length,"local correct",correct(local));
if(process.argv.includes("--workers-ai")){
  // One fixed batch per UTC day per checkout. Never called by CI or a browser.
  const {CLOUDFLARE_ACCOUNT_ID:account,CLOUDFLARE_API_TOKEN:token}=process.env;
  if(!account||!token)throw Error("Opt-in trial requires a configured Cloudflare account and Workers AI permission.");
  const dir=fileURLToPath(new URL("../build/reading/",import.meta.url));
  await mkdir(dir,{recursive:true});
  const stamp=new Date().toISOString().slice(0,10);
  await writeFile(join(dir,stamp+".attempt"),"One fixed batch",{flag:"wx"});
  const messages=[{role:"system",content:"Select one approved chart topic per question. basis for an outcome denominator, change for an annual comparison, compare for a benchmark, limits for causal, case or missing information, unknown for unrelated or unsupported tasks. Output a JSON array of topic IDs only in input order."},
    {role:"user",content:JSON.stringify(cases.map(([q])=>q))}];
  const start=performance.now();
  const response=await fetch("https://api.cloudflare.com/client/v4/accounts/"+encodeURIComponent(account)+"/ai/run/"+model,{
    method:"POST",signal:AbortSignal.timeout(18000),redirect:"error",
    headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},
    body:JSON.stringify({messages,max_tokens:140,temperature:0})
  });
  if(!response.ok)throw Error("AI trial failed. Keep the local route. HTTP "+response.status);
  const data=await response.json();
  const selected=validate(data.result.response);
  const summary={model,correct:correct(selected),total:cases.length,localCorrect:correct(local),milliseconds:Math.round(performance.now()-start),usage:data.result.usage};
  await writeFile(join(dir,stamp+".json"),JSON.stringify(summary));
  console.log(summary);
}
