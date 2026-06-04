"""
Drafter
Generates grounded legal drafts by sending retrieved evidence + doc metadata
to Claude via the Anthropic API.

The prompt is constructed so Claude can ONLY reference information present in
the evidence passages — this enforces grounding and prevents hallucination.
"""

import os
import json
import re
import urllib.request
import urllib.error
from datetime import datetime


DRAFT_TEMPLATES = {
    "case_fact_summary": {
        "title": "Case Fact Summary",
        "instruction": (
            "You are a legal analyst. Using ONLY the evidence passages provided, "
            "write a structured Case Fact Summary. Include: Parties Involved, Key Dates, "
            "Core Allegations / Claims, Relevant Documents Cited, and Open Issues. "
            "If any section cannot be determined from the evidence, write 'Not determinable from available documents'. "
            "Do NOT add information not present in the evidence."
        ),
    },
    "title_review_summary": {
        "title": "Title Review Summary",
        "instruction": (
            "You are a title examiner. Using ONLY the evidence passages provided, "
            "draft a Title Review Summary covering: Property Description, Chain of Title, "
            "Encumbrances / Liens, Defects or Gaps, and Recommendations. "
            "Mark any section as 'Not determinable from available documents' if evidence is insufficient."
        ),
    },
    "notice_summary": {
        "title": "Notice-Related Summary",
        "instruction": (
            "You are a legal clerk. Using ONLY the evidence passages provided, "
            "summarise all notices, their recipients, dates, and required response actions. "
            "Structure as: Notice Type | Issued By | Issued To | Date | Required Action | Status. "
            "Only include notices explicitly mentioned in the evidence."
        ),
    },
    "document_checklist": {
        "title": "Document Checklist",
        "instruction": (
            "You are a paralegal. Using ONLY the evidence passages provided, "
            "produce a Document Checklist listing: every document mentioned, its current status "
            "(present/missing/unclear), and any noted deficiencies. "
            "Format as a structured list. Do not invent document names not in the evidence."
        ),
    },
    "internal_memo": {
        "title": "First-Pass Internal Memo",
        "instruction": (
            "You are a senior associate. Using ONLY the evidence passages provided, "
            "write a concise internal memo (To: Review Team, From: AI Assistant) covering: "
            "Matter Overview, Key Facts, Identified Risks, Recommended Next Steps. "
            "Base every statement on specific evidence passages. Flag anything uncertain."
        ),
    },
}


class Drafter:
    def __init__(self):
        # API key is injected by the Claude.ai artifact runtime
        self.api_url = "https://api.anthropic.com/v1/messages"
        self.model = "claude-sonnet-4-20250514"

    def generate(
        self,
        doc: dict,
        evidence: list[dict],
        draft_type: str = "case_fact_summary",
        style_hints: list[str] = None,
    ) -> dict:
        template = DRAFT_TEMPLATES.get(draft_type, DRAFT_TEMPLATES["internal_memo"])
        style_hints = style_hints or []

        # Build the evidence block
        evidence_block = self._format_evidence(evidence)

        # Build structured fields summary
        fields_block = self._format_fields(doc.get("structured_fields", {}))

        hint_block = ""
        if style_hints:
            hint_block = "\n\nSTYLE GUIDANCE (learned from operator edits):\n" + "\n".join(
                f"- {h}" for h in style_hints
            )

        user_prompt = f"""Document: {doc.get('filename', 'unknown')} ({doc.get('page_count', '?')} pages)

EXTRACTED STRUCTURED FIELDS:
{fields_block}

RETRIEVED EVIDENCE PASSAGES (these are the ONLY facts you may use):
{evidence_block}
{hint_block}

TASK: {template['instruction']}

After the draft, append a section titled "EVIDENCE CITATIONS" listing each claim and the chunk_id(s) that support it.
"""

        system_prompt = (
            "You are a legal document analyst. You must ONLY use information from the "
            "provided evidence passages. Never fabricate facts. If evidence is insufficient "
            "for a section, explicitly say so. Be precise, structured, and professional."
        )

        draft_text = self._call_api(system_prompt, user_prompt)

        return {
            "title": template["title"],
            "text": draft_text,
            "draft_type": draft_type,
            "evidence_chunk_ids": [e["chunk_id"] for e in evidence],
            "created_at": datetime.utcnow().isoformat(),
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _format_evidence(self, evidence: list[dict]) -> str:
        if not evidence:
            return "[No evidence retrieved]"
        parts = []
        for i, ev in enumerate(evidence, 1):
            parts.append(
                f"[{i}] chunk_id={ev['chunk_id']} | page={ev['page']} | score={ev['score']}\n"
                f"{ev['text'][:600]}"
            )
        return "\n\n".join(parts)

    def _format_fields(self, fields: dict) -> str:
        if not fields:
            return "None extracted"
        return "\n".join(f"  {k}: {v}" for k, v in fields.items())

    def _call_api(self, system: str, user: str) -> str:
        payload = json.dumps({
            "model": self.model,
            "max_tokens": 1500,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }).encode()

        req = urllib.request.Request(
            self.api_url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read())
                return data["content"][0]["text"]
        except urllib.error.HTTPError as e:
            body = e.read().decode()
            return f"[API Error {e.code}]: {body[:300]}"
        except Exception as e:
            return f"[Draft generation failed: {e}]"
