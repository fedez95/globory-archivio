"""Ricava decolli e atterraggi da un giorno dell'archivio aperto adsb.lol (ODbL).

Uso: python3 adsb_index.py <cartella del giorno estratta> AAAA-MM-GG
Per ogni aereo segue la traccia: una tratta inizia quando lascia il suolo e finisce quando ci torna
(o quando la traccia si interrompe a bassa quota). Gli estremi vicini a un aeroporto diventano
partenza e arrivo, con l'ora del primo / ultimo punto in volo.
"""
import collections, datetime, glob, gzip, json, os, sys
from multiprocessing import Pool
from .common import load_airports, Nearest, db

LOW = 6000        # piedi: sotto questa quota l'estremo è vicino a un aeroporto
GAP = 45 * 60     # secondi senza dati a bassa quota = fine tratta
_near = None


def _init():
    global _near
    _near = Nearest(load_airports())


def _alt(p):
    return 0 if p[3] == 'ground' else p[3]


def legs_of(path):
    try:
        j = json.loads(gzip.open(path).read())
    except Exception:
        return []
    t0, tr = j['timestamp'], j['trace']
    if len(tr) < 5:
        return []
    hexid = j['icao']
    reg, typ = j.get('r'), j.get('t')
    out, cur, prev = [], None, None

    def close(leg, ground_after):
        if leg is None or len(leg['pts']) < 3:
            return
        p0, p1 = leg['pts'][0], leg['pts'][-1]
        if p1[0] - p0[0] < 8 * 60:
            return
        a0 = leg['ground_before'] or p0
        a1 = ground_after or p1
        dep = _near.find(a0[1], a0[2]) if (leg['ground_before'] or _alt(p0) is not None and _alt(p0) < LOW) else None
        arr = _near.find(a1[1], a1[2]) if (ground_after or _alt(p1) is not None and _alt(p1) < LOW) else None
        if not dep and not arr:
            return
        if dep and arr and dep['iata'] == arr['iata']:
            return  # giro locale, voli scuola, ecc.
        cs = collections.Counter(leg['cs']).most_common(1)
        out.append((hexid, reg, typ, cs[0][0] if cs else None,
                    dep and dep['iata'], int(t0 + p0[0]), int(_alt(p0) or 0),
                    arr and arr['iata'], int(t0 + p1[0]), int(_alt(p1) or 0)))

    for p in tr:
        alt = _alt(p)
        if alt is None:
            continue
        ground = p[3] == 'ground'
        if cur is not None and prev is not None and p[0] - prev[0] > GAP and _alt(prev) < LOW and (ground or alt < LOW):
            close(cur, None)
            cur = None
        if ground:
            if cur is not None:
                close(cur, p)
                cur = None
            prev = p
            last_ground = p
            continue
        if cur is None:
            gb = prev if prev is not None and prev[3] == 'ground' and p[0] - prev[0] < 15 * 60 else None
            cur = {'pts': [], 'cs': [], 'ground_before': gb}
        cur['pts'].append(p)
        d = p[8]
        if d and d.get('flight') and d['flight'].strip():
            cur['cs'].append(d['flight'].strip())
        prev = p
    close(cur, None)
    return out


def main(folder, day):
    files = glob.glob(os.path.join(folder, 'traces', '*', '*.json'))
    rows = []
    with Pool(initializer=_init) as pool:
        for r in pool.imap_unordered(legs_of, files, chunksize=200):
            rows.extend(r)
    c = db()
    c.execute('DELETE FROM adsb WHERE day=?', (day,))
    c.executemany('INSERT INTO adsb VALUES(?,?,?,?,?,?,?,?,?,?,?)', [(day,) + r for r in rows])
    c.execute('INSERT OR REPLACE INTO adsb_days VALUES(?,?,?)', (day, len(rows), datetime.datetime.now(datetime.UTC).isoformat()))
    c.commit()
    full = sum(1 for r in rows if r[4] and r[7])
    print(f'{day}: {len(files)} aerei, {len(rows)} tratte ({full} con partenza e arrivo)')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
