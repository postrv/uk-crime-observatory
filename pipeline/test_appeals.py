"""Offline public appeal maintenance fixtures. No HTTP."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from bs4 import BeautifulSoup

sys.path.insert(0,str(Path(__file__).resolve().parent))
import appeals


class AppealMaintenance(TestCase):
    def test_review_dates_and_domain(self):
        register=json.loads(appeals.INDEX.read_bytes())
        appeals.validate(register)
        self.assertEqual(appeals.validate(appeals.register([], "2027-01-26")), {})
        if not register["items"]:
            return
        for change in [{"published":"2099-01-01"},{"expires":"2099-01-01"},{"ref":""},
                       {"id":"A?"},{"summary":"Call 0123"},{"address":"unknown"},
                       {"url":"https://www.scotland.police.uk/../news/story"},
                       {"url":"https://www.psni.police.uk.example.org/latest-news/flight"}]:
            bad=deepcopy(register)
            bad["items"][0].update(change)
            with self.assertRaises(ValueError):
                appeals.validate(bad)
        with self.assertRaises(ValueError):
            appeals.register(register["items"]+[register["items"][0]])

    def test_reading_list_stays_private_and_filtered(self):
        doc=BeautifulSoup("""
            <a href="/latest-news/a">Appeal after theft</a>
            <a href="/latest-news/a">Theft again</a>
            <a href="/latest-news/z">Charged after burglary</a>
            <a href="/latest-news/old">Appeal after burglary</a>
            <a href="https://www.example.com/latest-news/x">Appeal after burglary</a>
            <a href="/latest-news/t?tag=demo">Appeal after burglary</a>
            <a href="/latest-news/ch">Missing person</a>""","html.parser")
        article="https://www.psni.police.uk/latest-news/"
        links=appeals.candidates("northern-ireland",doc,{article+"old"})
        self.assertEqual(links,[article+"a"])
        with TemporaryDirectory() as tmp:
            queue=Path(tmp)/"review/list.txt"
            appeals.stage(links,{},queue)
            self.assertEqual(queue.read_text(),article+"a\n")
            # A feed outage leaves earlier candidates intact. Publishing removes them.
            self.assertEqual(appeals.stage([],{},queue),links)
            self.assertEqual(appeals.stage([],set(links),queue),[])
            self.assertEqual(queue.read_text(),"")


if __name__=="__main__":
    main()
