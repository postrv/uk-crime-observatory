"""Optional network refresh. Run python -m pipeline.research6_fields from the repository root."""
from pathlib import Path
from tempfile import TemporaryDirectory
from collections import Counter,defaultdict
import io, json, csv, re, zipfile, argparse
from unittest.mock import patch
from pipeline import vintage_capture as v
month='2026-10'
root=Path('data/historical')
cover=json.loads((root/'police_uk_monthly_coverage_2017_2026.json').read_bytes())

wanted={k:a['monthly_totals'].get(month) for k,a in cover['forces'].items() if a['monthly_totals'].get(month)}
def audit():
    out=defaultdict(Counter)
    groups=defaultdict(Counter)
    first={}
    multiple=set()
    patterns=set()
    multi_category=set()
    multi_place=set()
    cross_force=set()
    ids=Counter()
    origin={}
    total=0
    with TemporaryDirectory() as t:
        archive=Path(t)/'public.zip'
        with patch.object(v,'inputs',return_value=wanted):
            meta=v.download(month,archive,n=1)
        assert meta["size_bytes"]==1732978348
        assert meta['etag']=='7920de7bae748097cf4acfd5bca9c630-207'
        with zipfile.ZipFile(archive) as z:
            members={m for m in z.namelist() if m.startswith(month) and m.endswith('-street.csv')}
            assert members=={v.member_name(month,force) for force in wanted},members.symmetric_difference({v.member_name(month,force) for force in wanted})
            for force,expected in wanted.items():
                n=0
                with z.open(v.member_name(month,force)) as f:
                    reader=csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig',newline=''))
                    for row in reader:
                        n+=1
                        assert row['Month']==month
                        crime=row['Crime ID'].strip()
                        cat=row['Crime type']
                        loc=(force,row['Month'],cat,row['Latitude'],row['Longitude'],row['Location'])
                        geocoded=bool(loc[3] and loc[4])
                        valid=bool(re.fullmatch(r'[0-9a-fA-F]{64}',crime))
                        if valid:
                            ids[crime]+=1
                            orig=origin.setdefault(crime,loc)
                            if orig!=loc: patterns.add(crime)
                            if orig[2]!=cat: multi_category.add(crime)
                            if orig[3:]!=loc[3:]: multi_place.add(crime)
                            if orig[0]!=force: cross_force.add(crime)
                            if geocoded and first.setdefault(loc,crime)!=crime: multiple.add(loc)
                        for heading in [cat,'All rows']+(['Excluding ASB'] if cat!='Anti-social behaviour' else []):
                            r=out[heading];r['total']+=1
                            r['with_64_hex_id']+=valid
                            r['nonempty_context']+=bool(row['Context'].strip())
                            r['geocoded']+=geocoded
                            if geocoded and valid:
                                r['both']+=1
                                groups[heading][loc]+=1
                assert n==expected,(force,n,expected)
                total+=n
        for cat,r in out.items():
            g=groups[cat]
            r['groups']=len(g)
            r['tied_rows']=sum(n for n in g.values() if n>1)
            r['sharing_fields_with_distinct_id']=sum(n for loc,n in g.items() if loc in multiple)
            r['tied_groups']=sum(1 for n in g.values() if n>1)
            r['in_groups_larger_than_five']=sum(n for n in g.values() if n>5)
    return dict(month=month,providers=len(wanted),archive=meta,unavailable=sorted(set(cover['forces'])-set(wanted)),total=total,distinct_ids=len(ids),repeated_ids=sum(1 for n in ids.values() if n>1),multiple_patterns=len(patterns),multiple_category=len(multi_category),multiple_places=len(multi_place),multiple_providers=len(cross_force),duplicate_id_excess=sum(max(n-1,0) for n in ids.values()),by_category=out)
if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    args = parser.parse_args()
    file = root/'research6_fields.json'
    d=audit()
    content = json.dumps(d,indent=2,sort_keys=True)+'\n'
    if args.check:
        if file.read_text()!=content:
            raise ValueError('Field audit differs')
    else:
        file.write_text(content)
    print(d['total'],d['duplicate_id_excess'])
    for k in ['Excluding ASB','Burglary','Shoplifting','Theft from the person']:
        print(k,dict(d['by_category'][k]))
