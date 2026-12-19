# Archivio voli Globory

Archivio gratuito dei voli per l'app, **senza un server nostro**.

## Come funziona

1. Ogni notte GitHub Actions (gratis per i repository pubblici) scarica il giorno prima dall'archivio aperto
   [adsb.lol](https://github.com/adsblol). Sono le tracce ADS-B di tutti gli aerei del mondo.
2. Per ogni volo ricava partenza, arrivo, decollo, atterraggio, nominativo, tipo d'aereo e marche.
3. Pubblica il risultato come file piccoli (15–100 KB) nelle *release* del repository:
   - `mAAAA-MM`: i file dei giorni (`AAAA-MM-GG_X.json.gz`, dove X è l'iniziale dell'aeroporto di partenza);
   - `abituali`: gli orari abituali per giorno della settimana, usati per proporre i voli futuri;
   - `stato`: l'elenco dei giorni già fatti.
4. L'app scarica direttamente solo il file che le serve.

Oltre al giorno prima, ogni notte recupera 6 giorni arretrati, andando indietro fino al 2023-01-01.
Si può alzare il numero in `.github/workflows/notte.yml` (`ARRETRATI`).
Si può anche lanciarlo a mano dalla scheda *Actions* → *Archivio voli notturno* → *Run workflow*, indicando i giorni.

Se GitHub sparisse, i file restano scaricabili e il programma gira uguale su qualsiasi computer:
`python -m globory_archivio.build AAAA-MM-GG cartella`.

## Attivazione (una volta sola, la fai tu)

1. Crea un account gratuito su github.com, se non ce l'hai.
2. Crea un repository **pubblico** chiamato `globory-archivio`.
3. Carica il contenuto di questa cartella, compresa `.github/`.
4. In *Settings* → *Actions* → *General* lascia attive le Actions e, sotto *Workflow permissions*, scegli **Read and write**.
5. Dimmi il tuo nome utente GitHub: lo inserisco nell'app.

## Licenze

- I dati di adsb.lol sono ODbL 1.0: i file derivati restano ODbL e vanno citati.
  L'app lo fa già («Dati voli: rete adsb.lol (ODbL)»). L'uso commerciale è permesso.
- Gli orari Ryanair sono letti dall'app dal loro orario pubblico, che non è un'interfaccia ufficiale documentata.
