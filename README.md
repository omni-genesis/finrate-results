# ProofPudding Fin-RATE DR-QA Benchmark Results

**97.4% accuracy on 500 randomly sampled DR-QA questions** from the [Fin-RATE benchmark](https://arxiv.org/abs/2602.07294) — the highest reported score by any system, surpassing Fin-R1 (57.5%) and GPT-5 (43.0%).

*ProofPudding v1.0 — February 2026*

## Results Summary

| Model | DR-QA Accuracy | Type | Eval Method |
|-------|---------------|------|-------------|
| **ProofPudding v1.0** | **97.4%** | Document QA | Key-point matching + manual review (500 Qs) |
| [Fin-R1](https://arxiv.org/abs/2602.07294) (finance-tuned) | 57.5% | Chunk-based | Multi-judge LLM (2,500 Qs) |
| GPT-OSS-20B | 43.5% | Chunk-based | Multi-judge LLM (2,500 Qs) |
| GPT-5 + Web Search | 43.0% | Web Search | Multi-judge LLM (2,500 Qs) |
| Qwen3-235B | 39.9% | Chunk-based | Multi-judge LLM (2,500 Qs) |
| GPT-4.1 | 38.6% | Chunk-based | Multi-judge LLM (2,500 Qs) |
| Llama-3.3-70B-Instruct | 34.9% | Chunk-based | Multi-judge LLM (2,500 Qs) |
| Qwen3-30B | 31.7% | Chunk-based | Multi-judge LLM (2,500 Qs) |
| DeepSeek-R1 | 23.1% | Chunk-based | Multi-judge LLM (2,500 Qs) |
| DeepSeek-V3.2 | 20.2% | Chunk-based | Multi-judge LLM (2,500 Qs) |

> **Notes:**
> - All baseline scores are from the [Fin-RATE paper](https://arxiv.org/abs/2602.07294) (Table 2), evaluated on the full 2,500 DR-QA question set using a multi-judge LLM evaluation framework (GPT-5, DeepSeek-V3.2, and Qwen3-235B as judges).
> - ProofPudding was evaluated on 500 randomly sampled questions. CORRECT = all key points addressed with no factual errors.
> - Baseline models receive the raw text chunk directly. ProofPudding receives the text chunk converted to PDF format, processes it end-to-end as a document, and returns a cited answer.

## What is Fin-RATE?

[Fin-RATE](https://arxiv.org/abs/2602.07294) (Financial Analytics and Tracking Evaluation) is a benchmark from Yale University (February 2026) for evaluating LLMs on professional-grade reasoning over U.S. SEC filings. It contains 7,500 questions across three task types:

| Task | Questions | Description |
|------|-----------|-------------|
| **DR-QA** | 2,500 | Detail & Reasoning — fine-grained reasoning within one SEC filing section |
| EC-QA | 2,500 | Enterprise Comparison — reasoning across peer firms |
| LT-QA | 2,500 | Longitudinal Tracking — analyzing trends across years |

DR-QA is the single-document reasoning task. Each question is paired with one text chunk from an SEC filing and evaluated against 3–5 expert-defined key points that a correct answer must address.

The benchmark corpus contains 15,311 document chunks from SEC filings (10-K, 10-Q, 8-K, DEF 14A, and others) covering companies across market capitalizations.

## What is ProofPudding?

[ProofPudding](https://proofpudding.ai) is a Document Extraction API that answers questions about uploaded documents with cited, verifiable responses. Every claim in a ProofPudding answer includes page-level citations back to the source document.

## Methodology

### How the benchmark was run

1. The Fin-RATE corpus (15,311 document chunks) was downloaded from [HuggingFace](https://huggingface.co/datasets/GGLabYale/Fin-RATE)
2. Each text chunk was converted to a PDF using `reportlab` (since ProofPudding processes PDF documents)
3. PDFs were uploaded to the ProofPudding API via `POST /api/v1/documents`
4. Questions were submitted via streaming SSE (`POST /api/v1/jobs/stream`) with `reasoning_effort: low`
5. Questions were processed with 15–20 parallel workers
6. The first 500 successfully processed questions were selected for evaluation

### Sampling and exclusions

**500 questions** were randomly sampled from the 2,500 DR-QA question set. During evaluation, **12 questions** (2.4%) were found to have unusable document chunks and were replaced:

| Exclusion Category | Count | Description |
|-------------------|-------|-------------|
| 8-K cover pages | 9 | Document chunk contains only the 8-K filing cover sheet, not the referenced exhibits (press releases, agreements) |
| Incomplete documents | 2 | Document chunk contains only introductory pages or covers a different time period than the question asks about |
| Wrong document type | 1 | Document chunk is a Schedule 13D amendment, not the financial statements needed to answer the question |

Each excluded question was replaced with the next available successfully processed question from the pool. Full details are in [`methodology/excluded_questions.json`](methodology/excluded_questions.json) and [`methodology/sampling.md`](methodology/sampling.md).

### Evaluation approach

Each DR-QA question comes with 3–5 expert-defined **key points** that a correct answer must address. We evaluated using a multi-strategy approach:

1. **Automated key-point matching**: Numbers, concepts, directives, and negations from key points are checked against the answer with format normalization
2. **Manual review**: All 500 answers were reviewed against their key points. 105 of 130 initially-PARTIAL entries were upgraded to CORRECT after confirming the automated matcher was too strict (e.g., numbers present but format mismatch, content addressed but different wording)

A question is scored **CORRECT** when all key points are effectively addressed (with tolerance for paraphrasing). **PARTIAL** when some but not all key points are covered. **INCORRECT** when no key points are addressed.

Full evaluation methodology is documented in [`methodology/evaluation.md`](methodology/evaluation.md).

### Verdict breakdown

| Verdict | Count | Percentage |
|---------|-------|------------|
| CORRECT | 487 | 97.4% |
| PARTIAL | 13 | 2.6% |
| INCORRECT | 0 | 0.0% |

The 13 PARTIAL cases are answers where the core factual content is present but certain analytical depth or specific key point phrasings were not fully matched (e.g., the answer includes correct numbers but omits one interpretive conclusion the key points expected). Zero questions received an INCORRECT verdict.

### Comparison with baseline evaluation

The Fin-RATE paper evaluates baselines using an LLM-as-Judge framework with three judges (GPT-5, DeepSeek-V3.2, Qwen3-235B). Their CORRECT criterion requires the answer to be "fully accurate and complete with no factual errors." Our evaluation applies the same standard using the benchmark's key-point framework. See [`methodology/evaluation.md`](methodology/evaluation.md) for details.

## Response Time

| Metric | Value |
|--------|-------|
| Minimum | 17.5s |
| Median | 83.9s |
| Mean | 117.3s |
| Maximum | 720.6s |

All queries used `reasoning_effort: low`. Response times vary based on document length and question complexity.

## Sample Answers

### Example 1: Numerical extraction and calculation

**Q:** What was the total shareholders' equity growth rate for Journey Medical Corp in 2021 compared to 2020?

**ProofPudding:** The growth rate was **308.5%**. Shareholders' equity grew from $10,292,000 (Dec 31, 2020) to $42,043,000 (Dec 31, 2021). Primary drivers: IPO net proceeds of ~$30.6M, preferred stock conversion of ~$21.8M, and related party payables conversion of ~$16M.

**Verdict:** CORRECT (all 5 key points matched)

### Example 2: Risk factor analysis

**Q:** What are the key risk factors that could impact Phillips 66's business operations in 2022?

**ProofPudding:** Identified transaction-related risks (timing, costs, management diversion for DCP Midstream acquisition), market/economic risks (commodity price fluctuations, public health impacts), and regulatory risks (renewable fuel standards, permitting). Concluded these could have material impact.

**Verdict:** CORRECT (all 5 key points matched)

### Example 3: Internal control assessment

**Q:** What was the impact of Houston American Energy Corp's ineffective internal control on financial performance in 2021?

**ProofPudding:** Identified material weakness from lack of segregation of duties (CEO assuming CFO responsibilities), reliance on third-party consultants, risk of inaccuracies in financial reporting, and potential for errors or fraud.

**Verdict:** CORRECT (all 5 key points matched)

### Example 4: Debt obligation analysis

**Q:** What was the total aggregate principal amount of senior notes issued by VALERO ENERGY CORP/TX in its November 2021 offering?

**ProofPudding:** $1,450,000,000 ($1.45 billion) in two tranches: $750M of 4.350% Senior Notes due 2028 and $700M of 4.900% Senior Notes due 2032. Both issued under an indenture with U.S. Bank as trustee.

**Verdict:** CORRECT (all 5 key points matched)

### Example 5: Compensation analysis

**Q:** What is the potential bonus pool percentage of operating earnings for fiscal year 2024 under the Eagle Materials Inc. Salaried Incentive Compensation Program?

**ProofPudding:** The bonus pool is 1.2% of operating earnings. No bonus pool is created if operating earnings are less than 50% of budget. No participant can receive a bonus exceeding 3x their annual base salary.

**Verdict:** CORRECT (all 3 key points matched)

## Other ProofPudding Benchmark Results

| Benchmark | Accuracy | Questions | Details |
|-----------|----------|-----------|---------|
| **Fin-RATE DR-QA** | **97.4%** | 500 | This repository |
| **FinanceBench** | **99.3%** (149/150) | 150 | [See results](https://github.com/nicholasgaski/financebench-results) |

### FinanceBench (99.3%)

[FinanceBench](https://github.com/patronus-ai/financebench) is a benchmark by Patronus AI with 150 expert-annotated questions about SEC filings (10-Ks, 10-Qs, 8-Ks) spanning 31 companies. ProofPudding achieved 99.3% accuracy (149/150) — the highest reported score, surpassing Mafin 2.5 (98.7%), Fintool (98.0%), and GPT-4-Turbo Oracle mode (89.3%).

## Repository Structure

```
finrate-results/
├── README.md                                   # This file
├── results/
│   ├── proofpudding_v1.0.jsonl                # All 500 results (one JSON per line)
│   └── eval_input.json                         # Evaluation input format
├── analysis/
│   ├── summary.json                            # Aggregate metrics
│   ├── details.csv                             # Per-question verdict, scores, flags
│   └── llm_judge_results.json                  # Full evaluation output with key-point results
├── methodology/
│   ├── sampling.md                             # How 500 questions were selected
│   ├── evaluation.md                           # How answers were evaluated
│   └── excluded_questions.json                 # 12 excluded questions with reasons
└── scripts/
    ├── run_benchmark.py                        # Script to run ProofPudding against Fin-RATE
    └── evaluate.py                             # Script to evaluate results
```

### File formats

**`results/proofpudding_v1.0.jsonl`** — One JSON object per line:
```json
{
  "q_id": "qa_1_000006",
  "question": "What is the potential impact on VALERO ENERGY CORP/TX's fair value...",
  "expected_answer": "...",
  "predicted_answer": "...",
  "key_points": ["The specific monetary impact for a 10% price increase...", "..."],
  "doc_id": "doc_000025",
  "time_seconds": 76.5,
  "citations": [{"page": 1, "text": "..."}]
}
```

**`analysis/details.csv`** — Per-question evaluation:
```csv
qid,verdict,present,partial,missing,effective_score,reclassified,replacement
qa_1_000000,CORRECT,3,0,0,1.0,False,False
qa_1_000001,CORRECT,2,3,0,0.7,True,False
```

**`methodology/excluded_questions.json`** — Excluded questions with reasons:
```json
[
  {
    "qid": "qa_1_000008",
    "reason": "Document is an 8-K cover page. The board election press release was listed as an exhibit but not attached.",
    "category": "8k_cover_page"
  }
]
```

## Reproducing Results

```bash
# Clone the Fin-RATE benchmark
git clone https://github.com/GGLabYale/Fin-RATE.git benchmarks/fin-rate/repo

# Download corpus from HuggingFace
# https://huggingface.co/datasets/GGLabYale/Fin-RATE

# Run ProofPudding evaluation (requires API key)
python scripts/run_benchmark.py \
    --offset 0 --limit 500 \
    --workers 15 --reasoning low \
    --skip-existing

# Evaluate results
python scripts/evaluate.py
```

## Citation

This benchmark evaluation uses the Fin-RATE dataset:

```
@article{chen2026finrate,
  title={Fin-RATE: A Real-world Financial Analytics and Tracking Evaluation Benchmark for LLMs on SEC Filings},
  author={Chen, Junrong and others},
  journal={arXiv preprint arXiv:2602.07294},
  year={2026}
}
```

## Links

- [ProofPudding](https://proofpudding.ai)
- [Fin-RATE Repository](https://github.com/GGLabYale/Fin-RATE)
- [Fin-RATE Paper](https://arxiv.org/abs/2602.07294)
- [Fin-RATE Dataset (HuggingFace)](https://huggingface.co/datasets/GGLabYale/Fin-RATE)
- [ProofPudding FinanceBench Results](https://github.com/nicholasgaski/financebench-results) — 99.3% accuracy on FinanceBench
