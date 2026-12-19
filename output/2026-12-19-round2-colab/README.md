# 2026-12-19 第二轮 Colab 全因子实验与双模型独立盲审 (`round2-v1`)

从 [English Experiment Report (Markdown)](reports/Round2_Experiment_Report_EN.md) / [English PDF](reports/rag-evidence-round2-report-en.pdf)（对应 [English Google Doc](https://docs.google.com/document/d/1vGw5mDjFEY8q9eDklu2vmiHGyj_yxroFhJWrJwz-HAE/edit)）或 [第二轮中文实验报告 (Markdown)](reports/Round2_Experiment_Report_CN.md) / [中文 PDF](reports/rag-evidence-round2-report-zh.pdf)（对应 [中文 Google Doc](https://docs.google.com/document/d/13wuYFB94NLuMOax-t0CCPQKLlSsl13hzYQL2aogildc/edit)）开始阅读。本目录完整归档了 CUHK AIMS5701 Group LZ08 第二轮 Colab Tesla T4 全因子重生成实验、GPT-6 与 Gemini 双模型独立盲审及中英文双版统计可视化成果。

| 文件或目录 | 内容说明 |
| --- | --- |
| [英文报告 MD](reports/Round2_Experiment_Report_EN.md) · [English PDF](reports/rag-evidence-round2-report-en.pdf) · [中文报告 MD](reports/Round2_Experiment_Report_CN.md) · [中文 PDF](reports/rag-evidence-round2-report-zh.pdf) | 基于本批全量数据独立撰写的中英文正式实验报告，含六阶段损耗分析、15 项主检验与行级定性案例 |
| [英文图表 (PNG + SVG)](figures-en/) · [中文图表 (PNG + SVG)](figures/) | 中英文各 5 幅由 `Matplotlib` 确定性渲染的图表（均含高清 `.png` 与无损矢量 `.svg`） |
| [Colab 实验 Notebook](notebooks/AIMS5701_LZ08_Round2_Colab.ipynb) | 在 Google Colab Tesla T4 上执行全量实验、断点续跑与盲审包导出的完整代码 |
| [原始运行数据 (`round2-v1`)](data/round2-v1/) | `run.json`、`hardware.json`、`preflight.json`、`matrix.csv`、`bm25.csv`、4 次 `sessions/`、`pilot/`、`failures/` 及 200 个 `pairs/*.json.gz`（共 1,186 对真实样本） |
| [双模型独立盲审与揭盲键](data/review/) | `review-A/`（GPT-6 全量 2,372 份盲审）、`review-B/`（Gemini 144 份分层独立复审）与 `private-keys/`（揭盲映射表、`overlap.csv`、`checksums.json`） |
| [汇总统计表](data/metrics/) | `scores_summary_72.csv`（单/跨框架各 36 条件）、`primary_15_comparisons.csv`（15 项主比较 Bootstrap CI + Holm 校正）、`verification_1186.csv`（逐对核验账本） |
| [Web UI 兼容摘要](data/runs/) | 供应用 `/api/experiments` 接口直接加载展示的 `formal/summary.json`（1,000 字符主预算全部 9 检索配置）与 `pilot/summary.json` |
| [复现分析与绘图脚本](scripts/) | `analyze_round2_complete.py`、`analyze_round2_stats.py`、`render_round2_charts_en.py` 与 `render_round2_charts.py` |

## 实验矩阵与数据校验摘要

- **固定语料与题集**：Django `5.2.19`（24 篇，1,091 切片）+ Flask `3.1.3`（23 篇，259 切片），共 `1,350` 切片；正式题集 `66` 题（60 道单框架 + 6 道跨框架）+ `12` 道试标题。
- **36 条件全因子设计**：`BM25 / Dense / Hybrid RRF` × `k ∈ {3, 5, 8}` × 单段窗口 `650 / 1,000` 字符（均真实重新生成）× 核验开关 `OFF / ON`（共享同一初始草稿）。
- **完成度**：成功生成并盲审 **`1,186 / 1,188` 对（`99.83%`，共 `2,372` 份输出）**；仅 `django-03_dense_5_1000` 与 `django-03_dense_8_650` 因模型 `missing_information` 字段超出 600 字符结构化长度限制记录于 `data/round2-v1/failures/` 与 `data/review/private-keys/not-reviewed.csv`。
- **双盲一致性（144 份交集）**：严格拒答一致率 `100.0%`（`κ = 1.0000`），答案正确性二次加权 `κ = 0.7861`（0 分判定零分歧），逐句有据二分类 `κ = 0.7865`，有效引文对 `κ = 0.7892`，有据参考事实 `κ = 0.7625`。
