"""Offline D1 decision, lifecycle and negative fixtures."""
from pathlib import Path
from copy import deepcopy
import sqlite3
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import appeal_review as review
from appeals import ROOT, SOURCES

DAY="2026-12-27"
VOCAB={"laptop"}
def sample():
    return dict(id="A5000",url="https://www.south-wales.police.uk/newyddion/test/",
                force="south-wales",nation="Wales",start="2026-12-01", end="2026-12-02",
                checked=DAY, expires="2027-01-25", published=None, place="Test place",
                ref="TEST-2026",refType="Police reference",category="burglary",tags=["laptop"],
                summary="A fictional laptop was taken.")


class DecisionTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        for _ in range(2):
            for file in ["intake","appeals"]:
                self.db.executescript((ROOT/f"infra/{file}.sql").read_text())
        self.row=sample()
        self.key=review.source_key(self.row["url"])

    def test_force_and_scope(self):
        self.assertEqual(len(SOURCES),48)
        for patch in [dict(nation="England"),dict(tags=["untested"]),dict(person="test"),
                      dict(url=self.row["url"]+"?extra=x"),dict(checked="2026-12-28")]:
            with self.assertRaises(ValueError):
                review.approve([{**self.row,**patch}],DAY,0,VOCAB)
        self.db.execute(review.approve([self.row],DAY,0,VOCAB))
        update={**self.row,"id":"A5001","url":self.row["url"]+"update/"}
        self.db.execute(review.approve([update],DAY,0,VOCAB))
        self.assertEqual(self.db.execute("select count(*) from appeal_ids").fetchone()[0],2)
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(review.approve([{**update,"url":update["url"]+"copy"}],DAY,0,VOCAB))
        self.db.execute(review.decide("withdraw",[self.key,review.source_key(update["url"])]))
        self.assertEqual(self.db.execute("select count(*) from appeal_ids").fetchone()[0],0)

    def test_queue_and_revision(self):
        d=self.db
        d.execute("insert into intake_candidates (key,slug,first_seen,last_seen,kind,fingerprint) values(?,?,?,?,'property',?)",
                  (self.key,self.row["force"],DAY,DAY,"f"*64))
        d.execute(review.approve([self.row],DAY,0,VOCAB))
        self.assertEqual(d.execute("select decision from intake_candidates").fetchone()[0],"accepted")
        replacement=deepcopy(self.row)
        replacement["summary"]="A fictional owner's laptop was taken."
        edit=review.approve([replacement],DAY,1,VOCAB)
        self.assertEqual(d.execute(edit).rowcount,1)
        self.assertEqual(d.execute(edit).rowcount,0)
        d.execute("update intake_candidates set kind='withdrawal',decision='pending'")
        self.assertEqual(d.execute("select state,document from appeals_public").fetchone(),("hold",None))
        d.execute(review.decide("withdraw",[self.key]))
        self.assertEqual(d.execute("select state,document from appeals_public").fetchone(),("withdrawn",None))
        self.assertEqual(d.execute("select count(*) from appeals_history").fetchone()[0],4)

    def test_bootstrap_never_revives(self):
        for q in review.bootstrap(DAY):
            self.db.execute(q)
        self.assertEqual(self.db.execute("select count(*) from appeal_ids").fetchone()[0],49)
        self.db.execute("update appeals_public set state='withdrawn',document=NULL,revision=revision+1")
        for q in review.bootstrap(DAY):
            self.db.execute(q)
        self.assertEqual(self.db.execute("select count(*) from appeal_ids").fetchone()[0],0)
        self.assertEqual(review.bootstrap("2027-01-26"),[])

if __name__=="__main__":
    unittest.main()
