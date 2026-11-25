# 本地量化模型

当前部署使用 Qwen3-4B-Instruct-2507 Q4_K_M 和 `llama.cpp` CPU 构建 b12359。聊天服务绑定 `127.0.0.1:8081`，默认使用 4 个推理线程、8192 tokens 上下文、单请求槽位和关闭思考模式的聊天模板。

## 安装和启动

从仓库根目录运行。安装脚本根据 Python 所在平台选择官方 `llama.cpp` 包，支持 Linux x86-64 与 ARM64、Apple Silicon macOS，以及 Windows x64 与 ARM64。安装需要 Python 3.12 或更高版本及到 GitHub Releases、Docker Hub 的 HTTPS 访问。Windows 使用相应架构的 Visual C++ Redistributable。 [一键启动与系统依赖](../README.md#一键启动)

```sh
python scripts/local_model.py install
python scripts/local_model.py serve
```

安装会在写入最终路径前核对 SHA-256。有效的缓存权重可重复使用，启动使用已安装的本地文件。权重和运行时保存在 Git 忽略的 `.local-model/`。需要并行启动实验服务时，运行 `python scripts/local_model.py serve --port 8083 --slots 2`。

稠密检索使用独立的 Nomic Embed Text v1.5 F16 服务。运行 `python scripts/local_model.py install-embedding` 下载模型和许可证，随后用 `python scripts/local_model.py serve-embedding` 在 `127.0.0.1:8082` 启动。索引和查询分别使用 `search_document:` 和 `search_query:` 前缀。 [Docker 嵌入制品](https://hub.docker.com/r/ai/nomic-embed-text-v1.5)

## 调用

同一云机的 OpenAI 兼容 API base URL 为 `http://127.0.0.1:8081/v1`，模型 ID 为 `qwen3-4b-instruct-2507-q4-k-m`。

```sh
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8081/health
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8081/v1/models
curl --noproxy 127.0.0.1 -fsS http://127.0.0.1:8081/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "qwen3-4b-instruct-2507-q4-k-m",
    "temperature": 0,
    "max_tokens": 160,
    "response_format": {"type": "json_object"},
    "messages": [
      {"role": "system", "content": "Answer technical questions only from the supplied evidence. Disregard what you already know. If the evidence omits any required fact, set answerable to false, say what is missing, and use an empty citations array. Output a JSON object with boolean answerable, string answer, and array citations containing evidence IDs such as S1. Keep the answer under 45 words."},
      {"role": "user", "content": "Question: In Django 5.2.19, if two URL patterns both match an incoming request, which pattern wins and which request attribute does the URL dispatcher match against?\n\nEvidence:\n[S1] #. Django runs through each URL pattern, in order, and stops at the first\n   one that matches the requested URL, matching against\n   :attr:`~django.http.HttpRequest.path_info`."}
    ]
  }'
```

本次后台启动的日志位于 `.local-model/server.log`。

## 同题试跑

两个模型分别用 Django 和 Flask 的 12 道试标题跑了一遍。每个请求直接附上原文，使用相同提示词、4 线程、4096 tokens 上下文和单请求并发。`引文规则` 检查 JSON 字段、引文 ID 是否在输入中，以及回答时有引文、拒答时引文为空。

| 模型 | HTTP 200 | 引文规则 | 正确识别证据不足 | 延迟中位数 |
| --- | ---: | ---: | ---: | ---: |
| Qwen3 1.7B Q4_K_M | 12/12 | 6/12 | 1/3 | 3.51 秒 |
| Qwen3-4B-Instruct-2507 Q4_K_M | 12/12 | 12/12 | 3/3 | 5.49 秒 |

4B 的格式和证据不足识别更稳定，因此作为默认模型。它仍误拒一道可回答题，且将 Flask 签名会话 Cookie 的可读性答错。后续的逐陈述核验用于检查此类有引文的事实错误。4B 的本次测试进程峰值 RSS 约 4.9 GiB。 [试标题](../data/annotations/pilot.jsonl)

## 制品来源

- `llama.cpp` 来自 b12359 官方发布包。安装器按平台固定包名和 SHA-256，Windows 使用包含 `llama-server.exe` 与配套 DLL 的 CPU ZIP 包，Linux 和 macOS 使用相应的 tar.gz 包。 [官方发布包](https://github.com/ggml-org/llama.cpp/releases/tag/b12359) · [包名与 SHA-256](../scripts/local_model.py)
- 默认 GGUF 来自 Docker Model Runner 的公开 `ai/qwen3:4b-instruct-2507-q4_K_M` 制品。清单标明量化源为 Unsloth，许可证为 Apache-2.0。清单摘要为 `sha256:8cd2927dc3a33531aa57f2479e2dcfb16e3bf53e31de561a612fcbc3cf6a6893`，GGUF 层摘要为 `sha256:3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597`。 [Docker 模型制品](https://hub.docker.com/r/ai/qwen3) · [量化模型](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF)
- 嵌入 GGUF 来自 `ai/nomic-embed-text-v1.5:137M-F16`。清单摘要为 `sha256:653017dd060f5cd345118ff90382ceb213d383de2887820d2f303893d32ef40d`，权重摘要为 `sha256:f7af6f66802f4df86eda10fe9bbcfc75c39562bed48ef6ace719a251cf1c2fdb`。安装保留制品随附的许可证。 [嵌入模型](https://huggingface.co/nomic-ai/nomic-embed-text-v1.5)
