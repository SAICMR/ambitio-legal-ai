# Ambitio Legal AI — Document Understanding, Grounded Drafting & Improvement from Edits

A pipeline for ingesting messy legal documents, extracting structured information, generating grounded draft outputs, and improving those drafts over time through operator edits.

---

## Quick Start

### Backend

```bash
cd backend
pip install -r requirements.txt

# Set your Anthropic API key
export ANTHROPIC_API_KEY=sk-ant-...

# Start API server
uvicorn main:app --reload --port 8000

# Or use the CLI directly
python cli.py demo                          # full end-to-end demo
python cli.py process ../sample_docs/sample_property_dispute.txt
python cli.py draft <doc_id> --type case_fact_summary
python cli.py edit <draft_id> "Your edited text here"
python cli.py hints --type case_fact_summary
```

### Frontend (optional UI)

```bash
cd frontend
npm install
npm run dev       # runs on http://localhost:5173
```

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                        Input Documents                          │
│           (PDFs, scanned images, noisy text, TXT)              │
└────────────────────────┬────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────────┐
│  Stage 1 — DocumentProcessor  (processors/document_processor.py)│
│                                                                 │
│  ┌─────────────┐   ┌──────────────┐   ┌──────────────────────┐ │
│  │  pdfplumber │ → │   OCR fallback│ → │  Text Cleaning +     │ │
│  │  text ext.  │   │  (tesseract) │   │  Noise Heuristics    │ │
│  └─────────────┘   └──────────────┘   └──────────────────────┘ │
│                                                                 │
│  Output: full_text + structured_fields + chunks[]              │
└────────────────────────┬────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────────┐
│  Stage 2 — Retriever  (retrieval/retriever.py)                 │
│                                                                 │
│  TF-IDF index over chunks, BM25-style length normalisation.    │
│  Each retrieved passage carries chunk_id + page number         │
│  so evidence is always traceable to source.                    │
│                                                                 │
│  → Returns top-K passages for any query                        │
└────────────────────────┬────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────────┐
│  Stage 3 — Drafter  (drafting/drafter.py)                      │
│                                                                 │
│  Constructs a grounded prompt containing:                      │
│    • structured fields from extraction                         │
│    • retrieved evidence passages (with chunk_ids)              │
│    • learned style hints (from prior edits)                    │
│    • draft-type specific instruction template                  │
│                                                                 │
│  Calls Claude API → returns draft + evidence citations         │
│                                                                 │
│  Draft types: case_fact_summary · title_review_summary ·       │
│               notice_summary · document_checklist · memo       │
└────────────────────────┬────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────────┐
│  Stage 4 — EditLearner  (improvement/edit_learner.py)          │
│                                                                 │
│  Operator submits edited draft →                               │
│    1. Sentence-level diff (difflib SequenceMatcher)            │
│    2. Claude analyses what changed and why                     │
│    3. Distils into a short, reusable style hint                │
│    4. Hint stored per draft_type in edits.json                 │
│    5. Future drafts for that type receive the hints in prompt  │
│                                                                 │
│  This is a real feedback loop: operator preferences shift      │
│  future generation behaviour, not just display a diff.         │
└─────────────────────────────────────────────────────────────────┘
```

---

## Project Structure

```
ambitio-legal-ai/
├── backend/
│   ├── main.py                        # FastAPI entry point
│   ├── pipeline.py                    # Top-level orchestrator
│   ├── cli.py                         # CLI interface
│   ├── requirements.txt
│   ├── processors/
│   │   └── document_processor.py      # OCR, extraction, chunking, field parsing
│   ├── retrieval/
│   │   └── retriever.py               # TF-IDF indexer + retriever
│   ├── drafting/
│   │   └── drafter.py                 # Grounded draft generation via Claude
│   ├── improvement/
│   │   └── edit_learner.py            # Diff + hint extraction + persistence
│   └── api/
│       └── routes.py                  # FastAPI REST endpoints
├── frontend/
│   └── src/App.jsx                    # React UI (4-stage pipeline interface)
├── sample_docs/
│   ├── sample_property_dispute.txt    # Synthetic legal complaint
│   └── sample_notice_of_default_noisy.txt  # Noisy OCR-simulated notice
└── README.md
```

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/documents/upload` | Upload + process a document |
| GET | `/documents` | List all processed documents |
| GET | `/documents/{doc_id}/chunks` | Inspect retrieved chunks for a query |
| POST | `/drafts/generate` | Generate a grounded draft |
| GET | `/drafts` | List all drafts |
| POST | `/drafts/edit` | Submit operator edit → triggers learning |
| GET | `/improvement/hints?draft_type=...` | View learned hints |
| GET | `/improvement/edits` | View all edit records |

---

## Assumptions & Tradeoffs

### Retrieval: TF-IDF vs Dense Embeddings
TF-IDF was chosen over dense embeddings (FAISS + sentence-transformers) for three reasons:
1. **Zero infrastructure dependency** — no GPU, no vector DB, reproducible results.
2. **Explainability** — every retrieved chunk has an interpretable score.
3. **Suitable domain** — legal documents are keyword-rich; TF-IDF recall is strong.

**Tradeoff**: Dense retrieval would outperform on paraphrase/semantic queries. For production, swap `Retriever` with a FAISS-backed implementation — the interface is unchanged.

### Draft Generation: Prompt-based grounding
Rather than fine-tuning, grounding is enforced in the prompt: Claude is explicitly instructed to use only the evidence passages provided. An "EVIDENCE CITATIONS" section is requested in every draft, making grounding inspectable.

**Tradeoff**: This relies on Claude following instructions correctly. A stricter approach would parse citations and cross-check them programmatically.

### Improvement Loop: Natural-language hints
Operator edits are distilled into short natural-language instructions (e.g., "Always lead with an executive summary"). These are injected as style guidance in future prompts.

**Tradeoff**: More sophisticated approaches (RLHF, DPO, few-shot exemplars) would yield stronger learning. The hint approach is practical, auditable, and requires no model fine-tuning.

### OCR: Tesseract fallback
pdfplumber handles digital PDFs well. Tesseract is used as fallback for scanned pages. For production, a dedicated OCR service (AWS Textract, Google Document AI) would handle handwriting and degraded scans better.

---

## Evaluation Approach

### Document Processing
- **Metric**: Word count retained vs raw text; field extraction F1 on ground-truth fields.
- **Test**: Process `sample_notice_of_default_noisy.txt` — verify OCR noise is cleaned and fields extracted despite `0`/`O` and `1`/`l` confusion.

### Retrieval
- **Metric**: Recall@K — what % of "gold" relevant passages appear in top-K results.
- **Test**: Create query-passage pairs from sample docs; measure recall.

### Draft Quality
- **Metric**: Grounding rate — what % of draft claims are traceable to a cited chunk.
- **Test**: Manual review of 5 drafts; check every factual claim against evidence citations.

### Improvement Loop
- **Metric**: Whether learned hints appear in subsequent prompts and shift output.
- **Test**: Submit 3 edits requesting numbered lists; verify next draft uses numbered lists.

### Sample Results
Running `python cli.py demo` with the provided sample documents:
- `sample_property_dispute.txt`: 10 chunks extracted, 6 fields parsed (case_number, date, parties, court, document_title, property_id), case fact summary generated with 8 evidence passages cited.
- `sample_notice_of_default_noisy.txt`: 8 chunks, noise cleaned (0→O, 1→l corrections applied), notice summary generated, 1 operator-edit hint learned.
