// Only the explicitly reviewed projection can reach visitors. No stale fallback.
export const SITE_RELEASE = "v0.10.0";
const publicKeys = "id force nation place category start end published ref refType url tags summary checked expires".split(" ");

export async function activeRegister(db, day = new Date().toISOString().slice(0,10)) {
  const {results} = await db.prepare(
    "SELECT source_key,slug,revision,checked,expires,document FROM appeals_public WHERE state='active' AND checked<=? AND expires>=? ORDER BY source_key LIMIT 5001"
  ).bind(day, day).all();
  if (results.length>5000) throw Error("Split the active index before continuing");
  const ids = new Set(), versions=[], items=[];
  for (const row of results) {
    const records=JSON.parse(row.document);
    if (!Array.isArray(records) || !records.length) throw Error("Review required");
    for (const record of records) {
      if (record.checked!==row.checked || record.expires!==row.expires ||
          record.force!==row.slug || ids.has(record.id) || record.url!==records[0].url ||
          !publicKeys.every(k=>Object.hasOwn(record,k))) throw Error("Review required");
      ids.add(record.id);
      items.push(Object.fromEntries(publicKeys.map(k=>[k,record[k]])));
    }
    versions.push([row.source_key,row.revision]);
  }
  items.sort((a,b)=>a.id<b.id?-1:(a.id>b.id?1:0));
  const latest=field=>items.reduce((current,r)=>r[field]>current?r[field]:current,"")||day;
  return {data:{checked:latest("checked"),expires:latest("expires"),items},versions};
}

export async function expireReviews(db, day = new Date().toISOString().slice(0,10)) {
  return db.prepare("UPDATE appeals_public SET state='expired',document=NULL,revision=revision+1,updated=CURRENT_TIMESTAMP WHERE state='active' AND expires<?").bind(day).run();
}

export function publicCoverage(report,register, day = new Date().toISOString().slice(0,10)) {
  const nextWeek = new Date(Date.parse(day)+7*86400000).toISOString().slice(0,10);
  const forces = report.forces.map(force=>{
    const records=register.items.filter(r=>r.force===force.slug);
    return {...force,active:records.length,pages:new Set(records.map(x=>x.url)).size,
      categories:[...new Set(records.map(x=>x.category))].sort(),
      next_expiry:records.map(x=>x.expires).sort()[0]||null,
      due_pages:new Set(records.filter(r=>r.expires<=nextWeek).map(x=>x.url)).size};
  });
  return {checked:report.checked,as_of:day,release:SITE_RELEASE,forces};
}
