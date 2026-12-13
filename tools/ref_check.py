#!/usr/bin/env python3
"""
BibTeX / 参考文献基础规范核验脚本 (零第三方依赖，仅使用 Python 3 标准库)

功能：
1. 重复 citation key 检测（含大小写敏感冲突提醒）
2. 缺失必填字段检查（author/editor、title、year、journal/booktitle/publisher/school 等）
3. DOI 格式基本合规性检查（标准 10.xxxx/... 前缀、冗余 URL 前缀提醒、非法字符）
4. 年份异常检查（非 4 位数字、早于 1900 或大于当前年份 + 1）
5. 支持输出终端可读报告与 Markdown 自查报告
"""

from __future__ import annotations

import argparse
import datetime
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple


DOI_URL_PREFIX_RE = re.compile(
    r"^\s*(?:https?://(?:dx\.)?doi\.org/|doi\s*:\s*)", re.IGNORECASE
)
DOI_CORE_RE = re.compile(r"^10\.\d{4,9}/[^\s]+$")
NON_ASCII_RE = re.compile(r"[^\x20-\x7e]")
PLACEHOLDER_RE = re.compile(r"\b(?:TODO|TBD|XXXX|FIXME)\b|\?\?\?", re.IGNORECASE)


@dataclass
class Issue:
    severity: str  # ERROR | WARNING | INFO
    rule: str
    message: str
    line: int
    key: str = ""
    entry_type: str = ""


@dataclass
class BibEntry:
    entry_type: str
    key: str
    start_line: int
    fields: Dict[str, str] = field(default_factory=dict)
    duplicate_fields: List[str] = field(default_factory=list)


def _strip_outer_delimiters(value: str) -> str:
    val = value.strip()
    if len(val) >= 2:
        if (val[0] == "{" and val[-1] == "}") or (val[0] == '"' and val[-1] == '"'):
            return val[1:-1].strip()
    return val


def _collapse_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _line_number_at(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _skip_ws_and_comments(text: str, idx: int, n: int) -> int:
    while idx < n:
        ch = text[idx]
        if ch.isspace():
            idx += 1
        elif ch == "%":
            nl = text.find("\n", idx)
            if nl == -1:
                return n
            idx = nl + 1
        else:
            break
    return idx


def _read_balanced(text: str, idx: int, open_ch: str, close_ch: str) -> Tuple[str, int, bool]:
    """Read content inside matching braces or parentheses starting at idx (after opener)."""
    n = len(text)
    depth = 1
    buf: List[str] = []
    while idx < n:
        ch = text[idx]
        if ch == "\\" and idx + 1 < n:
            buf.append(ch)
            buf.append(text[idx + 1])
            idx += 2
            continue
        if ch == open_ch:
            depth += 1
            buf.append(ch)
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return "".join(buf), idx + 1, True
            buf.append(ch)
        else:
            buf.append(ch)
        idx += 1
    return "".join(buf), idx, False


def _read_quoted(text: str, idx: int) -> Tuple[str, int, bool]:
    """Read content inside double quotes starting after opening quote, honoring braces."""
    n = len(text)
    brace_depth = 0
    buf: List[str] = []
    while idx < n:
        ch = text[idx]
        if ch == "\\" and idx + 1 < n:
            buf.append(ch)
            buf.append(text[idx + 1])
            idx += 2
            continue
        if ch == "{":
            brace_depth += 1
            buf.append(ch)
        elif ch == "}":
            if brace_depth > 0:
                brace_depth -= 1
            buf.append(ch)
        elif ch == '"' and brace_depth == 0:
            return "".join(buf), idx + 1, True
        else:
            buf.append(ch)
        idx += 1
    return "".join(buf), idx, False


def _parse_fields_body(
    body: str, entry_type: str, key: str, entry_line: int, issues: List[Issue]
) -> Tuple[Dict[str, str], List[str]]:
    fields: Dict[str, str] = {}
    dup_fields: List[str] = []
    n = len(body)
    idx = 0

    while idx < n:
        idx = _skip_ws_and_comments(body, idx, n)
        if idx >= n:
            break
        if body[idx] == ",":
            idx += 1
            continue

        # Parse field name
        name_start = idx
        while idx < n and (body[idx].isalnum() or body[idx] in "_-.:"):
            idx += 1
        field_name = body[name_start:idx].strip().lower()
        if not field_name:
            # Skip unexpected token up to next comma
            comma = body.find(",", idx)
            if comma == -1:
                break
            idx = comma + 1
            continue

        idx = _skip_ws_and_comments(body, idx, n)
        if idx >= n or body[idx] != "=":
            issues.append(
                Issue(
                    severity="ERROR",
                    rule="SYNTAX",
                    message=f"字段 `{field_name}` 缺少 `=` 赋值符",
                    line=entry_line,
                    key=key,
                    entry_type=entry_type,
                )
            )
            comma = body.find(",", idx)
            if comma == -1:
                break
            idx = comma + 1
            continue

        idx += 1  # skip '='
        parts: List[str] = []

        while True:
            idx = _skip_ws_and_comments(body, idx, n)
            if idx >= n:
                break
            ch = body[idx]
            if ch == "{":
                val, idx, closed = _read_balanced(body, idx + 1, "{", "}")
                if not closed:
                    issues.append(
                        Issue(
                            severity="ERROR",
                            rule="SYNTAX",
                            message=f"字段 `{field_name}` 大括号未闭合",
                            line=entry_line,
                            key=key,
                            entry_type=entry_type,
                        )
                    )
                parts.append(val)
            elif ch == '"':
                val, idx, closed = _read_quoted(body, idx + 1)
                if not closed:
                    issues.append(
                        Issue(
                            severity="ERROR",
                            rule="SYNTAX",
                            message=f"字段 `{field_name}` 引号未闭合",
                            line=entry_line,
                            key=key,
                            entry_type=entry_type,
                        )
                    )
                parts.append(val)
            else:
                val_start = idx
                while idx < n and body[idx] not in ",#\n\r":
                    idx += 1
                parts.append(body[val_start:idx].strip())

            idx = _skip_ws_and_comments(body, idx, n)
            if idx < n and body[idx] == "#":
                idx += 1
                continue
            break

        full_val = _collapse_whitespace(" ".join(parts))
        if field_name in fields:
            dup_fields.append(field_name)
        fields[field_name] = full_val

        idx = _skip_ws_and_comments(body, idx, n)
        if idx < n and body[idx] == ",":
            idx += 1

    return fields, dup_fields


def parse_bibtex(text: str) -> Tuple[List[BibEntry], List[Issue]]:
    entries: List[BibEntry] = []
    issues: List[Issue] = []
    n = len(text)
    idx = 0

    while idx < n:
        # Outside entries, '%' starts a line comment
        if text[idx] == "%":
            nl = text.find("\n", idx)
            if nl == -1:
                break
            idx = nl + 1
            continue
        if text[idx] != "@":
            idx += 1
            continue

        at_pos = idx
        entry_line = _line_number_at(text, at_pos)
        idx += 1
        while idx < n and text[idx].isspace():
            idx += 1

        type_start = idx
        while idx < n and (text[idx].isalnum() or text[idx] in "_-"):
            idx += 1
        entry_type = text[type_start:idx].lower()
        if not entry_type:
            continue

        while idx < n and text[idx].isspace():
            idx += 1
        if idx >= n or text[idx] not in "{(":
            issues.append(
                Issue(
                    severity="ERROR",
                    rule="SYNTAX",
                    message=f"条目 `@{entry_type}` 后缺少起始分隔符 `{{` 或 `(`",
                    line=entry_line,
                    entry_type=entry_type,
                )
            )
            continue

        opener = text[idx]
        closer = "}" if opener == "{" else ")"
        raw_content, next_idx, closed = _read_balanced(text, idx + 1, opener, closer)
        idx = next_idx

        if not closed:
            issues.append(
                Issue(
                    severity="ERROR",
                    rule="SYNTAX",
                    message=f"条目 `@{entry_type}` 的分隔符 `{opener}{closer}` 未闭合",
                    line=entry_line,
                    entry_type=entry_type,
                )
            )

        if entry_type in {"comment", "preamble", "string"}:
            continue

        # Split citation key and field body at first top-level comma
        comma_idx = raw_content.find(",")
        if comma_idx == -1:
            key_candidate = raw_content.strip()
            issues.append(
                Issue(
                    severity="ERROR",
                    rule="SYNTAX",
                    message="条目缺少逗号与字段定义",
                    line=entry_line,
                    key=key_candidate,
                    entry_type=entry_type,
                )
            )
            entries.append(
                BibEntry(
                    entry_type=entry_type,
                    key=key_candidate,
                    start_line=entry_line,
                )
            )
            continue

        key = raw_content[:comma_idx].strip()
        body = raw_content[comma_idx + 1 :]
        if not key:
            issues.append(
                Issue(
                    severity="ERROR",
                    rule="MISSING_KEY",
                    message="条目缺少 citation key",
                    line=entry_line,
                    entry_type=entry_type,
                )
            )

        fields, dup_fields = _parse_fields_body(body, entry_type, key, entry_line, issues)
        entries.append(
            BibEntry(
                entry_type=entry_type,
                key=key,
                start_line=entry_line,
                fields=fields,
                duplicate_fields=dup_fields,
            )
        )

    return entries, issues


def _has_nonempty_field(fields: Dict[str, str], names: Tuple[str, ...]) -> bool:
    for name in names:
        val = fields.get(name, "")
        if _strip_outer_delimiters(val).strip():
            return True
    return False


def validate_entries(
    entries: List[BibEntry], parse_issues: List[Issue], current_year: Optional[int] = None
) -> List[Issue]:
    if current_year is None:
        current_year = datetime.date.today().year
    max_year = current_year + 1

    issues: List[Issue] = list(parse_issues)
    seen_exact: Dict[str, int] = {}
    seen_lower: Dict[str, Tuple[str, int]] = {}

    for entry in entries:
        key = entry.key
        etype = entry.entry_type
        line = entry.start_line
        fields = entry.fields

        # 1. Duplicate citation key check
        if key:
            if key in seen_exact:
                issues.append(
                    Issue(
                        severity="ERROR",
                        rule="DUPLICATE_KEY",
                        message=f"citation key `{key}` 重复（首次出现于第 {seen_exact[key]} 行）",
                        line=line,
                        key=key,
                        entry_type=etype,
                    )
                )
            else:
                seen_exact[key] = line
                lower_key = key.lower()
                if lower_key in seen_lower:
                    orig_key, orig_line = seen_lower[lower_key]
                    issues.append(
                        Issue(
                            severity="WARNING",
                            rule="CASE_KEY_CONFLICT",
                            message=(
                                f"citation key `{key}` 与第 {orig_line} 行的 `{orig_key}` 仅大小写不同，"
                                "部分 BibTeX 引擎会视为冲突"
                            ),
                            line=line,
                            key=key,
                            entry_type=etype,
                        )
                    )
                else:
                    seen_lower[lower_key] = (key, line)

        # Duplicate fields inside same entry
        for df in entry.duplicate_fields:
            issues.append(
                Issue(
                    severity="WARNING",
                    rule="DUPLICATE_FIELD",
                    message=f"同一条目内重复定义字段 `{df}`",
                    line=line,
                    key=key,
                    entry_type=etype,
                )
            )

        # 2. Missing required fields check
        if etype in {"book", "proceedings", "collection"}:
            if not _has_nonempty_field(fields, ("author", "editor")):
                issues.append(
                    Issue(
                        severity="ERROR",
                        rule="MISSING_FIELD",
                        message="缺少必填字段 `author`（或 `editor`）",
                        line=line,
                        key=key,
                        entry_type=etype,
                    )
                )
        else:
            if not _has_nonempty_field(fields, ("author",)):
                issues.append(
                    Issue(
                        severity="ERROR",
                        rule="MISSING_FIELD",
                        message="缺少必填字段 `author`",
                        line=line,
                        key=key,
                        entry_type=etype,
                    )
                )

        if not _has_nonempty_field(fields, ("title",)):
            issues.append(
                Issue(
                    severity="ERROR",
                    rule="MISSING_FIELD",
                    message="缺少必填字段 `title`",
                    line=line,
                    key=key,
                    entry_type=etype,
                )
            )

        if not _has_nonempty_field(fields, ("year",)):
            issues.append(
                Issue(
                    severity="ERROR",
                    rule="MISSING_FIELD",
                    message="缺少必填字段 `year`",
                    line=line,
                    key=key,
                    entry_type=etype,
                )
            )

        if etype == "article":
            if not _has_nonempty_field(fields, ("journal", "journaltitle")):
                issues.append(
                    Issue(
                        severity="ERROR",
                        rule="MISSING_FIELD",
                        message="`@article` 条目缺少必填字段 `journal`（或 `journaltitle`）",
                        line=line,
                        key=key,
                        entry_type=etype,
                    )
                )
        elif etype in {"inproceedings", "conference", "incollection", "proceedings"}:
            if not _has_nonempty_field(fields, ("booktitle",)):
                issues.append(
                    Issue(
                        severity="ERROR",
                        rule="MISSING_FIELD",
                        message=f"`@{etype}` 条目缺少必填字段 `booktitle`",
                        line=line,
                        key=key,
                        entry_type=etype,
                    )
                )
        elif etype in {"book", "inbook"}:
            if not _has_nonempty_field(fields, ("publisher",)):
                issues.append(
                    Issue(
                        severity="ERROR",
                        rule="MISSING_FIELD",
                        message=f"`@{etype}` 条目缺少必填字段 `publisher`",
                        line=line,
                        key=key,
                        entry_type=etype,
                    )
                )
        elif etype in {"phdthesis", "mastersthesis"}:
            if not _has_nonempty_field(fields, ("school", "institution")):
                issues.append(
                    Issue(
                        severity="ERROR",
                        rule="MISSING_FIELD",
                        message=f"`@{etype}` 条目缺少必填字段 `school`（或 `institution`）",
                        line=line,
                        key=key,
                        entry_type=etype,
                    )
                )
        elif etype == "techreport":
            if not _has_nonempty_field(fields, ("institution",)):
                issues.append(
                    Issue(
                        severity="ERROR",
                        rule="MISSING_FIELD",
                        message="`@techreport` 条目缺少必填字段 `institution`",
                        line=line,
                        key=key,
                        entry_type=etype,
                    )
                )
        elif etype not in {"unpublished", "manual", "booklet"}:
            if not _has_nonempty_field(
                fields, ("journal", "journaltitle", "booktitle", "howpublished", "url")
            ):
                issues.append(
                    Issue(
                        severity="WARNING",
                        rule="MISSING_VENUE",
                        message="未找到出版载体字段（`journal`/`booktitle`/`howpublished`/`url`），建议补充",
                        line=line,
                        key=key,
                        entry_type=etype,
                    )
                )

        # 3. Year validity check
        raw_year = fields.get("year", "").strip()
        if raw_year:
            clean_year = _strip_outer_delimiters(raw_year)
            if re.fullmatch(r"\d{4}", clean_year):
                y_val = int(clean_year)
                if y_val < 1900 or y_val > max_year:
                    issues.append(
                        Issue(
                            severity="ERROR",
                            rule="INVALID_YEAR",
                            message=f"年份 `{y_val}` 异常（合法参考范围：1900–{max_year}）",
                            line=line,
                            key=key,
                            entry_type=etype,
                        )
                    )
            else:
                match_4 = re.search(r"\b(\d{4})\b", clean_year)
                if match_4:
                    y_val = int(match_4.group(1))
                    issues.append(
                        Issue(
                            severity="WARNING",
                            rule="YEAR_FORMAT",
                            message=f"年份字段 `{clean_year}` 包含非纯数字文本，建议规范为 4 位数字 `{y_val}`",
                            line=line,
                            key=key,
                            entry_type=etype,
                        )
                    )
                    if y_val < 1900 or y_val > max_year:
                        issues.append(
                            Issue(
                                severity="ERROR",
                                rule="INVALID_YEAR",
                                message=f"年份 `{y_val}` 异常（合法参考范围：1900–{max_year}）",
                                line=line,
                                key=key,
                                entry_type=etype,
                            )
                        )
                else:
                    issues.append(
                        Issue(
                            severity="ERROR",
                            rule="INVALID_YEAR",
                            message=f"年份字段 `{clean_year}` 无法解析为 4 位年份",
                            line=line,
                            key=key,
                            entry_type=etype,
                        )
                    )

        # 4. DOI basic compliance check
        raw_doi = fields.get("doi", "").strip()
        if raw_doi:
            clean_doi = _strip_outer_delimiters(raw_doi)
            prefix_match = DOI_URL_PREFIX_RE.match(clean_doi)
            core_doi = clean_doi
            if prefix_match:
                core_doi = clean_doi[prefix_match.end() :].strip()
                issues.append(
                    Issue(
                        severity="WARNING",
                        rule="DOI_PREFIX",
                        message=(
                            f"DOI 字段包含 URL 或标签前缀（`{clean_doi}`），"
                            f"建议按 BibTeX 规范仅写 `{core_doi}`"
                        ),
                        line=line,
                        key=key,
                        entry_type=etype,
                    )
                )

            if not core_doi:
                issues.append(
                    Issue(
                        severity="ERROR",
                        rule="INVALID_DOI",
                        message="DOI 字段内容为空或仅包含前缀",
                        line=line,
                        key=key,
                        entry_type=etype,
                    )
                )
            else:
                doi_problems: List[str] = []
                if any(ch.isspace() for ch in core_doi):
                    doi_problems.append("包含空格")
                if NON_ASCII_RE.search(core_doi):
                    doi_problems.append("包含非 ASCII/全角字符")
                if core_doi.endswith((".", ",", ";")):
                    doi_problems.append("末尾带有标点符号")
                if not DOI_CORE_RE.match(core_doi):
                    doi_problems.append("不符合 `10.<4~9位数字>/<后缀>` 基本格式")

                if doi_problems:
                    issues.append(
                        Issue(
                            severity="ERROR",
                            rule="INVALID_DOI",
                            message=f"DOI `{core_doi}` 格式不合规（{'、'.join(doi_problems)}）",
                            line=line,
                            key=key,
                            entry_type=etype,
                        )
                    )
        elif etype in {"article", "inproceedings", "conference"}:
            issues.append(
                Issue(
                    severity="INFO",
                    rule="MISSING_DOI",
                    message="未提供 `doi` 字段，投稿前建议补充以便审稿人与编辑核对文献",
                    line=line,
                    key=key,
                    entry_type=etype,
                )
            )

        # 5. Placeholder text check
        for fname, fval in fields.items():
            if PLACEHOLDER_RE.search(fval):
                issues.append(
                    Issue(
                        severity="WARNING",
                        rule="PLACEHOLDER",
                        message=f"字段 `{fname}` 疑似包含未替换占位词（`{fval}`）",
                        line=line,
                        key=key,
                        entry_type=etype,
                    )
                )

    issues.sort(key=lambda item: (item.line, {"ERROR": 0, "WARNING": 1, "INFO": 2}.get(item.severity, 9)))
    return issues


def render_text_report(
    file_path: Path, entries: List[BibEntry], issues: List[Issue], use_color: bool = False
) -> str:
    err_cnt = sum(1 for i in issues if i.severity == "ERROR")
    warn_cnt = sum(1 for i in issues if i.severity == "WARNING")
    info_cnt = sum(1 for i in issues if i.severity == "INFO")

    def paint(text: str, code: str) -> str:
        return f"\033[{code}m{text}\033[0m" if use_color else text

    lines: List[str] = [
        "=" * 68,
        f"参考文献 BibTeX 规范核验报告 | 文件: {file_path}",
        f"扫描条目: {len(entries)} 条 | 错误(ERROR): {err_cnt} | 警告(WARNING): {warn_cnt} | 提示(INFO): {info_cnt}",
        "=" * 68,
    ]

    if not issues:
        lines.append(paint("[PASS] 未发现重复 key、缺失必填字段、异常年份或 DOI 格式问题。", "32"))
        return "\n".join(lines)

    color_map = {"ERROR": "31", "WARNING": "33", "INFO": "36"}
    for idx, issue in enumerate(issues, start=1):
        tag = paint(f"[{issue.severity}]", color_map.get(issue.severity, "0"))
        target = f"`{issue.key}`" if issue.key else f"`@{issue.entry_type or 'unknown'}`"
        lines.append(
            f"{idx:02d}. {tag} 第 {issue.line} 行 | 条目 {target} ({issue.rule}): {issue.message}"
        )

    lines.append("-" * 68)
    if err_cnt > 0:
        lines.append(f"核验结论: 发现 {err_cnt} 项 ERROR，建议在投稿或编译前优先修正。")
    else:
        lines.append("核验结论: 无 ERROR 级硬伤，可结合 WARNING/INFO 进一步完善细节。")
    return "\n".join(lines)


def render_markdown_report(
    file_path: Path, entries: List[BibEntry], issues: List[Issue]
) -> str:
    err_cnt = sum(1 for i in issues if i.severity == "ERROR")
    warn_cnt = sum(1 for i in issues if i.severity == "WARNING")
    info_cnt = sum(1 for i in issues if i.severity == "INFO")

    lines: List[str] = [
        "# 参考文献 BibTeX 规范自查报告",
        "",
        f"- **待检文件**: `{file_path}`",
        f"- **扫描条目数**: {len(entries)}",
        f"- **问题统计**: ERROR `{err_cnt}` 项 · WARNING `{warn_cnt}` 项 · INFO `{info_cnt}` 项",
        "",
    ]

    if not issues:
        lines.append("> **检查结果**: 通过，未发现重复 key、缺失必填字段、DOI 格式异常或年份越界。")
        return "\n".join(lines)

    lines.extend(
        [
            "## 检测明细",
            "",
            "| 序号 | 级别 | 行号 | 条目 Key | 规则代码 | 问题描述 |",
            "|---|---|---|---|---|---|",
        ]
    )
    for idx, issue in enumerate(issues, start=1):
        key_cell = f"`{issue.key}`" if issue.key else "-"
        msg = issue.message.replace("|", "\\|")
        lines.append(
            f"| {idx} | **{issue.severity}** | L{issue.line} | {key_cell} | `{issue.rule}` | {msg} |"
        )

    lines.append("")
    return "\n".join(lines)


def check_file(file_path: Path, current_year: Optional[int] = None) -> Tuple[List[BibEntry], List[Issue]]:
    content = file_path.read_text(encoding="utf-8")
    entries, parse_issues = parse_bibtex(content)
    issues = validate_entries(entries, parse_issues, current_year=current_year)
    return entries, issues


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ref_check.py",
        description="科研论文 BibTeX 参考文献基础规范自查脚本（零第三方依赖）",
    )
    parser.add_argument(
        "bib_files",
        nargs="+",
        help="一个或多个待核验的 .bib 文件路径",
    )
    parser.add_argument(
        "--format",
        choices=("text", "markdown"),
        default="text",
        help="输出格式：text（默认终端报告）或 markdown",
    )
    parser.add_argument(
        "-o",
        "--out",
        type=Path,
        default=None,
        help="将报告额外写入指定文件（UTF-8 编码）",
    )
    parser.add_argument(
        "--fail-on-error",
        action="store_true",
        help="若检出 ERROR 级问题则返回退出码 1（默认完成核验后返回 0）",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    all_reports: List[str] = []
    total_errors = 0

    for raw_path in args.bib_files:
        path = Path(raw_path)
        if not path.is_file():
            print(f"[ERROR] 文件不存在或不可读: {path}", file=sys.stderr)
            return 2

        entries, issues = check_file(path)
        total_errors += sum(1 for i in issues if i.severity == "ERROR")

        if args.format == "markdown":
            report = render_markdown_report(path, entries, issues)
        else:
            use_color = sys.stdout.isatty() and args.out is None
            report = render_text_report(path, entries, issues, use_color=use_color)
        all_reports.append(report)

    combined = "\n\n".join(all_reports)
    print(combined)

    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(combined + "\n", encoding="utf-8")

    if args.fail_on_error and total_errors > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
