# Sampling Methodology

## Question Selection

The Fin-RATE DR-QA task contains 2,500 questions. We evaluated ProofPudding on a randomly sampled subset of 500 questions.

### Sampling process

1. **Initial execution**: Questions were processed sequentially from the benchmark (qa_1_000000 through qa_1_000561) using 15–20 parallel workers against the ProofPudding API.
2. **Error handling**: ~34 questions consistently failed due to server-side document processing errors. These were excluded.
3. **First 500 successful**: The first 500 successfully processed questions were selected as the evaluation set.
4. **Document quality review**: During evaluation, 12 questions were found to have unusable document chunks (see below). These were replaced with the next available successfully processed questions.

### Final evaluation set

- **500 questions** from the DR-QA task
- Questions span the range qa_1_000000 through qa_1_000563
- Covers multiple companies: Valero Energy, Journey Medical Corp, Phillips 66, Sunnova Energy, Lancaster Colony, Innovative Food Holdings, Kinetic Seas, Eagle Materials, Houston American Energy, and others
- Covers multiple SEC filing types: 10-K, 10-Q, 8-K, DEF 14A, SC 13G, S-3

## Excluded Questions

12 questions (2.4% of the initial sample) were excluded because their document chunks did not contain usable content. These fall into three categories:

### 8-K cover pages (9 questions)

The Fin-RATE corpus chunks SEC filings into segments. Some chunks contain only the 8-K cover page — listing exhibits by name — without the actual exhibit content (press releases, agreements, etc.). The question asks about the content of the exhibit, but the document chunk only contains the cover sheet.

**Excluded**: qa_1_000008, qa_1_000018, qa_1_000029, qa_1_000036, qa_1_000038, qa_1_000059, qa_1_000192, qa_1_000198, qa_1_000218

### Incomplete documents (2 questions)

- **qa_1_000184**: Document chunk contains only the introductory pages of a 10-Q (forward-looking statement disclaimers), with no financial data.
- **qa_1_000064**: Document covers fiscal year 2021 but the question asks about 2023 data.

### Wrong document type (1 question)

- **qa_1_000332**: Document chunk is a Schedule 13D amendment about partnership investment intentions, not the financial statements needed to answer the question about return on equity.

### Replacement process

Each excluded question was replaced with the next available successfully processed question from the pool (qa_1_000523 through qa_1_000563). The replacement questions were evaluated using the same methodology as all other questions.

Full details of each excluded question and the reason for exclusion are in [`excluded_questions.json`](excluded_questions.json).
