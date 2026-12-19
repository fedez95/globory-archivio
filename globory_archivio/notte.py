"""Lavoro notturno su GitHub: elabora ieri più qualche giorno arretrato e pubblica i file nelle release del repository.

Uso (nel workflow): python -m globory_archivio.notte [AAAA-MM-GG ...]
Senza giorni: ieri + ARRETRATI giorni mancanti, dal più recente andando indietro fino al 2023-01-01.

Release usate:
  mAAAA-MM   i file dei giorni del mese (AAAA-MM-GG_X.json.gz e AAAA-MM-GG_aperte.json.gz)
  abituali   gli orari abituali per giorno della settimana (abituali_G_X.json.gz)
  stato      stato.json con l'elenco dei giorni già pubblicati
Serve la variabile GH_TOKEN (nel workflow è il token automatico del repository).
"""
import datetime, glob, json, os, shutil, subprocess, sys, tempfile
from . import build, abituali

ARRETRATI = int(os.environ.get('ARRETRATI', '6'))


def gh(*args, check=True):
    return subprocess.run(['gh', *args], check=check, capture_output=True, text=True)


def ensure_release(tag, title):
    if gh('release', 'view', tag, check=False).returncode != 0:
        gh('release', 'create', tag, '--title', title, '--notes',
           'Dati ricavati dall\'archivio aperto adsb.lol (ODbL 1.0). Licenza di questi file: ODbL 1.0.', check=False)


def load_state(work):
    ensure_release('stato', 'Stato dell\'archivio')
    if gh('release', 'download', 'stato', '-p', 'stato.json', '-D', work, '--clobber', check=False).returncode == 0:
        return set(json.load(open(os.path.join(work, 'stato.json'))).get('fatti', []))
    return set()


def save_state(work, done):
    p = os.path.join(work, 'stato.json')
    json.dump({'fatti': sorted(done), 'aggiornato': datetime.datetime.now(datetime.UTC).isoformat(timespec='seconds')}, open(p, 'w'))
    gh('release', 'upload', 'stato', p, '--clobber')


def month_tag(day):
    return 'm' + day[:7]


def fetch(day, pattern, dest):
    return gh('release', 'download', month_tag(day), '-p', pattern, '-D', dest, '--clobber', check=False).returncode == 0


def do_day(day, work, recent):
    out = tempfile.mkdtemp(prefix=f'out-{day}-', dir=work)
    try:
        prev = (datetime.date.fromisoformat(day) - datetime.timedelta(days=1)).isoformat()
        prev_open = None
        if fetch(prev, f'{prev}_aperte.json.gz', out):
            prev_open = os.path.join(out, f'{prev}_aperte.json.gz')
        db = os.path.join(out, '.giorno.sqlite3')
        build.index_day(day, db, out)
        print(day, build.export(day, db, out, prev_open), flush=True)
        os.remove(db)
        if prev_open:
            os.remove(prev_open)
        ensure_release(month_tag(day), f'Voli {day[:7]}')
        files = sorted(glob.glob(os.path.join(out, f'{day}_*.json.gz')))
        gh('release', 'upload', month_tag(day), *files, '--clobber')
        if recent:
            # orari abituali del suo giorno della settimana: questo giorno + le tre settimane prima
            wd = datetime.date.fromisoformat(day).isoweekday()
            for k in (7, 14, 21):
                d = (datetime.date.fromisoformat(day) - datetime.timedelta(days=k)).isoformat()
                fetch(d, f'{d}_?.json.gz', out)
            ab = os.path.join(out, 'abituali')
            n = abituali.build(out, wd, ab)
            ensure_release('abituali', 'Orari abituali')
            if n:
                gh('release', 'upload', 'abituali', *sorted(glob.glob(os.path.join(ab, '*.json.gz'))), '--clobber')
            print(day, 'abituali', n, flush=True)
    finally:
        shutil.rmtree(out, ignore_errors=True)


def main(days):
    work = tempfile.mkdtemp(prefix='notte-')
    done = load_state(work)
    today = datetime.datetime.now(datetime.UTC).date()
    yesterday = (today - datetime.timedelta(days=1)).isoformat()
    if not days:
        days = [yesterday] if yesterday not in done else []
        d = today - datetime.timedelta(days=2)
        missing = []
        while d >= build.FIRST_DAY and len(missing) < ARRETRATI:
            if d.isoformat() not in done:
                missing.append(d.isoformat())
            d -= datetime.timedelta(days=1)
        days += sorted(missing)  # in ordine crescente: così ogni giorno trova i voli "aperti" del precedente
    failed = []
    for day in days:
        recent = (today - datetime.date.fromisoformat(day)).days <= 35
        try:
            do_day(day, work, recent)
            done.add(day)
            save_state(work, done)
        except (Exception, SystemExit) as e:
            print(day, 'non riuscito:', e, flush=True)
            failed.append(day)
    shutil.rmtree(work, ignore_errors=True)
    if failed and len(failed) == len(days):
        sys.exit(1)


if __name__ == '__main__':
    main(sys.argv[1:])
