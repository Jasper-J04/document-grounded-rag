# Document-Grounded Answer Generation with Claim-Level Evidence Checking

*How Retrieval Strategy, Excerpt Window Size, and Post-Hoc Verification Shape Answer Accuracy and Citation Quality*

**Course**: CUHK AIMS5701 Fundamentals in Artificial Intelligence (2026–27 Fall) | **Group**: LZ08 (Expected TA: Zeqiang Lai)  
**Team Members**: Yupeng Jin (1155264846), Yuan Wang (1155263132), Hongqin Zhang (1155263110)  
**Batch**: `round2-v1` (Colab Tesla T4 Full-Factorial Run + Dual-Model Blind Review) | **Google Doc (EN)**: [Open English Doc](https://docs.google.com/document/d/1vGw5mDjFEY8q9eDklu2vmiHGyj_yxroFhJWrJwz-HAE/edit) | **Google Doc (ZH)**: [Open Chinese Doc](https://docs.google.com/document/d/13wuYFB94NLuMOax-t0CCPQKLlSsl13hzYQL2aogildc/edit)

> **Executive Summary**  
> We built a fully local question-answering and evidence-checking system over 47 official Django `5.2.19` and Flask `3.1.3` manuals (`1,350` line-indexed chunks) and ran a controlled 36-condition factorial study (`1,186` real paired drafts; `2,372` blind-audited outputs). Three clear findings emerge:  
> 1. **Retrieving more chunks (`k=3 -> 8`) and widening each excerpt window (`650 -> 1,000` characters) are the strongest drivers of answer correctness**; a 650-character window silently clips nearly half of already-retrieved gold spans before generation starts.  
> 2. **Keyword search (`BM25`) leads on symbol-heavy single-framework questions, whereas `Dense` vector search and `Hybrid RRF` overtake `BM25` on cross-framework conceptual comparisons.**  
> 3. **Post-hoc claim checking with a local 4B model is a double-edged filter**: it removes unsupported statements significantly better than equal-size random deletion (`+35.1` kept supported claims), lifting citation precision (`+2.5 pp`) and unanswerable refusal (`49.1%`), yet it falsely drops `8.8%` of supported claims without re-retrieving missing lines—lowering grounded fact coverage by `-5.1 pp` (`p_Holm = 0.013`).

---

## 1. Motivation, Prior Work, and Analytic Contributions

Developers consulting technical manuals need every claim about an API argument, configuration default, or exception condition to trace back to exact source lines without invented details. Standard Retrieval-Augmented Generation (RAG; Lewis et al., 2020) evaluations often score only final answers, obscuring whether errors stem from lexical/vector/hybrid ranking misses (Robertson & Zaragoza, 2009; Nomic AI, 2024; Cormack et al., 2009), prompt-window clipping, or atomic post-hoc verification filtering (Gao et al., 2023; Min et al., 2023).

Addressing the LZ08 prompt, we implemented a fully local RAG pipeline (Qwen Team, 2025; Gerganov et al., 2026) with an interactive **Evidence Inspector** and **Answer Diff** UI. Targeting **Analytic Novelty**, our unified Round 2 factorial study isolates behavior, efficiency trade-offs, and failure modes around four research questions:

- **RQ1 (Retrieval Method and Top-k)**: Across `k in {3, 5, 8}`, when does `Hybrid RRF` genuinely outperform lexical `BM25` or `Dense` vector search, and how does that balance shift between single-framework API questions and cross-framework comparisons?
- **RQ2 (Excerpt Window vs. Chunk Count)**: Once relevant chunks are retrieved, does expanding the per-chunk window from `650` to `1,000` characters—with full answer regeneration—turn clipped lines into higher accuracy, and how does `5 x 1,000` compare against `8 x 650`?
- **RQ3 (Selectivity of Claim Verification)**: Holding the generated draft fixed, does a local 4B verifier selectively catch unsupported statements better than equal-size random deletion, and what trade-off does it create between citation precision and completeness?
- **RQ4 (Role of Upstream Evidence Sufficiency)**: How differently does post-hoc claim deletion behave when upstream excerpts are incomplete versus when they already contain all required reference facts?

## 2. Six-Stage Local Pipeline and Factorial Setup

The entire pipeline runs locally on a Google Colab Tesla T4 GPU (15 GB VRAM) via `llama.cpp b12359`. Both generation and claim checking share `Qwen3-4B-Instruct-2507` (`Q4_K_M`, temperature `0`, `8,192` context window), paired with local `Nomic Embed Text v1.5` (`f16`) embeddings and SQLite FTS5 `BM25`.

To isolate verification cleanly, each `(question, retriever, k, budget)` cell generates **one shared structured draft**. Display mode `OFF` runs deterministic citation-ID validation only, while `ON` audits each claim against its cited excerpts and deletes claims judged `Conflicting (C)` or `Insufficient (I)`.

![Figure 1: Six-Stage Local RAG Pipeline](../figures-en/fig1_architecture_funnel.png)

*Figure 1 Caption: Six-stage local RAG architecture and stage-wise evidence bottlenecks. (Visualization Note: Deterministically plotted via Python Matplotlib `render_round2_charts_en.py`; archived as both `.svg` and `.png`.)*

| Design Element | Round 2 Specification | Purpose and Rigor Control |
| :--- | :--- | :--- |
| **Pinned Corpus** | Django `5.2.19` (24 docs, 1,091 chunks) + Flask `3.1.3` (23 docs, 259 chunks) = `1,350` chunks | SHA-256 frozen files and 350/40 token chunking guarantee stable line citations |
| **Benchmark Split** | `66` formal questions: 60 single-framework (48 answerable, 69 gold spans; 12 unanswerable) + 6 cross-framework (15 spans) | Tests single-passage lookup, multi-passage synthesis, refusal, and cross-library alignment |
| **36-Condition Matrix** | 3 retrievers (`BM25`, `Dense`, `RRF`) × 3 `top-k` (`3, 5, 8`) × 2 windows (`650, 1,000` chars) × 2 modes (`OFF, ON`) | Full regeneration at both budgets; max prompt is `2,726 / 8,192` tokens (zero silent truncation) |
| **Three Core Metrics** | Full Accuracy `A` (2/2 share), Citation Precision `P` (valid claim-cite pairs), Grounded Coverage `G` (macro gold facts) | Separates factual correctness, citation cleanliness, and grounded completeness |
| **Paired Inference** | Question as pairing unit (`N = 48`); 10,000 stratified bootstrap CIs (seed 5704) + paired permutation + 15-test Holm adjustment | Accounts for within-question correlation and controls family-wise false positives |
| **Run Completeness** | `1,186 / 1,188` pairs completed (`99.83%`, `2,372` outputs) in `1.87` active GPU hours on Tesla T4 | 2 Dense pairs failed JSON length validation and remain missing (`N = 47`) rather than scored zero |

## 3. Retrieval Strategy and Excerpt Window Findings (RQ1 & RQ2)

![Figure 3: 15 Pre-Specified Primary Comparisons](../figures-en/fig3_primary_forest.png)

*Figure 3 Caption: Paired effect sizes and 95% stratified bootstrap confidence intervals across all 15 pre-specified primary contrasts on the 48 single-framework answerable questions. (Visualization Note: Plotted via Python Matplotlib.)*

Raising `top-k` from `3` to `8` (`+12.7 pp` in `A`, `+10.4 pp` in `G`) and widening excerpts from `650` to `1,000` characters (`+9.9 pp` in `A`, `+8.6 pp` in `G`) deliver reliable, Holm-significant gains. Comparing `Hybrid RRF` against `BM25` on single-framework docs yields small, non-significant differences (`+1.6 pp` in `A`, `p_Holm = 1.00`)—meaning current single-framework data do not provide sufficient evidence of an accuracy improvement over `BM25`—whereas `RRF` reliably exceeds `Dense` on grounded fact coverage (`+11.2 pp`, `p_Holm = 0.022`).

![Figure 2: Retrieval vs. Excerpt Visibility and Accuracy](../figures-en/fig2_retrieval_visibility.png)

*Figure 2 Caption: (a) Gap between retrieved chunks and visible gold spans; (b) Top-k by budget interaction on Full Accuracy A; (c) Accuracy jump grouped by whether the wider window newly completed gold evidence. (Visualization Note: Plotted via Python Matplotlib.)*

| Representative Single-Framework Config (OFF) | Visible Gold Spans | Full Acc. A | Cite Prec. P | Fact Cov. G | Median Prompt / Latency |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Tight-Budget Leader: Hybrid RRF (k=3, 650c)** | 40.6% (28/69) | **52.1%** | 88.6% | 60.4% | ~780 tokens / 2.47s |
| Tight-Budget Lexical: BM25 (k=3, 650c) | 37.7% (26/69) | 41.7% | 89.4% | 58.0% | ~785 tokens / 2.47s |
| Many Short Slices: BM25 (k=8, 650c) | 47.8% (33/69) | 58.3% | 92.8% | 69.4% | ~1,720 tokens / 3.24s |
| **Balanced Sweet Spot: BM25 (k=5, 1,000c)** | **72.5% (50/69)** | **64.6%** | **93.0%** | **70.8%** | **~1,490 tokens / 3.14s** |
| **Single-Framework Best: BM25 (k=8, 1,000c)** | **81.2% (56/69)** | **72.9%** | **95.2%** | **81.9%** | ~2,250 tokens / 3.60s |
| Dense Counterpart: Dense (k=8, 1,000c) | 65.2% (45/69) | 64.6% | 91.7% | 66.7% | ~2,225 tokens / 3.84s |

Key takeaways: (1) Under `BM25 k=8`, a `650`-char window clips retrieved gold spans from `89.9%` down to `47.8%`, whereas `1,000` chars restores `81.2%`—and on runs where `1,000` chars newly completes gold evidence (`n=138`), `A` surges from `56.5%` to `81.9%` (`+25.4 pp`). (2) `5 x 1,000` outperforms `8 x 650` while using ~12% fewer prompt tokens.

## 4. The Double-Edged Mechanism of Claim Verification (RQ3 & RQ4)

![Figure 4: Claim Verification Selectivity and Sufficiency Split](../figures-en/fig4_verification_tradeoff.png)

*Figure 4 Caption: (a) End-to-end metric shifts from OFF to ON; (b) Comparison against equal-size random deletion across 241 selective pairs; (c) Composition of deleted claims split by upstream evidence completeness. (Visualization Note: Plotted via Python Matplotlib.)*

| Verification Audit Dimension (1,078 Single-Fw Pairs) | Check OFF | Check ON | Mechanism Takeaway |
| :--- | :--- | :--- | :--- |
| **Deterministic Citation-ID Check** | Blocks 13 invalid IDs | Blocks same 13 IDs | Eliminates fabricated source IDs cleanly at zero LLM cost |
| **Retained Claims (Supported S vs. Unsup. C/I)** | 1,488 S + 661 C/I | 1,357 S + 476 C/I | Deletes 316 claims: 185 unsupported (`58.5%` precision) and 131 supported (`8.8%` false drop) |
| **Counterfactual Random Drop (241 selective pairs)** | 347.0 S before drop | **244.0 S** (208.9 rand) | Preserves **`+35.1` more** supported claims than equal-size random deletion |
| **Stratum A: Upstream Evidence Incomplete (442 pairs)** | High unsupported rate | **123 / 168** cuts are C/I | **`73.2%` of deletions remove real errors** when context is missing |
| **Stratum B: Upstream Evidence Complete (420 pairs)** | `89.8%` already S | **75 / 91** cuts are valid S | **`82.4%` of deletions are false drops**, cutting coverage `G` by `-7.1 pp` |
| **End-to-End Trade-Off (Refusal, Coverage & Latency)** | `45.4%` refusal / ~3.1s | `49.1%` refusal / ~5.5s | Lifts `P` (`+2.5 pp`), but lowers `G` (`-5.1 pp*`, `p_Holm = 0.013`) and nearly doubles latency |

## 5. Dual-Model Blind Audit Reliability and Cross-Framework Reversal

![Figure 5: Dual-Model Blind Agreement and Cross-Framework Reversal](../figures-en/fig5_blind_agreement_cross.png)

*Figure 5 Caption: (a) Raw agreement and Cohen's kappa between GPT-6 and Gemini across 144 stratified blind outputs; (b) Retriever performance reversal from single-framework to cross-framework tasks. (Visualization Note: Plotted via Python Matplotlib.)*

- **High Inter-Rater Reliability**: `GPT-6` (all `2,372` outputs) and `Gemini` (`144` stratified overlap) achieved `100%` agreement on strict refusal (`kappa = 1.00`), quadratic weighted `kappa = 0.79` on `0/1/2` answer correctness (`0%` disagreement on `0`-score errors), and `kappa = 0.76–0.79` across claim support, valid citations, and grounded gold facts.
- **Cross-Framework Reversal**: On the 6 Django-vs-Flask comparison questions (`k=8, 1,000c, OFF`), `Hybrid RRF` reaches **`100.0%` full accuracy (`6/6`)** and `100.0%` citation precision, overtaking `Dense` (`83.3%`) and lexical `BM25` (`66.7%`).

## 6. Line-Grounded Qualitative Case Studies

| Case Pattern & Run ID | Source File & Line Span | Observed Behavior and Score Shift | Diagnostic Lesson |
| :--- | :--- | :--- | :--- |
| **Window Recovery**<br>`flask-21` (BM25, k=8) | `appfactories.rst`<br>650c: L55–76 → 1000c: L55–85 | 650c clips `db.init_app(app)` on L81 (score 1); 1,000c exposes L81 and upgrades regenerated answer to full score 2 | Confirms RQ2: clipped code blocks mimic retrieval failures |
| **Window Boundary Shift**<br>`django-17` (BM25, k=8) | `applications.txt`<br>650c: L309–319 → 1000c: L288–315 | Query-centered window shifts upward by 21 lines, while rank-1 chunk (L318–331) covers the `ready()` warning (score 1 → 2) | Complementary top-k chunks buffer minor sliding-window drift |
| **Verifier False Drop**<br>`django-01` (BM25, k=3, 1000c) | `applications.txt`<br>L167–194 (100% gold visible) | OFF scores 2/2 by naming `AppConfig.label`; ON drops that sentence because source says `'label must be unique'` rather than `'resolves collision'` (2 → 1) | Confirms RQ4: literal 4B checking over-deletes valid synthesis |
| **Verifier Missed Error**<br>`django-08` (RRF, k=8, 1000c) | `transactions.txt`<br>L100–118 | Draft claims any nested `atomic` block raises `RuntimeError`, omitting `durable=True`; 4B checker approves it (score 1) | Explains missed C/I claims: small verifiers overlook omitted conditions |
| **Schema Length Overflow**<br>`django-03` (Dense, k=5/8) | `request-response.txt`<br>`missing_information`: 640 / 797c | Valid `POST` + `multipart/form-data` claims rejected because verbose caveat exceeded Pydantic's 600-char field cap | Auxiliary JSON fields need wider caps or safe code-side truncation |

## 7. Project Execution Plan, Limitations, and Conclusions

| Stage / Team Module | Scope, Baselines, and Deliverables | Key Risks and Executed Mitigations |
| :--- | :--- | :--- |
| **Phase 1: Proposal & Benchmark** | Pinned Django 5.2.19 & Flask 3.1.3 manuals; 66 formal + 12 pilot questions with line-level gold spans; single-retriever and OFF baselines | Risk: Doc drift & refusal ambiguity → SHA-256 lock; separated 48 answerable from 12 refusal items |
| **Phase 2: Local Stack & Round 1** | Built FTS5 + Nomic + RRF retrieval, ID validator, 4B checker, and FastAPI UI; identified 650-char clipping via replay | Risk: Replay lacked regeneration → Executed full Round 2 regeneration across 650 vs. 1,000 chars |
| **Phase 3: Round 2 & Dual Blind Audit** | Completed 1,186 / 1,188 pairs in 1.87 T4 GPU hours; GPT-6 full + Gemini 144-item blind review; 15 Holm-adjusted tests | Risk: Colab disconnects & rater leakage → Atomic 6-pair checkpoints; label-stripped & citation-renumbered blind packages |
| **Team Responsibilities** | **Yupeng Jin**: Indexing, local LLM pipeline & Colab runner; **Yuan Wang**: Gold annotations, blind protocol & cases; **Hongqin Zhang**: Statistics, Matplotlib figures, Web UI & report | Cross-verified all 13 SHA-256 digests and `validate_merge.py` (0 errors) |

**Conclusion & Next-Step Architecture**: Retrieval settings and excerpt window size set the ceiling on answer accuracy (`1,000`-char windows + `BM25` for single-library lookup, `Hybrid RRF` for cross-library queries), while post-hoc 4B deletion trades completeness for higher citation purity. The natural next improvement is **Verification-Triggered Window Expansion**: expanding a chunk's line window or re-retrieving whenever a claim is flagged `Insufficient`, preserving high citation precision without sacrificing grounded fact coverage.

## 8. References and Visualization / GenAI Disclosure

- Cormack, G. V., Clarke, C. L. A., & Buettcher, S. (2009). Reciprocal rank fusion outperforms Condorcet and individual rank learning methods. In Proceedings of SIGIR (pp. 758–759).
- Django Software Foundation. (2026). Official Django 5.2.19 Documentation (frozen line-indexed corpus snapshot in repository).
- Gao, T., Yen, H., Yu, J., & Chen, D. (2023). Enabling large language models to generate text with citations. In Proceedings of EMNLP (pp. 6465–6488).
- Gerganov, G., et al. (2023–2026). llama.cpp: Inference of LLaMA and Qwen models in pure C/C++ (build b12359).
- Holm, S. (1979). A simple sequentially rejective multiple test procedure. Scandinavian Journal of Statistics, 6(2), 65–70.
- Landis, J. R., & Koch, G. G. (1977). The measurement of observer agreement for categorical data. Biometrics, 33(1), 159–174.
- Lewis, P., et al. (2020). Retrieval-augmented generation for knowledge-intensive NLP tasks. In Advances in NeurIPS (Vol. 33, pp. 9459–9474).
- Min, S., et al. (2023). FActScore: Fine-grained atomic evaluation of factual precision in long form text generation. In Proceedings of EMNLP (pp. 12076–12100).
- Nomic AI. (2024). Nomic Embed Text v1.5: Open-weights long-context text embedding model (f16 GGUF).
- Pallets Projects. (2026). Official Flask 3.1.3 Documentation (frozen line-indexed corpus snapshot in repository).
- Qwen Team. (2025). Qwen3-4B-Instruct-2507 Technical Report & Quantized GGUF Checkpoints.
- Robertson, S., & Zaragoza, H. (2009). The probabilistic relevance framework: BM25 and beyond. Foundations and Trends in Information Retrieval, 3(4), 333–389.

> **Visualization & Generative AI Usage Disclosure**  
> 1. **Deterministic Plotting**: Figures 1–5 are deterministically rendered from archived CSV tables via Python `Matplotlib` (`render_round2_charts_en.py`, saved as both `.png` and vector `.svg`); no generative AI image-synthesis tools were used.  
> 2. **Evaluated Subject vs. Blind Auditors**: All evaluated retrieval, generation, and verification ran locally on `Qwen3-4B-Instruct-2507 (Q4_K_M)` and `Nomic Embed Text v1.5` (zero external API calls). Independent blind auditing was performed in isolated sessions by `GPT-6` (2,372 outputs) and `Gemini` (144 stratified outputs) and reported transparently with inter-rater agreement.
