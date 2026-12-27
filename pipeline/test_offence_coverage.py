"""Reconcile the code index, outcomes tables and a separate ONS publication."""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data' / 'all_crime_outcomes'
P1_HEADERS = [
    'all', 'Violence against the person', 'Homicide', 'Death or serious injury - unlawful driving',
    'Violence with injury', 'Violence without injury', 'Stalking and harassment', 'Sexual offences',
    'Robbery', 'Theft offences', 'Burglary', 'Residential burglary', 'Non-residential burglary',
    'Vehicle offences', 'Theft from the person', 'Bicycle theft', 'Shoplifting', 'Other theft offences',
    'Criminal damage and arson', 'Drug offences', 'Possession of weapons offences',
    'Public order offences', 'Miscellaneous crimes against society',
]
# Canonical digests derived directly from P1 and P3 in the ONS June 2026 tables.
# An offline CI runner can compare all 1,123 values without downloading the XLSX.
P1_DIGEST = 'a4aa4c4e6575d4a9513493dd985c714e525e0be83d91f36ca6331d8e57ddbafa'
P3_DIGEST = '63eaa6d4d3aae4cdb78bd3c1cd8ef1b315e7e583477932f60b486597bfe9a9d5'
EW = 'K04000001'
BTP = 'British Transport Police'


def digest(table):
    return hashlib.sha256(json.dumps(table, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def read_table(filename):
    with (DATA / filename).open(encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


def verify_ons_workbook(path, population):
    """Independently reproduce the two pinned digests from the official workbook."""
    import openpyxl

    if hashlib.sha256(path.read_bytes()).hexdigest() != population['source']['xlsx_sha256']:
        raise ValueError('ONS workbook digest mismatch')
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        areas = {p['pfa_code'] for p in population['forces'].values()} | {EW}
        p1 = {r[0] or r[1]: r[2:] for r in workbook['Table P1'].values if r[0] in areas or r[1] == BTP}
        p3 = {r[0]: r[2:4] for r in workbook['Table P3'].values if r[0] in areas}
        if digest(p1) != P1_DIGEST or digest(p3) != P3_DIGEST:
            raise ValueError('ONS data differ from the canonical reference')
    finally:
        workbook.close()


class OffenceCoverage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = json.loads((ROOT / 'site/data/code_index.json').read_text(encoding='utf-8'))
        cls.tax = json.loads((DATA / 'offence_taxonomy.json').read_text(encoding='utf-8'))
        cls.population = json.loads((DATA / 'force_populations.json').read_text(encoding='utf-8'))
        cls.periods = cls.index['periods']
        cls.forces = cls.index['forces']
        cls.codes = cls.index['codes']
        cls.annual = read_table('all_crime_outcomes.csv')

    def test_recorded_availability_and_outcome_definitions(self):
        self.assertEqual(self.periods, ['June 2025', 'June 2026', 'March 2026'])
        self.assertEqual(self.forces, sorted(self.population['forces']) + [BTP])
        self.assertEqual(self.index['fields'], [
            'recorded', 'pending', 'charge', 'oocd', 'o14', 'o15', 'o16', 'no_suspect', 'other',
        ])
        self.assertEqual(len({r['code'] for r in self.codes}), 176)
        self.assertEqual(len(self.codes), 176)
        self.assertEqual(sum(r['expired'] for r in self.codes), 32)
        self.assertEqual(sum(bool(r['totals'][1] and r['totals'][1][0]) for r in self.codes), 129)
        self.assertEqual(self.tax['outcome_buckets']['oocd']['outcome_types'], [2, 3, 6, 7, 8])
        self.assertIn(4, self.tax['outcome_buckets']['other_outcomes']['outcome_types'])
        for entry in self.codes:
            self.assertTrue(entry['title'])
            self.assertEqual(entry['category_ids'], [
                c['id'] for c in self.tax['categories'] if entry['code'] in c['ho_offence_codes']
            ])
            for p in range(len(self.periods)):
                rows = entry['rows'][p]
                self.assertEqual(len(rows), 44)
                if entry['expired']:
                    self.assertEqual(rows, [None] * 44)
                    self.assertIsNone(entry['totals'][p])
                    continue
                self.assertEqual(entry['totals'][p], [sum(col) for col in zip(*rows[:-1])])
                for i, values in enumerate(rows):
                    self.assertEqual(len(values), 9)
                    self.assertEqual(values[0], sum(values[1:]))
                    if min(values) < 0:
                        self.assertIn(i, entry['qa'][p])
        self.assertEqual(
            [sum(col) for col in zip(*(e['totals'][1] for e in self.codes if not e['expired']))],
            [5152584, 409552, 453362, 221467, 266114, 722908, 981306, 1912595, 185280],
        )

    def test_aggregate_against_annual_tables(self):
        checked = 0
        for row in self.annual + read_table('btp_outcomes.csv'):
            if row['year_ending'] not in self.periods:
                continue
            p = self.periods.index(row['year_ending'])
            i = self.forces.index(row['force'])
            codes = [c for c in self.codes if not c['expired'] and row['offence_id'] in c['category_ids']]
            n, pending, charge, oocd, o14, o15, o16, ns, other = [
                sum(col) for col in zip(*(e['rows'][p][i] for e in codes))
            ]
            self.assertEqual([n, pending, charge, oocd, o14 + o16, o15, ns, other], [
                int(row[key]) for key in ('recorded', 'pending', 'charge', 'oocd',
                    'evidential_victim_nosupport', 'evidential_suspect_id', 'no_suspect', 'other_outcomes')
            ], (row['offence_id'], row['force'], row['year_ending']))
            self.assertEqual(any(i in c['qa'][p] for c in codes), row['qa'].startswith('Negative'))
            checked += 1
        self.assertEqual(checked, 44 * 28 * 3)

    def test_sparse_strata_are_explicit(self):
        def key(r):
            return r['year_ending'], r['offence_id'], r['force']
        affected = {key(r): int(r['recorded']) for r in self.annual if r['qa'] == 'No comparable stratum'}
        fallback = read_table('fallback_expected.csv')
        self.assertEqual(len(fallback), 69)
        self.assertEqual({key(r) for r in fallback}, set(affected))
        for row in fallback:
            n = affected[key(row)]
            self.assertTrue(0 < int(row['n_fallback']) < n)
            expected = [float(v) for k, v in row.items() if k.startswith('expected_')]
            self.assertEqual(len(expected), 5)
            self.assertTrue(min(expected) >= 0 and sum(expected) <= n + 1e-5)

    def test_ons_tables(self):
        pop = self.population
        # Optional second pass from XLSX for local builds. Offline CI always checks
        # both reconstructed tables against the digests derived directly from ONS.
        source = ROOT / 'data/cache/pfatablesyejune2026.xlsx'
        if source.is_file():
            verify_ons_workbook(source, pop)
        p1, p3 = {}, {}
        for i, force in enumerate(self.forces):
            area = BTP
            if force != BTP:
                meta = pop['forces'][force]
                area = meta['pfa_code']
                p3[area] = [meta['population_mid2025'], meta['households_2025_proj']]
            bins = Counter()
            for e in self.codes:
                if not e['expired']:
                    for group in {'all', e['group'], e['subgroup']}:
                        bins[group] += e['rows'][1][i][0]
            bins['Residential burglary'] += bins['Domestic burglary']
            bins['Non-residential burglary'] += bins['Non-domestic burglary']
            bins['Burglary'] = bins['Residential burglary'] + bins['Non-residential burglary']
            p1[area] = [bins[k] for k in P1_HEADERS]
        p1[EW] = [sum(col) for col in zip(*p1.values())]
        p3[EW] = [pop['totals']['england_and_wales_population_mid2025'],
                  pop['totals']['england_and_wales_households_2025']]
        self.assertEqual(digest(p1), P1_DIGEST)
        self.assertEqual(digest(p3), P3_DIGEST)


if __name__ == '__main__':
    unittest.main()
