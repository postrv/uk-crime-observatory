// Public listing parsers. No article downloads. Transient labels are reduced to fingerprints before persistence.
const word = /\b(?:burgl\w*|stol(?:e|en)|theft\w*|housebreak\w*|break[- ]?ins?|shoplift\w*|criminal damage|vehicle crime|bike theft|arson|burgleriaeth\w*|bwrgleriaeth\w*|byrgleriaeth\w*|lladrad\w*|dwyn|ddwyn|dwyll|difrod troseddol|tân bwriadol)\b/i;
const sensitive = /\b(?:missing (?:person|child)|charged|sentenced|jailed|arrested|homicide|murder|domestic abuse|sexual|rape|assault|plentyn coll|ar goll|llofrudd\w*|rhywiol)\b/i;
const withdrawn = /\b(?:withdrawn|no longer appealing|appeal closed|appeal (?:has been )?cancelled|ap[eê]l wedi dod i ben|tynnu.+yn [oô]l)\b/i;

const entity = v => v.replace(/&(amp|apos|quot|gt|lt|nbsp|#\d{1,7}|#x[\da-f]{1,6});/gi, (_, name) => {
  if (name[0] !== '#') return ({amp:'&',apos:"'",quot:'"',gt:'>',lt:'<',nbsp:' '})[name.toLowerCase()];
  const n = name[1].toLowerCase() === 'x' ? parseInt(name.slice(2), 16) : +name.slice(1);
  return n <= 0x10ffff ? String.fromCodePoint(n) : ' ';
});
const attr = (s,k) => entity(new RegExp(`\\s${k}\\s*=\\s*(["'])([^"']*)\\1`,'i').exec(s)?.[2] || '');
const date = raw => raw && Number.isFinite(Date.parse(raw)) ? new Date(raw).toISOString() : null;
export const digest = async s => {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  return Array.from(new Uint8Array(buf), n=>n.toString(16).padStart(2,'0')).join('');
};

function canonical(source, raw) {
  if (!raw || raw.length > 900 || /[\\\s]/.test(raw)) return null;
  const home = new URL(source.feed || source.listing);
  let u;
  try { u = new URL(raw, home); } catch { return null; }
  if (home.origin !== u.origin || u.username || u.password || u.protocol !== 'https:' ||
      !/^\/(?:news(?:-article|-appeals)?|latest-news|what-s-happening\/news|government\/news|newyddion)\/[A-Za-z0-9_./%~-]+$/.test(u.pathname) ||
      /(?:\/category\/|\/page\/|%2f|%5c|%00)/i.test(u.pathname)) return null;
  // URLs with only a query identifier are intentionally unsupported.
  if (!/[a-z0-9_-]{6,}\/?$/i.test(u.pathname) || u.pathname === new URL(source.listing).pathname) return null;
  if (source.adapter === 'archive' && !/\/20\d\d\/[a-z]+\/[a-z0-9._%-]+\/?$/i.test(u.pathname)) return null;
  return u.origin + u.pathname;
}

// Deliberately narrow XML subset for the registered RSS 2.0 and Atom formats.
// Keep only direct item children. CDATA, comments and descriptions cannot create entries.
function feedRows(xml, atom) {
  if (/<!(?:DOCTYPE|ENTITY)|\0/i.test(xml)) throw Error('xml');
  const tags=[], rows=[];
  const token = /<!--[\s\S]*?-->|<!\[CDATA\[[\s\S]*?\]\]>|<\?[\s\S]*?\?>|<\/?[A-Za-z_][^<>]{0,4096}>|[^<]+/gy;
  let current, pos=0, root='';
  while (pos < xml.length) {
    const t=token.exec(xml)?.[0];
    if (!t) throw Error('xml');
    pos=token.lastIndex;
    if (t.startsWith('<!--') || t.startsWith('<?')) continue;
    if (t[0] !== '<' || t.startsWith('<![')) {
      if (current && tags.length === current.depth + 1) {
        const k=tags.at(-1);
        if (['title','pubDate','published','link','updated'].includes(k))
          current[k]=(current[k]||'')+(t[0]==='<'?t.slice(9,-3):entity(t));
      } else if (tags.length===0 && t.trim()) throw Error('xml');
      continue;
    }
    const name=/^<\/?([\w:.-]+)/.exec(t)[1];
    if (t.startsWith('</')) {
      if (tags.at(-1)!==name) throw Error('xml');
      if (current && current.depth===tags.length) { rows.push(current); current=null; }
      tags.pop();
      continue;
    }
    if (!tags.length) {
      if (root) throw Error('xml');
      root=name;
    }
    if (atom && name==='entry' && tags.length===1 ||
        !atom && name==='item' && tags.length===2 && tags[1]==='channel') {
      current={depth:tags.length+1};
    }
    if (current && tags.length===current.depth && atom && name==='link' &&
        ['alternate',''].includes(attr(t,'rel'))) current.link=attr(t,'href');
    if (!t.endsWith('/>')) tags.push(name);
    if (tags.length>30 || rows.length>1200) throw Error('bounds');
  }
  if (tags.length || root!==(atom?'feed':'rss') || !rows.length) throw Error('layout');
  return rows.map(r=>({url:r.link?.trim(),title:r.title,published:date(r.pubDate||r.published),updated:date(r.updated)}));
}

function htmlRows(html) {
  const safe=html.replace(/<!--[\s\S]*?-->|<(script|style|template|noscript)\b[^>]*>[\s\S]*?<\/\1>/gi,'');
  const rows=[];
  for (const m of safe.matchAll(/(<a\b[^<>]{0,1800}>)([\s\S]{0,3500}?)<\/a\s*>/gi)) {
    rows.push({url:attr(m[1],'href'),title:entity(m[2].replace(/<[^>]*>/g,' ')),published:null});
    if (rows.length>2500) throw Error('bounds');
  }
  return rows;
}

export function listingURLs(source, time) {
  if (source.adapter==='rss'||source.adapter==='atom') return [source.feed];
  if (source.adapter==='archive') {
    const day = new Date(time);
    const months = 'january february march april may june july august september october november december'.split(' ');
    return [0,1].map(offset=>{
      const m=new Date(Date.UTC(day.getUTCFullYear(),day.getUTCMonth()-offset,1));
      return new URL(`${m.getUTCFullYear()}/${months[m.getUTCMonth()]}/`,source.listing).href;
    });
  }
  const urls=[source.listing];
  if (source.slug==='northern-ireland') urls.push(new URL('?page=1',source.listing).href);
  return urls;
}

export function parseListing(source, body) {
  const raw = ['rss','atom'].includes(source.adapter) ? feedRows(body, source.adapter==='atom') : htmlRows(body);
  const unique=new Map();
  for (const item of raw) {
    const url=canonical(source,item.url);
    const label=item.title?.trim().normalize('NFC').replace(/\s+/g,' ');
    if (!url || !label || label.length>600 || unique.has(url)) continue;
    const kind=withdrawn.test(label)?'withdrawal':sensitive.test(label)?'skip':word.test(label)?'property':'sample';
    unique.set(url,{url,kind,published:item.published,updated:item.updated,signature:[item.published,item.updated,label].join('|')});
  }
  if (!unique.size || (['rss','atom'].includes(source.adapter) && unique.size*2<raw.length)) throw Error('layout');
  return [...unique.values()];
}

// One independently chosen off-keyword title per UTC day for a reviewer to audit.
// The seed is stable across retries. Neither names nor text are persisted.
export async function shortlist(rows, now, slug, accepted=new Set()) {
  const fresh=rows.filter(r=>{
    const dt=Date.parse(r.updated || r.published);
    return r.kind!=='skip' && (!Number.isFinite(dt) || dt<=now+300000 && dt>=now-30*86400000);
  });
  const selected=fresh.filter(r=>r.kind!=='sample');
  const samples=fresh.filter(r=>r.kind==='sample');
  if (samples.length) {
    const seed=await digest(slug+'|'+new Date(now).toISOString().slice(0,10));
    selected.push(samples[parseInt(seed.slice(0,8),16)%samples.length]);
  }
  // A renamed or newly excluded item can refer to a previously accepted
  // source. In that case compare its fingerprint regardless of the screen.
  if (accepted.size) {
    const selectedURLs=new Set(selected.map(r=>r.url));
    for (const row of rows) {
      if (selectedURLs.has(row.url) || !accepted.has(await digest(row.url))) continue;
      selected.push({...row,kind:row.kind==='skip'?'sample':row.kind});
    }
  }
  if (selected.length>100) throw Error('overflow');
  return Promise.all(selected.map(async row=>({
    key:await digest(row.url),fingerprint:await digest(row.signature),kind:row.kind,published:row.published
  })));
}
