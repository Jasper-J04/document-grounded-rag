# 实验归档

| 批次 | 实测数据 | 实验报告 | 课堂海报 |
| --- | --- | --- | --- |
| [2026-11-24 初期验收](2026-11-24-initial-evaluation/) | [试标、CPU 批测及浏览器对照](2026-11-24-initial-evaluation/data/) | [初期实验与验收](2026-11-24-initial-evaluation/reports/evaluation.md) | - |
| [2026-11-26 云环境复跑](2026-11-26-cloud-rerun/) | [检索、问答、评分、日志与截图](2026-11-26-cloud-rerun/data/) | [对比结果](2026-11-26-cloud-rerun/reports/summary.md) · [中文 PDF](2026-11-26-cloud-rerun/reports/rag-evidence-experiment-report-zh.pdf) · [English PDF](2026-11-26-cloud-rerun/reports/rag-evidence-experiment-report-en.pdf) | [A3 PDF、预览与 tldraw 文件](2026-11-26-cloud-rerun/posters/) |
| [2026-12-19 第二轮全因子与双盲审](2026-12-19-round2-colab/) | [Colab T4 全量 1,186 对、双盲审与揭盲键](2026-12-19-round2-colab/data/) | [English MD](2026-12-19-round2-colab/reports/Round2_Experiment_Report_EN.md) · [English PDF](2026-12-19-round2-colab/reports/rag-evidence-round2-report-en.pdf) · [中文 MD](2026-12-19-round2-colab/reports/Round2_Experiment_Report_CN.md) · [中文 PDF](2026-12-19-round2-colab/reports/rag-evidence-round2-report-zh.pdf) | [English 图表](2026-12-19-round2-colab/figures-en/) · [中文图表](2026-12-19-round2-colab/figures/) |

每次独立复跑使用新的批次目录。批次内的 `data/` 保存生成记录、指标、评分和截图，`reports/` 与 `posters/` 保存基于同批数据制作的成果。

## 开始新的复跑

从仓库根目录执行。准备锁定的 Python 环境、CPU 模型与向量索引，启动两个本地模型服务及 Web 应用。[项目启动说明](../README.md#分步启动)

```sh
export RAG_EXPERIMENT_DIR="$PWD/output/YYYY-MM-DD-cloud-rerun"
export RAG_LOCAL_BASE_URL=http://127.0.0.1:18081/v1
export RAG_EMBED_BASE_URL=http://127.0.0.1:18082/v1
export OPENBLAS_NUM_THREADS=1

.venv/bin/python -m rag.benchmark --workers 2 --output "$RAG_EXPERIMENT_DIR/data/runs/formal"
.venv/bin/python -m rag.benchmark --pilot --workers 2 --output "$RAG_EXPERIMENT_DIR/data/runs/pilot"
.venv/bin/python -m output.tools.supplement
.venv/bin/python -m output.tools.rebuild
.venv/bin/python -m output.tools.metrics
```

把日期和批次名替换成本次运行的唯一名称。用同一个目录继续本批时，正式、试标和补测会复用这个目录的检查点。实验工具默认使用可忽略的 `output/.work/data/`。

浏览器验收需要 Playwright 和 Chromium，向本机 3000 端口发实际请求。完成原文复核并在本批次保存 `data/review/judgments.jsonl` 后，可以生成评分表与统计图。

```sh
python -m output.tools.browser_acceptance
.venv/bin/python -m output.tools.score_review
python -m output.tools.plots
.venv/bin/python -m unittest discover -s tests -v
```
