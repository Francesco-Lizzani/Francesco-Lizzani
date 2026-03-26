"""Pydantic models for the Legal Experts Workflow."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class ExpertRole(str, Enum):
    ANALISTA = "analista_documentale"
    RICERCATORE = "ricercatore_giuridico"
    REDATTORE = "redattore_atti"
    REVISORE = "revisore_qualita"


class CaseType(str, Enum):
    CIVILE = "civile"
    PENALE = "penale"
    AMMINISTRATIVO = "amministrativo"
    TRIBUTARIO = "tributario"
    LAVORO = "lavoro"
    FAMIGLIA = "famiglia"
    COMMERCIALE = "commerciale"
    FALLIMENTARE = "fallimentare"


class DocumentType(str, Enum):
    ATTO_CITAZIONE = "atto_di_citazione"
    COMPARSA_RISPOSTA = "comparsa_di_risposta"
    RICORSO = "ricorso"
    MEMORIA = "memoria"
    CONTRATTO = "contratto"
    SENTENZA = "sentenza"
    DECRETO = "decreto"
    ORDINANZA = "ordinanza"
    PARERE = "parere"
    ALTRO = "altro"


class ActType(str, Enum):
    ATTO_CITAZIONE = "atto_di_citazione"
    COMPARSA_RISPOSTA = "comparsa_di_risposta"
    COMPARSA_CONCLUSIONALE = "comparsa_conclusionale"
    MEMORIA_183 = "memoria_ex_art_183"
    MEMORIA_REPLICA = "memoria_di_replica"
    RICORSO_APPELLO = "ricorso_in_appello"
    RICORSO_CASSAZIONE = "ricorso_per_cassazione"
    RICORSO_CAUTELARE = "ricorso_cautelare"
    QUERELA = "querela"
    DENUNCIA = "denuncia"
    ISTANZA = "istanza"
    PARERE_PRO_VERITATE = "parere_pro_veritate"


class WorkflowPhase(str, Enum):
    UPLOAD = "upload_documenti"
    ANALISI = "analisi_documentale"
    RICERCA = "ricerca_giuridica"
    REDAZIONE = "redazione_atto"
    REVISIONE = "revisione_qualita"
    COMPLETATO = "completato"


class ConfidenceLevel(str, Enum):
    MOLTO_ALTO = "molto_alto"
    ALTO = "alto"
    MEDIO = "medio"
    BASSO = "basso"
    INCERTO = "incerto"


class DocumentUpload(BaseModel):
    filename: str
    content_type: str
    size: int
    extracted_text: str = ""
    doc_type: DocumentType = DocumentType.ALTRO
    is_image: bool = False
    image_data_b64: str = ""  # base64-encoded image data for vision models


class NodeModelConfig(BaseModel):
    """Model configuration for a single workflow node."""
    node: ExpertRole
    model_id: str = "claude-sonnet-4-20250514"


class CaseRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=500)
    case_type: CaseType
    description: str = Field(..., min_length=10)
    act_type: ActType
    court: str = ""
    opposing_party: str = ""
    client_position: str = ""
    deadline: Optional[str] = None
    additional_notes: str = ""
    node_models: list[NodeModelConfig] = Field(default_factory=list)


class ExpertAnalysis(BaseModel):
    expert: ExpertRole
    phase: WorkflowPhase
    content: str
    confidence: ConfidenceLevel
    model_used: str = ""
    sources: list[str] = []
    warnings: list[str] = []
    input_tokens: int = 0
    output_tokens: int = 0
    timestamp: datetime = Field(default_factory=datetime.now)


class AntiHallucinationCheck(BaseModel):
    claim: str
    verified: bool
    source: str = ""
    confidence: ConfidenceLevel = ConfidenceLevel.INCERTO
    note: str = ""


class WorkflowState(BaseModel):
    case_id: str
    request: CaseRequest
    documents: list[DocumentUpload] = []
    current_phase: WorkflowPhase = WorkflowPhase.UPLOAD
    analyses: list[ExpertAnalysis] = []
    verification_checks: list[AntiHallucinationCheck] = []
    final_output: str = ""
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
