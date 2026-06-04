"""
Document Processor
Handles: PDFs (digital + scanned), images, text files, noisy/messy inputs.
Strategy:
  1. Try pdfminer for digital PDFs (fast, accurate).
  2. Fall back to pytesseract OCR for scanned / image-heavy pages.
  3. For raw images → tesseract directly.
  4. Apply noise-cleaning heuristics for partially illegible text.
"""

import re
import os
import io
from pathlib import Path
from datetime import datetime
from typing import Optional


# ---------------------------------------------------------------------------
# Optional heavy deps — gracefully degrade if not installed
# ---------------------------------------------------------------------------
try:
    import pdfplumber
    HAS_PDFPLUMBER = True
except ImportError:
    HAS_PDFPLUMBER = False

try:
    from PIL import Image
    import pytesseract
    HAS_OCR = True
except ImportError:
    HAS_OCR = False


class DocumentProcessor:
    # Minimum confidence heuristic: skip pages that look like pure noise
    MIN_WORD_COUNT = 10
    CHUNK_SIZE = 400          # tokens (words) per retrieval chunk
    CHUNK_OVERLAP = 60

    # Regex patterns for common legal fields
    FIELD_PATTERNS = {
        "case_number":    r"(?:Case\s*(?:No|Number)[.:]?\s*)([A-Z0-9\-/]+)",
        "date":           r"\b(\d{1,2}[\/\-\.]\d{1,2}[\/\-\.]\d{2,4})\b",
        "parties":        r"(?:Plaintiff|Defendant|Petitioner|Respondent|Appellant)[:\s]+([^\n]{3,80})",
        "court":          r"(?:IN THE\s+)?([A-Z][A-Za-z\s]+COURT[^\n]{0,40})",
        "document_title": r"^([A-Z][A-Z\s]{5,60})\n",
        "notarized_by":   r"(?:Notary|Notarized by)[:\s]+([^\n]{3,60})",
        "property_id":    r"(?:Property\s*(?:ID|No)[.:]?\s*)([A-Z0-9\-]+)",
    }

    def process(self, file_path: str) -> dict:
        path = Path(file_path)
        ext = path.suffix.lower()

        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        raw_pages = []

        if ext == ".pdf":
            raw_pages = self._extract_pdf(path)
        elif ext in (".png", ".jpg", ".jpeg", ".tiff", ".tif", ".bmp"):
            raw_pages = self._extract_image(path)
        elif ext in (".txt", ".md"):
            raw_pages = [path.read_text(errors="replace")]
        else:
            # Attempt text read with fallback
            try:
                raw_pages = [path.read_text(errors="replace")]
            except Exception:
                raw_pages = ["[Unreadable file]"]

        # Clean + normalise each page
        cleaned_pages = [self._clean_text(p) for p in raw_pages]
        full_text = "\n\n--- PAGE BREAK ---\n\n".join(
            p for p in cleaned_pages if p.strip()
        )

        structured = self._extract_fields(full_text)
        chunks = self._chunk(cleaned_pages)

        return {
            "filename": path.name,
            "file_path": str(path),
            "page_count": len(cleaned_pages),
            "full_text": full_text,
            "structured_fields": structured,
            "chunks": chunks,
            "processed_at": datetime.utcnow().isoformat(),
            "ocr_used": not HAS_PDFPLUMBER or ext != ".pdf",
            "quality_warnings": self._quality_warnings(cleaned_pages),
        }

    # ------------------------------------------------------------------
    # Extraction helpers
    # ------------------------------------------------------------------

    def _extract_pdf(self, path: Path) -> list[str]:
        pages = []
        if HAS_PDFPLUMBER:
            with pdfplumber.open(str(path)) as pdf:
                for page in pdf.pages:
                    text = page.extract_text() or ""
                    # If page text is sparse → OCR fallback
                    if len(text.split()) < self.MIN_WORD_COUNT and HAS_OCR:
                        text = self._ocr_pdf_page(page)
                    pages.append(text)
        else:
            # No pdfplumber – try reading as text
            try:
                import subprocess
                result = subprocess.run(
                    ["pdftotext", str(path), "-"],
                    capture_output=True, text=True, timeout=30
                )
                if result.returncode == 0 and result.stdout.strip():
                    pages = result.stdout.split("\x0c")  # form-feed = page break
                else:
                    pages = ["[PDF extraction unavailable – pdfplumber not installed]"]
            except Exception:
                pages = ["[PDF extraction failed]"]
        return pages

    def _ocr_pdf_page(self, page) -> str:
        if not HAS_OCR:
            return ""
        try:
            img = page.to_image(resolution=200).original
            return pytesseract.image_to_string(img, config="--oem 3 --psm 3")
        except Exception:
            return ""

    def _extract_image(self, path: Path) -> list[str]:
        if HAS_OCR:
            img = Image.open(str(path))
            text = pytesseract.image_to_string(img, config="--oem 3 --psm 3")
            return [text]
        return ["[OCR unavailable – pytesseract not installed]"]

    # ------------------------------------------------------------------
    # Text cleaning
    # ------------------------------------------------------------------

    def _clean_text(self, text: str) -> str:
        # Fix common OCR artefacts
        text = re.sub(r"[|}{\\]", " ", text)            # stray symbols
        text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)   # hyphenated line breaks
        text = re.sub(r"\n{3,}", "\n\n", text)           # excess blank lines
        text = re.sub(r"[ \t]{2,}", " ", text)           # collapse spaces
        text = re.sub(r"[^\x00-\x7F]+", " ", text)      # non-ASCII garble → space
        # Fix common OCR letter confusion in legal context
        text = re.sub(r"\b0(?=[A-Z]{2,})", "O", text)  # 0 → O in caps
        text = text.strip()
        return text

    # ------------------------------------------------------------------
    # Field extraction (rule-based, no LLM required)
    # ------------------------------------------------------------------

    def _extract_fields(self, text: str) -> dict:
        fields: dict = {}
        for field, pattern in self.FIELD_PATTERNS.items():
            matches = re.findall(pattern, text, re.IGNORECASE | re.MULTILINE)
            if matches:
                # Deduplicate while preserving order
                seen = []
                for m in matches:
                    v = m.strip() if isinstance(m, str) else " ".join(m).strip()
                    if v and v not in seen:
                        seen.append(v)
                fields[field] = seen[0] if len(seen) == 1 else seen[:5]
        return fields

    # ------------------------------------------------------------------
    # Chunking for retrieval
    # ------------------------------------------------------------------

    def _chunk(self, pages: list[str]) -> list[dict]:
        chunks = []
        for page_idx, page_text in enumerate(pages):
            words = page_text.split()
            start = 0
            while start < len(words):
                end = min(start + self.CHUNK_SIZE, len(words))
                chunk_text = " ".join(words[start:end])
                if chunk_text.strip():
                    chunks.append({
                        "chunk_id": f"p{page_idx}_c{len(chunks)}",
                        "page": page_idx + 1,
                        "text": chunk_text,
                        "word_count": end - start,
                    })
                start += self.CHUNK_SIZE - self.CHUNK_OVERLAP
        return chunks

    # ------------------------------------------------------------------
    # Quality assessment
    # ------------------------------------------------------------------

    def _quality_warnings(self, pages: list[str]) -> list[str]:
        warnings = []
        for i, page in enumerate(pages):
            wc = len(page.split())
            if wc < self.MIN_WORD_COUNT:
                warnings.append(f"Page {i+1}: very low word count ({wc}) – possibly blank or unreadable")
            garble_ratio = len(re.findall(r"[^a-zA-Z0-9\s.,;:()\-']", page)) / max(len(page), 1)
            if garble_ratio > 0.15:
                warnings.append(f"Page {i+1}: high noise ratio ({garble_ratio:.1%}) – OCR quality may be poor")
        return warnings
