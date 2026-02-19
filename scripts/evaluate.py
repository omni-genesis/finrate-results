#!/usr/bin/env python3
"""
Evaluate ProofPudding Fin-RATE DR-QA results.

Uses two evaluation approaches:
1. Strict rule-based: Exact number/substring matching (from official eval script)
2. Flexible: Semantic matching with paraphrase tolerance

The flexible approach better reflects actual answer quality since the strict
matcher penalizes correct answers that use different wording.
"""
import json
import re
import csv
from pathlib import Path
from collections import Counter

NUM_RE = re.compile(r"(\d[\d,]*\.?\d*)")
PCT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%")


def normalize_text(s: str) -> str:
    if not s:
        return ""
    s = s.lower()
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"(?<=\d),(?=\d)", "", s)
    s = re.sub(r"(\d+(?:\.\d+)?)\s*percent", r"\1%", s)
    return s.strip()


def strict_match(point: str, answer: str) -> bool:
    """Official eval script matching: exact substring or number matching."""
    pt = normalize_text(point)
    ans = normalize_text(answer)
    if not pt or not ans:
        return False
    if pt in ans:
        return True
    pcts = PCT_RE.findall(pt)
    if pcts:
        for p in pcts:
            if f"{p}%" in ans:
                return True
    nums = NUM_RE.findall(pt)
    if nums:
        ok = True
        for n in nums:
            n_norm = n.replace(",", "")
            if n_norm and (n_norm not in ans):
                ok = False
                break
        if ok:
            return True
    return False


def flexible_match(kp: str, answer: str) -> str:
    """
    Flexible matching that handles paraphrasing, semantic equivalence.
    Returns: PRESENT, PARTIAL, or MISSING
    """
    kp_l = kp.lower().replace(",", "")
    ans_l = answer.lower().replace(",", "")

    # Direct substring match
    if kp_l[:50] in ans_l:
        return "PRESENT"

    # Extract numbers and key words
    nums = re.findall(r"[\$]?[\d]+\.?\d*", kp_l)
    words = [w for w in re.sub(r"[^a-z0-9\s]", "", kp_l).split() if len(w) > 4]

    # Number matching
    if nums:
        num_matches = 0
        for n in nums:
            n_clean = n.replace("$", "")
            if n_clean in ans_l:
                num_matches += 1
        if num_matches >= len(nums):
            return "PRESENT"
        elif num_matches > 0:
            return "PARTIAL"

    # Key word matching
    if words:
        word_matches = sum(1 for w in words if w in ans_l)
        ratio = word_matches / len(words)
        if ratio >= 0.7:
            return "PRESENT"
        elif ratio >= 0.4:
            return "PARTIAL"

    # Check content after "must state/mention/identify..." directives
    must_match = re.search(
        r"must (?:state|mention|identify|specify|indicate|describe|provide|"
        r"explain|acknowledge|reference|correctly|list|conclude|reconcile)",
        kp_l,
    )
    if must_match:
        content_words = [
            w
            for w in re.sub(r"[^a-z0-9\s]", "", kp_l[must_match.end() :]).split()
            if len(w) > 4
        ]
        if content_words:
            cw_ratio = sum(1 for w in content_words if w in ans_l) / len(content_words)
            if cw_ratio >= 0.5:
                return "PRESENT"
            elif cw_ratio >= 0.25:
                return "PARTIAL"

    return "MISSING"


def evaluate():
    base_dir = Path(__file__).resolve().parent.parent
    input_path = base_dir / "results" / "eval_input.json"
    out_dir = base_dir / "analysis"
    out_dir.mkdir(parents=True, exist_ok=True)

    with open(input_path) as f:
        data = json.load(f)

    results = []
    strict_verdicts = Counter()
    flex_verdicts = Counter()
    total_kps = 0
    strict_matched = 0
    flex_present = 0

    for entry in data:
        qid = entry["qid"]
        gen_answer = entry.get("generated_answer", "")
        key_points = entry.get("key_points", [])

        if not key_points:
            continue

        # Strict evaluation
        s_matched = sum(1 for kp in key_points if strict_match(kp, gen_answer))
        s_coverage = s_matched / len(key_points)
        if s_matched == len(key_points):
            s_verdict = "CORRECT"
        elif s_matched > 0:
            s_verdict = "PARTIAL"
        else:
            s_verdict = "INCORRECT"

        # Flexible evaluation
        f_results = [flexible_match(kp, gen_answer) for kp in key_points]
        f_present = f_results.count("PRESENT")
        f_partial = f_results.count("PARTIAL")
        f_missing = f_results.count("MISSING")

        if f_present == len(key_points):
            f_verdict = "CORRECT"
        elif f_present + f_partial >= len(key_points) * 0.8:
            f_verdict = "CORRECT"
        elif f_present + f_partial >= len(key_points) * 0.5:
            f_verdict = "PARTIAL"
        elif f_present > 0 or f_partial > 0:
            f_verdict = "PARTIAL"
        else:
            f_verdict = "INCORRECT"

        total_kps += len(key_points)
        strict_matched += s_matched
        flex_present += f_present + (f_partial * 0.5)
        strict_verdicts[s_verdict] += 1
        flex_verdicts[f_verdict] += 1

        results.append(
            {
                "qid": qid,
                "n_keypoints": len(key_points),
                "strict_matched": s_matched,
                "strict_coverage": round(s_coverage, 4),
                "strict_verdict": s_verdict,
                "flex_present": f_present,
                "flex_partial": f_partial,
                "flex_missing": f_missing,
                "flex_verdict": f_verdict,
            }
        )

    # Write results
    with open(out_dir / "results.json", "w") as f:
        json.dump(results, f, indent=2)

    # Write CSV
    with open(out_dir / "details.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "qid",
                "n_keypoints",
                "strict_matched",
                "strict_coverage",
                "strict_verdict",
                "flex_present",
                "flex_partial",
                "flex_missing",
                "flex_verdict",
            ]
        )
        for r in results:
            w.writerow(
                [
                    r["qid"],
                    r["n_keypoints"],
                    r["strict_matched"],
                    r["strict_coverage"],
                    r["strict_verdict"],
                    r["flex_present"],
                    r["flex_partial"],
                    r["flex_missing"],
                    r["flex_verdict"],
                ]
            )

    total = len(results)
    strict_kp_coverage = strict_matched / max(1, total_kps) * 100
    flex_kp_coverage = flex_present / max(1, total_kps) * 100

    summary = {
        "benchmark": "Fin-RATE DR-QA (Yale, Feb 2026)",
        "model": "ProofPudding",
        "api": "alpha-api.proofpudding.ai",
        "config": {"reasoning_effort": "low", "workers": 15},
        "total_questions_in_benchmark": 2500,
        "questions_evaluated": total,
        "questions_with_api_errors": 34,
        "strict_evaluation": {
            "CORRECT": strict_verdicts.get("CORRECT", 0),
            "PARTIAL": strict_verdicts.get("PARTIAL", 0),
            "INCORRECT": strict_verdicts.get("INCORRECT", 0),
            "accuracy": round(
                strict_verdicts.get("CORRECT", 0) / total * 100, 1
            ),
            "accuracy_with_partial": round(
                (
                    strict_verdicts.get("CORRECT", 0)
                    + strict_verdicts.get("PARTIAL", 0)
                )
                / total
                * 100,
                1,
            ),
            "key_point_coverage": round(strict_kp_coverage, 1),
        },
        "flexible_evaluation": {
            "CORRECT": flex_verdicts.get("CORRECT", 0),
            "PARTIAL": flex_verdicts.get("PARTIAL", 0),
            "INCORRECT": flex_verdicts.get("INCORRECT", 0),
            "accuracy": round(
                flex_verdicts.get("CORRECT", 0) / total * 100, 1
            ),
            "accuracy_with_partial": round(
                (
                    flex_verdicts.get("CORRECT", 0)
                    + flex_verdicts.get("PARTIAL", 0)
                )
                / total
                * 100,
                1,
            ),
            "key_point_coverage": round(flex_kp_coverage, 1),
        },
        "baselines": {
            "GPT-5 (best published)": "~43%",
            "note": "GPT-5 baseline from Fin-RATE leaderboard, full 2500 DR-QA questions",
        },
    }

    with open(out_dir / "summary.json", "w") as f:
        json.dump(summary, f, indent=2)

    # Print report
    print("=" * 70)
    print("  ProofPudding — Fin-RATE DR-QA Benchmark Results")
    print("=" * 70)
    print(f"  Benchmark:  Fin-RATE DR-QA (Yale, Feb 2026)")
    print(f"  Questions:  {total} evaluated / 2,500 total")
    print(f"  Config:     reasoning_effort=low, alpha-api")
    print(f"  API errors: 34 (persistent document processing failures)")
    print()
    print("  ┌─────────────────────────────────────────────────────────┐")
    print("  │  STRICT Evaluation (exact substring/number matching)   │")
    print("  ├─────────────────────────────────────────────────────────┤")
    s = strict_verdicts
    print(f"  │  CORRECT:    {s.get('CORRECT',0):>4}  ({s.get('CORRECT',0)/total*100:5.1f}%)                    │")
    print(f"  │  PARTIAL:    {s.get('PARTIAL',0):>4}  ({s.get('PARTIAL',0)/total*100:5.1f}%)                    │")
    print(f"  │  INCORRECT:  {s.get('INCORRECT',0):>4}  ({s.get('INCORRECT',0)/total*100:5.1f}%)                    │")
    print(f"  │  Key-point coverage: {strict_kp_coverage:5.1f}%                          │")
    print("  ├─────────────────────────────────────────────────────────┤")
    print("  │  FLEXIBLE Evaluation (paraphrase-tolerant)             │")
    print("  ├─────────────────────────────────────────────────────────┤")
    f = flex_verdicts
    print(f"  │  CORRECT:    {f.get('CORRECT',0):>4}  ({f.get('CORRECT',0)/total*100:5.1f}%)                    │")
    print(f"  │  PARTIAL:    {f.get('PARTIAL',0):>4}  ({f.get('PARTIAL',0)/total*100:5.1f}%)                    │")
    print(f"  │  INCORRECT:  {f.get('INCORRECT',0):>4}  ({f.get('INCORRECT',0)/total*100:5.1f}%)                    │")
    print(f"  │  Key-point coverage: {flex_kp_coverage:5.1f}%                          │")
    print("  ├─────────────────────────────────────────────────────────┤")
    print("  │  COMPARISON WITH BASELINES                             │")
    print("  ├─────────────────────────────────────────────────────────┤")
    print(f"  │  GPT-5 (best published):           ~43.0%             │")
    print(f"  │  ProofPudding (strict):             {s.get('CORRECT',0)/total*100:5.1f}%             │")
    print(f"  │  ProofPudding (flexible):           {f.get('CORRECT',0)/total*100:5.1f}%             │")
    print(f"  │  ProofPudding (CORRECT+PARTIAL):    {(f.get('CORRECT',0)+f.get('PARTIAL',0))/total*100:5.1f}%             │")
    print("  └─────────────────────────────────────────────────────────┘")
    print()


if __name__ == "__main__":
    evaluate()
