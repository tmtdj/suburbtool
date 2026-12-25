#!/usr/bin/env python3
"""Pull Christchurch rental listings straight from letting agencies' own sites.

Run from the repo root:

    python3 scripts/fetch_agency_rentals.py

Sources are partial. Some withhold street addresses. Trade Me is excluded.

Adding an agency: most NZ agencies run on the CloudHI platform and share the
same markup, so a new one is usually a single entry in AGENCIES below.

Writes js/rentals.js in the format index.html already reads, plus a persistent
address -> lat/lon cache in data/geocache.json so repeat runs geocode only what
is new.
"""
import json
import os
import re
import sys
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

import lxml.html

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Standard crawler convention: the "Mozilla/5.0 (compatible; ...)" prefix that
# legitimate bots have always used, followed by an honest name and a contact.
# Put your own email or URL in the contact slot so agencies can reach you.
UA = "Mozilla/5.0 (compatible; SuburbTool/1.0; +personal-relocation-dashboard)"

CLOUDHI_RENT = "/listings/rent?listing-category=residential&category=residential"

# Sites that build their listings in JavaScript need a real browser. Each
# supplies a snippet returning one object per card; everything downstream
# (geocoding, dedupe, output) is shared with the plain-HTTP path.
PW_FIRSTNATIONAL = """() => [...document.querySelectorAll('div.wb-listing-bottom')].map(c => {
  const a = c.querySelector('h2 a');
  const detail = l => {
    const d = [...c.querySelectorAll('.listing-details-detail')]
      .find(d => (d.getAttribute('title') || '').toLowerCase().includes(l));
    const v = d && d.querySelector('.listing-details-value');
    return v ? v.textContent.trim() : '';
  };
  const card = c.closest('article, li, .wb-listing') || c.parentElement;
  const img = card && card.querySelector('img');
  const price = c.querySelector('.listing-price-value');
  return {
    url: a ? a.href : '', addr: a ? a.textContent.trim() : '',
    price: price ? price.textContent : '',
    beds: detail('bed'), baths: detail('bath'), park: detail('car'),
    img: img ? (img.currentSrc || img.src) : '',
  };
}).filter(x => x.url)"""

PW_QUINOVIC = """() => {
  const seen = new Set(), out = [];
  for (const a of document.querySelectorAll('a[href*="/rental-properties/"]')) {
    const href = a.getAttribute('href');
    if (!href || seen.has(href)) continue;
    seen.add(href);
    let c = a;
    for (let i = 0; i < 5 && c.parentElement; i++) {
      c = c.parentElement;
      if (c.innerText && /\\$\\s?\\d{3}/.test(c.innerText)) break;
    }
    const txt = (c.innerText || '').replace(/\\s+/g, ' ').trim();
    // "<Suburb> <title...> <beds> <baths> <parks> $<rent> per week"
    const m = txt.match(/(\\d+)\\s+(\\d+)\\s+(\\d+)\\s+\\$\\s?([\\d,]+)\\s*per week/i);
    const img = c.querySelector('img');
    out.push({
      url: a.href, addr: href.split('/').filter(Boolean)[2] || '', raw: txt,
      price: m ? '$' + m[4] : '',
      beds: m ? m[1] : '', baths: m ? m[2] : '', park: m ? m[3] : '',
      img: img ? (img.currentSrc || img.src) : '',
    });
  }
  return out;
}"""

AGENCIES = [
    dict(name="Harcourts Christchurch", city="christchurch", platform="cloudhi",
         base="https://harcourts.net", path="/nz/office/christchurch/listings/rent?listing-category=residential"),
    dict(name="Braziers", city="christchurch", platform="map", base="https://braziers.co.nz",
         path="/for-renters/properties-for-rent/"),
    dict(name="Rent Right", city="christchurch", platform="map", base="https://rentright.co.nz",
         path="/search-rentals/"),
    dict(name="Chch Rentals", city="christchurch", platform="furnished", base="https://chchrentals.co.nz",
         path="/our-christchurch-rentals/all-rental-list/"),
    dict(name="Morris & Co", city="christchurch", platform="ray", base="https://canterburypm.co.nz",
         path="/properties/residential-for-rent"),
    dict(name="Rentworks", city="christchurch", platform="local", base="https://www.rentworks.nz", path="/for-rent"),
    dict(name="Whittle Knight", city="christchurch", platform="local", base="https://whittleknight.co.nz",
         path="/christchurch-properties-for-rent/rental-properties-christchurch/"),
    *[dict(name=name, city="christchurch", platform="ray", base="https://"+host,
           path="/properties/residential-for-rent")
      for name, host in [("Ray White Canterbury", "rwcanterbury.co.nz"),
                         ("Ray White New Brighton", "rwnewbrighton.co.nz"),
                         ("Metro Property Management", "christchurchrentalproperties.co.nz")]],
    {"name": "Harcourts Grenadier", "city": "christchurch", "platform": "cloudhi",
     "base": "https://www.grenadier.co.nz", "path": CLOUDHI_RENT},
    {"name": "Harcourts Gold", "city": "christchurch", "platform": "cloudhi",
     "base": "https://www.harcourtsgold.co.nz", "path": CLOUDHI_RENT},

    # --- Wellington ---
    # Harcourts Team Group: 11 offices covering the whole Wellington region
    # (city, Hutt, Porirua, Kāpiti). CloudHI, server-rendered - same parser.
    {"name": "Harcourts Team Group", "city": "wellington", "platform": "cloudhi",
     "base": "https://teamharcourts.co.nz", "path": CLOUDHI_RENT},
    # Quinovic Wellington was tried and dropped: it publishes suburb only, and its
    # Wellington suburb names geocode unreliably (Te Aro/Wellington Central landed
    # outside the region). Team Group carries full street addresses instead.

    # First National lists nationally over ~27 pages; its URL slugs carry the
    # region, so we filter to Canterbury before spending geocoder calls.
    # Server-rendered, so no browser needed despite the JS-heavy front end.
    {"name": "First National", "city": "christchurch", "platform": "wpsight",
     "base": "https://firstnational.co.nz", "path": "/for-rent/",
     "page_url": "https://firstnational.co.nz/for-rent/page/{n}/",
     "keep": r"canterbury|christchurch"},

    # Quinovic publishes suburb only, never a street address, so every one of
    # its listings lands at suburb accuracy. Single page, no pagination. It is
    # server-rendered apart from the thumbnails, which JS fills in - the browser
    # is here only to collect those.
    {"name": "Quinovic", "city": "christchurch", "platform": "playwright",
     "base": "https://www.quinovic.co.nz", "path": "/for-rent/canterbury/",
     "page_url": None, "extract": PW_QUINOVIC, "keep": r"canterbury"},

    # Add another CloudHI agency with one line:
    #   {"name": "...", "city": "christchurch", "platform": "cloudhi",
    #    "base": "https://www.example.co.nz", "path": CLOUDHI_RENT},
    #
    # Checked and NOT usable (July 2026):
    #   holmwood.co.nz             - 403s every request including the homepage
    #   raywhite.co.nz             - /rent/ renders no listings even with JS
    #   bayleys.co.nz              - no residential rental section found
    #   Harcourts regional coverage uses the Christchurch office search above.
]

# Listings outside this box are dropped: agencies cover wider regions than the
# dashboard does. Generous enough to keep Rolleston/Lincoln/Lyttelton, which
# are already suburbs on the map.
CITY_BBOX = {
    "christchurch": (-43.75, -43.35, 172.30, 172.85),
    "wellington":   (-41.40, -41.05, 174.65, 175.15),
    "hamilton":     (-37.90, -37.62, 175.10, 175.40),
    "auckland":     (-37.10, -36.50, 174.40, 175.15),
}

PAGE_DELAY = 2.0    # seconds between page requests to one site
GEO_DELAY = 1.1     # Nominatim asks for max 1 request/second
MAX_PAGES = 35


def fetch(url):
    # Some macOS system Python builds use an older TLS stack than system curl.
    if urllib.parse.urlsplit(url).hostname in {"whittleknight.co.nz", "harcourts.net", "chchrentals.co.nz", "braziers.co.nz", "rentright.co.nz", "canterburypm.co.nz"}:
        return subprocess.check_output(["curl", "-fsSL", "--max-time", "40", "-A", UA, url],
                                       text=True, errors="replace")
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read().decode("utf-8", "replace")


def parse_cloudhi(html, base):
    """Pull listing cards out of a CloudHI-powered agency site."""
    doc = lxml.html.fromstring(html)
    out = []
    for body in doc.xpath("//div[contains(@class,'card-body')]"):
        links = body.xpath(".//a[contains(@href,'/listing/')]")
        if not links:
            continue
        href = links[0].get("href")
        title = " ".join(links[0].xpath(".//text()")).strip()

        price_txt = " ".join(body.xpath(".//span[contains(@class,'price')]//text()"))
        m = re.search(r"\$\s*([\d,]+)", price_txt)
        rent = int(m.group(1).replace(",", "")) if m else None

        addr = " ".join(body.xpath(".//span[contains(@class,'address')]//text()")).strip()
        if not addr:
            continue  # nothing to geocode, skip

        # Bed/bath/park counts carry no labels, only an icon. Some CloudHI
        # sites use <img src=".../g-bedroom.svg"> (nameable); others inline the
        # <svg>, leaving nothing to match on. The order is consistently
        # bedrooms, bathrooms, parking, so fall back to position.
        beds = baths = parks = None
        ordered = []
        for li in body.xpath(".//ul[contains(@class,'summary')]/li"):
            num = "".join(li.xpath("./span//text()")).strip()
            if not num.isdigit():
                continue
            n = int(num)
            icon = " ".join(li.xpath(".//img/@src"))
            if "bedroom" in icon:
                beds = n
            elif "bathroom" in icon:
                baths = n
            elif "park" in icon or "garage" in icon:
                parks = n
            else:
                ordered.append(n)
        if ordered and beds is None and baths is None and parks is None:
            beds, baths, parks = (ordered + [None, None, None])[:3]

        card = body.getparent()
        photos = card.xpath(".//img[contains(@src,'listings-photos')]/@src") if card is not None else []
        img = photos[0] if photos else ""
        img = re.sub(r"/\d+x\d+$", "/384x215", img)  # ask for a usable thumbnail

        # Suburb is the last real comma-part. Some CloudHI sites append a
        # "NZ 5014" country/postcode segment (Team Group does, Grenadier doesn't),
        # so drop any trailing NZ / postcode piece first. One part => the agency
        # published a suburb rather than a street address.
        parts = [p.strip() for p in addr.split(",") if p.strip()]
        while parts and re.match(r"^(NZ|New Zealand)(\s+\d{4})?$|^\d{4}$", parts[-1], re.I):
            parts.pop()
        sub = parts[-1] if parts else addr.strip()
        addr_clean = ", ".join(parts) if parts else addr
        if len(parts)==1 and sub.endswith(" NZ"):
            sub = addr_clean = sub[:-3]

        out.append({
            "id": href.split("/listing/")[-1].split("-")[0],
            "t": title or addr_clean,
            "ad": addr_clean,
            "sub": sub,
            "rent": rent,
            "bed": beds,
            "bath": baths,
            "park": parks,
            "m2": None,          # not exposed on the card; detail page only
            "pt": "",
            "img": img,
            "from": "",
            "url": urllib.parse.urljoin(base, href),
        })
    return out


def parse_wpsight(html, base):
    """Parse the WordPress 'wpsight' listings markup (First National)."""
    doc = lxml.html.fromstring(html)
    out = []
    for c in doc.xpath("//div[contains(@class,'wb-listing-bottom')]"):
        links = c.xpath(".//h2//a[@href]")
        if not links:
            continue
        href, addr = links[0].get("href"), links[0].text_content().strip()
        price_txt = " ".join(c.xpath(".//*[contains(@class,'listing-price-value')]//text()"))

        def detail(label):
            for d in c.xpath(".//*[contains(@class,'listing-details-detail')]"):
                if label in (d.get("title") or "").lower():
                    v = d.xpath(".//*[contains(@class,'listing-details-value')]//text()")
                    return "".join(v).strip()
            return ""

        # Thumbnails here are CSS background-image on an element inside the
        # enclosing .listing block, not <img> tags.
        img = ""
        card = c
        for _ in range(3):
            card = card.getparent()
            if card is None:
                break
            styles = [s for s in card.xpath(".//@style") if "url(" in s]
            if styles:
                m2 = re.search(r"url\(['\"]?([^'\")]+)", styles[0])
                if m2:
                    img = m2.group(1)
                    break

        out.append({
            "url": urllib.parse.urljoin(base, href), "addr": addr,
            "price": price_txt, "beds": detail("bed"), "baths": detail("bath"),
            "park": detail("car"), "img": img,
        })
    return out


PARSERS = {"cloudhi": None, "wpsight": parse_wpsight}


def scrape_paged(agency):
    """Plain-HTTP scrape of a site that paginates via a URL template."""
    keep = re.compile(agency.get("keep", "."), re.I)
    parser = PARSERS[agency["platform"]]
    listings, seen = [], set()
    for n in range(1, MAX_PAGES + 1):
        url = (agency["base"] + agency["path"] if n == 1
               else agency["page_url"].format(n=n))
        try:
            html = fetch(url)
        except urllib.error.HTTPError as e:
            print(f"    page {n}: HTTP {e.code}, stopping")
            break
        rows = parser(html, agency["base"])
        if not rows:
            print(f"    page {n}: 0 cards, stopping")
            break
        kept = 0
        for row in rows:
            if row["url"] in seen:
                continue
            seen.add(row["url"])
            if not keep.search(row["url"]):
                continue
            norm = _norm(row, agency)
            if norm:
                listings.append(norm)
                kept += 1
        if kept:
            print(f"    page {n}: {len(rows)} cards, {kept} in region "
                  f"({len(listings)} total)")
        time.sleep(0.7)
    else:
        print(f"    hit the {MAX_PAGES}-page cap - raise MAX_PAGES if this "
              f"agency has more")
    return listings


def next_page_url(html, base):
    doc = lxml.html.fromstring(html)
    for href in doc.xpath("//a/@href"):
        if "page=" in href:
            yield urllib.parse.urljoin(base, href.replace("&amp;", "&"))


def _norm(row, agency):
    """Turn one raw extracted card into the shape the map consumes."""
    m = re.search(r"\$\s*([\d,]+)", row.get("price") or "")
    rent = int(m.group(1).replace(",", "")) if m else None
    addr = (row.get("addr") or "").strip().replace("-", " ").strip()
    if not addr:
        return None
    addr = re.sub(r"\s+", " ", addr).title() if addr.islower() else addr

    def num(v):
        v = (v or "").strip()
        return int(v) if v.isdigit() and int(v) > 0 else None

    return {
        "id": re.sub(r"\W+", "", row["url"].rstrip("/").split("/")[-1])[:24],
        "t": addr, "ad": addr,
        "sub": addr.split(",")[-1].strip(),
        "rent": rent, "bed": num(row.get("beds")), "bath": num(row.get("baths")),
        "park": num(row.get("park")), "m2": None, "pt": "",
        "img": row.get("img") or "", "from": "",
        "url": row["url"], "agency": agency["name"],
    }


def scrape_playwright(agency, browser):
    """Render the site in a headless browser, then run its extractor."""
    keep = re.compile(agency.get("keep", "."), re.I)
    listings, seen = [], set()
    page_no = 1
    while page_no <= MAX_PAGES:
        url = (agency["base"] + agency["path"] if page_no == 1
               else (agency["page_url"] or "").format(n=page_no))
        if not url:
            break
        pg = browser.new_page(user_agent=UA)
        try:
            print(f"  {agency['name']} page {page_no}")
            pg.goto(url, wait_until="domcontentloaded", timeout=60000)
            pg.wait_for_timeout(5000)
            pg.mouse.wheel(0, 6000)        # trigger any lazy loading
            pg.wait_for_timeout(3000)
            rows = pg.evaluate(agency["extract"])
        except Exception as e:
            print(f"    render failed: {str(e)[:120]}")
            pg.close()
            break
        pg.close()

        if not rows:
            print("    0 cards, stopping")
            break
        kept = 0
        for row in rows:
            if not row.get("url") or row["url"] in seen:
                continue
            seen.add(row["url"])
            if not keep.search(row["url"]):
                continue
            norm = _norm(row, agency)
            if norm:
                listings.append(norm)
                kept += 1
        print(f"    {len(rows)} cards, {kept} in region ({len(listings)} total)")
        if not agency.get("page_url"):
            break
        page_no += 1
        time.sleep(1.0)
    return listings


def merge_listings(rows):
    """Match syndicated IDs, then street + rent. Never combine units just by suburb."""
    seen, result = set(), []
    for row in sorted(rows, key=lambda x: (x.get("acc") not in ("Address", "Agency pin"),
                                           x["agency"] == "Harcourts Christchurch", x["agency"])):
        keys = {("url",row["url"])}
        if row["agency"].startswith("Harcourts") and re.fullmatch(r"r\d+",row["id"],re.I):
            keys.add(("harcourts",row["id"].lower()))
        if row["agency"].startswith("Ray White") or row["agency"] in ("Metro Property Management","Morris & Co"):
            keys.add(("ray",row["id"]))
        if re.search(r"\d",row["ad"]) and row.get("rent"):
            address = re.sub(r"[^a-z0-9/]", "", row["ad"].lower())
            keys.add(("address",address,row["rent"]))
        if seen.isdisjoint(keys):
            result.append(row)
        seen.update(keys)
    return result


def map_json(html, variable):
    match = re.search(r"\bvar\s+"+variable+r"\s*=\s*(?=\[)",html)
    return json.JSONDecoder().raw_decode(html[match.end():])[0] if match else []


def add_pin(row, lat, lng):
    if not lat or not lng:
        return
    lat, lng = float(lat), float(lng)
    # Some feeds use the centre of NZ or an overseas default for missing pins.
    if not (-48 < lat < -33 and 165 < lng < 179) or (abs(lat+40.900557)<0.001 and abs(lng-174.885971)<0.001):
        return
    row.update(lat=lat,lon=lng,acc="Agency pin" if re.search(r"\d",row["ad"]) else "Suburb")


def field(card, name):
    return " ".join(card.xpath('.//*[contains(concat(" ",normalize-space(@class)," "),$cls)]//text()',
                               cls=" "+name+" ")).strip().strip(",")


def property_row(agency, link, address, sub, price, beds, baths, photo, ref):
    if sub in ("City Centre","City Central","City Centre (Christchurch City)","Central City"):
        sub="Christchurch Central"
    match = re.search(r"\$\s*([0-9,]+)",price)
    return dict(agency=agency["name"], id=ref, url=link, ad=address or sub, sub=sub, t=address or sub,
                rent=int(match[1].replace(",","")) if match else None,
                bed=int(beds) if beds.isdigit() else None,
                bath=float(baths) if re.fullmatch(r"\d+(?:\.\d+)?",baths) else None,
                m2=None, park=None, img=photo, pt="", **{"from":""})


def map_listings(agency):
    """Join card details to the location pins published alongside them."""
    html = fetch(agency["base"]+agency["path"])
    pins = {m["url"]:m for m in map_json(html,"propertiesMapData")}
    rows = []
    for card in lxml.html.fromstring(html).xpath('//article[contains(@class,"rh_list_card")]'):
        link=next((x for x in card.xpath(".//a/@href") if x in pins),None)
        if not link or field(card,"status")!="For Rent":
            continue
        pin=pins[link]
        addr=field(card,"listing-address").split(",")
        sub=addr[1].strip() if len(addr)>1 else field(card,"rh_list_card__location")
        labels=dict(zip(card.xpath('.//*[@class="rh_meta_titles"]/text()'),
                        card.xpath('.//*[@class="figure"]/text()')))
        row=property_row(agency,link,", ".join(v.strip() for v in addr[:2]),sub,pin["price"],labels.get("Bedrooms",""),
                         labels.get("Bathrooms",""),pin["thumb"],agency["name"]+str(pin["id"]))
        add_pin(row,pin["lat"],pin["lng"])
        rows.append(row)
    return rows


def furnished_listings(agency):
    """The map provides coordinates but the paginated cards give starting rents."""
    html=fetch(agency["base"]+"/our-christchurch-rentals/property-map/")
    pins={key:(lat,lon) for key,lat,lon in re.findall(
        r"myGmap\.addFeaturedMarker\('(\d+)', .*?, '([-\d.]*)', '([-\d.]*)', ",html)}
    url=agency["base"]+agency["path"]
    rows={}
    pages=None
    for page in range(1,MAX_PAGES+1):
        doc=lxml.html.fromstring(fetch(url))
        if page==1:
            count=re.search(r"Page 1 of (\d+)"," ".join(doc.xpath("//text()[not(ancestor::script or ancestor::style)]")))
            pages=int(count[1]) if count else None
        for card in doc.xpath('//div[contains(@class,"epl-listing-post") and contains(@class,"epl-status-current")]'):
            ref=card.get("id").split("-")[-1]
            link=card.xpath(".//a/@href")[0]
            sub=field(card,"item-suburb")
            if not sub:
                # The heading can supply a locality even when the address omits it.
                title=next(iter(card.xpath(".//a/text()[contains(.,'bedroom')]")),"")
                sub=title.partition(",")[0].strip()
            street=field(card,"item-street")
            row=property_row(agency,link,", ".join(filter(None,[street,sub])),sub,field(card,"price"),
                             field(card,"beds"),field(card,"bath"),next(iter(card.xpath(".//img/@src")),""),"chch"+ref)
            row.update(pt="Furnished",starting=True)
            if ref in pins:
                add_pin(row,*pins[ref])
            rows[link]=row
        prefix=agency["base"]+agency["path"]+f"page/{page+1}/"
        url=next((u for u in doc.xpath("//a/@href") if u.startswith(prefix)),None)
        if not url:
            break
        time.sleep(PAGE_DELAY)
    if pages and page<pages:
        raise ValueError(f"Chch Rentals pagination stopped on page {page} of {pages}")
    return list(rows.values())


def scrape(agency):
    listings, seen_urls = [], set()
    expected = None
    url = agency["base"] + agency["path"]
    page = 1
    while page <= MAX_PAGES:
        print(f"  {agency['name']} page {page}: {url}")
        try:
            html = fetch(url)
        except urllib.error.HTTPError as e:
            print(f"    HTTP {e.code}, stopping")
            break
        if page == 1:
            heading = " ".join(" ".join(lxml.html.fromstring(html).xpath("//text()[not(ancestor::script or ancestor::style)]")).split())
            match = re.search(r"([0-9,]+) properties found",heading,re.I)
            expected = int(match[1].replace(",","")) if match else None
        batch = parse_cloudhi(html, agency["base"])
        markers = {x["url"].split("/listing/")[-1].split("-")[0]:x
                   for x in map_json(html, "mapItemSearchResultsJSON")}
        for row in batch:
            pin = markers.get(row["id"])
            if pin:
                add_pin(row, pin["lat"], pin["lng"])
        fresh = [b for b in batch if b["url"] not in seen_urls]
        for b in fresh:
            seen_urls.add(b["url"])
        listings.extend(fresh)
        print(f"    {len(fresh)} new ({len(listings)} total)")
        if not fresh:
            break
        nxt = [u for u in next_page_url(html, agency["base"])
               if f"page={page + 1}" in u]
        if not nxt:
            break
        url, page = nxt[0], page + 1
        time.sleep(PAGE_DELAY)
    if expected and len(listings) < expected:
        print(f"    incomplete: found {len(listings)} of {expected} advertised results")
        if len(listings) < expected * .9:
            raise ValueError(f"{agency['name']} pagination incomplete")
    for l in listings:
        l["agency"] = agency["name"]
    return listings


# --- geocoding -------------------------------------------------------------

def load_cache():
    p = os.path.join(ROOT, "data", "geocache.json")
    if os.path.exists(p):
        try:
            return json.load(open(p))
        except (ValueError, OSError):
            pass
    return {}


def save_cache(cache):
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    json.dump(cache, open(os.path.join(ROOT, "data", "geocache.json"), "w"), indent=0)


def _nominatim(q):
    """Returns (coords_or_None, errored). A timeout is not the same as 'no such
    address' - only a clean empty result should be cached as a real miss."""
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
        {"q": q, "format": "json", "limit": 1})
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(2):
        try:
            r = json.load(urllib.request.urlopen(req, timeout=30))
            time.sleep(GEO_DELAY)
            return ([round(float(r[0]["lat"]), 6),
                     round(float(r[0]["lon"]), 6)] if r else None), False
        except Exception as e:
            print(f"    geocode {'retry' if not attempt else 'failed'} for {q}: {e}")
            time.sleep(GEO_DELAY * 2)
    return None, True


def street_query(addr, city):
    """Normalise Christchurch aliases and resolve the building, not a unit number."""
    if city == "christchurch":
        addr = re.sub(r", (?:City Centre(?: \(Christchurch City\))?|City Central|Central City)$",
                      ", Christchurch Central", addr, flags=re.I)
        addr = re.sub(r"^[A-Za-z0-9]+/(?=\d)", "", addr)
    return addr


def geocode(addr, city, cache):
    """Resolve an address, falling back to street then suburb.

    New subdivisions often have no house number in OSM yet, so rather than
    dropping the listing we degrade to street or suburb level and record how
    precise the result is - the popup shows "approx. location" for anything
    below a full address match.
    """
    key = f"{addr}|{city}"
    if key in cache:
        return cache[key]

    parts = [p.strip() for p in addr.split(",") if p.strip()]
    suburb = parts[-1] if len(parts) > 1 else (parts[0] if parts else "")
    # Only the presence of a house number justifies claiming address accuracy.
    # Agencies often publish just a suburb ("Rolleston") to keep the exact
    # address private; geocoding that as an address silently lands the pin on a
    # same-named street in town, which is worse than admitting it's approximate.
    numbered = bool(parts) and bool(re.match(r"^\d+[a-zA-Z]?[/\-]?\d*\s+\S", parts[0]))
    street = re.sub(r"^[\d/\-a-zA-Z]*\d[a-zA-Z]?\s+", "", parts[0]) if parts else ""

    attempts = []
    if numbered:
        attempts.append((f"{addr}, {city}, New Zealand", "Address"))
        if street and len(parts) > 1:
            attempts.append((f"{street}, {suburb}, {city}, New Zealand", "Street"))
    # Suburb-level lookups are qualified by region, not city: a Selwyn or
    # Waimakariri town is not "in Christchurch" and pairing them misresolves.
    if suburb:
        attempts.append((f"{suburb}, Canterbury, New Zealand", "Suburb"))

    val, errored = None, False
    for q, acc in attempts:
        ll, err = _nominatim(q)
        errored = errored or err
        if ll:
            val = {"ll": ll, "acc": acc}
            break
    if not errored:
        cache[key] = val  # only remember a definitive answer
    return val


def local_listings(agency):
    """Both local agencies publish suburb-level locations in search results."""
    rows = {}
    url = agency["base"] + agency["path"]
    for page in range(1, MAX_PAGES+1):
        try:
            doc = lxml.html.fromstring(fetch(url))
        except (OSError, subprocess.SubprocessError) as exc:
            if not rows:
                raise
            print("    partial results:", exc)
            break
        def add(link, sub, bed, bath, price, photo="", available=""):
            if not link.startswith("https://") or not sub:
                return
            if sub == "Kennedy's Bush":
                sub = "Kennedys Bush"
            if sub == "City Centre (Christchurch City)":
                sub = "Christchurch Central"
            rows[link] = dict(id=link.rstrip("/").split("/")[-1], t=sub, ad=sub, sub=sub,
                rent=int(price), bed=int(bed) if bed else None, bath=int(bath) if bath else None,
                park=None, m2=None, pt="", img=photo, url=link, agency=agency["name"],
                **{"from": available})
        if agency["name"]=="Rentworks":
            for a in doc.xpath('//a[contains(@href,"trademe.co.nz/Browse/Listing")]'):
                text = a.getparent().getparent().text_content().strip()
                m = re.match(r"(.+?), (\d+) bedroom.*?\$([\d,]+) per weekAvailable From:\s*(.*?)View",text)
                if m:
                    add(a.get("href"),m[1],m[2],None,m[3].replace(",",""),available=m[4])
            break
        for card in doc.xpath('//a[@class="listing"]/div[@data-searchprice]'):
            photos = card.xpath('.//@data-bg')
            add(card.getparent().get("href"),card.get("data-suburb"),card.get("data-bedrooms"),
                card.get("data-bathrooms"),card.get("data-searchprice"),photos[0] if photos else "")
        url = agency["base"] + agency["path"] + f"page/{page+1}/"
        if url not in doc.xpath("//a/@href"):
            break
        time.sleep(PAGE_DELAY)
    print("    returned",len(rows))
    return list(rows.values())


def ray_listings(agency):
    """Read published coordinates and follow listing links from the results page."""
    html = fetch(agency["base"] + agency["path"])
    state = html.split("window.INITIAL_STATE = ", 1)[1]
    info = json.JSONDecoder().raw_decode(state.replace(":undefined", ":null"))[0]["listings"]
    links = {u.rstrip("/").split("/")[-1]: u for u in
             lxml.html.fromstring(html).xpath("//a/@href") if "/residential-for-rent/" in u}
    rows = []
    for group in info["projections"].values():
        for key, item in group.items():
            if key not in links or item.get("typeCode") != "REN" or item.get("statusCode") != "CUR":
                continue
            addr = item["address"]
            ll = addr.get("location") or {}
            sub = addr["suburb"]
            rows.append(dict(id=key, ad=(addr["formatted"].splitlines()[0]+", "+sub if addr.get("streetNumber") else sub),
                t=item["title"], sub=sub, rent=item.get("rentPrice"), bed=item.get("bedrooms"),
                bath=item.get("bathrooms"), park=item.get("carSpaces"), m2=None, pt="",
                img=(item.get("images") or [{}])[0].get("url",""),
                url=urllib.parse.urljoin(agency["base"],links[key]), agency=agency["name"],
                lat=ll.get("lat"), lon=ll.get("lon"), acc="Agency pin" if addr.get("streetNumber") else "Suburb",
                **{"from": (item.get("availableDate") or "")[:10]}))
    print("    returned",len(rows),"of",next(iter(info["searches"].values()))["1"]["totalResults"])
    return rows


def main():
    only = sys.argv[1:]
    agencies = [a for a in AGENCIES if not only or a["name"] in only or a["city"] in only]
    if not agencies:
        sys.exit(f"No matching agency. Known: {[a['name'] for a in AGENCIES]}")

    by_city = {}
    reports = {}
    rendered = [a for a in agencies if a["platform"] == "playwright"]

    for a in [x for x in agencies if x["platform"] != "playwright"]:
        print(f"Scraping {a['name']}...")
        try:
            rows = {"map": map_listings, "furnished": furnished_listings, "local": local_listings, "ray": ray_listings, "cloudhi": scrape, "wpsight": scrape_paged}[a["platform"]](a)
        except Exception as exc:
            print("    failed:", exc)
            rows = []
        reports.setdefault(a["city"], {})[a["name"]] = len(rows)
        by_city.setdefault(a["city"], []).extend(rows)

    if rendered:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            print("\nSkipping JS-rendered sites: playwright is not installed.\n"
                  "  python3 -m pip install --user playwright\n"
                  "  python3 -m playwright install chromium")
            rendered = []
        else:
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                for a in rendered:
                    print(f"Scraping {a['name']} (headless browser)...")
                    rows = scrape_playwright(a, browser)
                    reports.setdefault(a["city"], {})[a["name"]] = len(rows)
                    by_city.setdefault(a["city"], []).extend(rows)
                browser.close()

    cache = load_cache()
    new_lookups = 0
    for city, rows in by_city.items():
        need = [r for r in rows if not r.get("lat") and f"{street_query(r['ad'], city)}|{city}" not in cache]
        if need:
            print(f"Geocoding {len(need)} new addresses "
                  f"(~{int(len(need) * GEO_DELAY)}s)...")
        for r in rows:
            if r.get("lat") and r.get("lon"):
                continue
            query = street_query(r["ad"], city)
            if f"{query}|{city}" not in cache:
                new_lookups += 1
            hit = geocode(query, city, cache)
            if hit:
                r["lat"], r["lon"] = hit["ll"]
                r["acc"] = hit["acc"]
    save_cache(cache)

    # Report every drop rather than quietly shrinking the map.
    out = {}
    for city, rows in by_city.items():
        good = [r for r in rows if r.get("lat")]
        missed = [r["ad"] for r in rows if not r.get("lat")]

        s, n, w, e = CITY_BBOX[city]
        in_area = [r for r in good if s <= r["lat"] <= n and w <= r["lon"] <= e]
        outside = [r for r in good if r not in in_area]

        # The same property can appear under two offices of the same brand.
        deduped = merge_listings(in_area)
        dupes = len(in_area) - len(deduped)

        out[city] = sorted(deduped, key=lambda r: (r["sub"], r["rent"] or 0))
        by_agency = {}
        for r in out[city]:
            by_agency[r["agency"]] = by_agency.get(r["agency"], 0) + 1
        print(f"\n{city}: {len(out[city])} plottable "
              f"({', '.join(f'{k}: {v}' for k, v in by_agency.items())})")
        if dupes:
            print(f"    {dupes} duplicate listing(s) merged across offices")
        if outside:
            print(f"    {len(outside)} outside the {city} map area: "
                  + ", ".join(sorted({r['sub'] or r['ad'] for r in outside})[:8]))
        for a in missed[:10]:
            print(f"    no coords: {a}")

    stamp = time.strftime("%Y-%m-%dT%H:%M")
    # Preserve cities not scraped this run (e.g. a Wellington-only refresh must
    # not wipe Christchurch). Start from what is already on disk, then overlay.
    listings = {"christchurch": [], "wellington": [], "hamilton": [], "auckland": []}
    fetched = {}
    sources = {}
    js_path = os.path.join(ROOT, "js", "rentals.js")
    if os.path.exists(js_path):
        txt = open(js_path).read()
        m = re.search(r"const RENTALS=(\{.*\});", txt, re.S)
        mf = re.search(r"const RENTALS_FETCHED=(\{.*?\});", txt, re.S)
        if m:
            listings.update(json.loads(m.group(1)))
        ms = re.search(r"const RENTAL_SOURCES=(.*);", txt)
        if ms:
            sources.update(json.loads(ms[1]))
        if mf:
            fetched.update(json.loads(mf.group(1)))
    for city, items in out.items():
        if not items:
            sys.exit(f"No usable results for {city}. Previous snapshot kept.")
    for a in agencies:
        reports.setdefault(a["city"], {}).setdefault(a["name"], 0)
    # A single-office retry should not discard every other office's results.
    for city, report in reports.items():
        if any(a["city"] == city and a not in agencies for a in AGENCIES):
            other = [r for r in listings[city] if r.get("agency") not in report]
            # Recheck old suburb-only pins that used ambiguous city-centre names.
            for old in other:
                query = street_query(old["ad"],city)
                if old.get("acc")=="Suburb" and query.endswith(", Christchurch Central"):
                    hit = geocode(query, city, cache)
                    if hit:
                        old.update(lat=hit["ll"][0],lon=hit["ll"][1],acc=hit["acc"])
            save_cache(cache)
            out[city] = merge_listings(other + out[city])
            report = {**sources.get(city, {}), **report}
        sources[city] = report
    listings.update(out)               # scraped cities replace their old data
    for city in out:
        if not only or city in only or city not in fetched:
            fetched[city] = stamp          # only bump timestamps we refreshed

    os.makedirs(os.path.join(ROOT, "js"), exist_ok=True)
    with open(js_path+".tmp", "w") as f:
        f.write("// Generated by scripts/fetch_agency_rentals.py - do not edit by hand.\n")
        f.write("// Source: letting agency websites, listings link back to the agency.\n")
        f.write(f"const RENTALS_FETCHED={json.dumps(fetched)};\n")
        f.write(f"const RENTAL_SOURCES={json.dumps(sources)};\n")
        f.write("const RENTALS=")
        json.dump(listings, f, separators=(",", ":"))
        f.write(";\n")

    os.replace(js_path+".tmp", js_path)
    total = sum(len(v) for v in out.values())
    print(f"\nWrote js/rentals.js - {total} listings, "
          f"{new_lookups} new geocodes ({len(cache)} cached)")


if __name__ == "__main__":
    main()
