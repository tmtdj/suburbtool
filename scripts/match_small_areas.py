"""Rebuild after changing NZDep or suburb boundaries. Requires Shapely 2."""
import json
from pathlib import Path
from shapely import Polygon, STRtree, union_all
from dashboard_data import suburbs

areas = json.loads(Path('js/nzdep.js').read_text().split('=',1)[1].strip().rstrip(';'))
districts = suburbs(drop_geometry=False)
shapes = [union_all([Polygon([(x,y) for y,x in ring]).buffer(0) for ring in s['coords']]) for s in districts]
tree = STRtree(shapes)
matches = {}
for code, _, decile, polys in areas:
    if not decile:
        continue
    shape = union_all([Polygon(rings[0], rings[1:]).buffer(0) for rings in polys])
    # Ignore tiny overlaps caused by simplified boundaries and ambiguous splits.
    owners = [districts[i]['name'] for i in tree.query(shape)
              if shape.intersection(shapes[i]).area > .8 * shape.area]
    if len(owners)==1:
        matches[code] = owners[0]
print(len(matches),len(set(matches.values())))
Path('js/area_matches.js').write_text('const areaMatches='+json.dumps(matches,separators=(',',':'))+';\n')
