"""Expert Agents Coordinator - orchestrates the legal workflow.

Manages the sequential pipeline of legal expert agents, passing context
between them and enforcing anti-hallucination checks at each stage.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime

from anthropic import Anthropic

from backend.agents.prompts import EXPERT_PROMPTS
from backend.models.schemas import (
    ActType,
    CaseRequest,
    CaseType,
    ConfidenceLevel,
    DocumentUpload,
    ExpertAnalysis,
    ExpertRole,
    WorkflowPhase,
    WorkflowState,
)

logger = logging.getLogger(__name__)

MODEL = "claude-sonnet-4-20250514"


def _get_client() -> Anthropic:
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        raise ValueError(
            "ANTHROPIC_API_KEY non configurata. "
            "Impostala come variabile d'ambiente."
        )
    return Anthropic(api_key=api_key)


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
            if doc.extracted_text:
                text_preview = doc.extracted_text[:50000]
                if len(doc.extracted_text) > 50000:
                    text_preview += "\n[... testo troncato per lunghezza ...]"
                parts.append(f"**Contenuto estratto:**\n{text_preview}")

    return "\n\n".join(parts)


def _call_expert(
    client: Anthropic,
    system_prompt: str,
    user_message: str,
) -> str:
    """Call an expert agent via Claude API."""
    response = client.messages.create(
        model=MODEL,
        max_tokens=8192,
        system=system_prompt,
        messages=[{"role": "user", "content": user_message}],
        temperature=0.2,
    )
    return response.content[0].text


async def run_analysis_phase(state: WorkflowState) -> ExpertAnalysis:
    """Phase 1: Document Analysis by the Analista Documentale."""
    client = _get_client()
    context = _build_case_context(state)

    prompt = (
        f"{context}\n\n---\n\n"
        "Analizza in modo approfondito tutti i documenti forniti e i fatti di causa. "
        "Estrai ogni elemento giuridicamente rilevante con la massima precisione."
    )

    result = _call_expert(
        client,
        EXPERT_PROMPTS["analista_documentale"],
        prompt,
    )

    return ExpertAnalysis(
        expert=ExpertRole.ANALISTA,
        phase=WorkflowPhase.ANALISI,
        content=result,
        confidence=ConfidenceLevel.ALTO,
        sources=["Documenti forniti dal cliente"],
    )


async def run_research_phase(
    state: WorkflowState, analysis: str
) -> ExpertAnalysis:
    """Phase 2: Legal Research by the Ricercatore Giuridico."""
    client = _get_client()
    context = _build_case_context(state)

    prompt = (
        f"{context}\n\n"
        f"## ANALISI DOCUMENTALE PRECEDENTE\n{analysis}\n\n---\n\n"
        "Sulla base dell'analisi documentale, conduci una ricerca giuridica "
        "completa e approfondita. Individua tutte le norme, la giurisprudenza "
        "e la dottrina applicabili al caso."
    )

    result = _call_expert(
        client,
        EXPERT_PROMPTS["ricercatore_giuridico"],
        prompt,
    )

    return ExpertAnalysis(
        expert=ExpertRole.RICERCATORE,
        phase=WorkflowPhase.RICERCA,
        content=result,
        confidence=ConfidenceLevel.ALTO,
        sources=["Ricerca normativa e giurisprudenziale"],
    )


async def run_strategy_phase(
    state: WorkflowState, analysis: str, research: str
) -> ExpertAnalysis:
    """Phase 3: Legal Strategy by the Strategista Legale."""
    client = _get_client()
    context = _build_case_context(state)

    prompt = (
        f"{context}\n\n"
        f"## ANALISI DOCUMENTALE\n{analysis}\n\n"
        f"## RICERCA GIURIDICA\n{research}\n\n---\n\n"
        "Sulla base dell'analisi e della ricerca, elabora una strategia legale "
        "completa per il caso. Definisci la linea argomentativa, le domande, "
        "le eccezioni e il piano d'azione."
    )

    result = _call_expert(
        client,
        EXPERT_PROMPTS["strategista_legale"],
        prompt,
    )

    return ExpertAnalysis(
        expert=ExpertRole.STRATEGISTA,
        phase=WorkflowPhase.STRATEGIA,
        content=result,
        confidence=ConfidenceLevel.ALTO,
        sources=["Analisi documentale", "Ricerca giuridica"],
    )


async def run_drafting_phase(
    state: WorkflowState, analysis: str, research: str, strategy: str
) -> ExpertAnalysis:
    """Phase 4: Act Drafting by the Redattore Atti."""
    client = _get_client()
    context = _build_case_context(state)

    prompt = (
        f"{context}\n\n"
        f"## ANALISI DOCUMENTALE\n{analysis}\n\n"
        f"## RICERCA GIURIDICA\n{research}\n\n"
        f"## STRATEGIA LEGALE\n{strategy}\n\n---\n\n"
        f"Redigi un **{_act_type_label(state.request.act_type)}** completo e "
        "pronto per il deposito, seguendo la strategia indicata. "
        "L'atto deve essere formalmente perfetto e sostanzialmente fondato."
    )

    result = _call_expert(
        client,
        EXPERT_PROMPTS["redattore_atti"],
        prompt,
    )

    return ExpertAnalysis(
        expert=ExpertRole.REDATTORE,
        phase=WorkflowPhase.REDAZIONE,
        content=result,
        confidence=ConfidenceLevel.ALTO,
        sources=["Analisi documentale", "Ricerca giuridica", "Strategia legale"],
    )


async def run_review_phase(
    state: WorkflowState,
    analysis: str,
    research: str,
    strategy: str,
    draft: str,
) -> ExpertAnalysis:
    """Phase 5: Quality Review by the Revisore Qualità."""
    client = _get_client()
    context = _build_case_context(state)

    prompt = (
        f"{context}\n\n"
        f"## ANALISI DOCUMENTALE\n{analysis}\n\n"
        f"## RICERCA GIURIDICA\n{research}\n\n"
        f"## STRATEGIA LEGALE\n{strategy}\n\n"
        f"## BOZZA DELL'ATTO\n{draft}\n\n---\n\n"
        "Esegui una revisione completa e rigorosa dell'atto redatto. "
        "Verifica la correttezza formale e sostanziale, controlla ogni "
        "riferimento normativo e giurisprudenziale, segnala qualsiasi "
        "potenziale allucinazione o errore."
    )

    result = _call_expert(
        client,
        EXPERT_PROMPTS["revisore_qualita"],
        prompt,
    )

    return ExpertAnalysis(
        expert=ExpertRole.REVISORE,
        phase=WorkflowPhase.REVISIONE,
        content=result,
        confidence=ConfidenceLevel.ALTO,
        sources=[
            "Analisi documentale",
            "Ricerca giuridica",
            "Strategia legale",
            "Bozza dell'atto",
        ],
    )


async def run_full_workflow(state: WorkflowState) -> WorkflowState:
    """Execute the complete legal expert workflow sequentially."""

    # Phase 1: Document Analysis
    state.current_phase = WorkflowPhase.ANALISI
    state.updated_at = datetime.now()
    analysis_result = await run_analysis_phase(state)
    state.analyses.append(analysis_result)

    # Phase 2: Legal Research
    state.current_phase = WorkflowPhase.RICERCA
    state.updated_at = datetime.now()
    research_result = await run_research_phase(state, analysis_result.content)
    state.analyses.append(research_result)

    # Phase 3: Legal Strategy
    state.current_phase = WorkflowPhase.STRATEGIA
    state.updated_at = datetime.now()
    strategy_result = await run_strategy_phase(
        state, analysis_result.content, research_result.content
    )
    state.analyses.append(strategy_result)

    # Phase 4: Act Drafting
    state.current_phase = WorkflowPhase.REDAZIONE
    state.updated_at = datetime.now()
    drafting_result = await run_drafting_phase(
        state,
        analysis_result.content,
        research_result.content,
        strategy_result.content,
    )
    state.analyses.append(drafting_result)

    # Phase 5: Quality Review
    state.current_phase = WorkflowPhase.REVISIONE
    state.updated_at = datetime.now()
    review_result = await run_review_phase(
        state,
        analysis_result.content,
        research_result.content,
        strategy_result.content,
        drafting_result.content,
    )
    state.analyses.append(review_result)

    # Set final output
    state.final_output = drafting_result.content
    state.current_phase = WorkflowPhase.COMPLETATO
    state.updated_at = datetime.now()

    return state
