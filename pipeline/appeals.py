"""Validate the frozen v0.6 evaluation input and candidate documents offline.

Only appeal_review.py generates changes for the current D1 register.
"""
from collections import defaultdict
from datetime import date
from pathlib import Path
import argparse
import json
import re
from urllib.parse import urljoin, urlsplit
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "site/data/appeals.json"
QUEUE = ROOT / "build/appeals/reading-list.txt"
MAX_AGE = 30
SOURCES = {s["slug"]:s for s in json.loads((ROOT/"site/data/appeal-sources.json").read_bytes())["forces"]}
HOSTS = {k:urlsplit(s["listing"]).hostname for k,s in SOURCES.items()}
TYPES = {"Crime reference", "Log reference", "Police reference", "Shared police reference",
         "Occurrence number", "Incident number", "Shared incident number", "Operation name"}
FIELDS = set("id force nation place category start end published ref refType url tags summary checked expires".split())
CATEGORIES = {"burglary", "other-theft", "bicycle-theft", "vehicle-crime", "shoplifting",
              "theft-from-the-person", "criminal-damage-arson"}


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def day(s):
    d = date.fromisoformat(s)
    require(d.isoformat() == s, "Use YYYY-MM-DD")
    return d


def valid_url(src, force):
    u = urlsplit(src)
    return (force in HOSTS and HOSTS[force].endswith(".police.uk") and u.scheme == "https" and u.netloc == HOSTS[force]
            and not u.query and not u.fragment and ".." not in src
            and re.fullmatch(r"/(?:news/|what-s-happening/news/|latest-news/|news-article/|news-item/|pressreleases/|news-appeals/|newyddion/)[a-zA-Z0-9._/-]+", u.path))


def validate(data):
    require(set(data) == {"checked", "expires", "items"}, "Unknown register field")
    require(isinstance(data["items"], list), "Expected a list of reviewed entries")
    if not data["items"]:
        require(day(data["checked"]) == day(data["expires"]), "Empty register cannot carry active entries")
        return {}
    ids, fingerprints = set(), set()
    sources = defaultdict(list)
    refs = defaultdict(list)
    for row in data["items"]:
        require(set(row) == FIELDS, "Unexpected or missing public field")
        name = row["id"]
        require(re.fullmatch(r"A\d{3,7}", name) and name not in ids, "Repeated or invalid ID")
        ids.add(name)
        force = row["force"]
        require(valid_url(row["url"], force), f"{name} unapproved force or source")
        nation = SOURCES[force]["area"]
        require(row["nation"] == nation and row["category"] in CATEGORIES, f"{name} unsupported mapping")
        start, end, checked, expires = (day(row[k]) for k in ("start", "end", "checked", "expires"))
        require(start <= end <= checked <= expires and (expires-checked).days < MAX_AGE, f"{name} dates")
        require(row["published"] is None or end <= day(row["published"]) <= checked, f"{name} publication")
        require(re.fullmatch(r"[A-Za-zÀ-ž '’.-]{2,60}", row["place"]), f"{name} locality")
        require(row["refType"] in TYPES and re.fullmatch(r"[A-Za-z0-9 ,*/-]{3,70}", row["ref"]), f"{name} reference")
        require(row["refType"] == "Operation name" or any(s.isdigit() for s in row["ref"]), f"{name} reference missing")
        tags = row["tags"]
        require(isinstance(tags, list) and 0 < len(tags) == len(set(tags)) <= 10
                and all(re.fullmatch("[a-z ]{2,32}", t) for t in tags), f"{name} tags")
        require(10 < len(row["summary"]) <= 230 and not re.search(r"[@<>]|https?:|[0-9]", row["summary"]),
                f"{name} summary should contain only a short description without contact details or numbers")
        fingerprint = (force, row["url"], row["ref"], start, end, row["place"], row["category"])
        require(fingerprint not in fingerprints, f"{name} duplicated occurrence")
        fingerprints.add(fingerprint)
        sources[row["url"]].append(row)
        refs[force,row["url"],row["ref"]].append(row)
    for rows in sources.values():
        require(len({(r["checked"],r["published"],r["expires"]) for r in rows}) == 1,
                "Review, date and expire all entries from an article together")
    for rows in refs.values():
        if len(rows) > 1:
            require(len({r["url"] for r in rows}) == 1 and all(r["refType"].startswith("Shared") for r in rows),
                    "Check duplicated reference and mark shared incident sources")
    require(day(data["checked"]) == max(day(r["checked"]) for r in data["items"]), "Incorrect register review date")
    require(day(data["expires"]) == max(day(r["expires"]) for r in data["items"]), "Incorrect last expiry date")
    return sources


# Public index pages only. Output is a local reading list for review, never live entries.
LISTINGS = {
    "avon-and-somerset":"https://www.avonandsomerset.police.uk/news/category/appeals/",
    "northern-ireland":"https://www.psni.police.uk/latest-news",
    "scotland":"https://www.scotland.police.uk/what-s-happening/news/",
}


def candidates(force, page, known):
    found = set()
    for a in page.select("a[href]"):
        url = urljoin(LISTINGS[force], a["href"])
        if not valid_url(url,force) or url in known or url in LISTINGS.values():
            continue
        title = " ".join(a.stripped_strings).lower()
        if not re.search(r"burgl|theft|housebreak|break.in|stolen|shoplift", title):
            continue
        if re.search(r"charged|jailed|arrest|sexual|assault|robbery|aggravated|missing person", title):
            continue
        found.add(url)
    return sorted(found)


def stage(new, known, queue=QUEUE):
    """Keep previous candidates through interruptions. Never copy to published assets."""
    prior = queue.read_text().splitlines() if queue.is_file() else []
    pending = sorted({u for u in [*prior, *new]
                      if u not in known and any(valid_url(u,force) for force in LISTINGS)})
    queue.parent.mkdir(parents=True,exist_ok=True)
    with NamedTemporaryFile("w", dir=queue.parent, delete=False, encoding="utf-8") as temp:
        temp.writelines(u+"\n" for u in pending)
    Path(temp.name).replace(queue)
    return pending


def register(rows, empty_on=None):
    if not rows:
        day(empty_on)
        return {"checked":empty_on, "expires":empty_on, "items":[]}
    payload = {"checked":max(r["checked"] for r in rows), "expires":max(r["expires"] for r in rows), "items":rows}
    validate(payload)
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", required=True)
    parser.parse_args()
    data = json.loads(INDEX.read_bytes())
    sources = validate(data)
    print(len(data["items"]), "frozen entries,", len(sources), "sources")


if __name__ == "__main__":
    main()
