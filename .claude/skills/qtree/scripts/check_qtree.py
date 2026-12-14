#!/usr/bin/env python3
"""Quantitatively check a qtree outline against the hard rules R1-R16.

Exit code 0 = all quantifiable hard rules pass; 1 = violations found.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from qtree_rules import Report, check_rules


def force_utf8_pipes() -> None:
    for stream in (sys.stdout, sys.stderr):
        if stream is None or stream.isatty():
            continue
        encoding = (getattr(stream, "encoding", "") or "").lower()
        if encoding not in ("utf-8", "utf8"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, ValueError):
                pass


def mark(ok: bool) -> str:
    return "✅" if ok else "❌"


def print_report(report: Report, path: Path) -> None:
    print("qtree 规则检查报告")
    print(f"文件: {path}")
    print()
    print("规模")
    print(f"  节点总数: {report.node_count}")
    print(f"  问题节点: {report.question_count}")
    print(f"  叶子节点: {report.leaf_count}")
    print(f"  最大深度: {report.depth}")
    print(f"  叶子父节点: {report.leaf_parent_count}")
    print(f"  最大子节点数: {report.max_fanout}")
    print()
    print("硬性规则")
    print(f"  {mark(not report.parse_errors)} 解析: {len(report.parse_errors)} 个错误")
    print(f"  {mark(report.roots == 1)} R1 根唯一: {report.roots} 个")
    questions_ok = len(report.questions_not_ending) == 0
    print(
        f"  {mark(questions_ok)} R2 非叶问句: "
        f"{report.question_count - len(report.questions_not_ending)}/{report.question_count}"
    )
    leaves_ok = len(report.leaves_bad_prefix) == 0
    print(
        f"  {mark(leaves_ok)} R2 叶子前缀: "
        f"{report.leaf_count - len(report.leaves_bad_prefix)}/{report.leaf_count}"
    )
    print(f"  {mark(not report.conjunction_questions)} R3 单主体: 违规 {len(report.conjunction_questions)}")
    print(f"  {mark(not report.duplicate_questions)} R4/R7 问题唯一: 重复 {len(report.duplicate_questions)}")
    print(f"  {mark(not report.mixed_nodes)} R11 节点纯净: 混合 {len(report.mixed_nodes)}")
    triples_ok = not report.leaf_parent_issues
    print(
        f"  {mark(triples_ok)} R11 叶子三元组: "
        f"父节点 {report.leaf_parent_count}，问题 {len(report.leaf_parent_issues)}"
    )
    print("  R12 每层 2^n:")
    for cap in report.level_caps:
        headroom = cap["cap"] - cap["count"]
        print(
            f"      第 {cap['depth']} 层: {cap['count']:>4} / {cap['cap']:<5}"
            f" {mark(cap['ok'])} 余量 {headroom}"
        )
    r13_ok = not report.contractible_single_child
    print(
        f"  {mark(r13_ok)} R13 单子最小化: "
        f"单子节点 {report.single_child_count}，可合并 {len(report.contractible_single_child)}"
    )
    r14_ok = report.max_single_run < 3
    print(f"  {mark(r14_ok)} R14 连续单子: 最长 {report.max_single_run} 代")
    if report.max_single_chain:
        print("      最长链: " + " → ".join(report.max_single_chain))
    r15_ok = report.max_no_sibling_run < 3
    print(
        f"  {mark(r15_ok)} R15 连续无兄弟: 最长 {report.max_no_sibling_run} 代"
        f"（无兄弟节点 {report.no_sibling_count}）"
    )
    if report.max_no_sibling_chain:
        print("      最长链: " + " → ".join(report.max_no_sibling_chain))
    r16_ok = not report.no_sibling_pairs
    print(f"  {mark(r16_ok)} R16 连续两代无兄弟: 违规 {len(report.no_sibling_pairs)} 处")
    for pair in report.no_sibling_pairs[:10]:
        print(f"      - {pair}")
    print()
    print("定性/启发式（需人工复核）")
    print(
        f"  ⚠️ R4 独立明确: 重复问题 {len(report.duplicate_questions)}，"
        f"超长问题 {len(report.long_questions)}（>{30} 字）"
    )
    print("  ⚠️ R6/R7 语义隶属: 结构解析已完成，兄弟互隶仍需人工检查")
    print(f"  ⚠️ R8 叶子父问题小白可懂: 术语命中 {len(report.jargon_leaf_parents)}")
    for question in report.jargon_leaf_parents[:10]:
        print(f"      - {question}")
    if len(report.jargon_leaf_parents) > 10:
        print(f"      ... 其余 {len(report.jargon_leaf_parents) - 10} 个")
    print("  ⚠️ R9 可回答: 需人工检查")
    if report.expand_all is None:
        print("  ⚠️ R10 全展开: 未提供 --html，未检查")
    else:
        print(f"  {mark(report.expand_all)} R10 全展开: initialExpandLevel: -1")
    print()
    if report.violations:
        print(f"结论: 失败，{len(report.violations)} 项硬性违规")
        for violation in report.violations:
            print(f"  - {violation}")
    else:
        print("结论: 通过，硬性规则 0 违规")
    if report.warnings:
        print(f"提示: {len(report.warnings)} 项警告（含启发式）")


def main() -> int:
    force_utf8_pipes()
    parser = argparse.ArgumentParser(
        description="Quantitatively check a qtree outline against R1-R16."
    )
    parser.add_argument("outline", type=Path, help="Nested-list Markdown outline")
    parser.add_argument("--max-depth", type=int, default=12, help="Maximum allowed depth (default 12)")
    parser.add_argument("--html", type=Path, help="Optional generated HTML to check R10 (full expansion)")
    parser.add_argument("--json", action="store_true", help="Print a machine-readable JSON report")
    args = parser.parse_args()

    if not args.outline.is_file():
        print(f"error: outline not found: {args.outline}", file=sys.stderr)
        return 1

    body = args.outline.read_text(encoding="utf-8")
    report = check_rules(body, args.max_depth)

    if args.html:
        if not args.html.is_file():
            print(f"error: html not found: {args.html}", file=sys.stderr)
            return 1
        html = args.html.read_text(encoding="utf-8", errors="replace")
        report.expand_all = (
            "initialExpandLevel: -1" in html
            or 'name="qtree-default-expand" content="-1"' in html
        )

    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print_report(report, args.outline)

    return 1 if report.violations else 0


if __name__ == "__main__":
    raise SystemExit(main())
