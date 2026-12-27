"""Read the fixed v0.6 UK source releases. Run with --build or --check from the repo root.

The pinned v0.5 panels are read only. The generated site panels are compact, explicitly
versioned aggregate series. No incident IDs, coordinates or user input are involved.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import re
import urllib.request
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
HIST = ROOT / 'data/historical'
DEST = ROOT / 'site/data'
MANIFEST = ROOT / 'data/nations_sources_v6.json'
DISTRICT_ALIASES = {'The Vale of Glamorgan': 'Vale of Glamorgan'}
DISTRICT_PANEL = HIST / 'police_uk_district_monthly_2017_2026.csv'
DISTRICT_HASH = 'c3e9379ad2a3c838abc028d7c16e945780c2cbd4757726d02ee49a1571b7272d'
VERSION = '2026-12-27.1'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def district_rows():
    """Yield the corrected v0.6 panel in v0.5 CSV schema, in monthly batches.

    W06000014 has two mutually exclusive source labels on individual Police.uk
    rows. Add their counts by month and category, but do not create absent rows.
    The source file is immutable and retained for v0.5 reproduction.
    """
    require(digest(DISTRICT_PANEL) == DISTRICT_HASH, 'Unexpected district input version')
    last = ''
    with DISTRICT_PANEL.open(encoding='utf-8', newline='') as f:
        for month, records in groupby(csv.DictReader(f), key=lambda r: r['month']):
            require(month > last, 'District file is not in chronological order')
            last = month
            cells, origins = {}, set()
            for row in records:
                label = row['district_harmonised']
                origin = label, row['category']
                require(origin not in origins, f'Repeated district cell {origin}')
                origins.add(origin)
                area = DISTRICT_ALIASES.get(label, label)
                if area == 'Vale of Glamorgan':
                    require(row['primary_force_id'] == 'south-wales', 'Check Vale geography')
                    row.update(district_harmonised=area, boundary_harmonised='1')
                key = area, row['category']
                if key in cells:
                    row['count'] = str(int(cells[key]['count']) + int(row['count']))
                cells[key] = row
            for key in sorted(cells):
                yield cells[key]


def read(path):
    return json.loads(path.read_bytes())


def encode(data):
    return (json.dumps(data, separators=(',', ':'), ensure_ascii=False, allow_nan=False) + '\n').encode()


def months(start, count):
    y, m = map(int, start.split('-'))
    return [f'{i//12:04}-{i%12+1:02}' for i in range(y*12+m-1, y*12+m+count-1)]


def get_inputs(cache, manifest, refresh):
    cache.mkdir(exist_ok=True, parents=True)
    for name, entry in manifest['files'].items():
        dest = cache / name
        if not dest.exists() or refresh:
            req = urllib.request.Request(entry['url'], headers={'User-Agent': 'UK Crime Observatory public data / 0.6'})
            with urllib.request.urlopen(req, timeout=80) as response:
                raw = response.read(entry['bytes']+1)
            require(sha256(raw).hexdigest() == entry['sha256'], f'Review source revision before replacing {name}')
            dest.write_bytes(raw)
        require(digest(dest) == entry['sha256'], f'Unexpected contents in {name}')


def panel(name, title, geography, source, note, dates, metrics, categories, values, **extras):
    # The key is a tuple of (area, category, measure). Omitted positions are unknown.
    n = len(dates)
    require(len(dates) == len(set(dates)), 'Repeated period')
    records = {}
    for (area, cat, metric), row in sorted(values.items()):
        require(len(row) == n, 'Unexpected series length')
        records.setdefault(area, {})[str(categories.index(cat)) + '.' + str(metrics.index(metric))] = row
    return dict(id=name, title=title, geography=geography, source=source, note=note,
                vintage=VERSION, dates=dates, metrics=metrics, categories=categories,
                areas=list(records), values=records, **extras)


def put(values, key, i, n, value):
    row = values.setdefault(key, [None] * n)
    require(row[i] is None, 'Duplicate cell')
    row[i] = value


def strings(book):
    return [''.join(row.itertext()).strip() for row in ET.fromstring(book.read('xl/sharedStrings.xml'))]


def gmp(cache, ref):
    dates, categories, values = months('2019-10', 84), [], {}
    metric = 'Crimes recorded'
    with ZipFile(cache/'gmp.xlsx') as book:
        # GMP uses strict OOXML and cached formula results. Read only the published block.
        ss = strings(book)
        for i in range(3, 9):
            sheet = ET.fromstring(book.read(f'xl/worksheets/sheet{i}.xml')).find('{*}sheetData')
            def cells(row):
                return [ss[int(c.findtext('{*}v'))] if c.get('t') == 's' else c.findtext('{*}v') for c in row]
            require([d[:7] for d in cells(sheet[0])][:86] == months('2019-08', 86), 'GMP dates')
            category = cells(sheet[2])[0]
            categories.append(category)
            for row in sheet[3:18]:
                area, *entries = cells(row)
                require(entries[:2] == ['0', '0'] and entries[86:] == ['#REF!']*3, 'GMP edge columns changed')
                values[(area, category, metric)] = list(map(int, entries[2:86]))
            for row in zip(*(v for (a, c, m), v in values.items() if c == category), strict=True):
                require(row[0] == sum(row[1:]) and row[0] > 0, 'GMP district totals')
    return panel('gmp', 'Greater Manchester', 'Policing district', ref,
                 'GMP groups crimes by recording date. The 13 districts include Manchester Airport. Unknown is a separate allocation. Six categories are available. Force totals reconcile including Unknown. All six categories show only zeros for August and September 2019, so these months are withheld. Invalid formulas after September 2026 are excluded.',
                 dates, [metric], categories, values, first='GMP', status='Selected crimes', files=['gmp.xlsx'])


def psni(cache, ref):
    dates = months('2024-12', 24)
    with ZipFile(cache/'psni.xlsx') as book:
        # The first published pivot cache holds the same dimensions as Pivot Table-Crime.
        info = ET.fromstring(book.read('xl/pivotCache/pivotCacheDefinition1.xml')).find('{*}cacheFields')
        fields = {f.get('name'): [v.get('v').strip() for v in f.find('{*}sharedItems')] for f in info}
        require(list(fields)==['Calendar_Year','Month','Policing_District','Crime_Type','Data_Measure','Count'], 'PSNI dimensions')
        data = ET.fromstring(book.read('xl/pivotCache/pivotCacheRecords1.xml'))
    periods = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()
    values = {}
    metrics, cats, places = (fields[key] for key in ('Data_Measure','Crime_Type','Policing_District'))
    for row in data:
        y, mon, area, category, met = [items[int(c.get('v'))] for items,c in zip(fields.values(),row) if items]
        value = float(row[-1].get('v'))
        require(value >= 0 and (met == metrics[2] or value.is_integer()), 'PSNI value')
        put(values, (area, category, met), dates.index(f'{y}-{periods.index(mon)+1:02}'), 24,
            int(value) if value.is_integer() else value)
    rates, pending = [], {}
    for area in places:
        for category in cats:
            for i,(crime, outcome, rate) in enumerate(zip(*(values[(area,category,met)] for met in metrics), strict=True)):
                require((rate is None) == (crime == 0), 'PSNI missing rate')
                if crime and abs(rate-100*outcome/crime) > .05001:
                    require(category==cats[0] and dates[i]>='2026-04', 'Check PSNI rate')
                    rates.append([area,dates[i]])
    for met in metrics[:2]:
        for cat in cats:
            for i,row in enumerate(zip(*(values[(area,cat,met)] for area in places), strict=True)):
                gap = row[0] - sum(row[1:])
                if gap:
                    require(gap>0 and met==metrics[0] and cat==cats[0] and dates[i]>='2026-04', 'PSNI districts')
                    pending[dates[i]] = gap
    require(len(pending)==7 and len(rates)==26, 'Review PSNI revision')
    return panel('psni', 'Northern Ireland', 'Policing district', ref,
                 'PSNI counts sanctions by the month applied, even for older crimes. The published monthly rate can exceed 100%. In 26 recent total cells it differs from dividing the two displayed counts. Blank rates have zero recorded crimes. Recent classifications may be incomplete. These figures overlap Police.uk. Do not add the two sources.',
                 dates, metrics, cats, values, first='Northern Ireland', status='Official monthly', files=['psni.xlsx'], rateCaveats=rates, unallocated=pending)


def official(cache, ref):
    dates = [f'{y}/{y+1}' for y in range(1996, 2026)]
    values, metrics, codes = {}, ['Crimes or offences recorded','Rate per 10,000 people'], {}
    with (cache/'annual').open(encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            c, area = row['Crime Or Offence'], row['GeographyName']
            require(codes.setdefault(area, row['GeographyCode']) == row['GeographyCode'], 'Council code')
            met = {'Count':metrics[0], 'Ratio':metrics[1]}[row['Measurement']]
            put(values, (area,c,met), dates.index(row['DateCode']), len(dates), int(row['Value']))
    cats = sorted({key[1] for key in values})
    exceptions = []
    for cat in cats:
        arrays = [values[(a,cat,metrics[0])] for a in ['Scotland']+sorted(set(codes)-{'Scotland'})]
        for i,row in enumerate(zip(*arrays, strict=True)):
            if not all(x is None for x in row) and (None in row or row[0] != sum(row[1:])):
                exceptions.append([cat,dates[i]])
    require(exceptions==[['Crimes: Group 3: Theft by opening lockfast places','1999/2000']], 'Council totals')
    return panel('annual', 'Scotland · official', 'Council area', ref,
                 'Scottish Government figures use the financial year of police recording. Crimes and offences are distinct Scottish groupings. Rate is per 10,000 residents. A blank means the selected category has no published value. Classifications and legislation have changed over this period.',
                 dates, metrics, cats, values, codes=codes, first='Scotland', status='Official annual', files=['annual'], caveats=exceptions)


def wards(cache, ref, kind):
    dates = months('2019-04',81)
    groups = {}
    names = {'Western Isles - Eilean Siar': 'Na h-Eileanan Siar'}
    files, values, broad, totals = [], {}, set(), Counter()
    metric = {'recorded':'Recorded by raised date', 'detected':'Detected by detection date'}[kind]
    # Read fixed, SHA-verified 10-column extracts. Some early files have >400k
    # trailing formatted empty rows. Splitting once by row keeps work linear.
    for file in sorted(cache.glob(f'mmw_{kind}_*.xlsx')):
        files.append(file.name)
        with ZipFile(file) as book:
            labels = strings(book)
            raw = book.read('xl/worksheets/sheet1.xml')
        rows = raw.split(b'<row ')[1:]
        header = [labels[int(i)].lower() for i in re.findall(rb'<v>([^<]+)</v>',rows[0])]
        require(len(header)==10 and header[0]=='psos_mmw_name' and header[9].startswith(kind), 'Ward headers')
        for row in rows[1:]:
            parts = re.findall(rb'<v>([^<]+)</v>',row)
            if not parts:
                continue
            require(len(parts)==10, 'Incomplete ward row')
            w, d, _, y, m, f, g, l, _, value = map(int,parts)
            require(1 <= g <= 8 and 1 <= m <= 12 and value >= 0, 'Ward value')
            council = names.get(labels[d],labels[d])
            district = labels[w].lstrip('.')
            area = council+' / '+district
            i = (y-2019)*12+m-4
            require(0 <= i < 81, 'Ward month')
            totals[i] += value
            group = f'Group {g} · {labels[l]}'
            require(groups.setdefault(g, group)==group, 'Ward classification changed')
            # These summaries use broad published groups. Never fill empty months with zero.
            cats = [group, 'Groups 1–5 · Crimes' if g < 6 else 'Groups 6–8 · Offences']
            if labels[f] in ('Robbery','Theft by shoplifting','Theft from a motor vehicle - not elsewhere classified'):
                cats.append(labels[f])
            if 'housebreaking' in labels[f].lower():
                cats.append('Housebreaking · including attempts')
            for level in [area, council+' / All locations']:
                for cat in cats:
                    key = level,cat,metric
                    if key not in values:
                        values[key] = [None]*81
                    track = values[key]
                    track[i] = (track[i] or 0)+value
            broad.update(cats)
    require(len(files)==7 and len(totals)==81, 'Ward archive coverage')
    categories = ['Groups 1–5 · Crimes','Groups 6–8 · Offences']+[groups[g] for g in sorted(groups)]
    categories.extend(sorted(broad-set(categories)))
    return panel(kind, 'Scotland · '+kind+' by ward', 'Council and ward', ref,
                 'Provisional Police Scotland management figures. Counted by '+('raised date' if kind=='recorded' else 'detection date, which may follow recording by months')+'. No detection rate can be inferred. Unknown locations are included in council sums. Ward labels and boundaries may change. No published cell means a gap here. Avoid direct comparisons with official annual totals or across pandemic restrictions.',
                 dates, [metric], categories, values, first='City of Edinburgh / All locations', status='Provisional monthly', files=files)


def local_panels():
    availability = read(ROOT/'data/police_uk_health.json')
    api = {f['id']:f['months'] for f in availability['forces']}
    archive = read(HIST/'police_uk_monthly_coverage_2017_2026.json')
    dates = archive['months']
    warnings = {(r['force_id'],r['month']) for r in archive['partial_upload_warnings']}
    status, name, totals, conflicts = {}, {}, defaultdict(Counter), []
    for code, meta in archive['forces'].items():
        name[code] = meta['force_name']
        status[name[code]] = states = []
        for month in dates:
            a = meta['monthly_totals'].get(month,0)
            b = api[code].get(month,{}).get('street_crime')
            if b is not None and bool(a) != (b != 'missing'):
                state = 'conflict'
                conflicts.append(dict(area=name[code],month=month,archive=a or None,api=b))
            elif not a:
                state = 'missing'
            elif (code, month) in warnings:
                state = 'partial'
            else:
                state = b or 'archive'
            states.append(state)
    rows, categories = {}, set()
    metric = 'Published street rows'
    with (HIST/'police_uk_monthly_2017_2026.csv').open(encoding='utf-8', newline='') as f:
        for row in csv.DictReader(f):
            code,cat = row['force_id'], row['category']
            i = dates.index(row['month'])
            categories.add(cat)
            totals[code][row['month']] += int(row['count'])
            put(rows,(name[code],cat,metric),i,len(dates),int(row['count']))
    for code in name:
        require(totals[code] == Counter(archive['forces'][code]['monthly_totals']), 'Archive totals')
    for code in name:
        for cat in categories:
            rows.setdefault((name[code],cat,metric),[None]*len(dates))
    ref = 'https://data.police.uk/data/archive/'
    p = panel('providers', 'Police.uk · providers', 'Reporting provider', ref,
              '43 territorial police forces in England and Wales, BTP and PSNI. Counts are anonymised street rows. Missing or conflicting months prevent comparison. Frauds reported outside this feed are excluded. Only shown providers have records here.',
              dates,[metric],sorted(categories),rows,first='South Wales',status='Archive and API audit',
              quality=status, conflicts=conflicts, apiAsOf=availability['metadata']['generated_at_utc'])
    # Expose corrected district counts separately. Months missing in the primary
    # force were removed by the original importer before our alias aggregation.
    rows, owners = {}, {}
    aliases = Counter()
    for row in district_rows():
        area, cat = row['district_harmonised'], row['category']
        force = name[row['primary_force_id']]
        require(force==owners.setdefault(area,force), 'District force changed')
        put(rows,(area,cat,metric),dates.index(row['month']),len(dates),int(row['count']))
        if area=='Vale of Glamorgan':
            aliases[row['month']]+=int(row['count'])
    require(sum(aliases.values())==94551 and aliases['2023-05']==863 and aliases['2023-06']==928,
            'Vale reconciliation')
    d = panel('districts','England and Wales · districts', 'District',ref,
              'District estimates from Police.uk small-area labels. Provider status refers to the primary force alone. Non-mapped records can be missing. Unlisted categories are left blank. W06000014 combines two Vale of Glamorgan spellings without changing the archived total.',
              dates,[metric],sorted(categories),rows,first='Vale of Glamorgan',status='Harmonised v0.6',
              quality=status,owners=owners,apiAsOf=availability['metadata']['generated_at_utc'])
    return [p,d]


def reconcile_scotland(official_data, ward_data):
    # Coverage diagnostic, not an adjustment. Include unknown-location rows in
    # the council totals. Compare only like periods and aligned broad groups.
    rows = {}
    for area in official_data['areas']:
        if area == 'Scotland':
            continue
        reports = ward_data['values'][area+' / All locations']
        pairs = {}
        for i in range(6):
            fy = official_data['dates'][23+i]
            for key in range(1,9):
                a = official_data['values'][area][f'{key}.0'][23+i]
                b = reports[f'{key+1}.0'][12*i:12*i+12]
                if len(b)==12 and None not in b:
                    pairs[f'{fy}.{key}'] = [a, sum(b)]
        rows[area] = pairs
    return rows


def summary(data, digest_text):
    row = {k:data[k] for k in ('id','title','status','geography','source')}
    row.update(areas=len(data['areas']), categories=len(data['categories']),
               start=data['dates'][0],end=data['dates'][-1],sha256=digest_text,
               cells=sum(v is not None for m in data['values'].values() for r in m.values() for v in r))
    return row


def build(cache, refresh=False):
    manifest = read(MANIFEST)
    get_inputs(cache,manifest,refresh)
    landing = manifest['landing']
    data = local_panels()
    for func, code in [(gmp,'gmp'),(psni,'psni'),(official,'scot')]:
        data.append(func(cache,landing[code]))
    annual = data[-1]
    data.extend(wards(cache, landing['ward'], k) for k in ('recorded','detected'))
    annual['reconciliation'] = reconcile_scotland(annual, data[-2])
    catalog = []
    for item in data:
        raw = encode(item)
        path = DEST / f'nations-{item["id"]}.json'
        path.write_bytes(raw)
        catalog.append(summary(item,sha256(raw).hexdigest()))
    (DEST/'nations.json').write_bytes(encode(dict(vintage=VERSION, panels=catalog, provenance=manifest, conflicts=data[0]['conflicts'])))


def check():
    index = read(DEST/'nations.json')
    require(index['vintage']==VERSION and index['provenance']==read(MANIFEST),'Vintage')
    expected = {'gmp':(15,6,84), 'psni':(12,19,24), 'annual':(33,60,30),
                'providers':(45,14,108), 'districts':(317,14,108),
                'recorded':(421,14,81), 'detected':(421,14,81)}
    require([item['id'] for item in index['panels']]==['providers','districts','gmp','psni','annual','recorded','detected'],'Panel list')
    panels = {}
    for meta in index['panels']:
        name = meta['id']
        file = DEST/f'nations-{name}.json'
        p = panels[name] = read(file)
        require(p['vintage']==VERSION and meta==summary(p,digest(file)), f'Check {name} manifest')
        require((len(p['areas']),len(p['categories']),len(p['dates']))==expected[name], f'Scope {name}')
        for area in p['areas']:
            for key, row in p['values'][area].items():
                i, j = map(int,key.split('.'))
                require(i<len(p['categories']) and j<len(p['metrics']), 'Axis')
                require(len(row)==len(p['dates']) and all(x is None or x>=0 for x in row), 'Missing or invalid values')
        print(name, meta['areas'], meta['categories'], meta['start'], meta['end'], meta['cells'])
    for p in local_panels():
        require(p==panels[p['id']], 'Local inputs changed. Rebuild after reviewing coverage.')
    require(panels['providers']['quality']['South Wales'][-1]=='conflict' and len(panels['providers']['conflicts'])==5,'Source conflicts')
    require(panels['providers']['conflicts']==index['conflicts'], 'Conflict register')
    require(panels['annual']['reconciliation']==reconcile_scotland(panels['annual'],panels['recorded']), 'Scotland QA')
    require(panels['gmp']['values']['GMP']['0.0'][-1]==587, 'GMP')
    require(panels['psni']['values']['Northern Ireland']['0.0'][-1]==7682, 'PSNI')
    require(panels['annual']['values']['Scotland']['0.0'][-1]==315357, 'Annual official count')
    for kind in ('recorded','detected'):
        ward = panels[kind]
        for a in panels['annual']['areas']:
            if a=='Scotland':
                continue
            whole = a+' / All locations'
            for cat in ('0.0','1.0'):
                local = [v.get(cat, [None]*81) for k,v in ward['values'].items() if k.startswith(a+' / ') and k!=whole]
                require([sum(x or 0 for x in cells) for cells in zip(*local)]==ward['values'][whole][cat], 'Ward sums')


def audit_vale():
    """Recheck alias evidence on the 36 South Wales files. Emit aggregate counts only."""
    import io
    import tempfile
    from unittest.mock import patch
    import vintage_capture as v

    labels = ['The Vale of Glamorgan', 'Vale of Glamorgan']
    ids = defaultdict(set)
    codes = defaultdict(set)
    monthly = defaultdict(Counter)
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)/'archive.zip'
        with patch.object(v, 'inputs', return_value=['south-wales']):
            meta = v.download('2023-10', path, n=36)
        require(meta['etag']=='8e36ea23294fe9d018f4bad47695d5d0','Check October 2023 archive identity')
        with ZipFile(path) as z:
            for month in v.months('2023-10',36):
                with z.open(v.member_name(month,'south-wales')) as f:
                    for row in csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig',newline='')):
                        for label in labels:
                            if row['LSOA name'].startswith(label+' '):
                                codes[label].add(row['LSOA code'])
                                if row['Crime ID']:
                                    ids[label].add(row['Crime ID'])
                                monthly[month][label]+=1
    shared_codes = len(set.intersection(*codes.values()))
    shared_ids = len(set.intersection(*ids.values()))
    shared_months = sum(len(x)==2 for x in monthly.values())
    require((shared_codes,shared_ids,shared_months)==(76,0,24), 'Review geography or ID overlap')
    print('South Wales shared LSOA codes',shared_codes,'shared non-empty IDs',shared_ids,'overlap months',shared_months)



if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', default=ROOT/'data/cache/nations_v6',type=Path)
    action=parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check',action='store_true',help='Verify committed snapshots offline')
    action.add_argument('--build',action='store_true',help='Regenerate using the pinned source files')
    parser.add_argument('--refresh',action='store_true',help='Check remote files again when rebuilding')
    parser.add_argument('--audit-vale',action='store_true',help='Also check the original 36 South Wales archive files online')
    args=parser.parse_args()
    if args.audit_vale:
        audit_vale()
    if args.build:
        build(args.cache,args.refresh)
    check()
