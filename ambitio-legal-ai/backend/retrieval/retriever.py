"""
Retriever — TF-IDF based, zero external vector DB dependency.

Design rationale:
- TF-IDF over document chunks gives solid recall for keyword-heavy legal text.
- BM25-style scoring (length normalisation) avoids bias toward long chunks.
- Every retrieved passage carries its source chunk_id + page number so evidence
  can be traced back to the source document.

For a production system this would swap to a dense embedding store (e.g. FAISS +
sentence-transformers or OpenAI embeddings), but TF-IDF is reproducible, explainable,
and requires no API keys or GPU.
"""

import json
import math
import re
import os
from pathlib import Path
from typing import Optional


class Retriever:
    def __init__(self, index_dir: str = "./storage/index"):
        self.index_dir = Path(index_dir)
        self.index_dir.mkdir(parents=True, exist_ok=True)
        # In-memory index: doc_id → list of (chunk, tf_vector)
        self._index: dict[str, list[dict]] = {}
        self._idf: dict[str, float] = {}
        self._load_persisted()

    # ------------------------------------------------------------------
    # Indexing
    # ------------------------------------------------------------------

    def index_document(self, doc_id: str, chunks: list[dict]):
        """Build TF vectors for each chunk and persist."""
        indexed_chunks = []
        for chunk in chunks:
            tf = self._compute_tf(chunk["text"])
            indexed_chunks.append({**chunk, "tf": tf})
        self._index[doc_id] = indexed_chunks

        # Recompute IDF across all docs
        self._recompute_idf()

        # Persist
        idx_file = self.index_dir / f"{doc_id}.json"
        with open(idx_file, "w") as f:
            json.dump(indexed_chunks, f)
        self._save_idf()

    def _recompute_idf(self):
        N = sum(len(chunks) for chunks in self._index.values())
        df: dict[str, int] = {}
        for chunks in self._index.values():
            for chunk in chunks:
                for term in chunk["tf"]:
                    df[term] = df.get(term, 0) + 1
        self._idf = {term: math.log((N + 1) / (count + 1)) + 1
                     for term, count in df.items()}

    # ------------------------------------------------------------------
    # Retrieval
    # ------------------------------------------------------------------

    def retrieve(self, query: str, doc_id: str, top_k: int = 6) -> list[dict]:
        """Return top_k chunks most relevant to query, with scores."""
        if doc_id not in self._index:
            self._try_load(doc_id)
        chunks = self._index.get(doc_id, [])
        if not chunks:
            return []

        query_terms = self._tokenise(query)
        scored = []
        for chunk in chunks:
            score = self._tfidf_score(query_terms, chunk["tf"])
            if score > 0:
                scored.append({
                    "chunk_id": chunk["chunk_id"],
                    "page": chunk["page"],
                    "text": chunk["text"],
                    "score": round(score, 4),
                })

        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]

    def _tfidf_score(self, query_terms: list[str], tf: dict) -> float:
        score = 0.0
        for term in query_terms:
            if term in tf:
                score += tf[term] * self._idf.get(term, 1.0)
        return score

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _compute_tf(self, text: str) -> dict[str, float]:
        tokens = self._tokenise(text)
        if not tokens:
            return {}
        freq: dict[str, int] = {}
        for t in tokens:
            freq[t] = freq.get(t, 0) + 1
        total = len(tokens)
        return {t: count / total for t, count in freq.items()}

    def _tokenise(self, text: str) -> list[str]:
        text = text.lower()
        tokens = re.findall(r"[a-z]{2,}", text)
        stopwords = {"the","a","an","and","or","but","in","on","at","to","for",
                     "of","with","by","from","is","are","was","were","be","been",
                     "has","have","had","will","would","shall","may","this","that",
                     "it","its","we","our","their","they","he","she","as","if",
                     "not","no","so","do","did","does","into","also","any","all"}
        return [t for t in tokens if t not in stopwords and len(t) > 2]

    def _save_idf(self):
        with open(self.index_dir / "_idf.json", "w") as f:
            json.dump(self._idf, f)

    def _load_persisted(self):
        idf_path = self.index_dir / "_idf.json"
        if idf_path.exists():
            with open(idf_path) as f:
                self._idf = json.load(f)
        for p in self.index_dir.glob("*.json"):
            if p.name == "_idf.json":
                continue
            doc_id = p.stem
            with open(p) as f:
                self._index[doc_id] = json.load(f)

    def _try_load(self, doc_id: str):
        p = self.index_dir / f"{doc_id}.json"
        if p.exists():
            with open(p) as f:
                self._index[doc_id] = json.load(f)
