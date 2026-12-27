"""Catalogo didattico originale, basato sull'allegato I del Reg. delegato UE 2026/1560.
Non è una riproduzione integrale dello standard né una dichiarazione di conformità.
Le etichette sono parafrasi operative per una PMI manifatturiera.
"""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import re

SOURCE = "https://eur-lex.europa.eu/eli/reg_del/2026/1560/oj"
VERSION = "UE 2026/1560 — allegato I"

@dataclass(frozen=True)
class Field:
    module: str
    key: str
    label: str
    unit: str = ""
    kind: str = "text"
    applicability: str = "required"
    ref: str = ""

TITLES = {
    "B1": "Perimetro e anagrafica", "B2": "Politiche e iniziative", "B3": "Energia ed emissioni",
    "B4": "Inquinamento", "B5": "Biodiversità", "B6": "Acqua", "B7": "Materiali e rifiuti",
    "B8": "Composizione del personale", "B9": "Salute e sicurezza", "B10": "Retribuzioni e formazione",
    "B11": "Condotta e anticorruzione",
    "C1": "Strategia e modello aziendale", "C2": "Politiche e obiettivi dettagliati",
    "C3": "Obiettivi climatici", "C4": "Rischi climatici", "C5": "Personale: approfondimenti",
    "C6": "Diritti umani: presidi", "C7": "Diritti umani: incidenti", "C8": "Ricavi da attività specifiche",
    "C9": "Composizione dell'organo di governo",
}

# required = non omettibile nel registro; conditional = spiegare la non applicabilità;
# small = facoltativo per imprese fino a 10 addetti; optional = dato facoltativo.
FIELDS = (
    Field("B1","perimeter","Perimetro individuale o consolidato",ref="27c"),
    Field("B1","subsidiaries","Società incluse e sedi",applicability="conditional",ref="27d"),
    Field("B1","legal_form","Forma giuridica",ref="27e-i"),
    Field("B1","nace","Codici attività NACE",ref="27e-ii"),
    Field("B1","assets","Totale attivo","EUR","number",ref="27e-iii"),
    Field("B1","turnover","Ricavi","EUR","number",ref="27e-iv"),
    Field("B1","employees","Dipendenti / FTE (specificare base)","n.","number",ref="27e-v"),
    Field("B1","locations","Paesi e ubicazioni degli asset","",ref="27e-vi"),
    Field("B1","geolocation","Geolocalizzazione siti","",ref="27e-vii"),
    Field("B1","omissions","Eventuali omissioni e motivazione","",applicability="conditional",ref="27b"),
    Field("B1","certifications","Certificazioni e marchi di sostenibilità; data, emittente, esito",applicability="conditional",ref="28"),
    Field("B2","practices","Pratiche adottate o assenza documentata",ref="29a"),
    Field("B2","policies","Politiche e disponibilità pubblica",ref="29b"),
    Field("B2","initiatives","Iniziative future",ref="29c"),
    Field("B2","policy_targets","Obiettivi di monitoraggio delle politiche",ref="29d"),
    Field("B3","energy_total","Energia totale","MWh","number","small","32"),
    Field("B3","electricity_renew","Elettricità rinnovabile","MWh","number","conditional","32"),
    Field("B3","electricity_nonrenew","Elettricità non rinnovabile","MWh","number","conditional","32"),
    Field("B3","fuel_renew","Combustibili rinnovabili","MWh","number","conditional","32"),
    Field("B3","fuel_nonrenew","Combustibili non rinnovabili","MWh","number","conditional","32"),
    Field("B3","scope1","Emissioni dirette Scope 1","tCO₂e","number","small","33a"),
    Field("B3","scope2","Emissioni Scope 2 location-based","tCO₂e","number","small","33b"),
    Field("B3","scope3","Scope 3: categorie significative e stime","",applicability="optional",ref="49–52"),
    Field("B4","pollution","Inquinanti, quantitativi e riferimento ai registri o documenti pubblici",applicability="conditional",ref="34"),
    Field("B5","biodiversity","Siti in prossimità di aree sensibili e denominazione delle aree",applicability="conditional",ref="35"),
    Field("B6","water_withdrawal","Prelievo idrico totale","m³","number","small","36"),
    Field("B6","water_discharge","Scarico da processi produttivi","m³","number","conditional","37 (supporto calcolo)"),
    Field("B6","water_consumption","Consumo produttivo netto","m³","number","conditional","37"),
    Field("B6","water_stress","Consumo in zone con stress idrico","m³","number","conditional","37"),
    Field("B7","circularity","Applicazione dei principi di circolarità",applicability="small",ref="38"),
    Field("B7","waste_total","Rifiuti prodotti","t","number","small","39a"),
    Field("B7","waste_hazardous","Rifiuti pericolosi","t","number","small","39a"),
    Field("B7","waste_nonhazardous","Rifiuti non pericolosi","t","number","small","39a"),
    Field("B7","waste_reuse","Quota avviata a riciclo o preparazione al riuso","%","percent","small","39b"),
    Field("B7","materials","Flussi annui di materiali rilevanti e unità",applicability="conditional",ref="39c"),
    Field("B8","contract_split","Ripartizione tra determinato e indeterminato",ref="40a"),
    Field("B8","gender_split","Ripartizione per genere",ref="40b"),
    Field("B8","country_split","Ripartizione per paese dei contratti",applicability="conditional",ref="40c"),
    Field("B9","accidents","Infortuni registrabili","n.","integer",ref="41a"),
    Field("B9","accident_rate","Tasso di infortuni (documentare formula e ore lavorate)","n.","number",ref="41a"),
    Field("B9","fatalities","Decessi per infortuni o malattie professionali registrabili","n.","integer","conditional","41b"),
    Field("B10","min_wage","Rispetto del minimo retributivo applicabile","","yesno",ref="42a"),
    Field("B10","pay_gap","Divario salariale di genere","%","signedpercent","conditional","42b"),
    Field("B10","collective","Copertura della contrattazione collettiva","%","percent",ref="42c"),
    Field("B10","training","Ore annue medie di formazione per dipendente","ore","number",ref="42d"),
    Field("B11","convictions","Condanne per violazioni anticorruzione","n.","integer","conditional","43"),
    Field("B11","fines","Ammende anticorruzione","EUR","number","conditional","43"),
    Field("C1","products","Prodotti e servizi principali",applicability="small",ref="46a"),
    Field("C1","markets","Mercati significativi",applicability="small",ref="46b"),
    Field("C1","relationships","Relazioni commerciali principali",applicability="small",ref="46c"),
    Field("C1","strategy","Elementi strategici con effetti ESG",applicability="conditional",ref="46d"),
    Field("C2","policy_details","Dettaglio pratiche, politiche, iniziative, target e filiera",applicability="conditional",ref="47"),
    Field("C2","responsibility","Responsabilità apicale per l'attuazione",applicability="conditional",ref="48"),
    Field("C3","climate_base","Anno base, emissioni e unità per Scope",applicability="conditional",ref="53"),
    Field("C3","climate_target","Anno obiettivo, valori assoluti, quote coperte",applicability="conditional",ref="53"),
    Field("C3","climate_actions","Azioni principali di riduzione",applicability="conditional",ref="53e"),
    Field("C3","transition_plan","Piano di transizione o intenzioni e tempi",applicability="conditional",ref="54–55"),
    Field("C4","climate_risks","Pericoli fisici e transizione, esposizione, sensibilità, orizzonte",applicability="conditional",ref="56"),
    Field("C4","adaptation","Misure di adattamento",applicability="conditional",ref="56d"),
    Field("C4","financial_effects","Possibili effetti economici e livello di rischio",applicability="optional",ref="57"),
    Field("C5","staff_turnover","Turnover del personale","%","number","small","58"),
    Field("C5","management_gender","Rapporto donne/uomini nella direzione",applicability="optional",ref="59"),
    Field("C5","other_workers","Autonomi esclusivi e somministrati",applicability="optional",ref="60"),
    Field("C6","human_policy","Codice o politica dei diritti umani","","yesno","small","61a"),
    Field("C6","human_coverage","Copertura: minori, lavoro forzato, tratta, discriminazione, prevenzione, altri temi",applicability="conditional",ref="61b"),
    Field("C6","grievance","Canale di reclamo per i dipendenti","","yesno","small","61c"),
    Field("C7","own_incidents","Incidenti accertati per categoria: lavoro minorile, forzato, tratta, discriminazione, altri",applicability="small",ref="62a"),
    Field("C7","remediation","Eventuali azioni di rimedio",applicability="optional",ref="62b"),
    Field("C7","value_chain_incidents","Incidenti accertati nella filiera, comunità e utenti",applicability="small",ref="62c"),
    Field("C8","restricted_revenue","Ricavi delle attività indicate nel §63, con distinzione per settore",applicability="conditional",ref="63"),
    Field("C9","board_gender","Rapporto di diversità di genere dell'organo di amministrazione",applicability="conditional",ref="64"),
)
BY_KEY = {f.key: f for f in FIELDS}

def selected_fields(option):
    if option not in ("A", "B"):
        raise ValueError("Opzione sconosciuta")
    return tuple(f for f in FIELDS if option == "B" or f.module.startswith("B"))

def parse_number(value):
    # Nessun separatore migliaia: così 1.234 non è interpretato arbitrariamente.
    if not re.fullmatch(r"[+-]?\d+(?:[.,]\d+)?", value.strip()):
        raise ValueError("Usa un numero senza separatori delle migliaia.")
    try:
        n = Decimal(value.strip().replace(",", "."))
    except InvalidOperation as exc:
        raise ValueError("Numero non valido.") from exc
    if not n.is_finite() or abs(n) > Decimal("1e15"):
        raise ValueError("Numero fuori intervallo.")
    return n

def validate(field, status, value, evidence, notes, employee_count=None):
    if status not in ("draft", "reviewed", "not_applicable"):
        raise ValueError("Stato non valido.")
    if status == "draft":
        return
    if status == "not_applicable":
        if field.applicability == "required":
            raise ValueError("Questa voce richiede una risposta.")
        if field.applicability == "small" and (employee_count is None or employee_count > 10):
            raise ValueError("L'esenzione dimensionale richiede il numero di dipendenti verificato, fino a 10.")
        if not notes.strip():
            raise ValueError("Motiva l'omissione o la non applicabilità.")
        if value.strip():
            raise ValueError("Rimuovi il valore oppure seleziona Verificato.")
        return
    if not value.strip() or not evidence.strip():
        raise ValueError("Un dato verificato richiede valore e fonte/evidenza.")
    if field.kind in ("number", "integer", "percent", "signedpercent"):
        n = parse_number(value)
        if field.kind != "signedpercent" and n < 0:
            raise ValueError("Valore negativo non ammesso.")
        if field.kind == "integer" and n != n.to_integral_value():
            raise ValueError("Serve un numero intero.")
        if field.kind == "percent" and n > 100:
            raise ValueError("Percentuale fuori intervallo 0–100.")
        if field.kind == "signedpercent" and n > 100:
            raise ValueError("Percentuale fuori intervallo.")
    elif field.kind == "yesno" and value.lower() not in ("sì", "si", "no"):
        raise ValueError("Indica Sì o No.")

def reconciliation(values):
    """Solo dati numerici verificati; nessun valore mancante viene sostituito con zero."""
    alerts = []
    def num(key):
        try:
            return parse_number(values[key])
        except (KeyError, ValueError):
            return None
    def check(total, parts, label, difference=False):
        nums = [num(total)] + [num(p) for p in parts]
        if any(n is None for n in nums):
            return
        expected = nums[1]-nums[2] if difference else sum(nums[1:])
        if abs(nums[0]-expected) > Decimal("0.01"):
            alerts.append(label)
    check("energy_total", ("electricity_renew","electricity_nonrenew","fuel_renew","fuel_nonrenew"), "Energia: totale diverso dalle quattro componenti.")
    check("waste_total", ("waste_hazardous","waste_nonhazardous"), "Rifiuti: totale diverso dalla somma delle categorie.")
    check("water_consumption", ("water_withdrawal","water_discharge"), "Acqua: verificare coerenza del perimetro di prelievo, scarico e consumo.", True)
    a,b=num("water_stress"), num("water_consumption")
    if a is not None and b is not None and a>b:
        alerts.append("Acqua: il consumo in aree a stress idrico supera il consumo totale.")
    return alerts
