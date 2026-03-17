# Studio Legale AI - Workflow Esperti Legali Italiani

Piattaforma professionale di collaborazione tra 5 esperti legali AI che si coordinano per fornire servizi legali ai più alti livelli di competenza e professionalità.

## Architettura del Workflow

Il sistema orchestra **5 avvocati esperti specializzati** che lavorano in sequenza, ciascuno costruendo sul lavoro del precedente:

| # | Esperto | Ruolo |
|---|---------|-------|
| 1 | **Analista Documentale** | Analisi forense di tutti i documenti, estrazione fatti rilevanti, timeline |
| 2 | **Ricercatore Giuridico** | Ricerca normativa, giurisprudenziale e dottrinale approfondita |
| 3 | **Strategista Legale** | Definizione strategia processuale, analisi SWOT, piano d'azione |
| 4 | **Redattore Atti** | Redazione dell'atto giudiziario completo e pronto al deposito |
| 5 | **Revisore Qualità** | Controllo qualità, verifica anti-allucinazione, validazione finale |

## Presidi Anti-Allucinazione

Ogni esperto è vincolato da regole rigorose:

- **Mai inventare riferimenti normativi** - marcati con `[VERIFICA NECESSARIA]`
- **Mai inventare giurisprudenza** - marcata con `[DA VERIFICARE SU BANCHE DATI UFFICIALI]`
- **Distinzione obbligatoria** tra fatto certo, interpretazione e ipotesi
- **Livelli di confidenza** per ogni affermazione (Molto Alto / Alto / Medio / Basso / Incerto)
- **Fonti obbligatorie** per ogni affermazione giuridica
- **Autocorrezione** con segnalazione immediata di incongruenze
- **Dichiarazione limiti** quando una questione richiede aggiornamento normativo

## Formati Documenti Supportati

PDF, DOC/DOCX, XLS/XLSX, TXT, RTF, ODT, ODS, JPG/PNG/TIFF/BMP (OCR), CSV, HTML, EML, MD

## Tipi di Atto Generabili

- Atto di Citazione
- Comparsa di Risposta / Conclusionale
- Memorie ex art. 183 c.p.c. / di Replica
- Ricorso in Appello / per Cassazione / Cautelare
- Querela, Denuncia, Istanza
- Parere Pro Veritate

## Materie Coperte

Civile, Penale, Amministrativo, Tributario, Lavoro, Famiglia, Commerciale, Fallimentare/Concorsuale

## Installazione e Avvio

```bash
# 1. Installa le dipendenze
pip install -r requirements.txt

# 2. Configura la API key
export ANTHROPIC_API_KEY='sk-ant-...'

# 3. Avvia l'applicazione
python run.py
```

L'interfaccia sarà disponibile su **http://localhost:8000**

## Struttura del Progetto

```
├── backend/
│   ├── app.py                    # FastAPI application
│   ├── agents/
│   │   ├── coordinator.py        # Orchestratore workflow esperti
│   │   └── prompts.py            # System prompts per ogni esperto
│   ├── models/
│   │   └── schemas.py            # Pydantic models
│   └── services/
│       └── document_processor.py # Elaborazione multi-formato documenti
├── frontend/
│   ├── index.html                # Interfaccia principale
│   ├── css/style.css             # Stile professionale
│   └── js/app.js                 # Logica frontend
├── uploads/                      # Documenti caricati
├── outputs/                      # Atti generati
├── requirements.txt
├── run.py                        # Script di avvio
└── .env.example                  # Template configurazione
```

## Requisiti

- Python 3.10+
- Anthropic API key (Claude)
- Per OCR immagini: Tesseract OCR installato nel sistema
