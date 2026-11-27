# 手动验收

## 1. 打开网页并检查服务

在自己的电脑上按 README 启动项目，等终端出现 `Open http://127.0.0.1:3000`，然后打开该地址。使用云机时，在电脑端 Codex 的 **编辑环境 → HTTP Previews** 添加网页端口 `3000`，选择 **应用到此对话**，打开生成的预览地址。支持云桌面的会话也可以在云桌面 Chrome 中打开 `http://127.0.0.1:3000`。 [启动命令](../README.md#一键启动)

在可访问的应用地址后追加 `/health`，确认返回 `{"status":"ok"}`。打开 `/api/status`，确认 `backends.local.ready` 为 `true`，`chunks` 为 `1350`，`methods` 包含 `bm25`、`dense` 和 `rrf`。回到首页后，顶部应显示 **Local CPU ready**。

## 2. 验证常规问答、原文和实时 Debug

1. 在 **Ask** 点击 **Which matching URL pattern wins?**。也可手动输入下方的完整问题。选择 **Django 5.2.19**、**Keyword · BM25**、**3 passages**、**Local CPU**，勾选 **Check claims against evidence**。

   ```text
   In Django 5.2.19, if two URL patterns both match an incoming request, which pattern wins and which request attribute does the URL dispatcher match against?
   ```

2. 点击 **Ask with evidence**，立即切到 **Debug**。Timeline 应先显示检索和生成开始，随后出现草稿和逐条核验返回。点 **Draft received** 与 **Claim checks complete**，右侧可查看模型输出和核验判定。等 Timeline 显示 **Complete** 再提交下一道题。
3. 回到 **Ask**。预期答案是第一个匹配的 URL 模式获胜，匹配使用 `request.path_info`。点击陈述后的引文，Evidence 面板会展开对应片段。点击片段里的 **Open** 链接可跳到固定版本的原文行。核对 Evidence 面板里的 Method、Top-k、Evidence check、排名和实际行号。

## 3. 用相同问题对比设置

在 **Compare** 依次选下表的对照模式。每次先点 **Load study question** 载入固定题目和设置，再点 **Run comparison**。等待两列结果完成，核对实际运行参数和参考原文。

| 对照模式 | 载入后的设置 | 核对内容 |
| --- | --- | --- |
| Retrieval method | BM25 对 Hybrid RRF，均为 Top-k 3、核验关 | Django 模板题参考证据命中从 `0/1` 变为 `1/1`，RRF 的第 1 名原文支持 `{{ items.0 }}` 和 `{{ page.title }}`。 [截图](../output/2026-11-24-initial-evaluation/data/comparison/retrieval-method.png) |
| Top-k | Dense 3 对 Dense 8，核验关 | Flask 默认日志题在 Top-k 8 找到第 4 名的 `Basic Configuration`，正确引用请求外写入 `sys.stderr` 的原文。 [截图](../output/2026-11-24-initial-evaluation/data/comparison/top-k.png) |
| Evidence checking | BM25、Top-k 3，A 核验关，B 核验开 | 两列共享检索结果和草稿。观察展示陈述、冲突提示与核验耗时。典型实测中，B 将错误等同 `vary_on_headers("User-Agent")` 和 `vary_on_cookie` 的陈述标为冲突。 [截图](../output/2026-11-24-initial-evaluation/data/comparison/evidence-checking.png) |

## 4. 验证证据不足与本地聊天

1. 在 **Ask** 选 **Keyword · BM25**，提交 `zzqvqxspork zznoframework zznonexistentfact`。预期 Evidence 显示 **0 passages**，答案状态显示 **Insufficient evidence**。
2. 在 **Debug → Local model chat** 打开新标签。先发送 `For this chat, the project codename is LANTERN-73. Reply only with the word Recorded.`，再发送 `What project codename did I ask you to remember? Reply with the codename only.`。预期看到流式回复，第二轮给出 `LANTERN-73`。点击 **Clear chat** 后，对话区恢复为空。

在本机完成验收后，可回到一键启动的终端按 `Ctrl+C` 停止服务。每组对照的实测结果和原文核对见实验报告。 [实验与验收](../output/2026-11-24-initial-evaluation/reports/evaluation.md#交互式对照验收)
