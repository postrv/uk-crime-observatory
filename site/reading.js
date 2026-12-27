/* Exact-row explanations. Every displayed quantity comes from the active chart's data. */
(function(host){
  "use strict";
  const num=x=>x.toLocaleString("en-GB"), rate=(x,n)=>(100*x/n).toFixed(1)+"%";
  const phrases={
    charge:"led to a charge or summons",no_suspect:"closed with no suspect identified",
    victim_attrition:"had a published outcome of no victim support (14 or 16)",
    evidential_suspect_id:"had evidential difficulties with a suspect identified",
    other:"had other outcomes",oocd:"led to an out-of-court disposal",pending:"were still awaiting an outcome"
  };
  const pp=x=>Math.abs(x)<0.05?"within 0.05 percentage points of":Math.abs(x).toFixed(1)+" percentage points "+(x>0?"above":"below");
  const questions={basis:"What counts?",change:"What changed?",compare:"How unusual is it?",limits:"What’s missing?"};
  const available=x=>x?.ok&&x.n>=20;
  const finite=Number.isFinite;
  function facts({area,period,offence,raw,metric,i,ref,prior,model,view,value,pop,code,group}){
    const selection=area+" · "+offence+" · Year ending "+period;
    const unavailable=(!raw?"There is no source row for this selection.":!raw.ok?"The source has an inconsistent outcome count. The comparison is withheld.":raw.n<20?"There are fewer than 20 recorded offences. Rates are withheld for this small group.":"There is no suitable denominator or comparison model for this selection.");
    if(!available(raw)||!finite(value)){
      return {selection,headline:unavailable,basis:"A blank cell cannot be counted as zero.",limits:"Try a wider offence group, a different measure or another period."};
    }
    const c=raw.counts[i], n=raw.n, pending=raw.counts[6],a=n-pending;
    const type=metric==="rate_per_100k"?"population":metric==="shrunk_gap"?"model":"share";
    let headline,compare,basis,limits;
    if(type==="population"){
      headline=`${num(n)} offences were recorded, or ${value.toFixed(1)} per 100,000 residents.`;
      basis=`We divide the recorded count by the mid-2025 population (${num(pop)}) and multiply by 100,000.`;
      if(available(ref)&&area!=="England and Wales")compare=`England and Wales recorded ${(ref.n*100000/62010000).toFixed(1)} per 100,000 residents across the 43 territorial forces. Population-based comparisons are sensitive to visitors and commuters.`;
      limits="Visitors and commuters can change local exposure. The rate describes recorded offences per resident. Individual exposure varies.";
    }else if(type==="model"){
      headline=`The estimated charge rate was ${pp(value)} the expected rate for this force’s mix of offences.`;
      basis="The gap compares the smoothed estimate with a benchmark for a similar mix of recorded offences. A percentage point is the difference between two percentages.";
      limits="The model cannot adjust for every difference in recording, evidence or circumstances.";
    }else{
      headline=`Of ${num(n)} recorded offences, ${num(c)} ${phrases[metric]} (${rate(c,n)}).`;
      basis=`The denominator includes ${num(pending)} pending cases.`;
      if(i!==6&&a>0)basis+=` Counting only the ${num(a)} with an assigned outcome gives ${rate(c,a)}. The numerator stays at ${num(c)}.`;
      if(i===6)basis+=" Pending means an outcome had yet to be assigned at publication.";
      const missing={shrunken:!finite(model?.shrunken_pct),msf:!finite(model?.msf_expected_pct),pending:!finite(model?.pending_min_pp)||!finite(model?.pending_max_pp),casemix:!finite(model?.expected_pct)};
      if(missing[view])headline="The selected model comparison is unavailable. These are the raw counts. "+headline;
      if(view==="shrunken"&&finite(model?.shrunken_pct))headline+=` The smoothed estimate is ${model.shrunken_pct.toFixed(1)}%. It gives less weight to fluctuations in small samples.`;
      if(view==="pending"&&finite(model?.pending_min_pp)&&finite(model?.pending_max_pp))headline+=` The gap ranges from ${model.pending_min_pp.toFixed(1)} to ${model.pending_max_pp.toFixed(1)} points under extreme assignments of pending cases.`;
      if(view==="msf"&&finite(model?.msf_expected_pct))headline+=` The similar-force benchmark is ${model.msf_expected_pct.toFixed(1)}%.`;
      if(view==="casemix"&&finite(model?.expected_pct))headline+=` The raw rate is ${pp(value-model.expected_pct)} the expected rate for this mix of offences.`;
      if(available(ref)&&area!=="England and Wales"){
        const benchmark=100*ref.counts[i]/ref.n;
        compare=`The 43-force share is ${benchmark.toFixed(1)}%. The local raw share is ${pp(value-benchmark)} that figure. The descriptive total includes the selected force and flagged source rows. The funnel excludes quality failures and groups below 20. Neither raw rate adjusts for offence mix.`;
      }
      limits=(metric==="charge"?"Charge or summons is a police outcome. It does not establish a conviction. ":metric==="no_suspect"?"Outcome 18 counts completed investigations without an identified suspect. Other outcomes can also lack a suspect. ":"")+"These totals describe recorded offences. They cannot predict how a particular case will end.";
    }
    if(model&&finite(model.family_q)&&(!view||view==="shrunken"||view==="casemix")&&!code&&area!=="England and Wales"){
      if(model.fallback_n>0)basis+=` The adjusted benchmark used broader comparison groups for ${num(model.fallback_n)} records.`;
      compare=(compare?compare+" ":"")+`In a separate screen of raw rates against the expected case mix, the adjusted q-value is ${model.family_q.toPrecision(2)}. ${model.family_q<0.05?"This clears a 5% screening threshold. Inspect pending cases and robustness before interpreting the difference.":"This does not clear a 5% screening threshold. A difference could still matter."}`;
    }
    if(finite(model?.pending_min_pp)&&finite(model?.pending_max_pp)&&model.pending_min_pp<=0&&model.pending_max_pp>=0)
      limits+=" The range of possible gaps includes zero when pending cases are reassigned.";
    if(group==="all_robbery"||group==="robbery_business"||code==="34A")
      limits+=" An April 2025 recording clarification moved some violent retail thefts into business robbery. This can affect changes across years.";
    if(group==="theft_from_person"||code==="39")
      limits+=" This includes theft of many types of property from the person. It cannot isolate mobile phones.";
    if(group==="robbery_personal"||code==="34B")
      limits+=" The published category does not separate mobile phone robberies.";
    let change="Choose the year ending June 2026 for a comparison against the separate year ending June 2025. The March and June 2026 windows share nine months.";
    if(period==="June 2026"){
      change=available(prior)?`The recorded count moved from ${num(prior.n)} in the year to June 2025 to ${num(n)} a year later (${n>prior.n?"+":""}${(100*(n/prior.n-1)).toFixed(1)}%).`:"The previous year is missing, below the display threshold or affected by a source flag.";
      if(available(prior)&&type==="share")change+=` The raw outcome share moved from ${rate(prior.counts[i],prior.n)} to ${rate(c,n)}. The earlier cohort had longer to receive an outcome.`;
    }
    return {selection,headline,basis,change,compare:compare||(area!=="England and Wales"?"A matching national benchmark is unavailable for this measure.":"The national totals cover the 43 territorial forces of England and Wales. British Transport Police is separate. Select a force for a local comparison."),limits};
  }
  // Local intent retrieval only. Free text never leaves this page.
  function intent(q){
    if(/\b(which cases|which incidents|why|caused?|who|identify|guilty|offender|migrant|nationality|person|suspects?|predict|risk|arrest|convict\w*)\b/i.test(q)&&!/\b(no suspect|without a suspect)\b/i.test(q))return "limits";
    if(/\b(year|quarter|trend|earlier|increas\w*|decreas\w*|fall|fell|rise|rose|change\w*|before|2025|2026)\b/i.test(q))return "change";
    if(/\b(unusual|compare\w*|average|local|higher|lower|rank\w*|typical|elsewhere|national|significant|benchmark|gap)\b/i.test(q))return "compare";
    if(/\b(count\w*|how many|mean\w*|measure\w*|calculat\w*|outcomes?|pending|assigned|closed|ratio|percentage\w*|denominator|fraction|share|rate|total|no suspect)\b/i.test(q))return "basis";
    if(/\b(missing|bias|limit\w*|withheld|absent|caveat\w*|explain\w*)\b/i.test(q))return "limits";
    return null;
  }
  function mount(id,params){
    const box=document.getElementById(id);
    box.hidden=false;
    const state=facts(params),open=box.querySelector("details")?.open||false;
    box.innerHTML='<details><summary><b>Explain this view</b> <span></span></summary><div class="reading-detail"><div class="reading-context"></div><div class="reading-actions"></div><p role="status"></p><div class="reading-question"><input maxlength="140" spellcheck="false" autocomplete="off" aria-label="Question about this chart" placeholder="Ask about this view, e.g. what if we exclude pending cases?"><button type="button">Ask</button></div><small>Local answers about this selection only · <a href="'+(params.code?'/data/code_index.json':'/data/all_crime_outcomes.json')+'">Source counts</a> · <a href="/about/">Methods</a></small></div></details>';
    box.querySelector("details").open=open;
    box.querySelector("summary span").textContent=state.headline;
    box.querySelector(".reading-context").textContent=state.selection;
    const answer=box.querySelector("p"),input=box.querySelector("input");
    function show(key){
      answer.textContent=state[key]||"I can only explain the selected figure. Choose a question above to see what the data support.";
      box.querySelectorAll("[data-topic]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.topic===key)));
    }
    for(const key of Object.keys(questions)){
      if(!state[key])continue;
      const btn=document.createElement("button");
      btn.dataset.topic=key;btn.type="button";btn.textContent=questions[key];btn.onclick=()=>show(key);
      box.querySelector(".reading-actions").append(btn);
    }
    show("basis");
    input.onkeydown=ev=>{if(ev.key==="Enter")show(intent(input.value))};
    box.querySelector(".reading-question button").onclick=()=>show(intent(input.value));
  }
  const api={facts,intent,mount};
  if(typeof module==="object")module.exports=api;
  else host.ChartReading=api;
})(globalThis);
