#!/usr/bin/env python3
"""
CLI — run the full Ambitio Legal AI pipeline end-to-end.

Usage:
    python cli.py process <file>
    python cli.py draft <doc_id> [--type case_fact_summary]
    python cli.py edit <draft_id> "<edited text>"
    python cli.py hints [--type case_fact_summary]
    python cli.py demo
"""

import sys
import os
import json
import argparse

sys.path.insert(0, os.path.dirname(__file__))
from pipeline import LegalPipeline

DRAFT_TYPES = [
    "case_fact_summary",
    "title_review_summary",
    "notice_summary",
    "document_checklist",
    "internal_memo",
]


def cmd_process(args, pipeline):
    print(f"\n📄 Processing: {args.file}")
    result = pipeline.process_document(args.file)
    print(f"  ✅ doc_id       : {result['doc_id']}")
    print(f"  📃 Pages        : {result['page_count']}")
    print(f"  🔍 Chunks       : {len(result['chunks'])}")
    print(f"  🏷  Fields found : {list(result['structured_fields'].keys())}")
    if result['quality_warnings']:
        print(f"  ⚠️  Warnings     :")
        for w in result['quality_warnings']:
            print(f"     {w}")
    print(f"\n  Structured fields:")
    for k, v in result['structured_fields'].items():
        print(f"    {k}: {v}")
    print(f"\n  Text preview:\n  {result['full_text'][:300]}…")
    return result['doc_id']


def cmd_draft(args, pipeline):
    dtype = getattr(args, 'type', 'case_fact_summary') or 'case_fact_summary'
    print(f"\n✍️  Generating '{dtype}' draft for doc {args.doc_id}…")
    draft = pipeline.generate_draft(args.doc_id, dtype)
    print(f"\n  draft_id : {draft['draft_id']}")
    print(f"  title    : {draft['title']}")
    print(f"  evidence : {len(draft.get('evidence', []))} passages cited")
    print(f"\n{'='*60}")
    print(draft['text'])
    print(f"{'='*60}")
    return draft['draft_id']


def cmd_edit(args, pipeline):
    print(f"\n📝 Submitting edit for draft {args.draft_id}…")
    result = pipeline.submit_edit(args.draft_id, args.edited_text)
    print(f"  Status : {result['status']}")
    if result.get('hint'):
        print(f"  Learned hint: \"{result['hint']}\"")
    return result


def cmd_hints(args, pipeline):
    from improvement.edit_learner import EditLearner
    dtype = getattr(args, 'type', 'case_fact_summary') or 'case_fact_summary'
    learner = EditLearner(db_path="./storage/edits.json")
    hints = learner.get_hints(dtype)
    print(f"\n💡 Learned hints for '{dtype}':")
    if not hints:
        print("  (none yet — submit some edits first)")
    for i, h in enumerate(hints, 1):
        print(f"  {i}. {h}")


def cmd_demo(pipeline):
    """Run a full end-to-end demo with the sample documents."""
    print("\n" + "="*60)
    print("  AMBITIO LEGAL AI — END-TO-END DEMO")
    print("="*60)

    sample_files = [
        "../sample_docs/sample_property_dispute.txt",
        "../sample_docs/sample_notice_of_default_noisy.txt",
    ]

    for f in sample_files:
        fp = os.path.join(os.path.dirname(__file__), f)
        if not os.path.exists(fp):
            print(f"  (skipping missing file: {f})")
            continue

        print(f"\n{'─'*60}")
        doc_id = cmd_process(argparse.Namespace(file=fp), pipeline)

        # Draft
        dtype = "case_fact_summary" if "dispute" in f else "notice_summary"
        draft_id = cmd_draft(argparse.Namespace(doc_id=doc_id, type=dtype), pipeline)

        # Simulate an operator edit
        simulated_edit = (
            "[OPERATOR EDITED VERSION]\n\n"
            "Please always lead with a one-paragraph executive summary before the structured sections. "
            "Use bold headers. Avoid bullet points — use numbered lists instead. "
            "Always include a 'Risk Level' indicator (High/Medium/Low) in the summary."
        )
        print(f"\n  Simulating operator edit…")
        result = cmd_edit(argparse.Namespace(draft_id=draft_id, edited_text=simulated_edit), pipeline)

    # Show learned hints
    print(f"\n{'─'*60}")
    cmd_hints(argparse.Namespace(type="case_fact_summary"), pipeline)
    cmd_hints(argparse.Namespace(type="notice_summary"), pipeline)
    print("\n✅ Demo complete.\n")


def main():
    parser = argparse.ArgumentParser(description="Ambitio Legal AI CLI")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("process", help="Process a document")
    p.add_argument("file")

    d = sub.add_parser("draft", help="Generate a draft")
    d.add_argument("doc_id")
    d.add_argument("--type", default="case_fact_summary", choices=DRAFT_TYPES)

    e = sub.add_parser("edit", help="Submit operator edit")
    e.add_argument("draft_id")
    e.add_argument("edited_text")

    h = sub.add_parser("hints", help="Show learned hints")
    h.add_argument("--type", default="case_fact_summary", choices=DRAFT_TYPES)

    sub.add_parser("demo", help="Run end-to-end demo")

    args = parser.parse_args()

    os.makedirs("./storage", exist_ok=True)
    pipeline = LegalPipeline(storage_dir="./storage")

    if args.command == "process":
        cmd_process(args, pipeline)
    elif args.command == "draft":
        cmd_draft(args, pipeline)
    elif args.command == "edit":
        cmd_edit(args, pipeline)
    elif args.command == "hints":
        cmd_hints(args, pipeline)
    elif args.command == "demo":
        cmd_demo(pipeline)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
