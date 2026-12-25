#!/usr/bin/env python3
"""Read the dashboard's data out of index.html so agents can query it headlessly.

index.html is the single source of truth - the suburb metrics live in JS object
literals inside it. Rather than duplicating them into another file that would
drift, this module parses them out on demand.

Used by scripts/serve.py (HTTP endpoints) and scripts/mcp_server.py (MCP tools).
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CITY_CONSTS = {
    "christchurch": "CHC_DATA",
    "wellington": "WLG_DATA",
    "hamilton": "HAM_DATA",
    "auckland": "AKL_DATA",
}

# Every choropleth layer: the toggle value used in the UI, the field on each
# suburb record, and whether a low number is good. `lower_is_better` is the bit
# agents get wrong most often - a high NZDep score is bad, a high decile is good.
LAYERS = {
    "price":         {"field": "price", "label": "Price / m²",           "unit": "NZD per m²",     "lower_is_better": True},
    "euro":          {"field": "euro",  "label": "% European ethnicity", "unit": "percent",        "lower_is_better": False},
    "vcrime":        {"field": "vcrime", "label": "Violent crime",       "unit": "estimated victimisations / 100 residents", "lower_is_better": True},
    "pcrime":        {"field": "pcrime", "label": "Property crime",      "unit": "estimated victimisations / 100 residents", "lower_is_better": True},
    "deprivation":   {"field": "dep",   "label": "NZDep2023",            "unit": "decile 1-10",    "lower_is_better": True},
    "income":        {"field": "inc",   "label": "Median household income", "unit": "NZD / year",  "lower_is_better": False},
    "youngfamilies": {"field": "yf",    "label": "Young families",       "unit": "percent of households with under-5s", "lower_is_better": False},
    "daycare":       {"field": "dc",    "label": "Daycare centre count score",      "unit": "score, observed range 1-15", "lower_is_better": False},
    "access":        {"field": "acc",   "label": "Public transport stop score", "unit": "score 1-10",  "lower_is_better": False},
    "school":        {"field": "sch",   "label": "School decile",        "unit": "decile 1-10",    "lower_is_better": False},
    "walkability":   {"field": "walk",  "label": "Walkability",          "unit": "score 1-10",     "lower_is_better": False},
    "socialhousing": {"field": "sh",    "label": "Social housing",       "unit": "% of households (KO+council+community)", "lower_is_better": True},
}

# const name -> the file it lives in. Most POI layers are inline in index.html;
# doctors is generated into its own js file like the rentals data.
POI_LAYERS = {
    "mosques": "POI_MOSQUES", "churches": "POI_CHURCHES", "gyms": "POI_GYMS",
    "supermarkets": "POI_SUPERMARKETS", "hospitals": "POI_HOSPITALS",
    "montessori": "POI_MONTESSORI", "doctors": "POI_DOCTORS",
}
POI_FILES = {"POI_DOCTORS": os.path.join("js", "poi_doctors.js")}
for layer in ("activities", "towers", "libraries", "playgrounds"):
    POI_LAYERS[layer] = "POI_" + layer.upper()
    POI_FILES[POI_LAYERS[layer]] = os.path.join("js", "poi_family.js")

YEAR_STOPS = [2013, 2015, 2018, 2020, 2023]

_cache = {}


def _js_object_to_json(src):
    """JS object literals allow bare keys and trailing commas; JSON allows
    neither."""
    src = re.sub(r'([{,]\s*)([A-Za-z_]\w*)\s*:', r'\1"\2":', src)
    return re.sub(r',(\s*[\]}])', r'\1', src)


def _extract(const_name, text, opener="["):
    """Pull `const NAME = [...];` out of the HTML by matching brackets."""
    m = re.search(r"const\s+%s\s*=\s*\%s" % (const_name, opener), text)
    if not m:
        return None
    start = m.end() - 1
    close = {"[": "]", "{": "}"}[opener]
    depth, i, in_str, quote = 0, start, False, ""
    while i < len(text):
        ch = text[i]
        if in_str:
            if ch == "\\":
                i += 2
                continue
            if ch == quote:
                in_str = False
        elif ch in "\"'":
            in_str, quote = True, ch
        elif ch == opener:
            depth += 1
        elif ch == close:
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
        i += 1
    return None


def _html():
    path = os.path.join(ROOT, "index.html")
    stamp = os.path.getmtime(path)
    if _cache.get("stamp") != stamp:
        _cache.clear()
        _cache["stamp"] = stamp
        _cache["text"] = open(path, encoding="utf-8").read()
    return _cache["text"]


def suburbs(city="christchurch", drop_geometry=True):
    """All suburb records for a city. Geometry is dropped by default - it is
    ~95% of the payload and agents almost never want it."""
    _html()  # Invalidate cached records when the dashboard changes.
    key = f"suburbs:{city}:{drop_geometry}"
    if key in _cache:
        return _cache[key]
    const = CITY_CONSTS.get(city)
    if not const:
        raise ValueError(f"unknown city {city!r}; expected one of {list(CITY_CONSTS)}")
    raw = _extract(const, _html())
    if raw is None:
        raise RuntimeError(f"could not find {const} in index.html")
    rows = json.loads(_js_object_to_json(raw))
    if drop_geometry:
        for r in rows:
            r.pop("coords", None)
    # Social housing % is generated separately (js/social_housing.js) and merged
    # into records at runtime in the browser; do the same here so the Python/MCP
    # side sees the 'sh' field too.
    sh = _social_housing().get(city, {})
    for r in rows:
        v = sh.get(r["name"], {})
        r["sh"] = v.get("sh")
        r["sh13"] = v.get("sh13")
        r["sh18"] = v.get("sh18")
    _cache[key] = rows
    return rows


def _social_housing():
    if "_sh" not in _cache:
        path = os.path.join(ROOT, "js", "social_housing.js")
        data = {}
        if os.path.exists(path):
            m = re.search(r"const SH_SUBURB=(\{.*?\});", open(path, encoding="utf-8").read(), re.S)
            if m:
                data = json.loads(m.group(1))
        _cache["_sh"] = data
    return _cache["_sh"]


def pois(layer, city="christchurch"):
    const = POI_LAYERS.get(layer)
    if not const:
        raise ValueError(f"unknown POI layer {layer!r}; expected one of {list(POI_LAYERS)}")
    key = f"poi:{const}"
    if key not in _cache:
        if const in POI_FILES:
            path = os.path.join(ROOT, POI_FILES[const])
            text = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
        else:
            text = _html()
        raw = _extract(const, text, opener="{")
        _cache[key] = json.loads(_js_object_to_json(raw)) if raw else {}
    return _cache[key].get(city, [])


def rentals(city="christchurch", min_beds=0):
    """Live rental listings, as last written by fetch_agency_rentals.py."""
    path = os.path.join(ROOT, "js", "rentals.js")
    if not os.path.exists(path):
        return {"fetched": None, "listings": []}
    text = open(path, encoding="utf-8").read()
    fetched = re.search(r"const RENTALS_FETCHED=(\{.*?\});", text, re.S)
    data = re.search(r"const RENTALS=(\{.*\});", text, re.S)
    rows = json.loads(data.group(1)).get(city, []) if data else []
    if min_beds:
        rows = [r for r in rows if (r.get("bed") or 0) >= min_beds]
    return {
        "fetched": (json.loads(fetched.group(1)).get(city) if fetched else None),
        "count": len(rows),
        "listings": rows,
    }


def ranges(city="christchurch"):
    """Min/max per metric - the normalisation basis the map's colours use."""
    rows = suburbs(city)
    out = {}
    for name, meta in LAYERS.items():
        vals = [r[meta["field"]] for r in rows if isinstance(r.get(meta["field"]), (int, float))]
        if vals:
            out[name] = {"min": min(vals), "max": max(vals)}
    return out


def context():
    """Everything an agent needs to interpret the rest: layers, units, direction,
    cities, sources and the caveats that matter."""
    return {
        "what": "NZ suburb livability dashboard. One record per suburb per city, "
                "plus point-of-interest layers and live rental listings.",
        "cities": list(CITY_CONSTS),
        "suburb_counts": {c: len(suburbs(c)) for c in CITY_CONSTS},
        "layers": LAYERS,
        "poi_layers": list(POI_LAYERS) + ["rentals", "evchargers", "cyclelanes"],
        "year_stops": YEAR_STOPS,
        "livability": {
            "how": "Each metric is min-max normalised across the current city, "
                   "flipped where lower_is_better, then combined as a weighted "
                   "mean and scaled 0-100.",
            "weights": "Default is price 5 and deprivation 5. Only selected metrics contribute.",
        },
        "caveats": [
            "School decile is the frozen 2014 value - deciles were replaced by "
            "the Equity Index in 2023 and never re-published.",
            "Suburb boundaries are Statistics NZ SA2 areas, so a 'suburb' here "
            "may not match colloquial usage.",
            "Years before 2023 are modelled by applying national/city trend "
            "multipliers to 2023 values, not measured per suburb.",
            "22 Christchurch suburbs have estimated price data (hatched on the map).",
            "Rental listings cover selected agency sites only, not the whole market, and "
            "do not include a direct Trade Me feed. Some agency links point to Trade Me.",
        ],
        "sources": {
            "census": "Stats NZ 2023 Census",
            "crime": "NZ Police RCVS via Figure.NZ",
            "schools": "Ministry of Education school directory (2014 deciles)",
            "deprivation": "University of Otago NZDep2023",
            "rentals": "Letting agency websites - see scripts/fetch_agency_rentals.py",
        },
    }


if __name__ == "__main__":
    import sys
    what = sys.argv[1] if len(sys.argv) > 1 else "context"
    city = sys.argv[2] if len(sys.argv) > 2 else "christchurch"
    fn = {"context": context, "suburbs": lambda: suburbs(city),
          "ranges": lambda: ranges(city), "rentals": lambda: rentals(city)}[what]
    print(json.dumps(fn(), indent=1)[:4000])
