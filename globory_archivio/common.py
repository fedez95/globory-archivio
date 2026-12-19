"""Cose condivise: aeroporti (lat, lon, fuso), distanza, database."""
import json, math, os, sqlite3

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.environ.get('GLOBORY_DB', os.path.join(HERE, 'globory.sqlite3'))


def load_airports():
    rows = json.load(open(os.path.join(HERE, 'airports.json')))
    return {r[0]: {'iata': r[0], 'lat': r[4], 'lon': r[5], 'size': r[6], 'tz': r[7], 'country': r[3]} for r in rows}


def km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371 * math.asin(min(1, math.sqrt(a)))


class Nearest:
    """Aeroporto più vicino con una griglia da 1 grado (veloce su milioni di punti)."""
    def __init__(self, airports):
        self.grid = {}
        for a in airports.values():
            self.grid.setdefault((math.floor(a['lat']), math.floor(a['lon'])), []).append(a)

    def find(self, lat, lon, max_km=12):
        best, bd = None, max_km
        la, lo = math.floor(lat), math.floor(lon)
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                for a in self.grid.get((la + i, lo + j), ()):
                    d = km(lat, lon, a['lat'], a['lon'])
                    if d < bd:
                        best, bd = a, d
        return best


def db():
    c = sqlite3.connect(DB)
    c.executescript('''
    CREATE TABLE IF NOT EXISTS adsb(day TEXT, hex TEXT, reg TEXT, type TEXT, callsign TEXT,
        dep TEXT, dep_ts INTEGER, dep_alt INTEGER, arr TEXT, arr_ts INTEGER, arr_alt INTEGER);
    CREATE INDEX IF NOT EXISTS adsb_route ON adsb(dep, arr, dep_ts);
    CREATE INDEX IF NOT EXISTS adsb_hex ON adsb(hex, dep_ts);
    CREATE TABLE IF NOT EXISTS adsb_days(day TEXT PRIMARY KEY, legs INTEGER, done_at TEXT);
    CREATE TABLE IF NOT EXISTS bts(date TEXT, carrier TEXT, no TEXT, dep TEXT, arr TEXT, tail TEXT,
        dep_sched INTEGER, dep_act INTEGER, arr_sched INTEGER, arr_act INTEGER, off INTEGER, onn INTEGER, cancelled INTEGER);
    CREATE INDEX IF NOT EXISTS bts_no ON bts(carrier, no, date);
    CREATE INDEX IF NOT EXISTS bts_route ON bts(dep, arr, date);
    CREATE TABLE IF NOT EXISTS bts_months(month TEXT PRIMARY KEY, rows INTEGER, done_at TEXT);
    ''')
    return c
