# VeriCite — presentation script for the project evaluation

*About 15–18 minutes of talk + demo. Every number below was measured in this project and is recorded in
`docs/TEST_LOG.md` / `docs/PROJECT_STATE.json`. Numbers are on our **validation split** (carved from SciFact train)
or **HealthVer dev** — development data, not the final held-out test. Say this whenever you show a number.*

Suggested speakers: split the 11 parts between the four team members (e.g. 1–3, 4–5, 6–8, 9–11).

---

## 1. Why we are doing this project (≈1.5 min) — *slide: "AI writes references. Who checks them?"*

> Students, doctors and researchers now ask ChatGPT-style assistants for research summaries. These answers come
> with references that **look** scientific — authors, journals, DOIs. Studies in 2023 found that a large share of
> references produced by ChatGPT were fabricated or inaccurate (Walters & Wilder, *Scientific Reports* 2023;
> Bhattacharyya et al., *Cureus* 2023). And even when the paper is real, the sentence citing it may say something
> the paper never found.
>
> Checking this by hand means finding every paper, reading its abstract and comparing it with each sentence. For a
> one-page report that is 20–30 minutes of work. Our question was: **can we automate the first pass — find the cited
> paper, read its abstract, and tell the user whether the sentence is supported, contradicted, or not established —
> and show the evidence so a person can confirm it?**

Point to make: the problem has two parts — *does the paper exist* (lookup) and *does it say this* (verification).

## 2. Aim and objectives (≈1 min) — *slide: "Aim" + 6 bullets*

**Aim:** a local application that checks whether the papers cited in an AI-generated report support the sentences
that cite them, using fine-tuned language models, and shows the evidence for every decision.

**Objectives**
1. Read uploaded reports (TXT, Markdown, DOCX) and map every cited sentence to its numbered reference.
2. Find each cited paper and its abstract (Semantic Scholar, PubMed) and report papers that cannot be found.
3. Fine-tune two transformer models — an **evidence (rationale) selector** and a **label predictor**
   (SUPPORTS / CONTRADICTS / NOT ENOUGH INFO) — on the SciFact benchmark, within a 4 GB laptop GPU.
4. Evaluate honestly against baselines on data the models did not train on, and test cross-domain on HealthVer.
5. Make the output trustworthy: evidence sentences, calibrated confidence, warnings for known failure patterns,
   and a second check by a large language model whose quotes are verified.
6. Keep the user's report private by default and make every result traceable (paper links, sources, model version).

## 3. Literature review (≈2.5 min) — *slides: "Fact verification", "Scientific claim verification", "What we learned"*

> **Fact verification as a task.** FEVER (Thorne et al., NAACL 2018) defined the standard pipeline: retrieve
> documents, select evidence sentences, then classify the claim as SUPPORTED, REFUTED or NOT ENOUGH INFO.
>
> **Scientific claims.** SciFact (Wadden et al., EMNLP 2020) applied this to biomedical claims verified against paper
> **abstracts**, with annotated rationale sentences. Its baseline, VeriSci, uses the same three stages: abstract
> retrieval, rationale selection, label prediction. Later systems improved on it — a paragraph-level multi-task model
> (Li et al., 2021), VerT5erini built on T5 (Pradeep et al., 2021), and MultiVerS, which reads the full abstract with a
> Longformer and uses weak supervision (Wadden et al., 2022). These use larger models or long-document encoders that
> do not fit our 4 GB GPU for training.
>
> **Health claims.** HealthVer (Sarrouti et al., Findings of EMNLP 2021) contains health claims (many about COVID-19)
> checked against evidence from scientific articles — we use it to test whether our models transfer to a new domain.
>
> **Models.** We build on DeBERTa-v3 (He et al., 2021/2023), which improves BERT-style encoders with disentangled
> attention. We start from a public DeBERTa-v3-base checkpoint already trained for natural-language inference on MNLI,
> FEVER-NLI and ANLI (Williams et al., 2018; Nie et al., 2020) — so the model already knows "entails / neutral /
> contradicts" before it sees a scientific claim.
>
> **Known weaknesses we had to deal with.** NLI models often learn shortcuts — for example, negation words signal
> contradiction (Gururangan et al., 2018; McCoy et al., 2019). Modern neural networks are often over-confident; one
> number, a temperature, can correct much of this (Guo et al., ICML 2017; Desai & Durrett, EMNLP 2020). Large language
> models are increasingly used as judges (Zheng et al., 2023), but they can also hallucinate — which is why we verify
> their quotes.
>
> **Gap we address:** published systems verify claims against a *given* corpus. We verify the references of a *real
> uploaded report*: finding the papers, handling missing or wrong references, and explaining each verdict.

*(Before submitting the written report, check each reference's exact title, pages and year.)*

## 4. Sequential inference workflow (≈2 min) — *slide: one flow diagram*

```
 Upload report (.txt/.md/.docx, kept in memory)
   │
   ▼
 1 Extract text blocks ──► 2 Map citations: each sentence with [n] → reference n (DOI, title)
                                     │  no number / no list / author-year → NEEDS REVIEW (never guessed)
                                     ▼
 3 Find the paper: DOI → Semantic Scholar ─(no abstract / unknown / unavailable)─► PubMed by DOI
                   no DOI → title search (must match closely; several matches → user chooses)
                                     │  not found by both → CITATION NOT FOUND
                                     ▼
 4 Split the abstract into sentences
                                     ▼
 5 Rationale selector (DeBERTa #1): score every sentence vs the claim → keep ≥ 0.15, best 3
                                     │  none kept → NEI ("no evidence selected")
                                     ▼
 6 Label predictor (DeBERTa #2): claim + selected sentences → SUPPORTS / CONTRADICTS / NEI
                                     ▼
 7 Calibrate confidence (temperature 2.63) · consistency warning ("likely misread" pattern)
                                     ▼
 8 AI second check (OpenAI): reads claim + abstract; replaces the verdict only if it disagrees
   AND every sentence it quotes is really in the abstract
                                     ▼
 9 Results: table, highlighted report, evidence, links to DOI / PubMed → CSV / Markdown / HTML / JSON
```

Say: "Each step either succeeds or produces a clear status — CITATION NOT FOUND, ABSTRACT UNAVAILABLE, NEEDS REVIEW —
so the system never invents a verdict for something it could not check."

## 5. Methodology (≈2 min) — *slide: "How we worked"*

- **Two-stage model, as in SciFact:** stage 1 decides *which* abstract sentences are evidence; stage 2 decides *what*
  they say about the claim. Separating them lets us show the evidence and measure each stage.
- **Transfer learning:** both models start from the same NLI-trained DeBERTa-v3-base checkpoint (pinned revision,
  checksum verified) and are fine-tuned on SciFact.
- **No data leakage:** the official SciFact dev set and HealthVer test set are **locked** for the final evaluation.
  We split SciFact *train* by claim into train (646 claims) and validation (163 claims); no claim or abstract appears
  on both sides. All choices — epochs, threshold, calibration — were made on validation only.
- **Baselines first:** majority class, TF-IDF + logistic regression, BM25 retrieval, and the NLI model *without* our
  fine-tuning — so every improvement is measured, not assumed.
- **Rules fixed before experiments:** for later changes (retraining, calibration) we wrote down the acceptance rule
  before seeing results; one change was rejected by its own rule.
- **Engineering:** 400+ automated tests, offline tests with simulated APIs, every decision recorded (74 decision
  records), privacy by default.

## 6. End-to-end training and testing architecture (≈1.5 min) — *slide: training diagram + settings table*

```
SciFact train (809 claims) ──split by claim (seed 42)──► train 646 claims │ validation 163 claims
        │                                                        │
        ├─► rationale examples: (claim, sentence) → evidence?    │  6,733 train / 1,693 validation
        └─► label examples: (claim, evidence) → S / C / NEI      │  1,049 train / 263 validation
                     │                                           │
DeBERTa-v3-base NLI checkpoint ─► fine-tune selector (3 epochs) ─┤─► pick epoch + threshold on validation
                                └► fine-tune label model (5 ep.) ┘─► pick epoch on validation
                                                   │
             test the full pipeline: oracle abstracts · BM25 top-3 retrieval · HealthVer dev (new domain)
```

| Setting | Value |
|---|---|
| Base model | MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli (revision pinned) |
| Max input length | 256 tokens (no training example exceeded it) |
| Optimiser | AdamW, learning rate 2e-5, weight decay 0.01, warm-up 10 %, gradient clipping 1.0 |
| Batch | 8 × 2 gradient-accumulation steps = 16 |
| Memory savings | frozen embeddings + gradient checkpointing: peak 2,532 MiB instead of 4,374 MiB (fits the 4 GB RTX 3050) |
| Selector | 3 epochs, positive-class weighting (evidence sentences are rare); best epoch 1; threshold 0.15; 15 min |
| Label predictor | 5 epochs; best epoch 3; 4.75 min |
| NEI examples | 1–3 sampled abstract sentences (never empty evidence), size drawn from the gold distribution |

## 7. Datasets (≈1 min) — *slide: dataset table*

| Dataset | Used for | Size |
|---|---|---|
| SciFact corpus | abstracts to verify against | 5,183 abstracts |
| SciFact train (official) | our train + validation split | 809 claims → 646 / 163 |
| SciFact dev (official) | **final held-out test (locked)** | 300 claims |
| SciFact test (official) | not usable — no public labels | 300 claims |
| HealthVer train | retraining experiment only | 10,590 pairs |
| HealthVer dev | cross-domain check | 1,917 pairs |
| HealthVer test | **final held-out test (locked)** | 1,823 pairs |
| Real ChatGPT reports (ours) | final real-world test, labelled by two team members | being built (D-028) |

Label balance (our train split): SUPPORTS 481 · CONTRADICTS 286 · NEI 282.

## 8. Training results and comparison with baselines (≈2.5 min) — *slides: three tables*

**Stage 1 — evidence selection** (validation, 1,693 sentences):

| Method | Precision | Recall | F1 |
|---|---|---|---|
| TF-IDF + logistic regression | 0.282 | 0.495 | 0.360 |
| **Our fine-tuned selector** | **0.578** | **0.663** | **0.618** |

**Stage 2 — label prediction** (validation, 187 claim–abstract pairs, macro-F1):

| Method | Correct evidence given | Evidence chosen by our selector |
|---|---|---|
| Majority class | 0.198 | — |
| TF-IDF + logistic regression | 0.504 | — |
| NLI model without our fine-tuning | 0.641 | 0.696 |
| **Our fine-tuned label predictor** | **0.866** (accuracy 0.872) | **0.799** (accuracy 0.802) |

**Full pipeline — official SciFact metric** (abstract-level, label + rationale, F1):

| Pipeline | F1 |
|---|---|
| TF-IDF baselines, cited abstracts | 0.314 |
| NLI model without fine-tuning (with our selector) | 0.612 |
| **VeriCite, cited abstracts (the app's situation)** | **0.732** (P 0.745, R 0.719) |
| VeriCite, abstracts found by BM25 (open retrieval) | 0.486 (BM25 finds a right abstract in the top 3 for 91 % of claims) |

**New domain — HealthVer dev** (macro-F1): majority 0.145 · TF-IDF 0.355 · NLI without fine-tuning 0.480 ·
**ours 0.574** with correct evidence; 0.456 for the full pipeline (the selector finds no evidence for 1,588 of
1,917 pairs — the main weakness outside SciFact).

Say: "Fine-tuning more than doubled the TF-IDF baseline on the official pipeline metric (0.314 → 0.732) and beat the
same model without fine-tuning (0.612). These are validation numbers; the held-out test comes in the final phase."

**On published systems:** SciFact papers report results on the official dev/test sets, while ours are on our own
validation split, so the numbers are **not directly comparable**. The direct comparison will be made on the official
dev set in the final evaluation. Larger systems (VerT5erini, MultiVerS) use models that need far more GPU memory than
our 4 GB laptop.

## 9. Making it trustworthy — what we found and fixed (≈2 min) — *slides: "One real error", "What we did"*

> In our own test report, VeriCite marked the sentence *"…found no statistically significant reduction in falls
> (OR 1.01; 95% CI 0.92–1.11)"* as **CONTRADICTED** — wrong. Scoring each evidence sentence separately showed why: the
> abstract says the odds "decreased … by 1% … however, not statistically significant". The model reacts to the word
> "decreased" and cannot read the confidence interval. (The abstract itself also calls an odds ratio of 1.01 a
> "decrease".) This is the shortcut behaviour known from the NLI literature.

What we did, each tested on development data:

| Step | Result |
|---|---|
| Calibrated confidence (temperature scaling) | raw scores averaged 96 % confidence while 79 % of verdicts were right (SciFact validation; HealthVer dev: 96 % vs 66 %); expected calibration error 0.177 → **0.082** (validation, out-of-fold) and 0.303 → **0.165** (HealthVer dev, not used for fitting). Verdicts unchanged. |
| Retrained with 10,590 HealthVer examples | HealthVer improved a lot (0.574 → 0.831 with correct evidence) but SciFact pipeline F1 fell 0.732 → 0.703 → **rejected by our pre-set rule**; original model kept. A negative result, reported. |
| Consistency warning | flags "no significant effect" claims marked CONTRADICTED when the evidence is non-significant ("likely misread"); never changes a verdict. |
| AI second check (OpenAI, gpt-4o-mini) | checks every verified pair; may replace the verdict only if every sentence it quotes exists in the abstract. On our report it corrected the error above and was **blocked** once when it quoted text that is not in the abstract. |

**Combined system on development data** (`python -m vericite evaluate-ai-check`; gpt-4o-mini; label accuracy and
macro-F1 per claim–abstract pair):

| | SciFact validation (187 pairs) | HealthVer dev, sample of 500 |
|---|---|---|
| Our model alone | 0.802 / **0.799** | 0.610 / 0.472 |
| Model + AI second check (all pairs) | 0.775 / 0.771 | 0.708 / **0.660** |
| Model + AI, doubtful pairs only | 0.781 / 0.778 | 0.706 / 0.656 |
| AI alone | 0.791 / 0.784 | 0.714 / 0.664 |
| Verdicts the AI fixed / broke | 17 / 22 | 76 / 27 |

Say: "The AI check helps exactly where our model is weak — a new domain, where macro-F1 rose from 0.47 to 0.66 —
and slightly hurts where our model is strong, on SciFact, mostly by calling 'not enough information' cases
'supported'. Our fine-tuned base model is still the best single system on scientific claims. The quote check blocked
about as many right as wrong AI answers, so its value is safety, not accuracy." *(Final held-out numbers in the
final evaluation.)*

## 10. Live demo (≈3 min) — *switch to the app*

1. `python -m vericite app` → upload a ChatGPT report (e.g. vitamin D and falls).
2. Preview: "5 references, 7 cited sentences, 7 uncited — uncited sentences are listed, never judged."
3. **Find papers:** "Four abstracts came from PubMed because Semantic Scholar had none — two sources."
4. **Verify:** show the counts ("not an accuracy score"), open the highlighted report, click the sentence that the
   model got wrong, show the evidence, the warning and the AI second check's correction with its quote.
5. Download the HTML report: "one file, every paper linked, every decision explained."

## 11. Limitations and future work (≈1 min) — *slide: two columns*

**Limitations (we say them ourselves):** abstracts only — not full text, tables or figures; trained on biomedical
claims; the model cannot do numerical reasoning; outside SciFact the selector often finds no evidence; the AI second
check sends text to OpenAI (switchable off); numbers so far are on development data.

**Future work:** final held-out evaluation on SciFact dev, HealthVer test and our labelled real reports (agreement
between two annotators); a small statistics checker for odds ratios and confidence intervals; full-text evidence for
open-access papers; a selector trained for health claims.

**Closing line:** "VeriCite doesn't replace reading the paper — it tells you which citations to read first, and shows
you exactly why."

---

## Likely evaluator questions — short answers

- **Why not just use ChatGPT?** It can hallucinate quotes and references; our pipeline is local, measured against
  benchmarks, shows evidence, and verifies any AI quote against the real abstract before using it.
- **Why two models?** Selecting evidence first makes the verdict explainable and lets each stage be measured.
- **Why DeBERTa-base, not large?** Training had to fit a 4 GB laptop GPU; base fits with gradient checkpointing
  (2.5 GB peak).
- **Is 0.732 good?** It is 2.3× the TF-IDF pipeline and +0.12 over the same model without fine-tuning, on validation
  data; the held-out score comes in the final evaluation.
- **What does "not found" mean?** Neither Semantic Scholar nor PubMed knows the paper — a reason to check it, not
  proof it was fabricated.
- **What if the AI is wrong?** It can only override when its quoted sentences are in the abstract; on our report this
  blocked one wrong AI answer. The model's own verdict is always shown next to it.

## References (check exact details before the written report)

- Thorne, J. et al. (2018). FEVER: a large-scale dataset for Fact Extraction and VERification. NAACL.
- Wadden, D. et al. (2020). Fact or Fiction: Verifying Scientific Claims. EMNLP.
- Li, X., Burns, G., Peng, N. (2021). A Paragraph-level Multi-task Learning Model for Scientific Fact-Verification. SDU @ AAAI.
- Pradeep, R. et al. (2021). Scientific Claim Verification with VerT5erini. LOUHI @ EACL.
- Wadden, D. et al. (2022). MultiVerS: Improving scientific claim verification with weak supervision and full-document context. Findings of NAACL.
- Sarrouti, M. et al. (2021). Evidence-based Fact-Checking of Health-related Claims. Findings of EMNLP.
- He, P. et al. (2021). DeBERTa: Decoding-enhanced BERT with Disentangled Attention. ICLR. / He, P., Gao, J., Chen, W. (2023). DeBERTaV3. ICLR.
- Williams, A., Nangia, N., Bowman, S. (2018). A Broad-Coverage Challenge Corpus for Sentence Understanding through Inference (MNLI). NAACL.
- Nie, Y. et al. (2020). Adversarial NLI. ACL.
- Gururangan, S. et al. (2018). Annotation Artifacts in Natural Language Inference Data. NAACL.
- McCoy, R. T., Pavlick, E., Linzen, T. (2019). Right for the Wrong Reasons (HANS). ACL.
- Guo, C. et al. (2017). On Calibration of Modern Neural Networks. ICML.
- Desai, S., Durrett, G. (2020). Calibration of Pre-trained Transformers. EMNLP.
- Zheng, L. et al. (2023). Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena. NeurIPS (Datasets and Benchmarks).
- Walters, W. H., Wilder, E. I. (2023). Fabrication and errors in the bibliographic citations generated by ChatGPT. Scientific Reports.
- Bhattacharyya, M. et al. (2023). High Rates of Fabricated and Inaccurate References in ChatGPT-Generated Medical Content. Cureus.
- Robertson, S., Zaragoza, H. (2009). The Probabilistic Relevance Framework: BM25 and Beyond. Foundations and Trends in IR.
- Ammar, W. et al. (2018). Construction of the Literature Graph in Semantic Scholar. NAACL (Industry).
