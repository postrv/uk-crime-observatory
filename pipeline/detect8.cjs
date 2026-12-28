// Independently drafted synthetic fragments. Micro metrics, exact canonical tags.
const holdout=process.argv.includes("--holdout"),en=holdout?36:24;
const cases=holdout?require("./finder8_holdout.json"):require("./finder8_cases.json"),v7=require("../site/appeals.js"),v8=require("../site/find/detect.js");
function score(extract,rows,verbose){
  let tp=0,fp=0,fn=0,exact=0;
  for(const {text,expected} of rows){
    const tags=extract(text), extra=tags.filter(x=>!expected.includes(x)),missing=expected.filter(x=>!tags.includes(x));
    tp+=tags.length-extra.length;fp+=extra.length;fn+=missing.length;
    if(!extra.length&&!missing.length)exact++;
    else if(verbose)console.log(text, {extra,missing});
  }
  return {n:rows.length,tp,fp,fn,exact,precision:tp/(tp+fp),recall:tp/(tp+fn)};
}
for(const [label,extract] of Object.entries({suggestions:v7.suggest,draft:text=>v8.detect(text).auto})){
  console.log(label,score(extract,cases,label==="draft"&&process.argv.includes("--show")));
  for(const part of [cases.slice(0,en),cases.slice(en)])console.log(score(extract,part,false));
}
