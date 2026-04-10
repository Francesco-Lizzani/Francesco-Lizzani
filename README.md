# PDF Analyzer — Agente Anthropic

App web in Python/Flask per caricare documenti PDF e analizzarli con l'API di Anthropic (Claude).

## Funzionalita

- Upload drag-and-drop di uno o piu file PDF
- Estrazione automatica del testo dal PDF
- Invio del contenuto a Claude (Anthropic API) con domanda personalizzata
- Suggerimenti rapidi: riassunto, punti chiave, traduzione, analisi critica
- Visualizzazione della risposta con formattazione Markdown
- Copia negli appunti con un click
- Conteggio token (input/output) per ogni richiesta

## Requisiti

- **Python 3.10+**
- **Chiave API Anthropic** (ottienila su [console.anthropic.com](https://console.anthropic.com))

## Installazione passo-passo

### 1. Clona il repository

```bash
git clone https://github.com/francesco-lizzani/francesco-lizzani.git
cd francesco-lizzani
```

### 2. Crea un ambiente virtuale

```bash
# Su macOS/Linux
python3 -m venv venv
source venv/bin/activate

# Su Windows
python -m venv venv
venv\Scripts\activate
```

### 3. Installa le dipendenze

```bash
pip install -r requirements.txt
```

### 4. Configura la chiave API

Crea un file `.env` nella cartella del progetto:

```bash
cp .env.example .env
```

Apri `.env` con un editor di testo e inserisci la tua chiave API:

```
ANTHROPIC_API_KEY=sk-ant-la-tua-chiave-qui
```

### 5. Avvia l'applicazione

```bash
python app.py
```

L'app sara disponibile su **http://localhost:5000**

## Come si usa

1. **Carica uno o piu PDF** trascinandoli nell'area di upload o cliccando su "sfoglia"
2. **Scrivi una domanda** nella casella di testo, oppure clicca uno dei suggerimenti rapidi
3. **Clicca "Analizza con Claude"** (o premi `Ctrl+Invio`)
4. **Leggi il risultato** — puoi copiarlo negli appunti o fare una nuova domanda

## Struttura del progetto

```
.
├── app.py                  # Applicazione Flask (backend)
├── requirements.txt        # Dipendenze Python
├── .env.example            # Template per la configurazione
├── .gitignore
├── templates/
│   └── index.html          # Interfaccia web
├── static/
│   ├── css/
│   │   └── style.css       # Stile dell'interfaccia
│   └── js/
│       └── app.js          # Logica frontend
└── uploads/                # Cartella temporanea per i PDF
```

## Stack tecnologico

| Componente | Tecnologia |
|------------|-----------|
| Backend | Flask 3.1 (Python) |
| API AI | Anthropic Claude (claude-sonnet-4) |
| Estrazione PDF | PyPDF2 |
| Frontend | HTML5, CSS3, JavaScript vanilla |

## Note

- I file PDF vengono elaborati in memoria e **non vengono salvati** sul server
- L'app funziona in locale — nessun dato viene inviato a terze parti oltre all'API Anthropic
- Il limite di upload e 50 MB per file
- I PDF scansionati (immagini) non sono supportati — serve testo estraibile
