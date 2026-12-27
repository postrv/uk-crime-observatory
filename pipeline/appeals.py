"""Maintain a small reviewed sample of public appeals. No visitor input or live case data.

The published JSON is the reviewed register. Never ingest raw articles into it.
The network checker reports issues for review and cannot renew an entry.
"""
from collections import defaultdict
from datetime import date
from pathlib import Path
import argparse
import json
import re
import time
from urllib.parse import urljoin, urlsplit
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "site/data/appeals.json"
QUEUE = ROOT / "build/appeals/reading-list.txt"
MAX_AGE = 30
HOSTS = {
    "dorset": "news.dorset", "scotland": "www.scotland", "northern-ireland": "www.psni",
    "norfolk": "www.norfolk", "leicestershire": "www.leics", "staffordshire": "www.staffordshire",
    "gwent": "www.gwent", "warwickshire": "www.warwickshire", "suffolk": "www.suffolk",
    "thames-valley": "www.thamesvalley", "hampshire": "www.hampshire", "wiltshire": "www.wiltshire",
    "avon-and-somerset": "www.avonandsomerset", "gloucestershire": "www.gloucestershire",
    "sussex": "www.sussex", "west-midlands": "www.westmidlands", "hertfordshire": "www.herts",
}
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
    return (force in HOSTS and u.scheme == "https" and u.netloc == HOSTS[force] + ".police.uk"
            and not u.query and not u.fragment and ".." not in src
            and re.fullmatch(r"/(?:news/|what-s-happening/news/|latest-news/|news-article/)[a-zA-Z0-9._/-]+", u.path))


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
        nation = {"gwent": "Wales", "scotland": "Scotland", "northern-ireland": "Northern Ireland"}.get(force, "England")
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
        fingerprint = (force, row["ref"], start, end, row["place"], row["category"])
        require(fingerprint not in fingerprints, f"{name} duplicated occurrence")
        fingerprints.add(fingerprint)
        sources[row["url"]].append(row)
        refs[force,row["ref"]].append(row)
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


def public_page(url):
    # Requests only the allowlisted official page. No redirects or saved article bodies.
    import requests
    from bs4 import BeautifulSoup
    with requests.get(url, timeout=(5, 15), allow_redirects=False, stream=True,
                      headers={"User-Agent":"UKCrimeObservatory/0.6 (+https://github.com/postrv/uk-crime-observatory)"}) as response:
        if response.status_code in (404, 410):
            return "absent", ""
        if response.status_code != 200 or "text/html" not in response.headers.get("Content-Type",""):
            return "review", ""
        body = bytearray()
        for chunk in response.iter_content(65536):
            body.extend(chunk)
            if len(body) > 2_000_000:
                return "review", ""
    dom = BeautifulSoup(bytes(body), "html.parser")
    for el in dom.select("script, style, nav, footer, form, noscript, aside"):
        el.decompose()
    return "ok", dom


def public_text(url):
    status, dom = public_page(url)
    if status != "ok":
        return status, ""
    article = dom.select_one("article") or dom.select_one("main") or dom
    return "ok", " ".join(article.stripped_strings)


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


def discover(known, save=False):
    import requests
    import sys
    links = set()
    for force, url in LISTINGS.items():
        try:
            state, dom = public_page(url)
        except requests.RequestException:
            state = "unavailable"
        if state != "ok":
            print(force, state, file=sys.stderr)
            continue
        found = candidates(force,dom,known)
        print(force, len(found), "candidate pages", file=sys.stderr)
        links.update(found)
    if save:
        pending = stage(links, known)
        print(len(pending), "candidate URLs staged in", QUEUE.relative_to(ROOT), file=sys.stderr)
    else:
        for item in sorted(links):
            print(item)



def probe(sources):
    import requests
    failures = 0
    seen = set()
    for url, rows in sources.items():
        host = urlsplit(url).hostname
        if host in seen:
            time.sleep(0.7)
        seen.add(host)
        try:
            state, text = public_text(url)
        except requests.RequestException:
            state, text = "unavailable", ""
        clean = lambda s: " ".join(s.casefold().split())
        if state == "ok":
            if re.search(r"appeal (?:has been |is )?(?:withdrawn|cancelled|closed)|no longer appealing", text, re.I):
                state = "possible-withdrawal"
            elif any(clean(r["ref"]) not in clean(text) for r in rows):
                state = "check-reference-or-page"
            else:
                state = "references-present"
        if state != "references-present":
            failures += 1
        print(state, " ".join(r["id"] for r in rows), flush=True)
    return failures


def register(rows, empty_on=None):
    if not rows:
        day(empty_on)
        return {"checked":empty_on, "expires":empty_on, "items":[]}
    payload = {"checked":max(r["checked"] for r in rows), "expires":max(r["expires"] for r in rows), "items":rows}
    validate(payload)
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--check", action="store_true", help="Validate the reviewed snapshot offline")
    modes.add_argument("--stage", action="store_true", help="Atomically stage newly discovered URLs under ignored build/appeals")
    modes.add_argument("--discover", action="store_true", help="List new official property-appeal links for local reading")
    modes.add_argument("--probe", action="store_true", help="Check public reference text without renewing reviews")
    modes.add_argument("--merge-reviewed", type=Path, metavar="FILE", help="JSON array of fact-checked additions or replacements by entry ID")
    modes.add_argument("--withdraw", metavar="ID", help="Remove all entries for this source URL")
    modes.add_argument("--prune", action="store_true", help="Remove expired entries as of UTC today")
    args = parser.parse_args()
    data = json.loads(INDEX.read_bytes())
    sources = validate(data)
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).date().isoformat()
    rows = data["items"]
    if args.discover or args.stage:
        return discover(sources, save=args.stage)
    if args.probe:
        raise SystemExit(int(bool(probe(sources))))
    if args.merge_reviewed or args.withdraw or args.prune:
        if args.withdraw:
            urls = {r["url"] for r in rows if r["id"] == args.withdraw}
            require(urls, "Unknown source ID")
            rows = [r for r in rows if r["url"] not in urls]
        elif args.prune:
            rows = [r for r in rows if r["expires"] >= now]
        else:
            added = json.loads(args.merge_reviewed.read_bytes())
            require(isinstance(added,list) and added and all(r["checked"] <= now for r in added), "Expected a dated review")
            replace = {r["id"] for r in added}
            rows = [r for r in rows if r["id"] not in replace] + added
        data = register(rows, empty_on=now)
        sources = validate(data)
        with NamedTemporaryFile("w", dir=INDEX.parent, delete=False, encoding="utf-8") as temp:
            temp.write(json.dumps(data, indent=2, ensure_ascii=False)+"\n")
        Path(temp.name).replace(INDEX)
    print(len(rows), "entries,", len(sources), "sources,", len({r["force"] for r in rows}),
          "forces,", sum(r["expires"] < now for r in rows), "past review date")


if __name__ == "__main__":
    main()
