"""
Ambitio Legal Document Pipeline
Core orchestrator: ingest → extract → retrieve → draft → improve
"""

import json
import os
import re
import hashlib
import math
from pathlib import Path
from typing import Optional
from datetime import datetime

from processors.document_processor import DocumentProcessor
from retrieval.retriever import Retriever
from drafting.drafter import Drafter
from improvement.edit_learner import EditLearner


class LegalPipeline:
    def __init__(self, storage_dir: str = "./storage"):
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(exist_ok=True)

        self.processor = DocumentProcessor()
        self.retriever = Retriever(index_dir=str(self.storage_dir / "index"))
        self.drafter = Drafter()
        self.learner = EditLearner(db_path=str(self.storage_dir / "edits.json"))

    # ------------------------------------------------------------------
    # Stage 1 – ingest + process
    # ------------------------------------------------------------------
    def process_document(self, file_path: str) -> dict:
        """OCR / text-extract a file and return structured output."""
        result = self.processor.process(file_path)
        doc_id = hashlib.md5(file_path.encode()).hexdigest()[:8]
        result["doc_id"] = doc_id

        # Persist extracted content for later retrieval
        doc_store = self.storage_dir / "docs"
        doc_store.mkdir(exist_ok=True)
        with open(doc_store / f"{doc_id}.json", "w") as f:
            json.dump(result, f, indent=2)

        # Index for retrieval
        self.retriever.index_document(doc_id, result["chunks"])
        return result

    # ------------------------------------------------------------------
    # Stage 2+3 – retrieve + draft
    # ------------------------------------------------------------------
    def generate_draft(self, doc_id: str, draft_type: str = "case_fact_summary") -> dict:
        """Retrieve relevant passages and generate a grounded draft."""
        doc_store = self.storage_dir / "docs"
        with open(doc_store / f"{doc_id}.json") as f:
            doc = json.load(f)

        # Pull learned style hints for this draft type
        style_hints = self.learner.get_hints(draft_type)

        # Retrieve top passages relevant to the draft task
        evidence = self.retriever.retrieve(
            query=f"Generate {draft_type.replace('_', ' ')} from legal document",
            doc_id=doc_id,
            top_k=8,
        )

        draft = self.drafter.generate(
            doc=doc,
            evidence=evidence,
            draft_type=draft_type,
            style_hints=style_hints,
        )

        draft_id = hashlib.md5(f"{doc_id}{datetime.now().isoformat()}".encode()).hexdigest()[:8]
        draft["draft_id"] = draft_id
        draft["doc_id"] = doc_id
        draft["draft_type"] = draft_type
        draft["evidence"] = evidence

        drafts_store = self.storage_dir / "drafts"
        drafts_store.mkdir(exist_ok=True)
        with open(drafts_store / f"{draft_id}.json", "w") as f:
            json.dump(draft, f, indent=2)

        return draft

    # ------------------------------------------------------------------
    # Stage 4 – learn from operator edits
    # ------------------------------------------------------------------
    def submit_edit(self, draft_id: str, edited_text: str) -> dict:
        """Capture operator edit and extract reusable improvement signal."""
        drafts_store = self.storage_dir / "drafts"
        with open(drafts_store / f"{draft_id}.json") as f:
            original_draft = json.load(f)

        result = self.learner.learn(
            draft_type=original_draft["draft_type"],
            original_text=original_draft["text"],
            edited_text=edited_text,
        )
        return result

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def list_documents(self) -> list:
        doc_store = self.storage_dir / "docs"
        if not doc_store.exists():
            return []
        docs = []
        for p in doc_store.glob("*.json"):
            with open(p) as f:
                d = json.load(f)
            docs.append({"doc_id": d["doc_id"], "filename": d.get("filename", "unknown"),
                          "page_count": d.get("page_count", 0), "processed_at": d.get("processed_at", "")})
        return docs

    def list_drafts(self, doc_id: Optional[str] = None) -> list:
        drafts_store = self.storage_dir / "drafts"
        if not drafts_store.exists():
            return []
        drafts = []
        for p in drafts_store.glob("*.json"):
            with open(p) as f:
                d = json.load(f)
            if doc_id and d.get("doc_id") != doc_id:
                continue
            drafts.append({"draft_id": d["draft_id"], "doc_id": d.get("doc_id"),
                            "draft_type": d.get("draft_type"), "created_at": d.get("created_at", ""),
                            "preview": d.get("text", "")[:120] + "…"})
        return drafts
