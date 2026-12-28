/* Local, deterministic draft tags. Emits only controlled vocabulary, never input spans. */
(function(root,factory){
  "use strict";
  if(typeof module==="object")module.exports=factory(require("../appeals.js"));
  else root.FinderDetails=factory(root.Appeals);
})(globalThis,function(Appeals){
  "use strict";
  const normalize=s=>s.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase()
    .replace(/['’]/g," ").replace(/[^a-z0-9]+/g," ").trim();
  const uncertain=/\b(may|might|could|possibly|possible|perhaps|probably|suspect(?:ed)?|apparently|unsure|uncertain|unconfirmed|unknown|not sure|not clear|not certain|don t know|can t tell|unclear|think|believe|seems?|looks like|looks as (?:if|though)|maybe|posibl|bosibl|appears?|attempt(?:ed)?|tried|trying|failed to|efallai|ansicr|ceisio)\b/;
  const negative=/\b(no|nobody|none|not|nothing|without|neither|nor|never|wasn t|weren t|hadn t|can t|couldn t|wouldn t|unable to|cannot|isn t|aren t|didn t|hasn t|haven t|did not|intact|untouched|undamaged|unbroken|left (?:alone|behind|in place|untouched|at home)|still (?:got|own|possess|in|there|here|have|had|present)|was safe|were safe|still on|still with|still safe|is safe|are safe|remained|unharmed|accounted for|leaving behind|recovered|found .{1,40} again|ruled out|dim|heb|ni chafodd|ni ddwynwyd|ni wnaeth|doedd|ddim|yn dal yma|yn ddiogel)\b/;
  const access=[
    ["rear entry",/\bentered (?:the |our |my |a |an )?(?:office|house|home|property|shop|garage|premises|building|shed) from the rear\b/],
    ["lock damage",/\b(?:damage (?:was )?to (?:the |a |our |my )?(?:door |pad |d )?lock|(?:cut|sawn|sawed|cropped) (?:straight |right )?(?:through )?(?:a |my |our |the )?(?:bike |cycle |u |d )lock)\b/],
    ["forced entry",/\b(?:forcing (?:open |up )?(?:the |a |our |my )?(?:roller |garage |front |rear |back |patio |side )?(?:shutters?|doors?|windows?)|fynediad drwy rym)\b/],
    ["lock damage",/\btorrodd (?:y |yr )?(?:lladron |lleidr )?(?:y |yr )?clo\b/],
    ["roof entry",/\b(?:through|via) (?:a |the |an )?(?:roof ?light|skylight|roof window)\b/],
    ["lock damage",/\b(?:clo (?:wedi ei |ei |wedi )?(?:dorri|torri)|(?:padlock|lock|barrel) (?:on|in|of) (?:the |my |our )?(?:front |back |side |shed |garage |patio )?door (?:was |had been |has been )?(?:snapped|cut|broken|drilled|damaged))\b/],
    ["lock damage",/\b(?:(?:pad\s*lock|lock|barrel|euro cylinder|door cylinder)s? (?:had been |was |were |has been |got )?(?:cut|snapped|broken|drilled|sawn|damaged|smashed|cropped|forced|removed|busted|snapping)|(?:sever|severed|snapped|cut|broke|broken|drilled|sawed|sawn|damaged|smashed|cropped|busted) (?:off |through )?(?:(?:the|a|my|our|door|bike|shed|garage|front|rear|back|upvc|euro) ){0,5}(?:pad\s*lock|lock|barrel|cylinder)s?|lock snapping)\b/],
    ["forced entry",/\b(?:(?:doors?|window|shutters?|gate|entrance) (?:had been |was |were |has been |got )?(?:forced(?: open)?|pr[yi]s?ed open|jemmied|levered open|kicked (?:in|down)|broken (?:down|open))|(?:pr[yi]s?ed|forced|jemmied|levered|kicked|barged|broke) (?:open |in |down )?(?:(?:a|the|our|my|rear|back|front|side|french|patio|garage|shed|upvc|sliding|glass) ){0,6}(?:door|window|shutter)s? (?:open|in|down)|(?:forced|pr[yi]s?ed|jemmied|levered) (?:the |a |our |my )?(?:rear |back |front |side |patio |garage |shed |upvc ){0,4}doors?|gained (?:access|entry) by force|forced (?:their |his |her )?way (?:in|into)|entry by force)\b/],
    ["window damage",/\b(?:(?:smashed|shattered|damaged|broke|broken|cracked) (?:through )?(?:(?:a|an|the|our|my|rear|front|side|back|downstairs|kitchen|bathroom|bedroom|ground|first|floor|upstairs|car|van|passenger|driver|s|small|double|glazed) ){0,6}windows?|windows?(?: glass| pane)? (?:had been |was |were |got |has been )?(?:broken|smashed|shattered|damaged|cracked)|torrodd y ffenestr)\b/],
    ["window entry",/\b(?:(?:through|via|in by|entry by|entered by|access by) (?:(?:an?|the|my|our|open|unlocked|smashed|broken|ajar|rear|side|back|front|kitchen|bathroom|bedroom|small|ground|first|floor|downstairs|upstairs|lounge|partly) ){0,7}windows?|window (?:was )?(?:used to (?:enter|gain entry)|point of entry)|(?:drwy|trwy) (?:y |r )?ffenestr)\b/],
    ["rear entry",/\b(?:(?:through|via|entered (?:at|by|from)|got in (?:at|by)|entry (?:at|from|by)) (?:(?:the|an?|my|our|open|unlocked|broken|smashed) ){0,5}(?:back|rear)(?: (?:patio|kitchen|garage|garden|french|upvc|glass|sliding)){0,3} (?:doors?|windows?|entrance)|(?:drwy|trwy) (?:y |r )?drws cefn)\b/],
    ["rear door",/\b(?:back|rear) (?:patio |upvc |french |glass |sliding ){0,3}doors?\b/],
    ["front door",/\bfront (?:upvc |glass )?doors?\b/],
    ["patio door",/\bpatio (?:sliding |glass )?doors?\b/],
    ["roof entry",/\b(?:through|via) (?:a |the |our |my )?(?:hole in the |garage |flat |shop |shed )?roof\b/]
  ];
  const aliases=[
    ["jewellery",/\b(?:pendants?|chains? of gold|lockets?|bangles?|brooch(?:es)?|wedding bands?|engagement rings?)\b/],
    ["watches",/\b(?:smart ?watches|smart ?watch|wrist watches|wrist watch|rolex|apple watch)\b/],
    ["cash",/\b(?:cash in notes|bank notes|paper money|pound notes|coins?)\b/],
    ["car keys",/\b(?:car key fobs?|keys? (?:for|to) (?:a|our|the|my) (?:vehicle|car))\b/],
    ["phone",/\b(?:cell ?phones?|smart phones?|android phones?)\b/],
    ["laptop",/\b(?:macbooks?|lap tops?)\b/],
    ["electric bicycle",/\b(?:electric cycles?|e cycles?|pedal assist bikes?)\b/],
    ["tools",/\b(?:tool kits?|toolboxes|tool bags?|tool sets?)\b/],
    ["bicycle",/\b(?:push ?bikes?|pedal cycles?)\b/],
    ["motorbike",/\b(?:motor ?bikes?|motor ?cycles?)\b/]
  ];
  // These observations are feedback only. Never turn an unreviewed subtype
  // into a source fact or give a single access route multiple votes.
  const scoredPatterns=[...access,...aliases];
  const observations=[
    ["snapped lock",/\b(?:lock snapping|(?:lock|cylinder|barrel) (?:was |had been )?snapped|snapped (?:the |a )?(?:door )?(?:lock|barrel|cylinder))\b/],
    ["cut padlock",/\b(?:pad ?lock (?:was |had been )?(?:cut|cropped)|(?:cut|cropped) (?:off |through )?(?:the |a )?(?:shed |garage )?pad ?lock)\b/],
    ["drilled lock",/\b(?:(?:lock|cylinder) (?:was )?drilled|drilled (?:the |a )?lock)\b/],
    ["unlocked door",/\b(?:unlocked (?:back |rear |front |side |patio )?door|door (?:was |left )?unlocked)\b/],
    ["open window",/\b(?:(?:open|ajar) (?:rear |back |side |upstairs |kitchen )?window|window (?:was |left )?(?:open|ajar))\b/],
    ["levered opening",/\b(?:pr[yi]s?ed|jemmied|levered) (?:open|the|a|my|our)\b/],
    ["key through letterbox",/\b(?:keys? .*?(?:letter ?box)|letter ?box .*?keys?)\b/],
    ["keyless vehicle entry",/\b(?:relay (?:attack|theft)|keyless (?:car |vehicle )?(?:theft|entry))\b/],
    ["door off hinges",/\b(?:(?:lifted|removed|taken) (?:the |a |my |our )?(?:door )?off (?:its |the )?hinges)\b/]
  ];
  function detect(text){
    const auto=new Set(),review=new Set(),info=new Set(),veto=new Set();
    // Keep lists with a shared predicate together. Split only where a new
    // positive action or an explicit contrast gives us a fresh clause.
    const parts=String(text??"").slice(0,700).toLowerCase()
      .replace(/\bwithout (?:using )?(?:force|damage|breaking (?:it|anything)) (?:and|but) /g,". ")
      .replace(/:\s*\n\s*/g," ").replace(/\n\s*[-*•]\s*/g,", ")
      .replace(/\?+/g," possibly.")
      .replace(/\b(taken|stolen|missing|gone|safe|left behind|untouched),\s+(?=(?:the|my|our|a|an)\s)/g,"$1. ")
      .split(/[.!;\n]|\b(?:but|yet|however|although|ond|serch hynny)\b|,\s*(?=leaving\b)|\s+(?=(?:when|and) (?:i |we )?(?:found|discovered|noticed|realised)\b)|(?<=\S)\s+(?=(?:without|(?:and|then) (?:left|spared|no|did not|didn.t|not)|but not)\b)|(?:,|\band\b|\bac\b)\s*(?=(?:(?:they|someone|thieves|we|i|then|also|the intruders?)\s+){0,3}(?:stole|took|removed|broke|smashed|cut|forced|entered|gained|dwyn|found|left|spared)\b)|,\s*(?=(?:no |without |possibly |not |nothing ))/i);
    for(let s of parts){
      s=normalize(s);
      if(!s)continue;
      const unsure=uncertain.test(s),neg=negative.test(s)&&!unsure;
      // Vetoes need literal mentions, including terms suppressed by v0.7.
      if(neg)for(const t of Appeals.mentions(s))veto.add(t);
      // Drop idioms and distinguish a tool used for entry from property taken.
      s=s.replace(/\b(?:bank holidays?|give (?:me|us|them) a ring|(?:mobile )?phone (?:rang|number|line|call)|(?:called|rang|phoned) (?:the )?police on (?:my|the|a) (?:mobile|phone)|ar y ffon|(?:went to|visited) (?:the |my )?bank to (?:cancel|block|report)|(?:i|we) (?:was|were) at (?:the |a )?(?:shop|office|bank|hotel) when|stay safe)\b/g," ")
        .replace(/\b(?:ring (?:door ?bell|camera|cctv)|(?:watch|check) (?:the )?(?:cctv|footage|video|recordings?)|(?:neighbourhood|neighborhood) watch|(?:cctv|doorbell|security|ring) cameras?|(?:a )?flat (?:tyre|tire|battery|screen)|safe (?:place|spot|location|to|way)|(?:feel|felt|keep|stayed|am|i m) safe|(?:keep |kept )?(?:a )?(?:close |careful )?watch on|(?:on the )?phone to (?:the )?police|(?:phoned|phone) 999|mobile (?:patrol|unit|home)|phone (?:the )?police|(?:used|using|with) (?:a |an |the )?(?:power |cordless )?(?:drill|tools?|hammer|crowbar|screwdriver))\b/g," ")
        .replace(/\s+/g," ").trim();
      const hits=new Set(unsure?Appeals.mentions(s):Appeals.suggest(s));
      if(/\b(?:left|spared)\b/.test(s)&&!/\b(?:took|stole|broken|smashed|damage|open|unlocked|entered|forced|stolen|missing)\b/.test(s)){
        for(const t of hits)veto.add(t);
        continue;
      }
      for(const [tag,re] of scoredPatterns)if(re.test(s))hits.add(tag);
      if(/\b(?:motor|electric|e|push|pedal assist) bikes?\b/.test(s)&&!/\bbikes?\b/.test(s.replace(/\b(?:motor|electric|e|push|pedal assist) bikes?\b/g,"")))hits.delete("bicycle");

      if(/\b(?:look(?:ed)?|looking|saw|see|watched|peered|reached|threw|thrown|smashed|broke|shot|passed) (?:(?:a \w+|me|him|her|us|it|them|inside|outside) )?through\b/.test(s)&&!/\b(?:entered|entry|got in|access|climbed in|came in)\b/.test(s)){
        hits.delete("window entry");hits.delete("rear entry");hits.delete("roof entry");
      }
      if(hits.has("window damage")&&/\bwindow and (?:then )?(?:climbed|entered|got in|came in) through it\b/.test(s))hits.add("window entry");
      if(/\b(?:through|via) (?:an? |the )?(?:back|rear) (?:garden|gate|yard)\b/.test(s))hits.delete("rear entry");
      if(/\b(?:forced|prised|kicked|levered|jemmied) (?:open|in) (?:a |an |the |my |our )?(?:safe|box|drawer|cash box|till|cupboard|locker)\b/.test(s))hits.delete("forced entry");
      if(neg){for(const t of hits)veto.add(t);continue}
      if(!unsure)for(const [label,re] of observations)if(re.test(s))info.add(label);
      for(const t of hits)(unsure?review:auto).add(t);
    }
    for(const t of veto)if(auto.delete(t))review.add(t);
    for(const t of auto)review.delete(t);
    return {auto:[...auto],review:[...review],info:[...info],veto:[...veto]};
  }
  function selections(){
    const include=new Set(),exclude=new Set(),skip=new Set(),saved=new Set();
    const recheck=new Set();let lastVeto=new Set();
    function change(tag,yes,checked){
      if(!Appeals.tags.includes(tag))return;
      saved.delete(tag);recheck.delete(tag);
      if(yes){
        if(checked){include.add(tag);skip.delete(tag);exclude.delete(tag)}
        else{include.delete(tag);skip.add(tag)}
      }else if(checked){exclude.add(tag);include.delete(tag);skip.add(tag)}
      else exclude.delete(tag);
    }
    function resolve(text){
      const d=detect(text);
      const flagged=new Set([...d.veto,...d.review]);
      for(const t of flagged)if(!lastVeto.has(t)&&include.delete(t))recheck.add(t);
      lastVeto=flagged;
      for(const t of [...recheck])if(!lastVeto.has(t))recheck.delete(t);
      d.review=[...new Set([...d.review,...recheck])];
      d.auto=[...new Set([...d.auto,...saved])];
      const chosen=new Set([...include,...d.auto.filter(x=>!exclude.has(x)&&!skip.has(x))]);
      return {...d,chosen,absent:new Set(exclude),manual:new Set(include)};
    }
    function restoreDraft(tags){for(const t of tags)if(include.delete(t))saved.add(t)}
    function reset(){include.clear();exclude.clear();skip.clear();saved.clear();lastVeto.clear();recheck.clear()}
    return {change,resolve,reset,restoreDraft,clearDraft:()=>saved.clear()};
  }
  return {detect,selections};
});
