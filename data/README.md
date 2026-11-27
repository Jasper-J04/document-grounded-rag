# Django 与 Flask 手册语料

`raw/` 保存官方英文手册的原始 reStructuredText 文本。`sources.json` 记录上游仓库、发布标签、固定提交、文档路径和证据永久链接前缀。

| 手册 | 版本 | 文本文件 | 来源 |
| --- | --- | ---: | --- |
| Django | 5.2.19（5.2 LTS） | 656 | [官方源码](https://github.com/django/django/tree/060cd4ad20b532a8ba0a446130bebead23cba671/docs) |
| Flask | 3.1.3 | 76 | [官方源码](https://github.com/pallets/flask/tree/22d924701a6ae2e4cd01e9a15bbaf3946094af65/docs) |

每套快照均附上游 BSD 三条款许可证及 `SHA256SUMS`。从仓库根目录运行以下命令可复核文档内容。

```sh
(cd data/raw/django/5.2.19 && sha256sum --strict --quiet -c SHA256SUMS)
(cd data/raw/flask/3.1.3 && sha256sum --strict --quiet -c SHA256SUMS)
```

## 试标数据

`annotations/pilot.jsonl` 是 `gpt-6.2-sol` 依据固定版本手册生成的英文试标。每行是一道题，包含框架与版本范围、问题类别和可回答性。可回答题附参考答案，并把事实陈述逐项绑定至原文文件、行号及逐字摘录。证据不足题记录回答所需但缺失的信息。

证据行号以 1 为起点，两端均包含。原文的 GitHub 永久链接由 `source_permalink_prefix`、快照内路径（从 `docs/` 起）和 `#L起始行-L结束行` 拼成。

入库章节清单固定为 47 篇，包含 Django 24 篇与 Flask 23 篇。试标用于检查问题类型、证据定位和标注规则。 [入库范围](corpus.json)

## 正式题集

`annotations/test.jsonl` 保存由 `gpt-6.2-sol` 标注的 66 道英文题。Django 与 Flask 各 30 道，每组含 16 道单段题、8 道多段题、6 道证据不足题。另有 6 道跨框架题。全部 111 处证据范围均与冻结文件逐行比对。试标和正式集分别运行。项目成员从两个框架各取 12 道正式题，评分表隐藏系统配置。 [正式题集](annotations/test.jsonl) · [匿名表](../output/2026-11-24-initial-evaluation/data/cpu-local/blind-review.csv)
