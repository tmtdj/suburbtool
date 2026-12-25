"""One read-only search for MCP, the command line and the local HTTP server."""
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode

import dashboard_data as dd

PUBLIC = "https://tmtdj.github.io/suburbtool/"
NEAR = ["playgrounds","libraries","activities","towers","churches","montessori"]
DEFAULT = {"price":5,"deprivation":5}
SCHEMA = {"type":"object", "additionalProperties":False, "properties":{
    "city":{"type":"string","enum":list(dd.CITY_CONSTS),"default":"christchurch"},
    "weights":{"type":"object","properties":{k:{"type":"integer","minimum":0,"maximum":10}
                                              for k in dd.LAYERS},"additionalProperties":False,
               "description":"Only these criteria count. Default is price 5 and deprivation 5."},
    "suburbs":{"type":"array","items":{"type":"string"},"description":"Optional shortlist by suburb name"},
    "min_beds":{"type":"integer","minimum":0,"maximum":5},
    "min_baths":{"type":"integer","minimum":0,"maximum":3},
    "max_rent":{"type":"integer","minimum":0,"description":"NZD per week. 0 means no limit."},
    "catalogue":{"type":"string","enum":["all","standard","furnished"],
                 "description":"standard excludes the furnished starting-price catalogue"},
    "near":{"type":"string","enum":NEAR},
    "metres":{"type":"integer","enum":[500,1000,2000],"description":"Straight line, requires near"},
    "available_only":{"type":"boolean","description":"Require at least one matching rental per suburb"},
    "limit":{"type":"integer","minimum":1,"maximum":300,"default":10},
    "per_suburb":{"type":"integer","minimum":0,"maximum":50,"default":3},
}}


def contains(ring, x, y):
    inside=False
    a,b=ring[-1]
    for c,d in ring:
        if (d>y)!=(b>y) and x < (a-c)*(y-d)/(b-d)+c:
            inside=not inside
        a,b=c,d
    return inside


def mapped(city):
    data=dd.rentals(city)
    areas=dd.suburbs(city,False)
    def key(s):
        return re.sub("[^a-z0-9]","",s.lower())
    names={key(a["name"]):a["name"] for a in areas}
    if city=="christchurch":
        names.update(centralcity="Christchurch Central",citycentrechristchurchcity="Christchurch Central")
    for p in data["listings"]:
        p["area"]=names.get(key(p["sub"])) or next((a["name"] for a in areas if any(
            contains(r,p["lat"],p["lon"]) for r in a["coords"])),None)
    data["by_agency"]=dict(Counter(p["agency"] for p in data["listings"]))
    return data


def distance(p,t):
    lat1,lat2=map(math.radians,[p["lat"],t["lat"]])
    a=math.sin((lat2-lat1)/2)**2+math.cos(lat1)*math.cos(lat2)*math.sin(math.radians(t["lon"]-p["lon"])/2)**2
    return 12742000*math.asin(math.sqrt(a))


def screened_areas(areas):
    """Match the default Christchurch screen. Raw feed exports stay complete."""
    js = Path(dd.ROOT) / "js"
    def dataset(file, name):
        raw = (js / file).read_text().split("const " + name + "=", 1)[1]
        return json.JSONDecoder().raw_decode(raw)[0]
    owners = dataset("area_matches.js", "areaMatches")
    social = {r["name"]: r["pct"] for r in dataset("social_housing.js", "SH_SA2")["christchurch"]}
    districts = {s["name"] for s in areas if s["real"] & 4 and s["vcrime"] <= .9 and s["pcrime"] <= 2.9}
    for code, name, dep, polys in dataset("nzdep.js", "nzAreas"):
        owner = owners.get(code)
        if owner not in districts or not dep or dep > 3 or social.get(name) is None or social[name] > 2:
            continue
        for outer, *holes in polys:
            x, y = zip(*outer)
            yield owner, min(x), max(x), min(y), max(y), outer, holes


def screen_pin(p, polygons):
    if p.get("acc") not in ("Address", "Agency pin"):
        return None
    x, y = p["lon"], p["lat"]
    return next((name for name, left, right, bottom, top, outer, holes in polygons
                 if left <= x <= right and bottom <= y <= top and contains(outer, x, y)
                 and not any(contains(r, x, y) for r in holes)), None)


def find_homes(**args):
    for k,v in args.items():
        spec=SCHEMA["properties"].get(k)
        if not spec:
            raise ValueError(f"Unknown option {k}")
        if "enum" in spec and v not in spec["enum"]:
            raise ValueError(f"Invalid {k}, choose from {spec['enum']}")
        if spec["type"]=="integer" and (type(v)!=int or not spec.get("minimum",0)<=v<=spec.get("maximum",10**9)):
            raise ValueError(f"Invalid {k}")
        if spec["type"]=="boolean" and type(v)!=bool:
            raise ValueError(f"Invalid {k}")
    city=args.get("city","christchurch")
    weights=args.get("weights",DEFAULT)
    if not isinstance(weights,dict) or any(k not in dd.LAYERS or type(v)!=int or not 0<=v<=10 for k,v in weights.items()):
        raise ValueError("Use layer names and integer weights from 0 to 10")
    weights={k:v for k,v in weights.items() if v}
    if not weights:
        raise ValueError("Choose at least one positive weight")
    areas=dd.suburbs(city)
    names={s["name"].casefold():s["name"] for s in areas}
    subset=args.get("suburbs",[])
    if not isinstance(subset,list) or any(not isinstance(n,str) or n.casefold() not in names for n in subset):
        raise ValueError("Use suburb names from list_suburbs")
    shortlist=list(dict.fromkeys(names[n.casefold()] for n in subset))
    near=args.get("near")
    if "metres" in args and not near:
        raise ValueError("Specify a near layer with metres")
    places=dd.pois(near,city) if near else []
    if near and not places:
        raise ValueError(f"No {near} layer for {city}")
    radius=args.get("metres",1000)
    beds,baths,budget=(args.get(k,0) for k in ("min_beds","min_baths","max_rent"))
    catalogue=args.get("catalogue","all")
    data=mapped(city)
    if city=="christchurch":
        polygons=list(screened_areas(areas))
        allowed={row[0] for row in polygons}
        areas=[s for s in areas if s["name"] in allowed]
    rows=[]
    for p in data["listings"]:
        if city=="christchurch":
            p=dict(p,area=screen_pin(p,polygons))
            if not p["area"]:
                continue
        if shortlist and p["area"] not in shortlist:
            continue
        if (p["bed"] or 0)<beds or (p["bath"] or 0)<baths or (budget and not 0<(p["rent"] or 0)<=budget):
            continue
        if catalogue!="all" and bool(p.get("starting"))!=(catalogue=="furnished"):
            continue
        if near:
            if p.get("acc") not in ("Address","Agency pin"):
                continue
            metres,place=min(((distance(p,t),t["n"]) for t in places))
            if metres>radius:
                continue
            p.update(nearest=place,metres=round(metres))
        rows.append(p)
    ranges=dd.ranges(city)
    q=dict(city=city,layers=",".join([*weights,"rentals"]+([near] if near else [])),
           weights=",".join(f"{k}:{v}" for k,v in weights.items()),minBeds=beds,baths=baths,
           budget=budget or "",rentType="" if catalogue=="all" else catalogue,available=int(args.get("available_only",False)))
    if near:
        q.update(near=radius,nearWhat=near)
    if shortlist:
        q.update(focus="|".join(shortlist),tab="homes")
    results=[]
    for s in areas:
        name=s["name"]
        if shortlist and name not in shortlist:
            continue
        homes=sorted((r for r in rows if r["area"]==name),key=lambda p:p["rent"] or 10**9)
        if args.get("available_only") and not homes:
            continue
        values={}
        score=0
        for k,w in weights.items():
            meta=dd.LAYERS[k]
            value=values[k]=s[meta["field"]]
            low,high=ranges[k]["min"],ranges[k]["max"]
            t=(value-low)/(high-low) if high!=low else .5
            score+=w*(1-t if meta["lower_is_better"] else t)
        results.append(dict(name=name,score=100*score/sum(weights.values()),values=values,
                            price_estimated=not bool(s["real"]&1),count=len(homes),
                            map_url=PUBLIC+"?"+urlencode(dict(q,focus=name,select=name,tab="homes")),
                            listings=[{k:v for k,v in p.items() if k not in ("img","t","m2")}
                                      for p in homes[:args.get("per_suburb",3)]]))
    results.sort(key=lambda s:(-s["score"],s["name"]))
    for s in results:
        s["score"]=round(s["score"],1)
    return dict(city=city,weights=weights,fetched=data["fetched"],matching_listings=len(rows),
                outside_named_areas=sum(not p["area"] for p in rows),matched_suburbs=len(results),
                map_url=PUBLIC+"?"+urlencode(q),suburbs=results[:args.get("limit",10)],
                caveat=("Christchurch applies the default area filters. " if city=="christchurch" else "")+"Partial agency coverage. Counts include all matches before limits. Starting rents and availability need confirmation.")


def export(path):
    def write(file,data):
        dest=Path(path)/file
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_text(json.dumps(data,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    context=dd.context()
    context.update(search_schema=SCHEMA,base_url=PUBLIC,paths={
        "areas":"api/{city}/areas.json","suburbs":"api/{city}/suburbs.json","rentals":"api/{city}/rentals.json",
        "places":"api/{city}/places.json","default_ranking":"api/{city}/matches.json"})
    write("context.json",context)
    for city in dd.CITY_CONSTS:
        write(city+"/suburbs.json",dict(suburbs=dd.suburbs(city),ranges=dd.ranges(city)))
        rentals=mapped(city)
        write(city+"/rentals.json",rentals)
        # Keep each suburb small enough to read in one agent web request.
        index=[]
        for area in dd.suburbs(city):
            name=area["name"]
            slug=re.sub("[^a-z0-9]+","-",name.lower()).strip("-")
            file=city+"/areas/"+slug+".json"
            rows=[p for p in rentals["listings"] if p["area"]==name]
            index.append(dict(name=name,count=len(rows),url=PUBLIC+"api/"+file))
            write(file,dict(suburb=area,fetched=rentals["fetched"],count=len(rows),listings=rows))
        if len({r["url"] for r in index})!=len(index):
            raise ValueError("Duplicate suburb file")
        write(city+"/areas.json",index)
        write(city+"/places.json",{k:dd.pois(k,city) for k in dd.POI_LAYERS})
        write(city+"/matches.json",find_homes(city=city,limit=300,per_suburb=0))


if __name__=="__main__":
    if sys.argv[1:2]==["--export"]:
        export(sys.argv[2])
    else:
        print(json.dumps(find_homes(**json.loads(sys.argv[1] if len(sys.argv)>1 else "{}")),indent=2))
