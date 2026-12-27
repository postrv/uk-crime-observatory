"""Prepare a reviewed source decision for D1. Offline, no credentials or HTTP.

The operator runs the output through Wrangler after checking the whole bulletin.
This command never alters the evaluation sample or publishes an unreviewed item.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

from appeals import INDEX, ROOT, register, require, validate

# Further electronic indexing of these publishers is held for rights review.
HOLD = {"avon-and-somerset", "gloucestershire"}
FROZEN = "ecdc0d17ac4b191d79a82bf01c1db6e18768154557e87db816e562a9b2139d66"
OUT = ROOT / "build/appeals"


def source_key(url):
    return hashlib.sha256(url.encode("utf-8")).hexdigest()


def sql(s):
    require(isinstance(s, str) and "\0" not in s, "Invalid field")
    return "'" + s.replace("'", "''") + "'"


def vocab():
    return set(json.loads(subprocess.check_output(
        ["node", "-p", "JSON.stringify(require('./site/appeals.js').tags)"], cwd=ROOT)))


def approve(rows, today, revision, vocabulary, bootstrap=False):
    require(type(revision) is int and revision >= 0, "Expected current revision, or zero for new source")
    require(0 < len(rows) <= 100, "One reviewed page of up to 100 entries required")
    groups = validate(register(rows))
    require(len(groups) == 1, "Review one entire canonical page at a time")
    first = rows[0]
    require(first["force"] not in HOLD, "Publisher held for rights review")
    require(first["checked"] <= today <= first["expires"], "Stale or future review")
    require(bootstrap or first["checked"] == today, "Use today's UTC review date")
    require(all(set(row["tags"]) <= vocabulary for row in rows), "Use confirmed vocabulary only")
    require(all(not re.search(r"[\x00-\x1f\x7f]",row["summary"]) for row in rows), "Invalid summary")
    body = json.dumps(rows, separators=(",", ":"), ensure_ascii=False)
    require(len(body.encode()) < 80000, "Document too large")
    key = sql(source_key(first["url"]))
    slug, checked, expires, document = map(sql, (first["force"],first["checked"],first["expires"],body))
    if revision == 0:
        suffix = " ON CONFLICT(source_key) DO NOTHING" if bootstrap else ""
        return ("INSERT INTO appeals_public(source_key,slug,checked,expires,state,document) "
                f"VALUES({key},{slug},{checked},{expires},'active',{document}){suffix};")
    return (f"UPDATE appeals_public SET checked={checked},expires={expires},document={document},"
            "revision=revision+1,state='active',updated=CURRENT_TIMESTAMP "
            f"WHERE source_key={key} AND slug={slug} AND revision={revision};")


def bootstrap(today):
    raw = INDEX.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == FROZEN, "Bootstrap requires the exact evaluation fixture")
    groups = validate(json.loads(raw))
    vocabulary = vocab()
    return [approve(rows, today, 0, vocabulary, True) for rows in groups.values()
            if rows[0]["force"] not in HOLD and rows[0]["checked"] <= today <= rows[0]["expires"]]


def decide(action, keys, revision=None):
    require(keys and all(re.fullmatch(r"[0-9a-f]{64}", k) for k in keys), "Use queue keys")
    selected = ",".join(map(sql, keys))
    if action == "dismiss":
        return f"UPDATE intake_candidates SET decision='dismissed' WHERE key IN ({selected}) AND decision='pending';"
    require(action in ("withdraw","hold"), "Unknown decision")
    state = "withdrawn" if action=="withdraw" else "hold"
    return (f"UPDATE appeals_public SET state='{state}',document=NULL,"
            f"revision=revision+1,updated=CURRENT_TIMESTAMP WHERE source_key IN ({selected}) "
            "AND state IN ('active','hold');")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--bootstrap",action="store_true",help="Initialise from the pinned review once")
    actions.add_argument("--approve",type=Path,help="JSON array of all checked entries for one page")
    actions.add_argument("--withdraw",nargs="+",help="All source keys affected by a withdrawal")
    actions.add_argument("--hold",nargs="+",help="Hide pending review")
    actions.add_argument("--dismiss",nargs="+",help="Reject a discovery candidate")
    parser.add_argument("--revision",type=int,help="Current source revision (0 for first publication)")
    parser.add_argument("--confirmed",action="store_true",
                        help="I checked reuse, attribution, details, dates, privacy and current status")
    args=parser.parse_args()
    today=datetime.now(timezone.utc).date().isoformat()
    if args.bootstrap:
        statements=bootstrap(today)
    elif args.approve:
        require(args.confirmed, "A human review is required for approval")
        statements=[approve(json.loads(args.approve.read_bytes()),today,args.revision,vocab())]
    else:
        action=next(k for k in ("withdraw","hold","dismiss") if getattr(args,k))
        statements=[decide(action,getattr(args,action))]
    OUT.mkdir(parents=True,exist_ok=True)
    # Never allow an earlier file to stand in for an empty or failed decision.
    import tempfile
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", prefix="decision-", suffix=".sql",
                                     dir=OUT,delete=False) as output:
        output.write("\n".join(statements) or "SELECT 0;")
    print(Path(output.name).relative_to(ROOT))


if __name__=="__main__":
    try:
        main()
    except (ValueError,KeyError,TypeError,OSError) as exc:
        sys.exit(f"Review failed ({type(exc).__name__}). Check the source, schema, dates and permissions.")
