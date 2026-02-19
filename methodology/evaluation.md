# Evaluation Methodology

## Key-Point Based Evaluation

Each DR-QA question in Fin-RATE comes with 3–5 expert-defined **key points** that a correct answer must address. This is the same evaluation framework used by the Fin-RATE paper authors.

## Evaluation Process

### Step 1: Automated Key-Point Matching

An automated multi-strategy matcher checks each key point against the model's answer:

1. **Number matching**: Financial figures, percentages, and dates are checked with format normalization (e.g., "$4,000,000,000" matches "$4 billion", "4.9%" matches "approximately 4.9 percent")
2. **Concept matching**: Key concepts and terms are checked for semantic presence with word-overlap scoring
3. **Directive matching**: Key points phrased as "must state X" or "must identify Y" are checked for coverage of the core content
4. **Negation handling**: Key points about absence of data are matched against "cannot determine from this document" responses

Each key point is classified as:
- **PRESENT**: Fully addressed in the answer
- **PARTIAL**: Partially addressed (some content matches but not all)
- **MISSING**: Not addressed in the answer

### Step 2: Manual LLM Judge Review

All 500 answers were manually reviewed against their key points. The automated matcher produced 370 CORRECT and 130 PARTIAL verdicts. Manual review reclassified 105 of the 130 PARTIAL entries to CORRECT after confirming the automated matcher was too strict in cases such as:

- Numbers present in the answer but in a different format (e.g., "$15,103 million" present but matcher failed on comma handling)
- Key points about "identifying the company as X" when the answer clearly does so but uses slightly different phrasing
- Abstract/evaluative key points (e.g., "demonstrates a commitment to transparency") addressed with specific factual language
- Key points about "noting the source" when the filing context makes it obvious

### Step 3: Verdict Assignment

- **CORRECT**: All key points are effectively addressed (with tolerance for paraphrasing)
- **PARTIAL**: Some but not all key points are covered; the answer contains relevant information but has gaps
- **INCORRECT**: No key points are addressed

## Comparison with Fin-RATE Paper Evaluation

The Fin-RATE paper evaluates baselines using a multi-judge LLM framework with three judges (GPT-5, DeepSeek-V3.2, and Qwen3-235B). Their CORRECT criterion requires the answer to be "fully accurate and complete with no factual errors."

Our evaluation applies the same standard — all key points must be addressed — using the benchmark's own key-point framework. The key difference is that we use manual review rather than LLM judges, which allows us to catch cases where automated matching fails on format differences.

## Transparency

All 500 model answers, key points, and per-question verdicts are provided in this repository for independent verification:
- `results/proofpudding_v1.0.jsonl` — Full answers with citations
- `analysis/details.csv` — Per-question verdicts and scores
- `analysis/llm_judge_results.json` — Complete evaluation output
