"""Rebuild the public research view from fixed aggregate data with no network."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from stats import query6, rolling6, sensitivity6
from stats.temporal_benchmark import ROOT, digest

OUT = ROOT/'site/data/research6.json'
AUDIT = ROOT/'data/historical/research6_fields.json'


def build():
    fields = json.loads(AUDIT.read_bytes())
    assert fields['month']=='2026-10' and fields['providers']==41
    assert fields['by_category']['Excluding ASB']['total']==399612
    assert fields['by_category']['Excluding ASB']['nonempty_context']==0
    inputs = [AUDIT, ROOT/'pipeline/research6_fields.py',
              *(Path(m.__file__) for m in (query6,rolling6,sensitivity6))]
    return dict(schema='research-6.0', source='https://data.police.uk/data/archive/',
                licence='Open Government Licence v3.0',
                code_and_audit={str(f.relative_to(ROOT)):digest(f) for f in inputs},
                query=query6.build(), rolling=rolling6.build(),
                sensitivity=sensitivity6.build(), fields=fields)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    args = parser.parse_args()
    results = build()
    content = (json.dumps(results,ensure_ascii=False,sort_keys=True,allow_nan=False,
                          separators=(',',':'))+'\n').encode()
    if args.check:
        if OUT.read_bytes()!=content:
            raise ValueError('Research v0.6.0 results changed')
    else:
        OUT.write_bytes(content)
    print('Research v0.6.0',len(content),'bytes,',results['rolling']['overall']['evaluated'],
          'district-offence years,',results['query']['revisit']['totals']['places'],
          'archive points')


if __name__=='__main__':
    main()
