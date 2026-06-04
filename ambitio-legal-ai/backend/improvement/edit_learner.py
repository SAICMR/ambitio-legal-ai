"""
EditLearner — the improvement loop.

When an operator edits a draft, we:
1. Diff the original vs edited text at sentence level.
2. Call Claude to analyse what changed and WHY (style, tone, structure, content).
3. Distil that into a short, reusable style hint stored per draft_type.
4. Future drafts for the same type receive those hints in their prompt.

This is a real feedback loop, not a version diff display.
The "learned" signal is structured natural-language guidance that shifts
future generation behaviour, not a lookup table of corrections.
"""

import json
import re
import difflib
import urllib.request
import urllib.error
from datetime import datetime
from pathlib import Path


class EditLearner:
    MAX_HINTS_PER_TYPE = 8  # keep the top N most recent hints per draft type

    def __init__(self, db_path: str = "./storage/edits.json"):
        self.db_path = Path(db_path)
        self._db: dict = self._load()

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def learn(self, draft_type: str, original_text: str, edited_text: str) -> dict:
        """Analyse operator edit, extract hint, persist."""
        if original_text.strip() == edited_text.strip():
            return {"status": "no_change", "hint": None}

        diff_summary = self._diff_summary(original_text, edited_text)
        hint = self._extract_hint(draft_type, diff_summary, original_text, edited_text)

        # Store
        if draft_type not in self._db:
            self._db[draft_type] = []
        self._db[draft_type].append({
            "hint": hint,
            "diff_summary": diff_summary,
            "recorded_at": datetime.utcnow().isoformat(),
        })
        # Keep only the most recent hints
        self._db[draft_type] = self._db[draft_type][-self.MAX_HINTS_PER_TYPE:]
        self._save()

        return {"status": "learned", "hint": hint, "diff_summary": diff_summary}

    def get_hints(self, draft_type: str) -> list[str]:
        """Return all stored hints for a draft type."""
        records = self._db.get(draft_type, [])
        return [r["hint"] for r in records if r.get("hint")]

    def get_all_edits(self) -> dict:
        return self._db

    # ------------------------------------------------------------------
    # Diff analysis
    # ------------------------------------------------------------------

    def _diff_summary(self, original: str, edited: str) -> str:
        orig_sents = self._sentences(original)
        edit_sents = self._sentences(edited)
        sm = difflib.SequenceMatcher(None, orig_sents, edit_sents)

        added, removed, changed = [], [], []
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "insert":
                added.extend(edit_sents[j1:j2])
            elif tag == "delete":
                removed.extend(orig_sents[i1:i2])
            elif tag == "replace":
                changed.append((orig_sents[i1:i2], edit_sents[j1:j2]))

        parts = []
        if removed:
            parts.append("REMOVED: " + " | ".join(removed[:3]))
        if added:
            parts.append("ADDED: " + " | ".join(added[:3]))
        if changed:
            for old, new in changed[:2]:
                parts.append(f"CHANGED: '{' '.join(old[:1])[:80]}' → '{' '.join(new[:1])[:80]}'")
        return "\n".join(parts) if parts else "Minor whitespace or formatting changes"

    def _sentences(self, text: str) -> list[str]:
        sents = re.split(r"(?<=[.!?])\s+", text.strip())
        return [s.strip() for s in sents if s.strip()]

    # ------------------------------------------------------------------
    # Hint extraction via Claude
    # ------------------------------------------------------------------

    def _extract_hint(self, draft_type: str, diff_summary: str,
                      original: str, edited: str) -> str:
        prompt = f"""An operator edited a '{draft_type}' legal draft. Analyse the changes and write ONE concise instruction (max 2 sentences) that would make future drafts closer to the operator's preference WITHOUT referencing this specific document.

Diff summary:
{diff_summary}

Original excerpt (first 300 chars):
{original[:300]}

Edited excerpt (first 300 chars):
{edited[:300]}

Write ONLY the instruction, starting with an action verb (e.g. "Always...", "Avoid...", "Include...", "Structure...").
"""
        payload = json.dumps({
            "model": "claude-sonnet-4-20250514",
            "max_tokens": 120,
            "messages": [{"role": "user", "content": prompt}],
        }).encode()

        req = urllib.request.Request(
            "https://api.anthropic.com/v1/messages",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read())
                return data["content"][0]["text"].strip()
        except Exception as e:
            # Fallback: simple heuristic hint if API unavailable
            return f"Apply operator style preferences for {draft_type} drafts (API hint extraction failed: {e})"

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def _load(self) -> dict:
        if self.db_path.exists():
            with open(self.db_path) as f:
                return json.load(f)
        return {}

    def _save(self):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.db_path, "w") as f:
            json.dump(self._db, f, indent=2)
