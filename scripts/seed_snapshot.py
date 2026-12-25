"""Preserve newer Pages data on code deploys. Reuse published coordinates on refresh."""
import json
from pathlib import Path
import re
import sys
import urllib.request
from fetch_agency_rentals import street_query
from urllib.error import URLError

snapshot = Path("js/rentals.js")
def read(text, name):
    return json.loads(re.search(r"^const "+name+r"=(.*);$", text, re.M)[1])["christchurch"]

text = snapshot.read_text()
if "--check" in sys.argv:
    if len(read(text, "RENTALS")) < 0.6 * int(Path("data/previous").read_text()):
        sys.exit("Unexpected coverage loss. Keeping previous deployment.")
    sources = read(text, "RENTAL_SOURCES")
    if not sources.get("Harcourts Christchurch") or not sources.get("Chch Rentals"):
        sys.exit("A major catalogue failed. Keeping previous deployment.")
    if sum(bool(n) for n in sources.values()) < 9:
        sys.exit("Too few sources responded. Keeping previous deployment.")
else:
    try:
        with urllib.request.urlopen("https://tmtdj.github.io/suburbtool/js/rentals.js",timeout=20) as response:
            published = response.read().decode()
        if read(published, "RENTALS_FETCHED") > read(text, "RENTALS_FETCHED"):
            text = published
            snapshot.write_text(text)
    except URLError as error:
        print("Published snapshot unavailable:", error)
    rows = read(text, "RENTALS")
    Path("data").mkdir(exist_ok=True)
    Path("data/previous").write_text(str(len(rows)))
    cache = {street_query(p["ad"],"christchurch")+"|christchurch":dict(ll=[p["lat"],p["lon"]],acc=p["acc"]) for p in rows
             if p["acc"] in ("Address","Suburb","Street")}
    Path("data/geocache.json").write_text(json.dumps(cache))
