# MASTER ISO SUITE

Sistemi di gestione per PMI manifatturiere in un'unica applicazione Flask:

- **ISO 9001** — obiettivi, rischi e opportunità (§6), formazione, qualifiche e polivalenza (§7.2), manutenzione (§7.1.3), tarature (§7.1.5), archivio documentale controllato (§7.5), non conformità con metodo 8D (§8.7, §10.2), audit interni con rapporto per punti norma (§9.2), riesame della direzione con verbale Word (§9.3).
- **ISO 56001 / 56002** — strategia e politica dell'innovazione, raccolta e valutazione delle idee, portafoglio progetti a fasi e gate, indicatori, autovalutazione di maturità per capitolo.
- **ISO 14001** — aspetti e impatti ambientali, obblighi di conformità con scadenze, emergenze, autovalutazione per punto.
- **ISO 45001** — pericoli e valutazione dei rischi (P × G), requisiti legali D.Lgs. 81/08, infortuni e quasi infortuni, autovalutazione.
- **SA8000** — rischi sociali in azienda e nella catena di fornitura, requisiti 1-9, segnalazioni e reclami, autovalutazione.
- **VSME** — registro degli indicatori di sostenibilità e relazione da allegare al bilancio.

Ogni modulo è collegato nel cruscotto al punto della norma che soddisfa.

## Dati dimostrativi

Al primo avvio carica un'azienda simulata, **ACME Saldature Srl** (carpenteria e saldatura conto terzi). Persone, clienti, fornitori e numeri sono inventati. PIN demo: direzione `9999`, qualità `1111`, reparto `1234`.
Per l'uso reale: `DEMO_DATA=0`, `RAGIONE_SOCIALE`, `SEDE_LEGALE`.

## Avvio

```bash
pip install -r requirements.txt
flask --app wsgi run
python -m pytest -q
```

Su Railway: servizio PostgreSQL (`DATABASE_URL`), `SECRET_KEY`, un Volume montato in `/data` con `UPLOAD_FOLDER=/data/documenti`. Le bozze con AI del riesame e della relazione VSME usano `ANTHROPIC_API_KEY`, se presente.

© Maurizio Gustinicchi Consulting


## Laboratorio didattico ISO 56001:2024

Il gestionale contiene il percorso **Innovazione → Laboratorio ISO 56001** (`/innovazione/iso56001`), distinto dall'autovalutazione di maturità ISO 56002.

- Valuta sette temi, organizzati secondo la struttura dei capitoli 4–10, con un riferimento alla norma ufficiale da indicare manualmente per ogni giudizio.
- Per classificare un tema come conforme o non conforme richiede un riferimento, un'evidenza documentata e una motivazione, e salva le risposte in PostgreSQL tramite il modello `InnovationComplianceReview`.
- Mostra lo storico delle valutazioni formative, le lacune e le azioni proposte, da usare come base per il riesame di direzione.
- Non certifica automaticamente la conformità e **non contiene il testo normativo ISO**.

I documenti riscritti per il corso Master Campus Academy sono consegnati in un archivio separato; non sono inclusi automaticamente nel deployment del gestionale. L'attivazione pubblica e l'esperienza dell'allievo richiedono collaudo e verifica del deploy.


## Registro VSME 2026 (bozza di lavoro)
Il cruscotto apre il registro basato sull'allegato I del Regolamento delegato (UE) 2026/1560: B1–B11, C1–C9 e opzioni A/B. Ogni voce verificata richiede fonte/evidenza; le omissioni devono essere motivate. I controlli di quadratura su energia, rifiuti e acqua segnalano anomalie, non certificano la conformità. Relazione stampabile da riesaminare.

I registri precedenti B/N/BP e i loro dati rimangono inalterati nella tabella storica. Le nuove tabelle vengono create con create_all, senza riclassificare automaticamente dati o unità. /vsme/ resta accessibile come schema storico; /vsme/v2026/ è il nuovo ingresso. Consultare lo [standard ufficiale](https://eur-lex.europa.eu/eli/reg_del/2026/1560/oj) e verificare perimetro, applicabilità e requisiti completi.

**Non aprire l'istanza ISO Suite agli allievi**: i gestionali condivisi non sono ancora multi-tenant. Il collegamento Academy richiede ambienti separati o isolamento a livello di database e verifiche delle autorizzazioni.
