# Architecture Overview

## Pipeline Stages

### Stage 1 — Document Processing (`processors/document_processor.py`)

```
Input file
    │
    ├─ PDF?  ──► pdfplumber (digital text)
    │              └─ sparse page? ──► Tesseract OCR fallback
    ├─ Image? ──► Tesseract OCR
    └─ TXT?  ──► direct read
                     │
              Text Cleaning
              (noise heuristics, OCR artefact fixes, garble detection)
                     │
              ┌──────┴──────┐
         Field Extraction   Chunking
         (regex patterns)   (400-word overlapping chunks)
              │                  │
         structured_fields    chunks[]  ──► Retriever.index_document()
```

### Stage 2 — Retrieval (`retrieval/retriever.py`)

- TF-IDF vectors computed per chunk at index time
- IDF recomputed across all documents to weight rare terms higher  
- Query → tokenise → cosine-like dot product with stored TF × IDF
- Returns top-K chunks with `chunk_id` + `page` + `score`

### Stage 3 — Drafting (`drafting/drafter.py`)

```
doc metadata + structured_fields
retrieved evidence passages (chunk_id, page, score, text)
learned style hints (from EditLearner)
draft_type instruction template
        │
        ▼
Claude API (claude-sonnet-4-20250514)
System: "Only use evidence provided. Never fabricate."
        │
        ▼
Draft text + EVIDENCE CITATIONS section
```

Five draft types: `case_fact_summary`, `title_review_summary`, `notice_summary`, `document_checklist`, `internal_memo`

### Stage 4 — Edit Learning (`improvement/edit_learner.py`)

```
operator submits edited draft
        │
   sentence diff (difflib.SequenceMatcher)
        │
   diff summary → Claude API
   "What changed and why? Give one reusable instruction."
        │
   style hint stored in edits.json keyed by draft_type
        │
   injected into future drafts of same type via STYLE GUIDANCE block
```

## Data Flow & Storage

```
./storage/
├── docs/           {doc_id}.json   ← full extraction result
├── index/          {doc_id}.json   ← TF vectors per chunk
│                   _idf.json       ← global IDF
├── drafts/         {draft_id}.json ← draft + evidence refs
└── edits.json                      ← learned hints per draft_type
```

## Key Design Decisions

| Decision | Choice | Reason |
|----------|--------|--------|
| Retrieval | TF-IDF | No infra deps, explainable, good for keyword-rich legal text |
| Grounding | Prompt constraint + citations | No fine-tuning needed, auditable |
| Improvement | Natural-language hints | Practical, prompt-injectable, no model training |
| Storage | JSON files | Zero-dependency, easy to inspect/debug |
| OCR | pdfplumber + tesseract fallback | Handles both digital and scanned PDFs |
| API | FastAPI | Async, auto-docs at /docs |
