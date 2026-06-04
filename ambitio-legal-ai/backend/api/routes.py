"""
FastAPI REST API — exposes all pipeline stages as HTTP endpoints.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
import shutil
import tempfile
from pathlib import Path

from pipeline import LegalPipeline

app = FastAPI(title="Ambitio Legal AI", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

pipeline = LegalPipeline(storage_dir="./storage")


# ------------------------------------------------------------------
# Request / Response models
# ------------------------------------------------------------------

class DraftRequest(BaseModel):
    doc_id: str
    draft_type: str = "case_fact_summary"


class EditRequest(BaseModel):
    draft_id: str
    edited_text: str


# ------------------------------------------------------------------
# Endpoints
# ------------------------------------------------------------------

@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/documents/upload")
async def upload_document(file: UploadFile = File(...)):
    """Upload and process a document (PDF, image, or text)."""
    suffix = Path(file.filename).suffix or ".pdf"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp_path = tmp.name
    try:
        result = pipeline.process_document(tmp_path)
        # Attach original filename
        result["filename"] = file.filename
        return {
            "doc_id": result["doc_id"],
            "filename": result["filename"],
            "page_count": result["page_count"],
            "structured_fields": result["structured_fields"],
            "quality_warnings": result["quality_warnings"],
            "chunk_count": len(result["chunks"]),
            "text_preview": result["full_text"][:500],
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        Path(tmp_path).unlink(missing_ok=True)


@app.get("/documents")
def list_documents():
    return pipeline.list_documents()


@app.get("/documents/{doc_id}/chunks")
def get_chunks(doc_id: str, q: str = ""):
    """Retrieve relevant chunks for a query (useful for grounding inspection)."""
    from retrieval.retriever import Retriever
    r = Retriever(index_dir="./storage/index")
    evidence = r.retrieve(query=q or "legal summary", doc_id=doc_id, top_k=10)
    return {"doc_id": doc_id, "evidence": evidence}


@app.post("/drafts/generate")
def generate_draft(req: DraftRequest):
    try:
        draft = pipeline.generate_draft(req.doc_id, req.draft_type)
        return draft
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/drafts")
def list_drafts(doc_id: Optional[str] = None):
    return pipeline.list_drafts(doc_id)


@app.post("/drafts/edit")
def submit_edit(req: EditRequest):
    """Submit operator edit — triggers the improvement loop."""
    try:
        result = pipeline.submit_edit(req.draft_id, req.edited_text)
        return result
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/improvement/hints")
def get_hints(draft_type: str = "case_fact_summary"):
    from improvement.edit_learner import EditLearner
    learner = EditLearner(db_path="./storage/edits.json")
    hints = learner.get_hints(draft_type)
    return {"draft_type": draft_type, "hints": hints}


@app.get("/improvement/edits")
def get_all_edits():
    from improvement.edit_learner import EditLearner
    learner = EditLearner(db_path="./storage/edits.json")
    return learner.get_all_edits()
