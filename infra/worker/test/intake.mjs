// Offline, disposable database. Synthetic public listings only.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import {registry,runIntake,intakeStatus,robotsPolicy} from '../src/intake.js';
import {parseListing,listingURLs,shortlist,digest} from '../src/intake-parse.js';

const now=Date.parse('2026-12-27T12:00:00Z'), hour=3600000;
const force=slug=>registry.forces.find(f=>f.slug===slug);
const west=force('west-yorkshire'), config={forces:[west]};
const article='https://www.westyorkshire.police.uk/news-appeals/demo-property';
const item=(url=article,title='Burglary appeal')=>`<item><title>${title}</title><link>${url}</link><pubDate>Sat, 26 Dec 2026 10:00:00 GMT</pubDate></item>`;
const rss=(items=item())=>`<?xml version="1.0"?><rss version="2.0"><channel>${items}</channel></rss>`;
const response=(s,kind='application/rss+xml',extra={})=>new Response(s,{headers:{'Content-Type':kind,...extra}});
const robots=()=>response('User-agent: *\nDisallow: /private/\nCrawl-delay: 4','text/plain');
function dbFor(t){
  const db=new DatabaseSync(':memory:');
  t.after(()=>db.close());
  for(const file of ['intake.sql','appeals.sql']) {
    const migration=readFileSync(new URL('../../'+file,import.meta.url),'utf8');
    db.exec(migration);db.exec(migration);
  }
  const DB={
    prepare(sql) {
      const stmt=db.prepare(sql);
      return {
        bind(...args){this.args=args;return this;},
        all(){return {results:stmt.all(...(this.args||[]))};},
        run(){return {meta:stmt.run(...(this.args||[]))};}
      };
    },
    batch(group) {
      db.exec('BEGIN');
      try {
        const result=group.map(x=>x.run());
        db.exec('COMMIT');
        return result;
      }catch(err){db.exec('ROLLBACK');throw err;}
    }
  };
  return {db,DB};
}
function once(env,match,time=now,overrides={}) {
  const get=async(url,opts)=>url.endsWith('/robots.txt')?robots():match(url,opts);
  return runIntake(env,{now:time,config,get,sleep:async()=>{},...overrides});
}
async function publicRow(env,time=now){
  return (await intakeStatus(env,time)).forces.find(x=>x.slug===west.slug);
}

test('Distinct force register and explicit internal-use gates',()=>{
  const rows=registry.forces;
  assert.equal(new Set(rows.map(f=>f.slug)).size,48);
  assert.equal(rows.filter(f=>f.scope==='Territorial').length,45);
  assert.equal(rows.filter(f=>f.area==='Wales'&&f.language.includes('cy')).length,4);
  assert.deepEqual(rows.filter(f=>f.enabled).map(f=>f.slug).sort(),['cnc','cumbria','west-yorkshire']);
  assert(rows.every(f=>!f.auto_publish&&(!f.enabled||f.terms&&f.feed&&f.use==='internal-feed')));
  assert(rows.every(f=>f.listing.startsWith('https://')));
});
test('Robots combines applicable groups, wildcard and end rules and honours specific agent limits',()=>{
  const rules='User-agent: *\nDisallow: /news/*/feed$\nUser-agent: *\nCrawl-delay: 60';
  assert.deepEqual(robotsPolicy(rules,[west.feed]),{allowed:false,delay:60});
  assert.deepEqual(robotsPolicy(rules+'\nAllow: /news/appeals/feed',[west.feed]),{allowed:true,delay:60});
  assert.equal(robotsPolicy(rules+'\nUser-agent: UKCrimeObservatory\nAllow: /\nRequest-rate: 2/80',[west.feed]).delay,40);
  assert.equal(robotsPolicy('User-agent: *\nDisallow: /search/all*',[force('cnc').feed]).allowed,true);
});
test('RSS and Atom require genuine items, same-origin article paths, no active markup or external entities',async()=>{
  const a=item(article+'?tracker=4','<![CDATA[Apêl yn dilyn byrgleriaeth]]>');
  const noise=item('https://www.example.org/news-appeals/offsite')+item(article+'#fragment');
  const found=parseListing(west,rss(a+item(article+'-other','Assault')+noise));
  assert.equal(found.length,2);
  assert.equal(found[0].kind,'property');
  assert.equal(found[0].url,article);
  assert.equal((await shortlist(found,now,west.slug)).length,1);
  assert.throws(()=>parseListing(west,'<!DOCTYPE html>'+rss()),/xml/);
  assert.throws(()=>parseListing(west,rss().slice(0,-3)),/xml/);
  assert.throws(()=>parseListing(west,'<rss><channel><!--'+item()+'--></channel></rss>'),/layout/);
  assert.throws(()=>parseListing(west,rss(item('https://www.westyorkshire.police.uk.example.org/news/offsite'))),/layout/);
  const atom='<feed><entry><title>Appeal for a stolen vehicle</title><updated>2026-12-27T10:00:00Z</updated><link rel="alternate" href="https://www.gov.uk/government/news/synthetic-demo"/><summary><![CDATA[<item>not a record</item>]]></summary></entry></feed>';
  const rec=parseListing(force('cnc'),atom);
  assert.equal(rec.length,1);
  assert.equal(rec[0].published,null,'an edit is not a publication date');
  assert.equal(rec[0].kind,'property');
});
test('Scottish archives keep navigation links and bound months across year boundary. PSNI enumerates two pages',()=>{
  const sc=force('scotland');
  const urls=listingURLs(sc,Date.parse('2027-01-01'));
  assert(urls[0].endsWith('/2027/january/')&&urls[1].endsWith('/2026/december/'));
  const anchor='<a href="/what-s-happening/news/2026/december/example-case/">Witness <b>housebreaking</b></a>';
  const rows=parseListing(sc,`<nav>${anchor}</nav><main>${anchor}</main><script>${anchor}</script>`);
  assert.equal(rows.length,1);
  assert.equal(rows[0].kind,'property');
  assert.equal(listingURLs(force('northern-ireland'),now)[1],'https://www.psni.police.uk/latest-news?page=1');
  assert.throws(()=>parseListing(sc,'<main>Empty template</main>'));
});
test('A successful empty shortlist differs from a failed parser, with no raw text in the database',async t=>{
  const env=dbFor(t);
  assert.equal((await publicRow(env)).state,'pending');
  await once(env,()=>response(rss(item(article,'Synthetic test assault'))));
  const result=await publicRow(env);
  assert.equal(result.state,'ok');assert.equal(result.items,1);assert.equal(result.queue,0);
  await once(env,()=>response('not RSS'),now+6*hour);
  assert.equal((await publicRow(env)).state,'review');
  assert.equal((await once(env,()=>response(rss()),now+96*hour)).attempted,0);
  const stored=JSON.stringify(env.db.prepare('SELECT * FROM intake_sources').all());
  assert.doesNotMatch(stored,/synthetic|demo-property/i);
});
test('Durable batch, one reviewer sample, title correction, and unchanged validators preserve prior decisions',async t=>{
  const env=dbFor(t),db=env.db;
  const input=rss(item()+item(article+'-2','Ordinary news')+item(article+'-3','Ordinary press notice'));
  const delays=[];
  const checks=await once(env,(url,options)=>{
    assert.equal(url,west.feed);
    assert.equal(options.redirect,'manual');
    return response(input,'application/rss+xml',{ETag:'"v1"'});
  },now,{sleep:async ms=>delays.push(ms)});
  assert.deepEqual(checks,{attempted:1,successful:1,failed:0});assert.deepEqual(delays,[4000]);
  assert.equal((await publicRow(env)).queue,2);
  const sourceKey=await digest(article);
  const existing=()=>db.prepare('SELECT * FROM intake_candidates WHERE key=?').get(sourceKey);
  assert.equal(existing().kind,'property');
  const report=JSON.stringify(await intakeStatus(env,now));
  assert(!report.includes(sourceKey)&&!report.includes('demo-property'));
  for (const table of ['intake_candidates','intake_hosts','intake_sources','intake_runs']) {
    assert.doesNotMatch(JSON.stringify(db.prepare('SELECT * FROM '+table).all()),/Burglary appeal|demo-property/);
  }
  db.prepare("INSERT INTO appeals_public(source_key,slug,checked,expires,state,document) VALUES(?,?,'2026-12-27','2027-01-05','active','[{\"id\":\"A111\"}]')").run(sourceKey,west.slug);
  assert.equal(existing().decision,'accepted');
  assert.equal((await once(env,()=>response(rss()),now+hour)).attempted,0);
  let condition;
  await once(env,(_,opts)=>{condition=opts.headers['If-None-Match'];return new Response(null,{status:304});},now+6*hour);
  assert.equal(condition,'"v1"');
  assert.equal((await publicRow(env,now+6*hour)).state,'unchanged');
  assert.equal(existing().decision,'accepted');
  await once(env,()=>response(rss(item(article,'Appeal withdrawn'))),now+12*hour);
  assert.equal(existing().decision,'pending');assert.equal(existing().kind,'withdrawal');
  assert.equal(db.prepare('SELECT state FROM appeals_public').get().state,'hold');
  assert.equal((await publicRow(env,now+26*hour)).state,'stale');
});
test('Denials stop future polling. Retry-After is honoured and no blocked result discards earlier coverage',async t=>{
  const env=dbFor(t);
  await once(env,()=>response(rss()));
  await once(env,()=>new Response('',{status:429,headers:{'Retry-After':'86400'}}),now+6*hour);
  const row=await publicRow(env,now+7*hour);
  assert.equal(row.state,'unavailable');assert.equal(row.last_success,new Date(now).toISOString());
  assert.equal((await once(env,()=>response(rss()),now+20*hour)).attempted,0);
  await once(env,()=>new Response('',{status:403}),now+31*hour);
  assert.equal((await publicRow(env,now+31*hour)).state,'blocked');
  assert.equal((await once(env,()=>response(rss()),now+100*hour)).attempted,0);
});
test('Robots exclusion prevents the listing request. No public errors include a destination',async t=>{
  const env=dbFor(t),urls=[];
  await once(env,null,now,{get:async u=>{urls.push(u);return response('User-agent: *\nDisallow: /','text/plain');}});
  assert.equal(urls.length,1);assert(urls[0].endsWith('/robots.txt'));
  assert.equal((await publicRow(env)).state,'blocked');
});
test('Parallel invocation leases, stale-feed gap persistence and all-or-nothing checkpoints',async t=>{
  const env=dbFor(t);
  const calls=await Promise.all([0,1].map(()=>once(env,()=>response(rss()))));
  assert.equal(calls.reduce((n,x)=>n+x.attempted,0),1);
  const old=env.db.prepare('SELECT overlap FROM intake_sources').get().overlap;
  env.db.exec("CREATE TRIGGER failbatch BEFORE UPDATE ON intake_sources BEGIN SELECT RAISE(ABORT,'simulate outage'); END;");
  const changed=()=>response(rss(item(article+'-next')));
  await assert.rejects(()=>once(env,changed,now+6*hour),/simulate outage/);
  assert.equal(env.db.prepare('SELECT COUNT(*) AS n FROM intake_candidates').get().n,1);
  assert.equal(env.db.prepare('SELECT overlap FROM intake_sources').get().overlap,old);
  env.db.exec('DROP TRIGGER failbatch');
  await once(env,changed,now+7*hour);
  assert.equal((await publicRow(env,now+7*hour)).state,'gap');
  await once(env,changed,now+13*hour);
  assert.equal((await publicRow(env,now+13*hour)).state,'gap');
});
test('Reject oversize XML, and an empty input or redirect never advances a checkpoint',async t=>{
  for(const make of [()=>response('a'.repeat(2097153)),()=>response(''),()=>new Response(null,{status:301})]){
    const env=dbFor(t);
    const result=await once(env,make);
    assert.equal(result.failed,1);
    const row=await publicRow(env);
    assert.equal(row.last_success,null);assert.equal(row.state,'review');
  }
});

test('Daily reconciliation identifies changed titles even when now excluded. Old queue records age out',async t=>{
  const env=dbFor(t);
  await once(env,()=>response(rss(),'text/xml',{etag:'"stable"'}));
  const key=await digest(article);
  env.db.prepare("INSERT INTO appeals_public(source_key,slug,checked,expires,state,document) VALUES(?,?,'2026-12-27','2027-01-05','active','[{\"id\":\"A111\"}]')").run(key,west.slug);
  let conditional=true;
  await once(env,(_,opts)=>{
    conditional=Boolean(opts.headers['If-None-Match']);
    return response(rss(item(article,'Two charged')));
  },now+12*hour);
  assert.equal(conditional,false);
  assert.equal(env.db.prepare('SELECT state FROM appeals_public').get().state,'hold');
  await once(env,()=>response(rss(item(article+'-fresh'))),now+100*24*hour);
  assert.equal(env.db.prepare('SELECT COUNT(*) AS n FROM intake_candidates').get().n,0);
  assert.equal(env.db.prepare('SELECT COUNT(*) AS n FROM intake_runs').get().n,1);
});

test('A monthly archive can be staged after clearance. Any failed page prevents partial writes',async t=>{
  const env=dbFor(t);
  const source={...force('scotland'),enabled:true,use:'internal-list',interval_hours:6};
  const config={forces:[source]};
  const first='<nav><a href="/what-s-happening/news/2026/december/synthetic-example/">Stolen tools</a></nav>';
  const second=first.replace('december','november');
  const failed=await once(env,url=>response(url.endsWith('december/')?first:'<div>layout changed</div>','text/html'),now,{config});
  assert.equal(failed.failed,1);
  assert.equal(env.db.prepare('SELECT COUNT(*) AS n FROM intake_candidates').get().n,0);
  const clean=dbFor(t);
  const ok=await once(clean,url=>response(url.endsWith('december/')?first:second,'text/html'),now,{config});
  assert.equal(ok.successful,1);
  assert.equal(clean.db.prepare('SELECT COUNT(*) AS n FROM intake_candidates').get().n,2);
});

test('A page approved before discovery is tracked and later edits hold it',async t=>{
  const approve=(db,key)=>db.prepare("INSERT INTO appeals_public(source_key,slug,checked,expires,state,document) VALUES(?,?,'2026-12-27','2027-01-05','active','[{\"id\":\"A111\"}]')").run(key,west.slug);
  const state=db=>db.prepare('SELECT state FROM appeals_public').get().state;
  const decision=(db,key)=>db.prepare('SELECT decision FROM intake_candidates WHERE key=?').get(key)?.decision;
  const key=await digest(article), other=item(article+'-other','Ordinary notice');
  for (const title of ['Burglary appeal','Ordinary appeal notice']) {
    const ctx=dbFor(t);
    approve(ctx.db,key);
    await once(ctx,()=>response(rss(item(article,title)+other)));
    assert.equal(decision(ctx.db,key),'accepted');
    assert.equal(state(ctx.db),'active');
    await once(ctx,()=>response(rss(item(article,'Two charged')+other)),now+6*hour);
    assert.equal(decision(ctx.db,key),'pending');
    assert.equal(state(ctx.db),'hold');
  }
  // A withdrawal seen on first discovery still holds the page.
  const gone=dbFor(t);
  approve(gone.db,key);
  await once(gone,()=>response(rss(item(article,'Appeal withdrawn'))));
  assert.equal(state(gone.db),'hold');
  // Rows left pending by the earlier behaviour are repaired.
  const legacy=dbFor(t);
  await once(legacy,()=>response(rss()));
  approve(legacy.db,key);
  legacy.db.exec("UPDATE intake_candidates SET decision='pending'");
  await once(legacy,()=>response(rss()),now+6*hour);
  assert.equal(decision(legacy.db,key),'accepted');
});
