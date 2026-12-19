"""Orari abituali per giorno della settimana: i voli che si ripetono ogni settimana sulla stessa tratta.

Uso: python -m globory_archivio.abituali CARTELLA_GIORNI GIORNO_SETTIMANA(1=lun..7=dom) CARTELLA_USCITA
Legge i file AAAA-MM-GG_X.json.gz delle ultime settimane per quel giorno della settimana e scrive
abituali_G_X.json.gz: [partenza, arrivo, nominativo, minuti locali di decollo, durata in minuti, tipo aereo, settimane viste, su quante].
L'app li usa per proporre i voli delle date future (orari "in programma", da verificare dopo il volo).
"""
import collections, datetime, glob, gzip, json, os, re, statistics, sys
from zoneinfo import ZoneInfo
from .common import load_airports

WEEKS = 4


def build(days_dir, weekday, out):
    ap = load_airports()
    days = sorted({os.path.basename(p)[:10] for p in glob.glob(os.path.join(days_dir, '????-??-??_?.json.gz'))
                   if datetime.date.fromisoformat(os.path.basename(p)[:10]).isoweekday() == weekday}, reverse=True)[:WEEKS]
    if not days:
        return 0
    seen = collections.defaultdict(list)  # (dep, arr, nominativo) → [(minuti locali, durata, tipo)]
    for day in days:
        for p in glob.glob(os.path.join(days_dir, f'{day}_?.json.gz')):
            for dep, arr, t0, t1, cs, typ, _reg in json.load(gzip.open(p, 'rt')):
                if not cs or dep not in ap:
                    continue
                d = datetime.datetime.fromtimestamp(t0, ZoneInfo(ap[dep]['tz']))
                if d.date().isoweekday() != weekday:  # conta il giorno della settimana locale della partenza
                    continue
                seen[(dep, arr, cs)].append((d.hour * 60 + d.minute, round((t1 - t0) / 60), typ))
    buckets = collections.defaultdict(list)
    for (dep, arr, cs), xs in seen.items():
        mins = int(statistics.median(x[0] for x in xs))
        dur = int(statistics.median(x[1] for x in xs))
        typ = collections.Counter(x[2] for x in xs).most_common(1)[0][0]
        buckets[dep[0]].append([dep, arr, cs, mins, dur, typ, len(xs), len(days)])
    os.makedirs(out, exist_ok=True)
    for letter, items in buckets.items():
        items.sort(key=lambda x: (x[0], x[1], x[3]))
        with gzip.open(os.path.join(out, f'abituali_{weekday}_{letter}.json.gz'), 'wt', encoding='utf-8', compresslevel=9) as f:
            json.dump({'giorni': days, 'voli': items}, f, separators=(',', ':'))
    return sum(len(v) for v in buckets.values())


if __name__ == '__main__':
    print(build(sys.argv[1], int(sys.argv[2]), sys.argv[3]))
