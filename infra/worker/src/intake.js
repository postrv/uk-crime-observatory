// Scheduled discovery only. No web request can select a URL, trigger a fetch,
// or move a candidate into the reviewed catalogue.
import sources from '../../../site/data/appeal-sources.json' with {type:'json'};
import {digest,listingURLs,parseListing,shortlist} from './intake-parse.js';

export const registry=sources;
const UA='UKCrimeObservatory/0.7 (+https://github.com/postrv/uk-crime-observatory)';
const HOUR=3600000;
const iso=n=>new Date(n).toISOString();
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));

function matches(path,pattern) {
  const end=pattern.endsWith('$');
  const parts=(end?pattern.slice(0,-1):pattern).split('*');
  if (!path.startsWith(parts[0])) return false;
  if (parts.length===1) return !end||path===parts[0];
  let pos=parts[0].length;
  const suffix=end?parts.pop():'';
  for (let i=1;i<parts.length;i++) {
    const next=path.indexOf(parts[i],pos);
    if (next<0) return false;
    pos=next+parts[i].length;
  }
  return !end || path.length-pos>=suffix.length && path.endsWith(suffix);
}

export function robotsPolicy(text, urls) {
  const groups=[];
  let group;
  for (const raw of text.split(/\r?\n/)) {
    const line=raw.split('#')[0].trim();
    const i=line.indexOf(':');
    if (i<1) continue;
    const k=line.slice(0,i).toLowerCase().trim(),v=line.slice(i+1).trim();
    if (k==='user-agent') {
      if (!group||group.rules.length) {
        group={agents:[],rules:[]};
        groups.push(group);
      }
      group.agents.push(v.toLowerCase());
    } else if (group&&['allow','disallow','crawl-delay','request-rate'].includes(k)) group.rules.push([k,v]);
  }
  const direct=groups.filter(g=>g.agents.includes('ukcrimeobservatory'));
  const rules=(direct.length?direct:groups.filter(g=>g.agents.includes('*'))).flatMap(g=>g.rules);
  let delay=0;
  for(const [k,v] of rules) {
    if(k==='crawl-delay') delay=Math.max(delay,Number(v));
    if(k==='request-rate') {
      const [count,seconds]=v.split('/').map(Number);
      delay=Math.max(delay,seconds/count);
    }
  }
  const allowed=urls.every(url=>{
    const {pathname,search}=new URL(url);
    let length=-1,pass=true;
    for (const [k,v] of rules) {
      if (!v||!['allow','disallow'].includes(k)||!matches(pathname+search,v)) continue;
      if (v.length>length || v.length===length && k==='allow') {
        length=v.length; pass=k==='allow';
      }
    }
    return pass;
  });
  return {allowed,delay};
}

class CheckFailure extends Error {
  constructor(state,retry=0) { super(state); this.state=state; this.retry=retry; }
}
async function readBounded(res,max) {
  const reader=res.body?.getReader();
  if (!reader) throw new CheckFailure('review');
  const decoder=new TextDecoder('utf-8',{fatal:true});
  let size=0,body='';
  try {
    for (;;) {
      const {value,done}=await reader.read();
      if(done)break;
      size+=value.byteLength;
      if (size>max) throw new CheckFailure('review');
      body+=decoder.decode(value,{stream:true});
    }
    return body+decoder.decode();
  } finally { await reader.cancel().catch(()=>{}); }
}
async function request(get,url,type,prior,now) {
  const headers={'User-Agent':UA,Accept:type==='robots'?'text/plain':type==='html'?'text/html':'application/rss+xml, application/atom+xml, application/xml, text/xml'};
  if (prior?.etag) headers['If-None-Match']=prior.etag;
  if (prior?.modified) headers['If-Modified-Since']=prior.modified;
  const res=await get(url,{redirect:'manual',headers,signal:AbortSignal.timeout(14000)});
  const status=res.status;
  if (status!==200) {
    await res.body?.cancel();
    if (status===304 && prior?.last_success && (prior.etag || prior.modified)) return {unchanged:true};
    if (type==='robots' && [404,410].includes(status)) return {body:''};
    const after=res.headers.get('Retry-After');
    const retry=after && /^\d+$/.test(after)?now+1000*Number(after):Date.parse(after)||0;
    if (!Number.isSafeInteger(retry)) throw new CheckFailure('review');
    if ([401,403,451].includes(status)) throw new CheckFailure('blocked');
    throw new CheckFailure(status===429||status>=500?'unavailable':'review',retry);
  }
  const mime=(res.headers.get('content-type')||'').split(';')[0].trim().toLowerCase();
  if (type==='robots'?mime!=='text/plain':type==='html'?mime!=='text/html':!['application/rss+xml','application/atom+xml','application/xml','text/xml'].includes(mime)) {
    await res.body?.cancel();
    throw new CheckFailure('review');
  }
  const body=await readBounded(res,type==='robots'?512000:2097152);
  const etag=res.headers.get('ETag'),modified=res.headers.get('Last-Modified');
  return {body,etag:etag && /^(?:W\/)?"[\w.:/-]{1,160}"$/.test(etag)?etag:null,
    modified:modified&&Number.isFinite(Date.parse(modified))?new Date(modified).toUTCString():null};
}

async function inspect(DB,source,prior,now,get,sleep) {
  const urls=listingURLs(source,now);
  const host=new URL(urls[0]);
  const rules=await request(get,new URL('/robots.txt',host).href,'robots',null,now);
  const policy=robotsPolicy(rules.body,urls);
  if (!policy.allowed) throw new CheckFailure('blocked');
  const delay=Math.max(source.min_delay_seconds,policy.delay);
  // Very long or unparseable restrictions require a reviewed scheduling change.
  if (!Number.isFinite(delay)||delay>60) throw new CheckFailure('review');
  const rows=new Map();
  // The first UTC polling window each day reconciles even a stuck validator.
  const conditional=urls.length===1 && now%(24*HOUR)>=source.interval_hours*HOUR;
  let response;
  for(const url of urls) {
    await sleep(1000*delay);
    response=await request(get,url,source.adapter==='rss'||source.adapter==='atom'?'xml':'html',conditional?prior:null,now);
    if (response.unchanged) return {state:'unchanged',candidates:[]};
    try {
      for(const row of parseListing(source,response.body)) rows.set(row.url,row);
    } catch { throw new CheckFailure('review'); }
  }
  const records=[...rows.values()].sort((a,b)=>(b.updated||b.published||'').localeCompare(a.updated||a.published||''));
  // Active pages approved before discovery have no candidate row yet. Track them too.
  const accepted=await DB.prepare(`SELECT key FROM intake_candidates WHERE decision='accepted' AND slug=?
    UNION SELECT source_key FROM appeals_public WHERE state='active' AND slug=? LIMIT 501`).bind(source.slug,source.slug).all();
  if (accepted.results.length>500) throw new CheckFailure('review');
  let candidates;
  try { candidates=await shortlist(records,now,source.slug,new Set(accepted.results.map(r=>r.key))); } catch { throw new CheckFailure('review'); }
  // Save enough markers for a short feed. A broken overlap stays visible until reconciliation.
  const previous=new Set(prior?.overlap?JSON.parse(prior.overlap):[]);
  const first=await Promise.all(records.slice(0,10).map(r=>digest(r.url)));
  let overlap=!previous.size || first.some(key=>previous.has(key));
  if (!overlap) {
    for (const row of records.slice(10)) {
      if (previous.has(await digest(row.url))) { overlap=true;break; }
    }
  }
  return {state:overlap?'ok':'gap',items:records.length,candidates,
    overlap:JSON.stringify(first),etag:urls.length===1?response.etag:null,modified:urls.length===1?response.modified:null};
}

async function poll(DB,source,prior,now,get,sleep) {
  const host=new URL(source.feed||source.listing).hostname,owner=crypto.randomUUID();
  const take=await DB.prepare(`INSERT INTO intake_hosts(host,owner,busy_until) VALUES(?,?,?)
    ON CONFLICT(host) DO UPDATE SET owner=excluded.owner,busy_until=excluded.busy_until
    WHERE intake_hosts.busy_until<=?`).bind(host,owner,now+5*60000,now).run();
  if (!take.meta.changes) return null;
  let result;
  try { result=await inspect(DB,source,prior,now,get,sleep); }
  catch(e) { result={state:e.state||'unavailable',retry:e.retry||0,candidates:[]}; }
  const stamp=iso(now),success=['ok','unchanged','gap'].includes(result.state);
  const failures=success?0:(prior?.failures||0)+1;
  const hours=source.interval_hours*Math.pow(2,Math.min(failures,4));
  const next=Math.max(now+hours*HOUR,result.retry||0);
  const replace=success&&result.state!=='unchanged';
  const items=replace?result.items:prior?.items??null;
  const gap=prior?.gap_since || (result.state==='gap'?stamp:null);
  const group=result.candidates;
  const statements=[];
  // Keep D1 batches small even for a busy feed. Candidate routing and checkpoint
  // advance together. A title edit returns an accepted/dismissed item for review.
  // A page already live when first discovered starts as accepted. Withdrawal
  // notices stay pending so the hold trigger in appeals.sql still fires.
  if(group.length) statements.push(DB.prepare(`INSERT INTO intake_candidates
    (key,slug,first_seen,last_seen,published,kind,fingerprint,decision)
    SELECT json_extract(value,'$.key'),?,?,?,json_extract(value,'$.published'),json_extract(value,'$.kind'),
        json_extract(value,'$.fingerprint'),
        CASE WHEN json_extract(value,'$.kind')<>'withdrawal' AND EXISTS(SELECT 1 FROM appeals_public
          WHERE source_key=json_extract(value,'$.key') AND state='active') THEN 'accepted' ELSE 'pending' END
        FROM json_each(?) WHERE 1
    ON CONFLICT(key) DO UPDATE SET
      last_seen=excluded.last_seen,published=excluded.published,kind=excluded.kind,
      decision=CASE WHEN excluded.fingerprint<>intake_candidates.fingerprint THEN 'pending'
        WHEN excluded.decision='accepted' THEN 'accepted' ELSE intake_candidates.decision END,
      fingerprint=excluded.fingerprint`)
    .bind(source.slug,stamp,stamp,JSON.stringify(group)));
  const carry=k=>replace?result[k]:prior?.[k]??null;
  statements.push(DB.prepare(`INSERT INTO intake_sources
    (slug,state,last_attempt,last_success,next_due,failures,items,overlap,gap_since,etag,modified) VALUES(?,?,?,?,?,?,?,?,?,?,?)
    ON CONFLICT(slug) DO UPDATE SET state=excluded.state,last_attempt=excluded.last_attempt,
      last_success=excluded.last_success,next_due=excluded.next_due,failures=excluded.failures,
      items=excluded.items,overlap=excluded.overlap,gap_since=excluded.gap_since,
      etag=excluded.etag,modified=excluded.modified`)
    .bind(source.slug,result.state,stamp,success?stamp:prior?.last_success??null,next,failures,items,carry('overlap'),gap,carry('etag'),carry('modified')));
  statements.push(DB.prepare('INSERT INTO intake_runs(slug,checked,state,items,shortlist,sample) VALUES(?,?,?,?,?,?)')
    .bind(source.slug,stamp,result.state,success?items:null,replace?group.filter(x=>x.kind!=='sample').length:null,
      replace?group.filter(x=>x.kind==='sample').length:null));
  statements.push(DB.prepare('UPDATE intake_hosts SET busy_until=? WHERE host=? AND owner=?')
    .bind(now+5*60000,host,owner));
  await DB.batch(statements);
  return success;
}

// Authorised cron only. The optional dependency overrides support deterministic tests.
export async function runIntake(env,{now=Date.now(),get=fetch,sleep=wait,config=registry}={}) {
  const DB=env.DB;
  const status=await DB.prepare('SELECT * FROM intake_sources').all();
  const saved=new Map(status.results.map(row=>[row.slug,row]));
  const summary={attempted:0,successful:0,failed:0};
  for (const source of config.forces) {
    const prior=saved.get(source.slug);
    if (!source.enabled || source.auto_publish!==false ||
        (source.feed?source.use!=='internal-feed':source.use!=='internal-list') ||
        !source.interval_hours || ['blocked','review'].includes(prior?.state) || prior?.next_due>now) continue;
    const ok=await poll(DB,source,prior,now,get,sleep);
    if (ok===null) continue;
    summary.attempted++;
    summary[ok?'successful':'failed']++;
  }
  if (summary.attempted || now%(24*HOUR)<900000) await DB.batch([
    DB.prepare('DELETE FROM intake_candidates WHERE last_seen<?').bind(iso(now-60*24*HOUR)),
    DB.prepare('DELETE FROM intake_runs WHERE checked<?').bind(iso(now-90*24*HOUR))
  ]);
  return summary;
}

export async function intakeStatus(env,now=Date.now()) {
  const [sources,counts]=await Promise.all([
    env.DB.prepare('SELECT slug,state,last_attempt,last_success,items,gap_since FROM intake_sources').all(),
    env.DB.prepare("SELECT slug,COUNT(*) AS n,MIN(first_seen) AS oldest FROM intake_candidates WHERE decision='pending' GROUP BY slug").all()
  ]);
  const states=new Map(sources.results.map(x=>[x.slug,x]));
  const queues=new Map(counts.results.map(x=>[x.slug,x]));
  return {...registry,forces:registry.forces.map(f=>{
    const row=states.get(f.slug),q=queues.get(f.slug);
    let state=f.enabled?row?.state||'pending':'manual';
    if (['ok','unchanged'].includes(state)) {
      if (now-Date.parse(row.last_success)>f.interval_hours*2*HOUR) state='stale';
      else if (row.gap_since) state='gap';
    }
    return {...f,state,last_attempt:row?.last_attempt||null,last_success:row?.last_success||null,
      items:row?.items??null,queue:q?.n||0,oldest_pending:q?.oldest||null,gap_since:row?.gap_since||null};
  })};
}
