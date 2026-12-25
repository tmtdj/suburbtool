"""Build the Christchurch family layers from an Overpass JSON export."""
import json, sys
from pathlib import Path
from collections import defaultdict

# OSM objects checked for the family outings layer (exclude bus stops and shops).
venues = {559607945,5203748154,4830813,23504426,26405909,26584049,27035489,
          32151848,34988463,83461742,101973147,102290988,292960985,330606807,
          596815185,738797315,1018404166,1349907117,8450011}
skip = {2691880746,8806092387,102574575,133034308,133266257,193053945,1165238295}
groups = defaultdict(list)
for e in json.load(open(sys.argv[1]))['elements']:
    t=e['tags']
    if t.get('access') in ('private','no','customers','permit') or e['id'] in skip:
        continue
    name=t.get('name')
    if t.get('leisure')=='playground':
        group='playgrounds'
        name=name or 'Playground'
    elif t.get('tower:type')=='bell_tower' or e['id']==1450790858:
        group='towers'
        name=name or 'Bell tower'
    elif t.get('amenity')=='library':
        group='libraries'
    elif e['id'] in venues or t.get('leisure') in ('miniature_golf','trampoline_park','indoor_play'):
        group='activities'
    else:
        continue
    if name:
        c=e.get('center',e)
        groups[group].append(dict(n=name,lat=c['lat'],lon=c['lon'],osm=f"{e['type']}/{e['id']}"))
with open(Path(__file__).resolve().parents[1]/'js/poi_family.js','w') as f:
    f.write('// © OpenStreetMap contributors, ODbL https://www.openstreetmap.org/copyright\n')
    for key in ('playgrounds','libraries','activities','towers'):
        print(key,len(groups[key]))
        f.write('const POI_'+key.upper()+'='+json.dumps({'christchurch':groups[key]},ensure_ascii=False)+';\n')
