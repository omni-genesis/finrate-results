#!/usr/bin/env python3
"""ProofPudding Fin-RATE DR-QA Benchmark Runner

Runs Fin-RATE DR-QA (2,500 single-document reasoning questions on SEC filings)
against the ProofPudding Document Extraction API.

Workflow:
  1. Load DR-QA.json questions and corpus.jsonl (text chunks)
  2. Convert corpus text chunks to simple PDFs via reportlab
  3. Upload PDFs to ProofPudding (serial, with caching)
  4. Process questions in parallel (streaming or sync)
  5. Save per-question results and aggregate eval_input.json
"""

import argparse
import hashlib
import json
import os
import sys
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from io import BytesIO
from pathlib import Path

import requests
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).parent
REPO_DIR = BASE_DIR / "repo"
CORPUS_DIR = BASE_DIR / "corpus"
CORPUS_PDF_DIR = BASE_DIR / "corpus_pdfs"
RESULTS_DIR = BASE_DIR / "results" / "proofpudding"
DOC_CACHE_DIR = BASE_DIR / ".doc_cache"
QA_FILE = REPO_DIR / "qa" / "DR-QA.json"
CORPUS_FILE = CORPUS_DIR / "corpus.jsonl"

API_KEY = os.getenv("PROOFPUDDING_API_KEY", "YOUR_API_KEY_HERE")
BASE_URL = os.getenv("PROOFPUDDING_BASE_URL", "https://alpha-api.proofpudding.ai")
HEADERS = {"Authorization": f"Bearer {API_KEY}"}

RESULTS_DIR.mkdir(parents=True, exist_ok=True)
DOC_CACHE_DIR.mkdir(parents=True, exist_ok=True)
CORPUS_PDF_DIR.mkdir(parents=True, exist_ok=True)

_print_lock = threading.Lock()


def tprint(*args, **kwargs):
    kwargs["flush"] = True
    with _print_lock:
        print(*args, **kwargs)


# ---------------------------------------------------------------------------
# Corpus loading
# ---------------------------------------------------------------------------
def load_corpus(corpus_path: Path) -> dict:
    """Load corpus.jsonl into {doc_id: text} mapping."""
    print(f"  Loading corpus from {corpus_path}...")
    corpus = {}
    with open(corpus_path, "r", encoding="utf-8") as f:
        for line in f:
            data = json.loads(line.strip())
            if "_id" in data:
                corpus[data["_id"]] = data.get("text", "")
    print(f"  Loaded {len(corpus)} documents")
    return corpus


# ---------------------------------------------------------------------------
# Text-to-PDF conversion
# ---------------------------------------------------------------------------
def text_to_pdf(text: str, output_path: Path):
    """Convert text to a simple PDF using reportlab."""
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=letter,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
    )
    styles = getSampleStyleSheet()
    style = styles["Normal"]
    style.fontSize = 9
    style.leading = 12

    story = []
    # Split text into paragraphs and add to story
    # Replace characters that reportlab can't handle
    safe_text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    for para_text in safe_text.split("\n"):
        para_text = para_text.strip()
        if para_text:
            story.append(Paragraph(para_text, style))
        else:
            story.append(Spacer(1, 6))

    if not story:
        story.append(Paragraph("(empty document)", style))

    doc.build(story)


def generate_corpus_pdfs(corpus: dict, needed_doc_ids: set, pdf_dir: Path):
    """Generate PDFs for all needed corpus documents."""
    to_generate = []
    for doc_id in needed_doc_ids:
        pdf_path = pdf_dir / f"{doc_id}.pdf"
        if not pdf_path.exists():
            to_generate.append(doc_id)

    if not to_generate:
        print(f"  All {len(needed_doc_ids)} PDFs already exist")
        return

    print(f"  Generating {len(to_generate)} PDFs ({len(needed_doc_ids) - len(to_generate)} already exist)...")
    errors = 0
    for i, doc_id in enumerate(to_generate):
        if (i + 1) % 100 == 0 or i == 0:
            tprint(f"    PDF generation: {i+1}/{len(to_generate)}")
        text = corpus.get(doc_id, "")
        pdf_path = pdf_dir / f"{doc_id}.pdf"
        try:
            text_to_pdf(text, pdf_path)
        except Exception as e:
            errors += 1
            if errors <= 5:
                tprint(f"    WARNING: PDF generation failed for {doc_id}: {e}")
            # Write a minimal fallback PDF
            try:
                fallback_text = text[:5000] if text else "(empty)"
                fallback_text = "".join(c if ord(c) < 128 else " " for c in fallback_text)
                text_to_pdf(fallback_text, pdf_path)
            except Exception:
                tprint(f"    ERROR: Fallback PDF also failed for {doc_id}")

    print(f"  PDF generation complete. Errors: {errors}")


# ---------------------------------------------------------------------------
# Document upload with caching
# ---------------------------------------------------------------------------
def pdf_hash(path: str) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def get_or_upload_document(pdf_path: str, doc_name: str, base_url: str) -> str:
    h = pdf_hash(pdf_path)
    cache_file = DOC_CACHE_DIR / f"{h}.json"
    if cache_file.exists():
        cached = json.loads(cache_file.read_text())
        return cached["document_id"]

    tprint(f"    [{doc_name}] Uploading...")
    with open(pdf_path, "rb") as f:
        r = requests.post(
            f"{base_url}/api/v1/documents",
            headers=HEADERS,
            files={"file": f},
            timeout=300,
        )
    r.raise_for_status()
    data = r.json()
    doc_id = data.get("document_id") or data.get("id")
    cache_file.write_text(json.dumps({"document_id": doc_id, "doc_name": doc_name}))
    tprint(f"    [{doc_name}] Uploaded: {doc_id}")
    return doc_id


# ---------------------------------------------------------------------------
# Answer extraction (sync)
# ---------------------------------------------------------------------------
def extract_answer_sync(doc_id: str, question: str, base_url: str) -> dict:
    start_time = time.time()
    payload = {"document_id": doc_id, "question": question, "config": {"reasoning_effort": REASONING_EFFORT}}

    r = requests.post(
        f"{base_url}/api/v1/jobs",
        headers={**HEADERS, "Content-Type": "application/json"},
        json=payload,
        timeout=1200,
    )
    r.raise_for_status()
    data = r.json()
    elapsed = time.time() - start_time

    if not data.get("success"):
        return {
            "answer": None,
            "error": data.get("error", "Unknown error"),
            "citations": [],
            "usage": {},
            "time_seconds": elapsed,
        }

    result = data.get("result", {})
    return {
        "answer": result.get("answer", "").strip(),
        "citations": result.get("citations", []),
        "confidence": result.get("confidence", ""),
        "usage": data.get("usage", {}),
        "time_seconds": elapsed,
    }


# ---------------------------------------------------------------------------
# Answer extraction (streaming)
# ---------------------------------------------------------------------------
def extract_answer_stream(doc_id: str, question: str, base_url: str) -> dict:
    start_time = time.time()

    r = requests.post(
        f"{base_url}/api/v1/jobs/stream",
        headers={**HEADERS, "Content-Type": "application/json", "Accept": "text/event-stream"},
        json={"document_id": doc_id, "question": question, "config": {"reasoning_effort": REASONING_EFFORT}},
        stream=True,
        timeout=1200,
    )
    r.raise_for_status()

    result_data = None
    last_event = None

    for line in r.iter_lines(decode_unicode=True):
        if not line or not line.startswith("data:"):
            continue
        try:
            d = json.loads(line[5:].strip())
        except json.JSONDecodeError:
            continue

        last_event = d
        event_type = d.get("event", "")

        if event_type == "complete":
            result_data = d.get("result", {})
        elif event_type == "error":
            elapsed = time.time() - start_time
            return {
                "answer": None,
                "error": d.get("message", "Stream error"),
                "citations": [],
                "usage": {},
                "time_seconds": elapsed,
            }

    elapsed = time.time() - start_time

    if result_data is None:
        return {
            "answer": None,
            "error": f"Stream ended without complete event. Last: {json.dumps(last_event)[:200] if last_event else 'none'}",
            "citations": [],
            "usage": {},
            "time_seconds": elapsed,
        }

    if not result_data.get("success", True):
        return {
            "answer": None,
            "error": result_data.get("error", "Unknown error"),
            "citations": [],
            "usage": {},
            "time_seconds": elapsed,
        }

    inner = result_data.get("result", result_data)
    return {
        "answer": (inner.get("answer") or inner.get("text", "")).strip(),
        "citations": inner.get("citations", []),
        "confidence": inner.get("confidence", ""),
        "usage": result_data.get("usage", {}),
        "time_seconds": elapsed,
    }


# ---------------------------------------------------------------------------
# Worker
# ---------------------------------------------------------------------------
USE_SYNC = False
REASONING_EFFORT = "auto"


def process_question(i: int, total: int, qa_entry: dict, pp_doc_map: dict, base_url: str) -> dict:
    """Process a single DR-QA question against ProofPudding."""
    q_id = qa_entry["q_id"]
    doc_id = qa_entry["doc_id"]
    question = qa_entry["question"]
    expected = qa_entry["answer"]
    key_points = qa_entry.get("key_points", [])

    result_file = RESULTS_DIR / f"{q_id}.json"

    # Skip if already exists
    if result_file.exists():
        return json.loads(result_file.read_text())

    tprint(f"  [{i+1}/{total}] {q_id} | {doc_id}")
    tprint(f"    Q: {question[:100]}...")

    pp_doc_id = pp_doc_map.get(doc_id)
    if not pp_doc_id:
        tprint(f"    ERROR: No ProofPudding doc_id for {doc_id}")
        output = {
            "q_id": q_id, "doc_id": doc_id, "question": question,
            "expected_answer": expected, "key_points": key_points,
            "predicted_answer": None, "error": "Document not uploaded",
            "citations": [], "usage": {}, "time_seconds": 0,
        }
        result_file.write_text(json.dumps(output, indent=2))
        return output

    try:
        if USE_SYNC:
            result = extract_answer_sync(pp_doc_id, question, base_url)
        else:
            result = extract_answer_stream(pp_doc_id, question, base_url)

        if result.get("error"):
            tprint(f"    [{q_id}] ERROR: {result['error'][:80]}")
            output = {
                "q_id": q_id, "doc_id": doc_id, "question": question,
                "expected_answer": expected, "key_points": key_points,
                "predicted_answer": None, "error": result["error"],
                "citations": [], "usage": {}, "time_seconds": result["time_seconds"],
            }
            result_file.write_text(json.dumps(output, indent=2))
            return output

        predicted = result["answer"]
        tprint(f"    [{q_id}] OK {result['time_seconds']:.0f}s | "
               f"Citations: {len(result['citations'])} | "
               f"Answer: {predicted[:80]}...")

        output = {
            "q_id": q_id, "doc_id": doc_id, "question": question,
            "expected_answer": expected, "key_points": key_points,
            "predicted_answer": predicted,
            "citations": result["citations"],
            "confidence": result.get("confidence", ""),
            "usage": result.get("usage", {}),
            "time_seconds": result["time_seconds"],
            "error": None,
        }
        result_file.write_text(json.dumps(output, indent=2))
        return output

    except Exception as exc:
        tprint(f"    [{q_id}] EXCEPTION: {exc}")
        output = {
            "q_id": q_id, "doc_id": doc_id, "question": question,
            "expected_answer": expected, "key_points": key_points,
            "predicted_answer": None, "error": str(exc),
            "citations": [], "usage": {}, "time_seconds": 0,
        }
        result_file.write_text(json.dumps(output, indent=2))
        return output


# ---------------------------------------------------------------------------
# Aggregation — build eval_input.json for Fin-RATE evaluation script
# ---------------------------------------------------------------------------
def aggregate_results(qa_data: list):
    """Read all per-question result files and build eval_input.json."""
    eval_input = []
    found = 0
    errors = 0

    for qa_entry in qa_data:
        q_id = qa_entry["q_id"]
        result_file = RESULTS_DIR / f"{q_id}.json"
        if not result_file.exists():
            continue
        found += 1
        result = json.loads(result_file.read_text())

        if result.get("error") or not result.get("predicted_answer"):
            errors += 1
            generated = result.get("predicted_answer") or "(error: no answer)"
        else:
            generated = result["predicted_answer"]

        # Map q_id -> qid for eval script compatibility
        eval_input.append({
            "qid": q_id,
            "question": qa_entry["question"],
            "answer": qa_entry["answer"],
            "generated_answer": generated,
            "key_points": qa_entry.get("key_points", []),
            "doc_id": qa_entry.get("doc_id", ""),
            "source": qa_entry.get("source", "chunk_based"),
        })

    eval_path = BASE_DIR / "results" / "eval_input.json"
    eval_path.parent.mkdir(parents=True, exist_ok=True)
    with open(eval_path, "w") as f:
        json.dump(eval_input, f, indent=2)

    print(f"\n  Aggregated {found} results ({errors} errors) -> {eval_path}")
    return eval_input


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Run Fin-RATE DR-QA against ProofPudding")
    parser.add_argument("--limit", type=int, default=0, help="Limit number of questions (0=all)")
    parser.add_argument("--offset", type=int, default=0, help="Skip first N questions")
    parser.add_argument("--base-url", default=BASE_URL)
    parser.add_argument("--skip-existing", action="store_true", help="Skip already-processed questions")
    parser.add_argument("--workers", type=int, default=5, help="Parallel workers for queries")
    parser.add_argument("--sync", action="store_true", help="Use sync /api/v1/jobs instead of streaming")
    parser.add_argument("--reasoning", default="auto", choices=["auto", "low", "high"])
    parser.add_argument("--skip-pdf-gen", action="store_true", help="Skip PDF generation step")
    parser.add_argument("--skip-upload", action="store_true", help="Skip document upload step")
    parser.add_argument("--aggregate-only", action="store_true", help="Only aggregate existing results")
    args = parser.parse_args()

    global USE_SYNC, REASONING_EFFORT
    USE_SYNC = args.sync
    REASONING_EFFORT = args.reasoning

    # Load questions
    if not QA_FILE.exists():
        print(f"ERROR: {QA_FILE} not found")
        sys.exit(1)

    with open(QA_FILE) as f:
        qa_data = json.load(f)

    print(f"\n{'='*60}")
    print(f"  ProofPudding Fin-RATE DR-QA Benchmark")
    print(f"  Questions: {len(qa_data)} total")

    if args.aggregate_only:
        aggregate_results(qa_data)
        return

    # Load corpus
    if not CORPUS_FILE.exists():
        print(f"ERROR: {CORPUS_FILE} not found. Download from HuggingFace first.")
        sys.exit(1)

    corpus = load_corpus(CORPUS_FILE)

    # Apply offset/limit
    questions = qa_data[args.offset:]
    if args.limit:
        questions = questions[:args.limit]
    print(f"  Processing: {len(questions)} (offset={args.offset}, limit={args.limit or 'all'})")

    # Get unique doc_ids needed
    needed_doc_ids = set(q["doc_id"] for q in questions)
    print(f"  Unique documents needed: {len(needed_doc_ids)}")

    # Check corpus coverage
    missing = needed_doc_ids - set(corpus.keys())
    if missing:
        print(f"  WARNING: {len(missing)} doc_ids missing from corpus!")

    mode = "Sync" if args.sync else "Streaming"
    print(f"  API:     {args.base_url}")
    print(f"  Mode:    {mode}")
    print(f"  Workers: {args.workers}")
    print(f"  Reasoning: {args.reasoning}")

    # Health check
    try:
        h = requests.get(f"{args.base_url}/health", timeout=10).json()
        print(f"  API healthy: v{h.get('version','?')} ({h.get('environment','?')})")
    except Exception as e:
        print(f"  API health check failed: {e}")
        sys.exit(1)

    # Phase 2: Generate PDFs
    if not args.skip_pdf_gen:
        print(f"\n--- Phase 2: Generate PDFs ---")
        generate_corpus_pdfs(corpus, needed_doc_ids, CORPUS_PDF_DIR)

    # Phase 3: Upload documents
    pp_doc_map = {}  # fin-rate doc_id -> proofpudding document_id

    if not args.skip_upload:
        print(f"\n--- Phase 3: Upload Documents ---")
        upload_count = 0
        upload_errors = 0
        for i, doc_id in enumerate(sorted(needed_doc_ids)):
            if (i + 1) % 50 == 0 or i == 0:
                print(f"  Upload progress: {i+1}/{len(needed_doc_ids)}")
            pdf_path = CORPUS_PDF_DIR / f"{doc_id}.pdf"
            if not pdf_path.exists():
                tprint(f"    [{doc_id}] PDF not found, skipping")
                upload_errors += 1
                continue
            try:
                pp_id = get_or_upload_document(str(pdf_path), doc_id, args.base_url)
                pp_doc_map[doc_id] = pp_id
                upload_count += 1
            except Exception as e:
                tprint(f"    [{doc_id}] Upload failed: {e}")
                upload_errors += 1
        print(f"  Uploaded: {upload_count} | Errors: {upload_errors}")
    else:
        # Rebuild map from cache
        print(f"\n--- Phase 3: Loading upload cache ---")
        for doc_id in needed_doc_ids:
            pdf_path = CORPUS_PDF_DIR / f"{doc_id}.pdf"
            if pdf_path.exists():
                h = pdf_hash(str(pdf_path))
                cache_file = DOC_CACHE_DIR / f"{h}.json"
                if cache_file.exists():
                    cached = json.loads(cache_file.read_text())
                    pp_doc_map[doc_id] = cached["document_id"]
        print(f"  Loaded {len(pp_doc_map)} cached document mappings")

    # Phase 4: Process questions
    print(f"\n--- Phase 4: Process Questions ---")

    # Skip existing
    to_process = []
    skipped = 0
    for q in questions:
        result_file = RESULTS_DIR / f"{q['q_id']}.json"
        if args.skip_existing and result_file.exists():
            skipped += 1
            continue
        to_process.append(q)

    print(f"  To process: {len(to_process)} (skipped {skipped} existing)")
    print(f"{'='*60}\n")

    if not to_process:
        print("  Nothing to process!")
        aggregate_results(qa_data)
        return

    results = []
    start_time = time.time()

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {}
        for i, q in enumerate(to_process):
            fut = executor.submit(
                process_question, i, len(to_process), q, pp_doc_map, args.base_url
            )
            futures[fut] = q

        for fut in as_completed(futures):
            try:
                result = fut.result()
                results.append(result)
            except Exception as e:
                tprint(f"  Worker exception: {e}")

    total_time = time.time() - start_time

    # Summary
    success = [r for r in results if not r.get("error")]
    errors = [r for r in results if r.get("error")]
    times = [r.get("time_seconds", 0) for r in success]

    print(f"\n{'='*60}")
    print(f"  RESULTS")
    print(f"  Processed: {len(results)}")
    print(f"  Success: {len(success)} | Errors: {len(errors)}")
    if times:
        times.sort()
        print(f"  Response times: min={times[0]:.0f}s median={times[len(times)//2]:.0f}s "
              f"max={times[-1]:.0f}s avg={sum(times)/len(times):.0f}s")
    print(f"  Total wall time: {total_time:.0f}s ({total_time/60:.1f}m)")
    print(f"{'='*60}\n")

    # Aggregate
    aggregate_results(qa_data)


if __name__ == "__main__":
    main()
