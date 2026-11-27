# 云环境复跑与实证评估

从[对比报告](REPORT.md)开始。运行记录、浏览器截图、逐题数据和统计图都可以在本目录查到。

| 文件或目录 | 内容 |
| --- | --- |
| 实验报告 · [中文 PDF](pdf/rag-evidence-experiment-report-zh.pdf) · [English PDF](pdf/rag-evidence-experiment-report-en.pdf) | 两版与海报共用同一批复跑数据，含系统架构、实验设计、逐配置图表、实测截图与结论 |
| [运行环境](run-environment.json) | 应用提交、模型摘要、服务状态、CPU 配额、推理参数和提示词 |
| [索引重建](index-audit.json) | 官方快照校验、题集引文校验、全新稀疏与稠密索引的重建时间和向量差异 |
| [正式实验](runs/formal/) · [试标实验](runs/pilot/) · [补充实验](runs/supplement/) | 检索排名及分数、原文坐标、原稿、核验判定、开关两侧结果、阶段用量和失败记录 |
| [指标表](metrics/) | 逐题和分组 CSV，含全片段、摘录、引用三个证据覆盖层次及核验配对变化 |
| [原文复核](review/) | 可复核的匿名条目评分、答案与引文评分汇总、逐题配对变化 |
| [图表](figures/) · [浏览器截图](browser/) · [HTTP 记录](http/) | Matplotlib 统计图、Chromium 验收画面及实际流式请求返回 |
| [课堂展示海报](posters/) | 十张纯英文 A3 海报、横竖版预览、印刷 PDF 和可编辑 tldraw 文件 |
| [运行日志](logs/) | 服务启动、推理、测试、重建和 30 秒 CPU 与内存采样 |

## 对照范围

LZ08 要求在一小组文档上实现检索、带引用生成和无支持陈述检查，并研究检索参数与核验对答案和引用的影响。实验把 Django 5.2.19 和 Flask 3.1.3 的官方手册固定到提交，使用同一语料与同一份 Qwen3-4B-Instruct-2507 Q4_K_M 检查点。 [语料和标注](../data/README.md) · [实验设计](../IMPLEMENTATION_PLAN.md)

| 实验 | 样本与设置 | 对照方式 |
| --- | --- | --- |
| 完整检索 | 60 道单框架正式题、6 道跨框架正式题、12 道试标题。三种检索方式各跑 `k=3、5、8`。 | 每题重复九种设置。观察完整切片、模型摘录及延迟。 |
| 正式问答 | 60 道单框架题各跑 BM25 与 Hybrid RRF 的 `k=3、8`。6 道跨框架题用 RRF `k=5`。 | 每组只生成一份草稿，分别展示关闭与开启语义核验的结果。 |
| 试标问答 | 11 道单框架题用 BM25 `k=3`，1 道跨框架题用 RRF `k=5`。 | 覆盖从路由选择到跨手册回答与证据不足。 |
| 九组问答补充 | 从正式题按框架和题型各取两道，共 12 道。保留这些题的四种正式设置结果，额外生成另外五种设置的草稿。 | 同一批题可以直接观察 Dense 和 `k=5` 对答案的影响。 |
| 原文复核 | 正式问答每个框架和题型各取四道。九组补充样本来自相同分层。固定随机种子 `5701`。 | 逐条展示所提交的原文和答案，隐藏检索方法、Top-k、核验状态与模型判定。 |

## 统计口径

- **证据覆盖。** 以可回答题的标注原文范围为分母。只有该范围的每一行都被选中时才算命中。完整检索切片、生成器实际收到的摘录、答案所引摘录分别统计。相邻片段可以联合覆盖同一范围。
- **回答正确性。** 原文复核以 `2` 记录完整正确或恰当说明证据不足，以 `1` 记录部分正确，以 `0` 记录关键错误、误拒或实质上没有回答。正确性与引用支持分开计量。自动统计的严格拒答要求答案区无展示陈述。
- **引文质量。** 一条陈述可以由多条引文共同支持。逐条记录陈述是否完整有据，以及每个「陈述与引文」对是否提供实质证据。单纯命中参考行号属于覆盖指标。引用覆盖、陈述有据率和引文支持率各有独立分母。
- **核验开关。** 两侧都检查引文 ID。开启的一侧额外用模型判断陈述与其引用原文的语义关系。根据配对数据统计保留、误删、拦截和仍然展示的无据陈述。
- **耗时。** 批量问答使用预热服务和两路并发。端到端时间为检索、生成和实际执行的核验用时之和，包含模型服务的排队。检索单测独立量测查询嵌入与排序。浏览器验收使用实际 SSE 请求，记录浏览器和应用的时延。

所有的原文复核由一次 Codex 单审完成。复核条目可以按精确文本及引文摘要复用，统计脚本只根据本轮输出计分。审核记录和独立的组别映射可供团队成员重新评阅。 [评分实现](tools/score_review.py) · [正式实验匿名表](runs/formal/blind-review.csv)

## 复跑命令

在新的工作目录检出项目，准备锁定的 Python 环境、CPU 模型和向量索引。在云机内为生成和嵌入服务选择可用的环回端口，启动两槽生成模型并配置应用使用这两个端口。以下命令使用本轮的端口。 [服务与索引启动](../README.md#分步启动)

```sh
export RAG_LOCAL_BASE_URL=http://127.0.0.1:18081/v1
export RAG_EMBED_BASE_URL=http://127.0.0.1:18082/v1
export OPENBLAS_NUM_THREADS=1
.venv/bin/python -m rag.benchmark --workers 2 --output output/runs/formal
.venv/bin/python -m rag.benchmark --pilot --workers 2 --output output/runs/pilot
.venv/bin/python -m output.tools.supplement
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m output.tools.rebuild
```

正式和试标评估会复用现有成品或检查点，补测从逐题检查点恢复。进行独立复测时，在新工作副本把 `output/runs/` 移到归档路径，并用空的 `output/runs/` 运行以上命令。回放图表使用已保存的 CSV 和 JSON，Matplotlib 仅是报告依赖。浏览器验收需要 Playwright 和 Chromium，向当前云机 `3000` 端口发请求。重新生成推理结果时，复核工具会提示与已有评分不一致的条目。

```sh
python -m output.tools.browser_acceptance
.venv/bin/python -m output.tools.metrics
.venv/bin/python -m output.tools.score_review
python -m output.tools.plots
```
