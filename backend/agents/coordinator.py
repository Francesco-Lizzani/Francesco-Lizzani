"""Multi-node Legal Workflow Coordinator.

Orchestrates a 4-node pipeline where each node can use either
Claude or OpenAI models, selected by the user per-node.

Nodes:
  1. Analista Documentale  - Document analysis & fact extraction
  2. Ricercatore Giuridico - Legal research (norms, jurisprudence)
  3. Redattore Atti        - Legal document drafting
  4. Revisore Qualita      - Quality review & anti-hallucination
"""

from __future__ import annotations

import base64
import logging
from datetime import datetime

from backend.agents.prompts import EXPERT_PROMPTS
from backend.models.schemas import (
    ActType,
    CaseRequest,
    CaseType,
    ConfidenceLevel,
    ExpertAnalysis,
    ExpertRole,
    WorkflowPhase,
    WorkflowState,
)
from backend.services.model_provider import ImageAttachment, call_model

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "claude-sonnet-4-20250514"

# Maps each node to its default model
NODE_DEFAULTS = {
    ExpertRole.ANALISTA: DEFAULT_MODEL,
    ExpertRole.RICERCATORE: DEFAULT_MODEL,
    ExpertRole.REDATTORE: DEFAULT_MODEL,
    ExpertRole.REVISORE: DEFAULT_MODEL,
}


def _get_node_model(state: WorkflowState, role: ExpertRole) -> str:
    """Get the model ID configured for a specific node."""
    for cfg in state.request.node_models:
        if cfg.node == role:
            return cfg.model_id
    return NODE_DEFAULTS.get(role, DEFAULT_MODEL)


def _case_type_label(ct: CaseType) -> str:
    labels = {
        CaseType.CIVILE: "Civile",
        CaseType.PENALE: "Penale",
        CaseType.AMMINISTRATIVO: "Amministrativo",
        CaseType.TRIBUTARIO: "Tributario",
        CaseType.LAVORO: "Lavoro",
        CaseType.FAMIGLIA: "Famiglia",
        CaseType.COMMERCIALE: "Commerciale",
        CaseType.FALLIMENTARE: "Fallimentare",
    }
    return labels.get(ct, ct.value)


def _act_type_label(at: ActType) -> str:
    labels = {
        ActType.ATTO_CITAZIONE: "Atto di Citazione",
        ActType.COMPARSA_RISPOSTA: "Comparsa di Risposta",
        ActType.COMPARSA_CONCLUSIONALE: "Comparsa Conclusionale",
        ActType.MEMORIA_183: "Memoria ex art. 183 c.p.c.",
        ActType.MEMORIA_REPLICA: "Memoria di Replica",
        ActType.RICORSO_APPELLO: "Ricorso in Appello",
        ActType.RICORSO_CASSAZIONE: "Ricorso per Cassazione",
        ActType.RICORSO_CAUTELARE: "Ricorso Cautelare",
        ActType.QUERELA: "Querela",
        ActType.DENUNCIA: "Denuncia",
        ActType.ISTANZA: "Istanza",
        ActType.PARERE_PRO_VERITATE: "Parere Pro Veritate",
    }
    return labels.get(at, at.value)


def _build_case_context(state: WorkflowState) -> str:
    """Build a comprehensive context string from the case state."""
    parts = [
        f"# CASO: {state.request.title}",
        f"**Tipo di causa**: {_case_type_label(state.request.case_type)}",
        f"**Atto richiesto**: {_act_type_label(state.request.act_type)}",
        f"**Descrizione**: {state.request.description}",
    ]
    if state.request.court:
        parts.append(f"**Foro competente**: {state.request.court}")
    if state.request.opposing_party:
        parts.append(f"**Controparte**: {state.request.opposing_party}")
    if state.request.client_position:
        parts.append(f"**Posizione del cliente**: {state.request.client_position}")
    if state.request.additional_notes:
        parts.append(f"**Note aggiuntive**: {state.request.additional_notes}")
    if state.request.deadline:
        parts.append(f"**Scadenza**: {state.request.deadline}")

    if state.documents:
        parts.append("\n## DOCUMENTI ALLEGATI")
        for i, doc in enumerate(state.documents, 1):
            parts.append(f"\n### Documento {i}: {doc.filename}")
            parts.append(f"Tipo: {doc.content_type} | Dimensione: {doc.size} bytes")
            if doc.is_image:
                parts.append("[Immagine allegata - analisi visiva disponibile]")
            if doc.extracted_text:
                text_preview = doc.extracted_text[:50000]
                if len(doc.extracted_text) > 50000:
                    text_preview += "\n[... testo troncato per lunghezza ...]"
                parts.append(f"**Contenuto estratto:**\n{text_preview}")

    return "\n\n".join(parts)


def _get_image_attachments(state: WorkflowState) -> list[ImageAttachment]:
    """Extract image attachments from uploaded documents for vision models."""
    images = []
    for doc in state.documents:
        if doc.is_image and doc.image_data_b64:
            try:
                data = base64.b64decode(doc.image_data_b64)
                images.append(ImageAttachment(
                    data=data,
                    media_type=doc.content_type,
                    filename=doc.filename,
                ))
            except Exception as e:
                logger.warning("Could not decode image %s: %s", doc.filename, e)
    return images


def _call_node(
    model_id: str,
    system_prompt: str,
    user_message: str,
    images: list[ImageAttachment] | None = None,
) -> tuple[str, str, int, int]:
    """Call a model for a workflow node. Returns (text, model_used, in_tok, out_tok)."""
    response = call_model(
        model_id=model_id,
        system_prompt=system_prompt,
        user_message=user_message,
        images=images,
        max_tokens=16384,
        temperature=0.2,
    )
    return response.text, response.model_used, response.input_tokens, response.output_tokens


# ── Node 1: Document Analysis ──────────────────────────────────────────────


async def run_analysis_phase(state: WorkflowState) -> ExpertAnalysis:
    """Node 1: Document Analysis - extracts facts, timeline, key elements."""
    model_id = _get_node_model(state, ExpertRole.ANALISTA)
    context = _build_case_context(state)
    images = _get_image_attachments(state)

    prompt = (
        f"{context}\n\n---\n\n"
        "Analizza in modo approfondito tutti i documenti forniti e i fatti di causa. "
        "Estrai ogni elemento giuridicamente rilevante con la massima precisione. "
        "Se sono presenti immagini, analizzale visivamente per estrarre ogni informazione utile."
    )

    text, model_used, in_tok, out_tok = _call_node(
        model_id, EXPERT_PROMPTS["analista_documentale"], prompt, images=images,
    )

    return ExpertAnalysis(
        expert=ExpertRole.ANALISTA,
        phase=WorkflowPhase.ANALISI,
        content=text,
        confidence=ConfidenceLevel.ALTO,
        model_used=model_used,
        sources=["Documenti forniti dal cliente"],
        input_tokens=in_tok,
        output_tokens=out_tok,
    )


# ── Node 2: Legal Research ─────────────────────────────────────────────────


async def run_research_phase(
    state: WorkflowState, analysis: str
) -> ExpertAnalysis:
    """Node 2: Legal Research - norms, jurisprudence, doctrine."""
    model_id = _get_node_model(state, ExpertRole.RICERCATORE)
    context = _build_case_context(state)

    prompt = (
        f"{context}\n\n"
        f"## ANALISI DOCUMENTALE PRECEDENTE\n{analysis}\n\n---\n\n"
        "Sulla base dell'analisi documentale, conduci una ricerca giuridica "
        "completa e approfondita. Individua tutte le norme, la giurisprudenza "
        "e la dottrina applicabili al caso."
    )

    text, model_used, in_tok, out_tok = _call_node(
        model_id, EXPERT_PROMPTS["ricercatore_giuridico"], prompt,
    )

    return ExpertAnalysis(
        expert=ExpertRole.RICERCATORE,
        phase=WorkflowPhase.RICERCA,
        content=text,
        confidence=ConfidenceLevel.ALTO,
        model_used=model_used,
        sources=["Ricerca normativa e giurisprudenziale"],
        input_tokens=in_tok,
        output_tokens=out_tok,
    )


# ── Node 3: Act Drafting ──────────────────────────────────────────────────


async def run_drafting_phase(
    state: WorkflowState, analysis: str, research: str
) -> ExpertAnalysis:
    """Node 3: Drafting - produces the complete legal document."""
    model_id = _get_node_model(state, ExpertRole.REDATTORE)
    context = _build_case_context(state)

    prompt = (
        f"{context}\n\n"
        f"## ANALISI DOCUMENTALE\n{analysis}\n\n"
        f"## RICERCA GIURIDICA\n{research}\n\n---\n\n"
        f"Redigi un **{_act_type_label(state.request.act_type)}** completo e "
        "pronto per il deposito. L'atto deve essere formalmente perfetto "
        "e sostanzialmente fondato, con stile forense italiano autorevole."
    )

    text, model_used, in_tok, out_tok = _call_node(
        model_id, EXPERT_PROMPTS["redattore_atti"], prompt,
    )

    return ExpertAnalysis(
        expert=ExpertRole.REDATTORE,
        phase=WorkflowPhase.REDAZIONE,
        content=text,
        confidence=ConfidenceLevel.ALTO,
        model_used=model_used,
        sources=["Analisi documentale", "Ricerca giuridica"],
        input_tokens=in_tok,
        output_tokens=out_tok,
    )


# ── Node 4: Quality Review ────────────────────────────────────────────────


async def run_review_phase(
    state: WorkflowState,
    analysis: str,
    research: str,
    draft: str,
) -> ExpertAnalysis:
    """Node 4: Quality Review & Anti-Hallucination check."""
    model_id = _get_node_model(state, ExpertRole.REVISORE)
    context = _build_case_context(state)

    prompt = (
        f"{context}\n\n"
        f"## ANALISI DOCUMENTALE\n{analysis}\n\n"
        f"## RICERCA GIURIDICA\n{research}\n\n"
        f"## BOZZA DELL'ATTO\n{draft}\n\n---\n\n"
        "Esegui una revisione completa e rigorosa dell'atto redatto. "
        "Verifica la correttezza formale e sostanziale, controlla ogni "
        "riferimento normativo e giurisprudenziale, segnala qualsiasi "
        "potenziale allucinazione o errore. "
        "Se trovi errori critici, riscrivi le parti problematiche."
    )

    text, model_used, in_tok, out_tok = _call_node(
        model_id, EXPERT_PROMPTS["revisore_qualita"], prompt,
    )

    return ExpertAnalysis(
        expert=ExpertRole.REVISORE,
        phase=WorkflowPhase.REVISIONE,
        content=text,
        confidence=ConfidenceLevel.ALTO,
        model_used=model_used,
        sources=["Analisi documentale", "Ricerca giuridica", "Bozza dell'atto"],
        input_tokens=in_tok,
        output_tokens=out_tok,
    )


# ── Full Workflow ──────────────────────────────────────────────────────────


async def run_full_workflow(state: WorkflowState) -> WorkflowState:
    """Execute the complete 4-node legal workflow sequentially."""

    # Node 1: Document Analysis
    state.current_phase = WorkflowPhase.ANALISI
    state.updated_at = datetime.now()
    logger.info("Node 1: Analisi Documentale [model=%s]",
                _get_node_model(state, ExpertRole.ANALISTA))
    analysis_result = await run_analysis_phase(state)
    state.analyses.append(analysis_result)

    # Node 2: Legal Research
    state.current_phase = WorkflowPhase.RICERCA
    state.updated_at = datetime.now()
    logger.info("Node 2: Ricerca Giuridica [model=%s]",
                _get_node_model(state, ExpertRole.RICERCATORE))
    research_result = await run_research_phase(state, analysis_result.content)
    state.analyses.append(research_result)

    # Node 3: Act Drafting
    state.current_phase = WorkflowPhase.REDAZIONE
    state.updated_at = datetime.now()
    logger.info("Node 3: Redazione Atto [model=%s]",
                _get_node_model(state, ExpertRole.REDATTORE))
    drafting_result = await run_drafting_phase(
        state, analysis_result.content, research_result.content,
    )
    state.analyses.append(drafting_result)

    # Node 4: Quality Review
    state.current_phase = WorkflowPhase.REVISIONE
    state.updated_at = datetime.now()
    logger.info("Node 4: Revisione Qualita [model=%s]",
                _get_node_model(state, ExpertRole.REVISORE))
    review_result = await run_review_phase(
        state,
        analysis_result.content,
        research_result.content,
        drafting_result.content,
    )
    state.analyses.append(review_result)

    # Set final output
    state.final_output = drafting_result.content
    state.current_phase = WorkflowPhase.COMPLETATO
    state.updated_at = datetime.now()

    return state
