# 科研返修工具箱（Fanxiu Toolbox）

[![License: MIT](https://img.shields.io/badge/License-MIT-1d4ed8.svg)](./LICENSE)

**Fanxiu Toolbox** 是一个面向学术论文投稿与审稿返修阶段的自查辅助开源项目，提供零第三方依赖的 BibTeX 参考文献基础规范核验脚本，以及开源免费阅读的 SCI/SSCI 投稿前双盲脱敏与审稿回复自查清单。

An open-source helper toolkit for academic manuscript submission checks and peer-review revision workflows, featuring a zero-dependency Python 3 BibTeX validation script and a 20-item double-blind & rebuttal checklist.

- **项目官网 / Project Website**: https://fanxiutoolbox.github.io/
- **GitHub 主页 / Organization Profile**: https://github.com/fanxiutoolbox
- **项目维护与完整手册支持 / Project Support (Afdian)**: https://afdian.com/a/fanxiutoolbox

---

## 目录结构 / Repository Structure

```text
fanxiutoolbox.github.io/
├── index.html                      # 静态项目官网首页 (GitHub Pages)
├── style.css                       # 响应式学术排版样式 (无外部 CDN 依赖)
├── tools/
│   └── ref_check.py                # BibTeX 参考文献规范核验脚本 (Python 3 标准库)
├── examples/
│   └── sample_refs.bib             # 8 条格式检测演示样例 (含正常与常见异常条目)
├── checklists/
│   └── revision_checklist.md       # SCI/SSCI 投稿前双盲脱敏与审稿回复自查清单 (20 条)
├── README.md
└── LICENSE                         # MIT License
```

---

## 快速开始 / Quick Start

### 环境要求 / Requirements

- Python 3.8+（仅依赖 Python 标准库，无需 `pip install` 任何第三方包）

### 运行示例 / Usage

1. 克隆仓库并运行默认终端核验：

```bash
git clone https://github.com/fanxiutoolbox/fanxiutoolbox.github.io.git
cd fanxiutoolbox.github.io
python3 tools/ref_check.py examples/sample_refs.bib
```

2. 导出 Markdown 格式自查报告（便于归档至论文项目仓库）：

```bash
python3 tools/ref_check.py examples/sample_refs.bib --format markdown -o ref_report.md
```

3. 纳入自动化检查（存在 `ERROR` 时返回非零退出码）：

```bash
python3 tools/ref_check.py references.bib --fail-on-error
```

### 检测能力说明 / Checks Covered

- **重复引用键检测 (`DUPLICATE_KEY` / `CASE_KEY_CONFLICT`)**：发现完全重复的 citation key，并提示仅大小写不同的潜在 BibTeX 引擎冲突。
- **必填字段完整性 (`MISSING_FIELD`)**：按条目类型核验 `author`/`editor`、`title`、`year` 以及 `@article` 必需的 `journal`、`@inproceedings` 必需的 `booktitle` 等载体字段。
- **DOI 格式基本合规性 (`INVALID_DOI` / `DOI_PREFIX`)**：检查 `10.<4~9位数字>/<后缀>` 结构、空格、非 ASCII 字符、末尾冗余标点，并提醒剥离 `https://doi.org/` 等冗余前缀。
- **年份合理性核验 (`INVALID_YEAR` / `YEAR_FORMAT`)**：识别非 4 位年份、占位词，以及早于 `1900` 或大于 `当前年份 + 1` 的异常出版年份。

### 示例输出 / Sample Output

```text
====================================================================
参考文献 BibTeX 规范核验报告 | 文件: examples/sample_refs.bib
扫描条目: 8 条 | 错误(ERROR): 8 | 警告(WARNING): 2 | 提示(INFO): 2
====================================================================
01. [ERROR] 第 31 行 | 条目 `demo_missing_fields` (MISSING_FIELD): 缺少必填字段 `year`
02. [ERROR] 第 31 行 | 条目 `demo_missing_fields` (MISSING_FIELD): `@article` 条目缺少必填字段 `journal`（或 `journaltitle`）
03. [ERROR] 第 38 行 | 条目 `demo_chen2024_workflow` (DUPLICATE_KEY): citation key `demo_chen2024_workflow` 重复（首次出现于第 9 行）
04. [ERROR] 第 47 行 | 条目 `demo_bad_doi_format` (INVALID_DOI): DOI `10.5555/bad doi space.` 格式不合规（包含空格、末尾带有标点符号、不符合 `10.<4~9位数字>/<后缀>` 基本格式）
...
```

---

## 开源清单与项目支持 / Checklist & Support

- **免费自查清单**：[checklists/revision_checklist.md](./checklists/revision_checklist.md)（共 20 条，覆盖双盲匿名脱敏、审稿意见逐条拆解、改动追溯与图表数据一致性）。
- **项目维护与支持**：如果你希望获取《审稿意见回复实战手册（完整版）》与持续更新的配套实用工具包，欢迎访问爱发电官方主页支持本项目维护：  
  **https://afdian.com/a/fanxiutoolbox**

---

## 学术诚信声明 / Academic Integrity Statement

本项目所有脚本与清单仅用于作者本人撰写与修改论文时的**规范自查、格式核验与返修流程梳理**，严格恪守学术道德与期刊出版政策。

## License

Released under the [MIT License](./LICENSE). Copyright (c) 2026 Fanxiu Toolbox Contributors.
