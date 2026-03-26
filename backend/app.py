"""FastAPI application for the Legal Experts Workflow.

Multi-model legal workflow with Claude and OpenAI support,
document upload with vision capabilities, and 4-node pipeline.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import uuid
from datetime import datetime
from pathlib import Path

import aiofiles
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.agents.coordinator import run_full_workflow
from backend.models.schemas import (
    ActType,
    CaseRequest,
    CaseType,
    DocumentUpload,
    ExpertRole,
    NodeModelConfig,
    WorkflowPhase,
    WorkflowState,
)
from backend.services.document_processor import extract_text, get_supported_formats
from backend.services.model_provider import get_available_models

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "outputs"
FRONTEND_DIR = BASE_DIR / "frontend"

UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".tiff", ".bmp", ".gif", ".webp"}

app = FastAPI(
    title="Studio Legale AI - Multi-Model Workflow",
    description="Workflow legale multi-nodo con supporto Claude e OpenAI",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files
app.mount("/css", StaticFiles(directory=str(FRONTEND_DIR / "css")), name="css")
app.mount("/js", StaticFiles(directory=str(FRONTEND_DIR / "js")), name="js")

# In-memory storage for workflow states
workflows: dict[str, WorkflowState] = {}

MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB


@app.get("/", response_class=HTMLResponse)
async def serve_index():
    """Serve the main application page."""
    index_path = FRONTEND_DIR / "index.html"
    content = index_path.read_text(encoding="utf-8")
    return HTMLResponse(content=content)


@app.get("/api/formats")
async def get_formats():
    """Return supported document formats."""
    return {"formats": get_supported_formats()}


@app.get("/api/models")
async def get_models():
    """Return available AI models."""
    return {"models": get_available_models()}


@app.post("/api/upload")
async def upload_documents(files: list[UploadFile] = File(...)):
    """Upload and process documents, including images for vision analysis."""
    if not files:
        raise HTTPException(status_code=400, detail="Nessun file caricato")

    processed = []
    for file in files:
        content = await file.read()

        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=413,
                detail=f"File {file.filename} troppo grande (max 50MB)",
            )

        # Save file
        file_id = str(uuid.uuid4())
        ext = Path(file.filename or "unknown").suffix.lower()
        save_path = UPLOAD_DIR / f"{file_id}{ext}"
        async with aiofiles.open(save_path, "wb") as f:
            await f.write(content)

        # Determine if it's an image
        is_image = ext in IMAGE_EXTENSIONS

        # Extract text
        extracted = await extract_text(content, file.filename or "unknown")

        # For images, also store base64 data for vision models
        image_data_b64 = ""
        if is_image:
            image_data_b64 = base64.b64encode(content).decode("utf-8")

        doc = DocumentUpload(
            filename=file.filename or "unknown",
            content_type=file.content_type or "application/octet-stream",
            size=len(content),
            extracted_text=extracted,
            is_image=is_image,
            image_data_b64=image_data_b64,
        )
        processed.append(doc)

        logger.info(
            "Uploaded %s (%d bytes, extracted %d chars, image=%s)",
            file.filename,
            len(content),
            len(extracted),
            is_image,
        )

    return {
        "status": "success",
        "documents": [
            {
                "filename": d.filename,
                "size": d.size,
                "content_type": d.content_type,
                "text_length": len(d.extracted_text),
                "is_image": d.is_image,
                "text_preview": d.extracted_text[:500] + "..."
                if len(d.extracted_text) > 500
                else d.extracted_text,
            }
            for d in processed
        ],
        "raw_documents": [d.model_dump() for d in processed],
    }


@app.post("/api/workflow/start")
async def start_workflow(
    title: str = Form(...),
    case_type: str = Form(...),
    description: str = Form(...),
    act_type: str = Form(...),
    court: str = Form(""),
    opposing_party: str = Form(""),
    client_position: str = Form(""),
    deadline: str = Form(""),
    additional_notes: str = Form(""),
    documents_json: str = Form("[]"),
    node_models_json: str = Form("[]"),
):
    """Start the full legal expert workflow with per-node model selection."""

    try:
        # Parse node model configurations
        node_models = []
        try:
            nm_data = json.loads(node_models_json)
            for nm in nm_data:
                node_models.append(NodeModelConfig(
                    node=ExpertRole(nm["node"]),
                    model_id=nm["model_id"],
                ))
        except Exception as e:
            logger.warning("Error parsing node_models: %s, using defaults", e)

        case_request = CaseRequest(
            title=title,
            case_type=CaseType(case_type),
            description=description,
            act_type=ActType(act_type),
            court=court,
            opposing_party=opposing_party,
            client_position=client_position,
            deadline=deadline if deadline else None,
            additional_notes=additional_notes,
            node_models=node_models,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Dati non validi: {str(e)}")

    # Parse uploaded documents
    docs = []
    try:
        docs_data = json.loads(documents_json)
        for d in docs_data:
            docs.append(DocumentUpload(**d))
    except Exception as e:
        logger.warning("Error parsing documents JSON: %s", e)

    case_id = str(uuid.uuid4())
    state = WorkflowState(
        case_id=case_id,
        request=case_request,
        documents=docs,
        current_phase=WorkflowPhase.UPLOAD,
    )

    workflows[case_id] = state

    # Check for at least one API key
    has_claude = bool(os.environ.get("ANTHROPIC_API_KEY"))
    has_openai = bool(os.environ.get("OPENAI_API_KEY"))
    if not has_claude and not has_openai:
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "message": (
                    "Nessuna API key configurata. "
                    "Imposta ANTHROPIC_API_KEY e/o OPENAI_API_KEY."
                ),
            },
        )

    try:
        state = await run_full_workflow(state)
        workflows[case_id] = state

        return {
            "status": "success",
            "case_id": case_id,
            "phases": [
                {
                    "expert": a.expert.value,
                    "phase": a.phase.value,
                    "content": a.content,
                    "confidence": a.confidence.value,
                    "model_used": a.model_used,
                    "sources": a.sources,
                    "warnings": a.warnings,
                    "input_tokens": a.input_tokens,
                    "output_tokens": a.output_tokens,
                }
                for a in state.analyses
            ],
            "final_act": state.final_output,
        }
    except ValueError as e:
        return JSONResponse(
            status_code=500,
            content={"status": "error", "message": str(e)},
        )
    except Exception as e:
        logger.exception("Workflow error")
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "message": f"Errore durante l'elaborazione: {str(e)}",
            },
        )


@app.get("/api/workflow/{case_id}")
async def get_workflow_status(case_id: str):
    """Get the current status of a workflow."""
    state = workflows.get(case_id)
    if not state:
        raise HTTPException(status_code=404, detail="Caso non trovato")

    return {
        "case_id": case_id,
        "title": state.request.title,
        "current_phase": state.current_phase.value,
        "phases_completed": len(state.analyses),
        "analyses": [
            {
                "expert": a.expert.value,
                "phase": a.phase.value,
                "content": a.content,
                "confidence": a.confidence.value,
                "model_used": a.model_used,
            }
            for a in state.analyses
        ],
        "final_output": state.final_output,
    }
