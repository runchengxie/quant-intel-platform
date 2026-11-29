# quant-intel-platform

本仓库前身为 `market-intel`。当前项目统一称为 `quant-intel-platform`，Python 分发包名、发布清单消费者标识 `market-intel`、模块名及现有配置与环境变量标识仍作为兼容接口保留。

[公开内容包 CLI](docs/publication/site-content-bundles.zh-CN.md)：打包并校验索引内的公开快照。

[English README](README.md)

[市场日报](https://runchengxie.github.io/quant-intel-pages/) · [在线文档](https://runchengxie.github.io/quant-intel-platform/docs/)

语言规范：[English](docs/LANGUAGE_POLICY.md) · [简体中文](docs/LANGUAGE_POLICY.zh-CN.md)

`quant-intel-platform` 负责自动生成市场报告、维护公开发布契约并投递信息。它汇总市场与新闻信息，读取其他项目发布的版本化研究结果，再负责校验、整理和投递。独立的 `quant-intel-pages` 仓库负责渲染和托管公开日报。

本项目属于 Quant Research 项目系列，与同系列的数据平台、研究项目和生产部署项目各自独立维护、按接口协作。策略研究和回测由各自的 owner 项目负责，本项目不复制这些实现。

## 快速开始

需要 Python 3.11 至 3.13，以及 `uv`。安装项目依赖后，先查看可用命令：

```bash
uv sync --locked --no-dev
uv run dm --help
```

从[入门指南](docs/getting-started.zh-CN.md)了解本地报告流程。全球市场报告可以独立试用。需要 A 股正式研究产物、数据湖或生产调度时，还需配置对应的 owner 项目和权限，详见[跨项目边界](docs/boundary-contract.md)。

## 你可以在这里做什么

- 生成市场日报、A 股晨报晚报和风格周报
- 导出经过校验的公开报告快照和版本化消费契约
- 查看每日更新的美股与亚洲市场公开日报，阅读近五个报告日期的归档
- 按配置向指定受众投递报告并记录回执

## 文档

- [历史链接复核](docs/migration/legacy-materials/README.md)
- [入门指南](docs/getting-started.zh-CN.md)：准备环境并运行报告
- [新机器配置](docs/new-machine-setup.md)：了解本地环境和配置
- [系统架构](docs/architecture.zh-CN.md)：查看报告生成和投递流程
- [市场日报网站](docs/how-to/market-site.md)：预览网站、了解公开数据与发布边界
- [运维手册](docs/operations.zh-CN.md)：查看运行、恢复与排障
- [文档索引](docs/index.zh-CN.md)：按主题查找其他技术说明

报告和分析用于市场信息整理，不构成投资建议。

## AI Agent 报告工具

- `quant-market-brief` 读取已验证的公开市场日报 bundle，并输出包含日期、哈希、来源和数据缺口的结构化 JSON。随仓库提供的 [Skill](skills/quant-market-brief/SKILL.md) 调用已安装的 CLI；工具不抓取数据、不重新生成报告、不写文件，也不发送消息。详见[使用与评分语义](docs/agent-market-brief.md)。
- `quant-research-review` 比较两份已验证的美国市场日报快照，整理事实、报告陈述和数据质量缺口的变化。随仓库提供的 [Skill](skills/quant-research-review/SKILL.md) 调用已安装的 CLI；工具不抓取数据，也不生成策略收益结论。详见[比较语义](docs/agent-research-review.md)。
