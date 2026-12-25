"""Bundle Christchurch NZDep2023 small areas from the EHINZ map service."""
import json
import subprocess
from pathlib import Path
from urllib.parse import urlencode

URL = 'https://services6.arcgis.com/ZVM1rEuVZjtC1Wwk/arcgis/rest/services/New_Zealand_Index_of_Deprivation_2023_WFL1/FeatureServer/0/query'


def fetch(offset):
    query = urlencode(dict(geometry='172.32,-43.72,172.86,-43.35',
                           geometryType='esriGeometryEnvelope', inSR=4326,
                           spatialRel='esriSpatialRelIntersects', outSR=4326,
                           outFields='SA12023_V1,SA22023_name,NZDep2023',
                           geometryPrecision=6, orderByFields='OBJECTID_1',
                           resultOffset=offset, resultRecordCount=1000, f='geojson'))
    return json.loads(subprocess.check_output(['curl', '-fsS', '--retry', '3', URL+'?'+query]))


if __name__ == '__main__':
    rows = []
    while True:
        batch = fetch(len(rows))['features']
        for f in batch:
            p = f['properties']
            g = f['geometry']
            assert g['type'] in ('Polygon', 'MultiPolygon')
            polys = [g['coordinates']] if g['type'] == 'Polygon' else g['coordinates']
            rows.append([p['SA12023_V1'], p['SA22023_name'], p['NZDep2023'], polys])
        if len(batch) < 1000:
            break
    print(len(rows),len(set(r[0] for r in rows)),rows[0][:3])
    assert len(rows) == len(set(r[0] for r in rows)) >= 3100
    assert all(r[2] is None or r[2] in range(1, 11) for r in rows)
    Path('js/nzdep.js').write_text('const nzAreas=' + json.dumps(rows, separators=(',', ':')) + ';\n')
