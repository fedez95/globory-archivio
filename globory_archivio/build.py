"""Un giorno dell'archivio aperto adsb.lol → file piccoli che l'app Globory legge direttamente.

Uso:
  python -m globory_archivio.build AAAA-MM-GG CARTELLA_USCITA [--prev-open FILE] [--db FILE_SQLITE]

Con --db si esporta un giorno già indicizzato in un database (prove in locale, niente scarico).

Uscita in CARTELLA_USCITA:
  AAAA-MM-GG_X.json.gz   voli completi con partenza da aeroporti la cui sigla IATA inizia per X
  AAAA-MM-GG_aperte.json.gz   voli ancora in aria a mezzanotte UTC (servono per collegarli il giorno dopo)

Ogni volo: [partenza, arrivo, decollo, atterraggio, nominativo, tipo aereo, marche]  (orari in secondi UTC).
Un volo partito il giorno prima e atterrato dopo la mezzanotte UTC finisce nel file del giorno in cui atterra:
l'app legge sempre anche il giorno dopo, quindi lo trova.
"""
import argparse, datetime, gzip, json, os, shutil, sqlite3, subprocess, tempfile, urllib.request

FIRST_DAY = datetime.date(2023, 1, 1)
STITCH_GAP = 20 * 60  # secondi massimi tra l'ultimo punto di ieri e il primo di oggi


def _assets(day):
    """Le parti .tar del giorno sull'archivio adsb.lol (prima 'prod', poi 'staging')."""
    y = day[:4]
    headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'globory-archivio'}
    if os.environ.get('GH_TOKEN'):
        headers['Authorization'] = 'Bearer ' + os.environ['GH_TOKEN']
    for kind in ('prod-0', 'prod-1', 'staging-0', 'staging-1'):
        tag = f'v{day.replace("-", ".")}-planes-readsb-{kind}'
        url = f'https://api.github.com/repos/adsblol/globe_history_{y}/releases/tags/{tag}'
        try:
            rel = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30))
        except Exception:
            continue
        parts = sorted((a['name'], a['browser_download_url']) for a in rel.get('assets', []) if '.tar' in a['name'])
        if parts:
            return [u for _, u in parts]
    return []


def index_day(day, db_path, work):
    """Scarica in streaming le tracce del giorno (niente .tar su disco) e le indicizza nel database."""
    os.environ['GLOBORY_DB'] = db_path
    from . import common
    common.DB = db_path
    from . import adsb_index
    urls = _assets(day)
    if not urls:
        raise SystemExit(f'{day}: nessun file nell\'archivio adsb.lol')
    tmp = tempfile.mkdtemp(prefix=f'adsb-{day}-', dir=work)
    try:
        gnu = b'GNU' in subprocess.run(['tar', '--version'], capture_output=True).stdout
        only = '--wildcards "*traces/*"' if gnu else '--include "*traces/*"'
        cat = ' '.join(f'curl -sSfL --retry 3 "{u}";' for u in urls)
        subprocess.run(['/bin/sh', '-c', f'({cat}) | tar -xf - -C "{tmp}" {only}'], check=True)
        root = tmp
        for dp, dn, _ in os.walk(tmp):
            if 'traces' in dn:
                root = dp
                break
        adsb_index.main(root, day)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _write(path, obj):
    with gzip.open(path, 'wt', encoding='utf-8', compresslevel=9) as f:
        json.dump(obj, f, separators=(',', ':'))


def export(day, db_path, out, prev_open=None):
    c = sqlite3.connect(db_path)
    cols = 'hex,reg,type,callsign,dep,dep_ts,arr,arr_ts'
    rows = [dict(zip(cols.split(','), r)) for r in c.execute(f'SELECT {cols} FROM adsb WHERE day=?', (day,))]
    legs = [r for r in rows if r['dep'] and r['arr']]
    # voli partiti ieri e atterrati oggi: si collegano la parte di ieri (aperta) e quella di oggi (senza partenza)
    stitched = 0
    if prev_open and os.path.exists(prev_open):
        landed = {}
        for r in rows:
            if not r['dep'] and r['arr']:
                landed.setdefault(r['hex'], []).append(r)
        for o in json.load(gzip.open(prev_open, 'rt')):
            hexid, dep, dep_ts, last_ts, cs, typ, reg = o
            for r in landed.get(hexid, []):
                if last_ts <= r['dep_ts'] <= last_ts + STITCH_GAP and r['arr'] != dep:
                    legs.append({'hex': hexid, 'reg': reg, 'type': typ, 'callsign': cs or r['callsign'],
                                 'dep': dep, 'dep_ts': dep_ts, 'arr': r['arr'], 'arr_ts': r['arr_ts']})
                    stitched += 1
                    break
    buckets = {}
    for r in legs:
        buckets.setdefault(r['dep'][0], []).append(
            [r['dep'], r['arr'], r['dep_ts'], r['arr_ts'], r['callsign'] or '', r['type'] or '', r['reg'] or ''])
    os.makedirs(out, exist_ok=True)
    for letter, items in buckets.items():
        items.sort(key=lambda x: (x[0], x[1], x[2]))
        _write(os.path.join(out, f'{day}_{letter}.json.gz'), items)
    opened = [[r['hex'], r['dep'], r['dep_ts'], r['arr_ts'], r['callsign'] or '', r['type'] or '', r['reg'] or '']
              for r in rows if r['dep'] and not r['arr']]
    _write(os.path.join(out, f'{day}_aperte.json.gz'), opened)
    return {'voli': len(legs), 'collegati': stitched, 'file': len(buckets)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('day')
    ap.add_argument('out')
    ap.add_argument('--prev-open')
    ap.add_argument('--db')
    a = ap.parse_args()
    d = datetime.date.fromisoformat(a.day)
    if not (FIRST_DAY <= d < datetime.datetime.now(datetime.UTC).date()):
        raise SystemExit(f'{a.day}: fuori dall\'archivio (dal {FIRST_DAY} a ieri)')
    os.makedirs(a.out, exist_ok=True)
    db_path = a.db
    if not db_path:
        db_path = os.path.join(a.out, f'.{a.day}.sqlite3')
        index_day(a.day, db_path, a.out)
    print(a.day, export(a.day, db_path, a.out, a.prev_open), flush=True)
    if not a.db:
        os.remove(db_path)


if __name__ == '__main__':
    main()
