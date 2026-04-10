import os
import uuid
import logging
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, render_template, request, jsonify, session
from werkzeug.utils import secure_filename
import anthropic
from PyPDF2 import PdfReader

load_dotenv()

app = Flask(__name__)
app.secret_key = os.urandom(32)

UPLOAD_FOLDER = Path(__file__).parent / "uploads"
UPLOAD_FOLDER.mkdir(exist_ok=True)

app.config["UPLOAD_FOLDER"] = str(UPLOAD_FOLDER)
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50 MB

ALLOWED_EXTENSIONS = {"pdf"}

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# In-memory store: session_id -> list of {"filename", "text", "pages"}
documents_store: dict[str, list[dict]] = {}


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def extract_pdf_text(filepath: str) -> tuple[str, int]:
    """Extract text from a PDF file. Returns (text, page_count)."""
    reader = PdfReader(filepath)
    pages = []
    for i, page in enumerate(reader.pages, 1):
        text = page.extract_text() or ""
        if text.strip():
            pages.append(f"--- Pagina {i} ---\n{text}")
    return "\n\n".join(pages), len(reader.pages)


def get_anthropic_client() -> anthropic.Anthropic:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise ValueError("ANTHROPIC_API_KEY non configurata. Crea un file .env con la tua chiave.")
    return anthropic.Anthropic(api_key=api_key)


def get_session_id() -> str:
    if "session_id" not in session:
        session["session_id"] = str(uuid.uuid4())
    return session["session_id"]


# ── Routes ────────────────────────────────────────────────────────────────────


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/upload", methods=["POST"])
def upload_pdf():
    if "file" not in request.files:
        return jsonify({"error": "Nessun file selezionato"}), 400

    file = request.files["file"]
    if file.filename == "":
        return jsonify({"error": "Nome file vuoto"}), 400

    if not allowed_file(file.filename):
        return jsonify({"error": "Formato non supportato. Carica un file PDF."}), 400

    sid = get_session_id()
    filename = secure_filename(file.filename)
    unique_name = f"{uuid.uuid4().hex[:8]}_{filename}"
    filepath = os.path.join(app.config["UPLOAD_FOLDER"], unique_name)
    file.save(filepath)

    try:
        text, page_count = extract_pdf_text(filepath)
    except Exception as e:
        logger.error("Errore estrazione PDF: %s", e)
        os.remove(filepath)
        return jsonify({"error": f"Impossibile leggere il PDF: {e}"}), 400

    if not text.strip():
        os.remove(filepath)
        return jsonify({"error": "Il PDF non contiene testo estraibile (potrebbe essere un'immagine scansionata)."}), 400

    doc_entry = {
        "filename": filename,
        "stored_as": unique_name,
        "text": text,
        "pages": page_count,
        "chars": len(text),
    }

    documents_store.setdefault(sid, []).append(doc_entry)

    # Clean up file after extraction
    os.remove(filepath)

    return jsonify({
        "success": True,
        "document": {
            "filename": filename,
            "pages": page_count,
            "chars": len(text),
        },
        "total_documents": len(documents_store[sid]),
    })


@app.route("/api/documents", methods=["GET"])
def list_documents():
    sid = get_session_id()
    docs = documents_store.get(sid, [])
    return jsonify({
        "documents": [
            {"filename": d["filename"], "pages": d["pages"], "chars": d["chars"]}
            for d in docs
        ]
    })


@app.route("/api/documents", methods=["DELETE"])
def clear_documents():
    sid = get_session_id()
    documents_store.pop(sid, None)
    return jsonify({"success": True})


@app.route("/api/analyze", methods=["POST"])
def analyze():
    sid = get_session_id()
    docs = documents_store.get(sid, [])

    if not docs:
        return jsonify({"error": "Nessun documento caricato. Carica almeno un PDF."}), 400

    data = request.get_json() or {}
    user_prompt = data.get("prompt", "").strip()

    if not user_prompt:
        return jsonify({"error": "Inserisci una domanda o un'istruzione per l'agente."}), 400

    # Build the documents context
    doc_sections = []
    for i, doc in enumerate(docs, 1):
        doc_sections.append(
            f"══════════════════════════════════════\n"
            f"📄 DOCUMENTO {i}: {doc['filename']} ({doc['pages']} pagine)\n"
            f"══════════════════════════════════════\n\n"
            f"{doc['text']}"
        )
    documents_text = "\n\n".join(doc_sections)

    system_prompt = (
        "Sei un assistente AI esperto nell'analisi di documenti PDF. "
        "L'utente ti ha fornito uno o più documenti PDF e ti farà una domanda o ti darà un'istruzione. "
        "Analizza attentamente il contenuto dei documenti e rispondi in modo preciso, completo e ben strutturato. "
        "Usa il formato Markdown per formattare la risposta. "
        "Se non trovi l'informazione richiesta nei documenti, dillo chiaramente. "
        "Rispondi sempre nella lingua in cui ti viene posta la domanda."
    )

    user_message = (
        f"Ecco i documenti PDF caricati dall'utente:\n\n"
        f"{documents_text}\n\n"
        f"{'─' * 40}\n\n"
        f"RICHIESTA DELL'UTENTE:\n{user_prompt}"
    )

    try:
        client = get_anthropic_client()
        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=8192,
            system=system_prompt,
            messages=[{"role": "user", "content": user_message}],
        )

        answer = response.content[0].text

        return jsonify({
            "success": True,
            "answer": answer,
            "model": response.model,
            "usage": {
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
            },
        })

    except anthropic.AuthenticationError:
        return jsonify({"error": "Chiave API non valida. Controlla il file .env."}), 401
    except anthropic.RateLimitError:
        return jsonify({"error": "Limite di richieste API raggiunto. Riprova tra qualche minuto."}), 429
    except Exception as e:
        logger.error("Errore API Anthropic: %s", e)
        return jsonify({"error": f"Errore nella comunicazione con l'API: {e}"}), 500


# ── Main ──────────────────────────────────────────────────────────────────────


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    debug = os.getenv("FLASK_DEBUG", "true").lower() == "true"
    print(f"\n{'=' * 50}")
    print(f"  PDF Analyzer con Agente Anthropic")
    print(f"  http://localhost:{port}")
    print(f"{'=' * 50}\n")
    app.run(host="0.0.0.0", port=port, debug=debug)
