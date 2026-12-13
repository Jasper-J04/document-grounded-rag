# Grounded QA

AIMS5701 文档问答原型。语料固定为 Django 5.2.19 和 Flask 3.1.3 的 47 份官方手册章节。Ask 页面支持英文提问、选择手册、检索方式和模型。Debug 页面实时显示每个请求的检索命中、模型返回、逐条核验和阶段耗时。 [实施方案](IMPLEMENTATION_PLAN.md) · [语料说明](data/README.md)

## 启动

### 一键启动

| 平台 | 安装条件 |
| --- | --- |
| Linux x86-64 / ARM64 | 使用与官方 Ubuntu CPU 发布包兼容的环境 |
| macOS Apple Silicon | 使用原生 arm64 的 `uv` 和 Python |
| Windows x64 / ARM64 | 安装对应架构的 [Microsoft Visual C++ Redistributable](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) |

安装 `uv` 后，在仓库根目录运行同一条命令。`uv` 会准备 Python 3.12 和锁定依赖，Python 需要支持 SQLite FTS5。 [uv 安装说明](https://docs.astral.sh/uv/getting-started/installation/)

```sh
uv run --locked --python 3.12 python scripts/start.py
```

启动器会选择并校验官方 CPU 运行时，下载 Qwen 和 Nomic 权重，启动两个模型服务，复用或重建索引，最后启动网页。首次部署需要访问 PyPI、GitHub Releases 和 Docker Hub，下载约 2.8 GB。稠密索引的首次构建耗时取决于 CPU。出现 `Open http://127.0.0.1:3000` 后在本机浏览器打开该地址。按 `Ctrl+C` 停止这一键启动的服务。

默认端口为网页 `3000`、聊天 `8081`、嵌入 `8082`，都绑定本机回环地址。端口占用时可给启动命令附加 `--port`、`--model-port` 或 `--embedding-port`。模型和服务日志在 `.local-model/`，索引在 `.rag/`。

### 分步启动

安装运行时和权重。

```sh
uv run --locked --python 3.12 python scripts/local_model.py install
uv run --locked --python 3.12 python scripts/local_model.py install-embedding
```

在各自的终端启动聊天与嵌入服务。两个模型服务分别绑定本机 8081 和 8082。 [模型部署与制品校验](docs/local-model.md)

```sh
uv run --locked --python 3.12 python scripts/local_model.py serve
```

```sh
uv run --locked --python 3.12 python scripts/local_model.py serve-embedding
```

先建立稠密索引，再启动问答页面。有 BM25 需求时可直接启动，应用会自动建立文本索引。完成稠密索引后，界面中的 Semantic 与 Hybrid 选项可用。

```sh
uv run --locked --python 3.12 python -m rag index --dense
uv run --locked --python 3.12 python -m rag serve --port 3000
```

在运行服务器的机器上打开 `http://127.0.0.1:3000`。云机预览可用时，在平台中转发应用端口，并用 `--host 0.0.0.0` 启动应用。模型端口保持本机绑定。

## 使用

1. 在 **Ask** 选择 Django、Flask 或 Both manuals，填写英文问题，也可从建议问题开始。
2. 点击 **Ask with evidence**。**Pipeline** 实时显示问题嵌入、检索、生成和核验的状态与耗时。BM25 会跳过嵌入。点击有事件的阶段可在 **Debug** 查看对应的入参摘要和返回结果。
3. 点击回答中的证据编号，或展开 Evidence 中的片段，点 **Inspect context** 打开 **Evidence Inspector**。对照模型摘录与完整检索片段，高亮行表示送入模型的内容。点击行号范围可打开固定上游提交的原文。
4. 展开 **Answer Diff**，按陈述查看草稿、引文、核验判定及理由。关闭 **Check claims against evidence** 后，系统仍校验引文编号，保留的陈述标为未核验。

### 对照检索与证据核验

在 **Compare** 中选择 **Retrieval method**、**Top-k** 或 **Evidence checking**。输入同一个问题，或点击 **Load study question** 载入标注题，然后运行对比。前两种设置每次改变一个检索参数。核验对照复用同一组检索结果和同一份草稿，**Answer Diff** 区分 Run A 已标记的陈述与 Run B 核验后新增的标记。两列分别显示阶段进度、配置、检索排名和分数、原文行号、引文及耗时。匹配标注题时，也会显示命中的参考证据范围。 [实测记录](output/2026-11-24-initial-evaluation/reports/evaluation.md#交互式对照验收)

### 查看实验批次

在 **Experiments** 用 **Batch** 切换归档批次，用 **Study** 选择正式集或试标集，再按手册筛选。在两张图中分别切换指标，比较不同检索方式和 Top-k 的证据召回率，以及核验开关对回答覆盖率、正确拒答率和耗时的影响。页面只读取单手册题的汇总数据，图表下方标明来源文件。 [实验归档](output/README.md)

### 本地模型调试

在 **Debug** 中点 **Local model chat**，在新标签页打开 `/chat`。聊天页沿用应用端口，直接向本地 `llama.cpp` 模型发送消息，支持流式回复、停止和清空。对话存于当前页面，刷新会开始新会话。模型按实际分词使用最近的完整轮次，裁剪时页面会显示本次保留的轮数。

## 托管模型

启动应用的进程可以配置以下环境变量。服务端用 OpenAI 兼容的 `/chat/completions`，所选模型需要支持结构化输出和确定性的温度参数。密钥由运行环境注入。可用 `RAG_HOSTED_MAX_CALLS` 限制单次应用进程的调用数，并在提供商侧设置金额预算。

| 变量 | 用途 |
| --- | --- |
| `RAG_HOSTED_BASE_URL` | 带 `/v1` 的 HTTPS 服务地址 |
| `RAG_HOSTED_MODEL` | 提供商的准确模型 ID |
| `RAG_HOSTED_API_KEY` | 应用专用 API 凭证 |
| `RAG_HOSTED_MAX_CALLS` | 可选的本次进程调用数上限，生成与核验各占一次 |

## 验收与内部实验

按手动验收指引可复查服务就绪状态、带引文问答、检索与核验对照，以及本地聊天。 [手动验收指引](docs/manual-verification.md)

```sh
uv run --locked --python 3.12 python -m unittest discover -s tests -v
```

安装 Playwright 与 Chromium 并启动网页服务后，任选一种方式验收。截图默认保存在 `.rag/screenshots/`。

- 本地模型就绪后运行 `python tests/browser_check.py`，验证实时问答、阶段状态、原文对照、答案差异、实验图表和移动布局。
- 仅启动网页服务时可运行 `python tests/browser_check.py --replay`。脚本回放归档的 Ask 和 Compare 事件，覆盖三种对照模式，无需模型推理。证据和实验数据仍从当前服务读取。

正式实验使用同一检查点、两个推理槽位。先单独启动实验模型服务，再运行以下环境变量指向它的命令。线上问答服务仍可使用 8081。每次独立复跑使用新的批次名。 [实验归档与完整复跑命令](output/README.md)

```sh
.venv/bin/python scripts/local_model.py serve --port 8083 --slots 2
```

```sh
export RAG_EXPERIMENT_DIR="$PWD/output/YYYY-MM-DD-cloud-rerun"
RAG_LOCAL_BASE_URL=http://127.0.0.1:8083/v1 OPENBLAS_NUM_THREADS=1 \
  .venv/bin/python -m rag.benchmark --workers 2
```

正式实验读取冻结的 60 道英文主测题和 6 道跨框架题。相同运行配置重复执行时会读取已完成的原子检查点。生成一次草稿后分别评估核验开关，结果记录证据范围、原稿、状态、用量和耗时。人审表使用匿名编号并隐藏实验配置。 [正式题集](data/annotations/test.jsonl) · [实验与验收](output/2026-11-24-initial-evaluation/reports/evaluation.md)

使用相同实验服务可复跑 12 道试标题。

```sh
RAG_LOCAL_BASE_URL=http://127.0.0.1:8083/v1 OPENBLAS_NUM_THREADS=1 \
  .venv/bin/python -m rag.benchmark --pilot --workers 2
```
