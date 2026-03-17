"""Bridge API per integrare Claude nei workflow di OpenAI Agent Builder.

Questo modulo espone endpoint REST che possono essere registrati come
"Actions" nell'Agent Builder di OpenAI, permettendo al GPT custom di
invocare Claude (Anthropic) per le analisi legali.

Per usarlo:
1. Aggiungi le route al tuo FastAPI app esistente (vedi in fondo)
2. Copia lo schema OpenAPI nel pannello Actions dell'Agent Builder
3. Imposta l'autenticazione con la tua API key
"""

from __future__ import annotations

import logging
import os
from enum import Enum

from anthropic import Anthropic
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

# ── Configurazione ──────────────────────────────────────────────────

MODEL = "claude-sonnet-4-20250514"
MAX_TOKENS = 8192

# ── Modelli request/response ────────────────────────────────────────


class RuoloEsperto(str, Enum):
    ANALISTA = "analista_documentale"
    RICERCATORE = "ricercatore_giuridico"
    STRATEGISTA = "strategista_legale"
    REDATTORE = "redattore_atti"
    REVISORE = "revisore_qualita"
    GENERICO = "generico"


class ClaudeRequest(BaseModel):
    """Richiesta per invocare Claude tramite l'Agent Builder."""

    messaggio: str = Field(
        ...,
        description="Il messaggio o la domanda da inviare a Claude.",
        min_length=1,
    )
    ruolo: RuoloEsperto = Field(
        default=RuoloEsperto.GENERICO,
        description="Il ruolo dell'esperto legale da attivare.",
    )
    contesto: str = Field(
        default="",
        description="Contesto aggiuntivo (es. documenti, analisi precedenti).",
    )
    temperatura: float = Field(
        default=0.2,
        ge=0.0,
        le=1.0,
        description="Temperatura per la generazione (0.0 = deterministico, 1.0 = creativo).",
    )
    max_tokens: int = Field(
        default=MAX_TOKENS,
        ge=1,
        le=16384,
        description="Numero massimo di token nella risposta.",
    )


class ClaudeResponse(BaseModel):
    """Risposta di Claude restituita all'Agent Builder."""

    risposta: str = Field(..., description="La risposta generata da Claude.")
    modello: str = Field(..., description="Il modello Claude utilizzato.")
    ruolo: str = Field(..., description="Il ruolo dell'esperto attivato.")
    tokens_usati: int = Field(..., description="Token usati nella risposta.")


class AnalisiLegaleRequest(BaseModel):
    """Richiesta di analisi legale completa."""

    titolo: str = Field(..., description="Titolo del caso.")
    tipo_causa: str = Field(
        ...,
        description=(
            "Tipo di causa: civile, penale, amministrativo, tributario, "
            "lavoro, famiglia, commerciale, fallimentare."
        ),
    )
    descrizione: str = Field(..., description="Descrizione dettagliata del caso.")
    tipo_atto: str = Field(
        default="parere_pro_veritate",
        description="Tipo di atto richiesto.",
    )
    documenti_testo: str = Field(
        default="",
        description="Testo dei documenti rilevanti (già estratto).",
    )


class AnalisiLegaleResponse(BaseModel):
    """Risposta con l'analisi legale completa."""

    analisi_documentale: str
    ricerca_giuridica: str
    strategia_legale: str
    bozza_atto: str
    revisione_qualita: str
    modello: str


# ── System prompts per ruolo ────────────────────────────────────────

SYSTEM_PROMPTS: dict[str, str] = {
    "analista_documentale": (
        "Sei un Analista Documentale esperto in diritto italiano. "
        "Analizza i documenti forniti con precisione forense, estraendo "
        "ogni elemento giuridicamente rilevante. Crea una timeline e "
        "identifica gli elementi critici. Usa il tag [VERIFICA NECESSARIA] "
        "per informazioni incerte."
    ),
    "ricercatore_giuridico": (
        "Sei un Ricercatore Giuridico esperto in diritto italiano ed europeo. "
        "Conduci ricerche normative (Codici italiani, diritto UE) e "
        "giurisprudenziali (Cassazione, Appello, Corte Costituzionale). "
        "Usa [DA VERIFICARE SU BANCHE DATI UFFICIALI] per giurisprudenza "
        "non verificata."
    ),
    "strategista_legale": (
        "Sei uno Strategista Legale. Elabora strategie processuali complete "
        "con analisi SWOT, valutazione rischi/benefici e opzioni di "
        "risoluzione alternativa delle controversie."
    ),
    "redattore_atti": (
        "Sei un Redattore di Atti Giudiziari esperto. Redigi atti completi "
        "e formalmente perfetti secondo le formule procedurali italiane, "
        "pronti per il deposito."
    ),
    "revisore_qualita": (
        "Sei un Revisore Qualita per atti legali. Verifica la correttezza "
        "formale e sostanziale, controlla ogni riferimento normativo e "
        "giurisprudenziale, segnala potenziali allucinazioni o errori."
    ),
    "generico": (
        "Sei un assistente legale AI esperto in diritto italiano. "
        "Rispondi in modo preciso e professionale. Usa il tag "
        "[VERIFICA NECESSARIA] per informazioni di cui non sei certo."
    ),
}

# ── Router FastAPI ──────────────────────────────────────────────────

router = APIRouter(prefix="/api/claude", tags=["OpenAI Agent Builder Bridge"])


def _get_client(api_key: str | None = None) -> Anthropic:
    key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
    if not key:
        raise HTTPException(
            status_code=500,
            detail="ANTHROPIC_API_KEY non configurata.",
        )
    return Anthropic(api_key=key)


@router.post(
    "/completamento",
    response_model=ClaudeResponse,
    summary="Invia un messaggio a Claude",
    description=(
        "Invia un messaggio a Claude con un ruolo esperto opzionale. "
        "Usalo dall'Agent Builder di OpenAI come Action."
    ),
)
async def completamento_claude(
    request: ClaudeRequest,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> ClaudeResponse:
    """Endpoint principale per chiamare Claude dall'Agent Builder."""
    client = _get_client(x_api_key)

    system_prompt = SYSTEM_PROMPTS.get(request.ruolo.value, SYSTEM_PROMPTS["generico"])

    user_message = request.messaggio
    if request.contesto:
        user_message = f"## CONTESTO\n{request.contesto}\n\n---\n\n{request.messaggio}"

    response = client.messages.create(
        model=MODEL,
        max_tokens=request.max_tokens,
        system=system_prompt,
        messages=[{"role": "user", "content": user_message}],
        temperature=request.temperatura,
    )

    return ClaudeResponse(
        risposta=response.content[0].text,
        modello=MODEL,
        ruolo=request.ruolo.value,
        tokens_usati=response.usage.output_tokens,
    )


@router.post(
    "/analisi-legale",
    response_model=AnalisiLegaleResponse,
    summary="Analisi legale completa con 5 esperti",
    description=(
        "Esegue il workflow completo con 5 esperti legali AI: "
        "analisi documentale, ricerca giuridica, strategia, "
        "redazione atto e revisione qualita."
    ),
)
async def analisi_legale_completa(
    request: AnalisiLegaleRequest,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> AnalisiLegaleResponse:
    """Esegue il workflow completo a 5 fasi dall'Agent Builder."""
    client = _get_client(x_api_key)

    contesto_caso = (
        f"# CASO: {request.titolo}\n"
        f"**Tipo causa**: {request.tipo_causa}\n"
        f"**Descrizione**: {request.descrizione}\n"
        f"**Atto richiesto**: {request.tipo_atto}\n"
    )
    if request.documenti_testo:
        contesto_caso += f"\n## DOCUMENTI\n{request.documenti_testo}\n"

    def _chiama(ruolo: str, messaggio: str) -> str:
        resp = client.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            system=SYSTEM_PROMPTS[ruolo],
            messages=[{"role": "user", "content": messaggio}],
            temperature=0.2,
        )
        return resp.content[0].text

    # Fase 1: Analisi Documentale
    analisi = _chiama(
        "analista_documentale",
        f"{contesto_caso}\n\n---\n\nAnalizza tutti i fatti e i documenti.",
    )

    # Fase 2: Ricerca Giuridica
    ricerca = _chiama(
        "ricercatore_giuridico",
        f"{contesto_caso}\n\n## ANALISI DOCUMENTALE\n{analisi}\n\n---\n\n"
        "Conduci una ricerca giuridica completa.",
    )

    # Fase 3: Strategia Legale
    strategia = _chiama(
        "strategista_legale",
        f"{contesto_caso}\n\n## ANALISI\n{analisi}\n\n## RICERCA\n{ricerca}\n\n---\n\n"
        "Elabora la strategia legale.",
    )

    # Fase 4: Redazione Atto
    bozza = _chiama(
        "redattore_atti",
        f"{contesto_caso}\n\n## ANALISI\n{analisi}\n\n## RICERCA\n{ricerca}\n\n"
        f"## STRATEGIA\n{strategia}\n\n---\n\nRedigi l'atto completo.",
    )

    # Fase 5: Revisione Qualita
    revisione = _chiama(
        "revisore_qualita",
        f"{contesto_caso}\n\n## ANALISI\n{analisi}\n\n## RICERCA\n{ricerca}\n\n"
        f"## STRATEGIA\n{strategia}\n\n## BOZZA ATTO\n{bozza}\n\n---\n\n"
        "Revisiona l'atto redatto.",
    )

    return AnalisiLegaleResponse(
        analisi_documentale=analisi,
        ricerca_giuridica=ricerca,
        strategia_legale=strategia,
        bozza_atto=bozza,
        revisione_qualita=revisione,
        modello=MODEL,
    )


# ── Come integrare nel tuo app.py esistente ─────────────────────────
#
#   from backend.openai_agent_bridge import router as claude_bridge_router
#   app.include_router(claude_bridge_router)
#
# Poi avvia il server normalmente con:
#   uvicorn backend.app:app --host 0.0.0.0 --port 8000
