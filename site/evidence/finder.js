// Published synthetic diagnostics. The browser makes no request for individual scenarios.
(async function(){
  const $=id=>document.getElementById(id);
  const pct=x=>(x*100).toFixed(1)+"%";
  const req=await fetch("/data/evaluation8.json",{credentials:"omit",redirect:"error"});
  if(!req.ok)throw Error();
  const data=await req.json();
  if(data.version!=="0.8.0"||!data.synthetic)throw Error();
  const p=data.extraction.v7Suggestions,t=data.extraction.auto;
  $("extractOld").textContent=p.exact;$("extractNew").textContent=t.exact;
  $("extractResults").textContent=`Across ${t.descriptions} fictional descriptions, the newer rules identified ${t.tp} of ${t.tp+t.fn} details, with ${t.fp} extra ticks. The earlier suggestions included ${p.tp} correct details and ${p.fp} extras.`;
  $("extractPost").textContent=`After correcting errors, the released rules got ${data.postReviewRegression.exact} of the same ${t.descriptions} descriptions completely right. The repeated test includes examples used for tuning and cannot measure performance on new reports.`;
  function show(){
    const scenario=$("check8").value,blank=scenario==="absent";
    const sample=data.experiment[scenario],metric=blank?"any":"top3";
    $("question8").textContent=blank?"Searches showing any result · lower is better":"Target in first three · higher is better";
    $("bars8").replaceChildren();
    for(const [k,label] of [["baseline","v0.7 · all"],["all","v0.8 · all"],["strict","v0.7 · strict"],["primary","v0.8 · main list"]]){
      const row=document.createElement("div"),title=document.createElement("span"),bar=document.createElement("progress"),value=document.createElement("b");
      const score=sample[k][metric];
      title.textContent=label;bar.setAttribute("aria-label",label);bar.max=1;bar.value=score;
      value.textContent=pct(score);row.append(title,bar,value);$("bars8").append(row);
    }
    const ci=sample.fullMinusBaseline;
    $("reading8").textContent=blank?
      "A shorter list means fewer distractions. The wider list still returns overlaps in every trial with no planted companion. A high rank alone cannot establish a connection.":
      (scenario==="normal"?"The full lists performed equally in these clean examples. A strict shortlist missed more targets.":
      `Confirming the correct detail improved full-list recovery by ${(ci.delta*100).toFixed(1)} percentage points. The paired simulation range was ${(ci.lower*100).toFixed(1)} to ${(ci.upper*100).toFixed(1)} points. Relying only on the main list missed most planted reports.`);
  }
  $("check8").onchange=show;show();
  $("sim8").hidden=false;$("loading8").hidden=true;
})().catch(()=>{
  const link=document.createElement("a");
  link.href="/data/evaluation8.json";link.textContent="Download the v0.8 results";
  document.getElementById("loading8").replaceChildren("The latest comparison is unavailable. ",link,".");
});
