"""Public BCWS fire points. No household data leaves the server."""
import json
import math
import time
from datetime import datetime, timezone
from threading import Lock
from urllib.parse import urlencode
from urllib.request import urlopen

FEED = 'https://delivery.maps.gov.bc.ca/arcgis/rest/services/mpcm/bcgwpub/MapServer/502/query'
ACTIVE = ('New', 'Out of Control', 'Being Held', 'Under Control', 'Fire of Note')
_lock = Lock()
_cache = None


def distance_km(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 6371 * 2 * math.asin(math.sqrt(min(1, max(0, h))))


def fetch_fires():
    global _cache
    with _lock:
        if _cache and time.monotonic() - _cache[0] < 300:
            return _cache[1], _cache[2]
        rows, offset = [], 0
        while True:
            params = dict(f='json', where='FIRE_STATUS IN (' + ','.join("'"+s+"'" for s in ACTIVE) + ')',
                          outFields='OBJECTID,FIRE_NUMBER,INCIDENT_NAME,FIRE_STATUS,CURRENT_SIZE,LATITUDE,LONGITUDE',
                          returnGeometry='false', orderByFields='OBJECTID', resultOffset=offset, resultRecordCount=1000)
            with urlopen(FEED+'?'+urlencode(params), timeout=6) as response:
                data = json.load(response)
            if 'error' in data or not isinstance(data.get('features'), list):
                raise ValueError('Unexpected wildfire feed')
            batch = data['features']
            for feature in batch:
                a = feature['attributes']
                lat, lng = a.get('LATITUDE'), a.get('LONGITUDE')
                if not isinstance(lat,(float,int)) or not isinstance(lng,(float,int)) or not (-90 <= lat <= 90 and -180 <= lng <= 180):
                    continue
                if a.get('FIRE_STATUS') in ACTIVE:
                    rows.append(dict(id=str(a['OBJECTID']), number=a.get('FIRE_NUMBER'), name=a.get('INCIDENT_NAME') or a.get('FIRE_NUMBER') or 'Unnamed fire', status=a['FIRE_STATUS'], size=a['CURRENT_SIZE'] if isinstance(a.get('CURRENT_SIZE'), (int, float)) and math.isfinite(a['CURRENT_SIZE']) else None, lat=lat, lng=lng))
            if not data.get('exceededTransferLimit') and len(batch)<1000:
                break
            if not batch or offset >= 20000:
                raise ValueError('Incomplete wildfire feed')
            offset += len(batch)
        fetched = datetime.now(timezone.utc).isoformat()
        _cache = (time.monotonic(), rows, fetched)
        return rows, fetched


def nearby_fires(center, fires, limit=30):
    ranked = sorted(fires, key=lambda f: distance_km(center, (f['lat'], f['lng'])))
    return [dict(f, distanceKm=round(distance_km(center,(f['lat'], f['lng'])), 1)) for f in ranked[:limit]]
