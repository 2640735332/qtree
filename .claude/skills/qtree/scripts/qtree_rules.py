"""Shared parser and quantitative rule checker for qtree outlines."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import asdict, dataclass, field

QUESTION_CONJUNCTION = re.compile(r"、|以及|和|与|或")
LEAF_LABELS = ("◆ 是什么：", "◆ 什么时候遇到：", "◆ 怎么处理：")
LONG_QUESTION_CHARS = 30

# Heuristic jargon check for R8 (leaf-parent questions should be novice-friendly).
JARGON_TERMS = (
    "draw call", "self time", "overdraw", "pso", "mipmap", "shader",
    "msaa", "taa", "fxaa", "dlss", "fsr", "xess", "hlod", "lod", "gi",
    "ssr", "rtt", "tick", "gc", "soc", "trc", "tcr", "bindless",
    "impostor", "lru", "lfc", "vrr", "vsync", "ssao", "imposter",
)


class QuestionNode:
    __slots__ = ("text", "depth", "children", "leaves", "parent")

    def __init__(self, text: str, depth: int, parent: QuestionNode | None = None):
        self.text = text
        self.depth = depth
        self.children: list[QuestionNode] = []
        self.leaves: list[str] = []
        self.parent = parent


@dataclass
class Report:
    parse_errors: list[str] = field(default_factory=list)
    roots: int = 0
    question_count: int = 0
    leaf_count: int = 0
    node_count: int = 0
    depth: int = 0
    level_counts: dict[int, int] = field(default_factory=dict)
    level_caps: list[dict] = field(default_factory=list)
    questions_not_ending: list[str] = field(default_factory=list)
    leaves_bad_prefix: list[str] = field(default_factory=list)
    conjunction_questions: list[str] = field(default_factory=list)
    duplicate_questions: dict[str, int] = field(default_factory=dict)
    mixed_nodes: list[str] = field(default_factory=list)
    leaf_parent_count: int = 0
    leaf_parent_issues: list[str] = field(default_factory=list)
    single_child_count: int = 0
    single_child_nodes: list[str] = field(default_factory=list)
    contractible_single_child: list[str] = field(default_factory=list)
    max_single_run: int = 0
    max_single_chain: list[str] = field(default_factory=list)
    no_sibling_count: int = 0
    max_no_sibling_run: int = 0
    max_no_sibling_chain: list[str] = field(default_factory=list)
    no_sibling_pairs: list[str] = field(default_factory=list)
    max_fanout: int = 0
    fanout_histogram: dict[int, int] = field(default_factory=dict)
    max_question_length: int = 0
    long_questions: list[str] = field(default_factory=list)
    jargon_leaf_parents: list[str] = field(default_factory=list)
    depth_warning: str | None = None
    expand_all: bool | None = None

    @property
    def violations(self) -> list[str]:
        out: list[str] = list(self.parse_errors)
        if self.roots != 1:
            out.append(f"R1 根节点应为 1 个，当前 {self.roots} 个")
        if self.questions_not_ending:
            out.append(f"R2 有 {len(self.questions_not_ending)} 个问题节点未以「？」结尾")
        if self.leaves_bad_prefix:
            out.append(f"R2 有 {len(self.leaves_bad_prefix)} 个叶子未以「◆」开头")
        if self.conjunction_questions:
            out.append(f"R3 有 {len(self.conjunction_questions)} 个问题包含多个主体")
        if self.duplicate_questions:
            out.append(f"R4/R7 有 {len(self.duplicate_questions)} 个重复问题")
        if self.mixed_nodes:
            out.append(f"R11 有 {len(self.mixed_nodes)} 个节点同时有子问题和叶子")
        if self.leaf_parent_issues:
            out.append(f"R11 有 {len(self.leaf_parent_issues)} 个叶子父节点不满足三元组")
        for cap in self.level_caps:
            if not cap["ok"]:
                out.append(
                    f"R12 第 {cap['depth']} 层有 {cap['count']} 个节点，"
                    f"超过 2^{cap['depth']}={cap['cap']}"
                )
        if self.contractible_single_child:
            out.append(f"R13 有 {len(self.contractible_single_child)} 个单子节点可以合并")
        if self.max_single_run >= 3:
            out.append(f"R14 存在连续 {self.max_single_run} 代单子节点")
        if self.max_no_sibling_run >= 3:
            out.append(f"R15 存在连续 {self.max_no_sibling_run} 代无兄弟非叶节点")
        if self.no_sibling_pairs:
            out.append(f"R16 存在 {len(self.no_sibling_pairs)} 处连续两代无兄弟")
        if self.depth_warning:
            out.append(self.depth_warning)
        if self.expand_all is False:
            out.append("R10 生成的 HTML 不是全展开（initialExpandLevel 不是 -1）")
        return out

    @property
    def warnings(self) -> list[str]:
        out = list(self.violations)
        if self.jargon_leaf_parents:
            out.append(
                f"R8 叶子父问题含术语 {len(self.jargon_leaf_parents)} 个（启发式，需人工改写）"
            )
        if self.long_questions:
            out.append(f"R4 有 {len(self.long_questions)} 个问题超过 {LONG_QUESTION_CHARS} 字")
        return out

    def to_dict(self) -> dict:
        data = asdict(self)
        data["level_counts"] = {str(k): v for k, v in self.level_counts.items()}
        data["fanout_histogram"] = {str(k): v for k, v in self.fanout_histogram.items()}
        data["violations"] = self.violations
        data["warnings"] = self.warnings
        return data


def parse_outline(body: str) -> tuple[list[QuestionNode], list[str]]:
    """Parse a nested-list outline (2 spaces per level)."""
    roots: list[QuestionNode] = []
    stack: list[tuple[int, QuestionNode]] = []
    errors: list[str] = []

    for lineno, raw in enumerate(body.splitlines(), 1):
        if not raw.strip():
            continue
        leading = len(raw) - len(raw.lstrip(" "))
        stripped = raw.strip()
        if leading % 2:
            errors.append(f"第 {lineno} 行缩进不是 2 的倍数")
        depth = leading // 2
        if not stripped.startswith("- "):
            errors.append(f"第 {lineno} 行不是列表项：{stripped}")
            continue
        text = stripped[2:].strip()

        if text.startswith("◆"):
            while stack and stack[-1][0] >= depth:
                stack.pop()
            if not stack or stack[-1][0] != depth - 1:
                errors.append(f"第 {lineno} 行叶子没有正确父问题：{text}")
                continue
            stack[-1][1].leaves.append(text)
            continue

        node = QuestionNode(text, depth)
        while stack and stack[-1][0] >= depth:
            stack.pop()
        if stack:
            if stack[-1][0] != depth - 1:
                errors.append(f"第 {lineno} 行问题跳级：{text}")
            node.parent = stack[-1][1]
            stack[-1][1].children.append(node)
        else:
            if depth != 0:
                errors.append(f"第 {lineno} 行根节点缩进不为 0：{text}")
            roots.append(node)
        stack.append((depth, node))

    return roots, errors


def walk_nodes(root: QuestionNode):
    yield root
    for child in root.children:
        yield from walk_nodes(child)


def level_counts(root: QuestionNode) -> Counter[int]:
    counts: Counter[int] = Counter()

    def walk(node: QuestionNode, depth: int) -> None:
        counts[depth] += 1
        for _ in node.leaves:
            counts[depth + 1] += 1
        for child in node.children:
            walk(child, depth + 1)

    walk(root, 0)
    return counts


def single_child_paths(root: QuestionNode) -> list[tuple[QuestionNode, list[int]]]:
    out: list[tuple[QuestionNode, list[int]]] = []

    def walk(node: QuestionNode, path: list[int]) -> None:
        if node.children and not node.leaves and len(node.children) == 1:
            out.append((node, path))
        for index, child in enumerate(node.children):
            walk(child, path + [index])

    walk(root, [])
    return out


def longest_single_chain(node: QuestionNode, chain: list[str] | None = None) -> list[str]:
    chain = chain or []
    is_single = bool(node.children) and not node.leaves and len(node.children) == 1
    current = chain + [node.text] if is_single else []
    best = current
    for child in node.children:
        candidate = longest_single_chain(child, current)
        if len(candidate) > len(best):
            best = candidate
    return best


def no_sibling_stats(root: QuestionNode) -> tuple[int, int, list[str]]:
    """Count no-sibling questions and the longest consecutive no-sibling chain."""
    count = 0
    best: list[str] = []

    def walk(node: QuestionNode, chain: list[str]) -> None:
        nonlocal count, best
        for child in node.children:
            if len(node.children) == 1:
                child_chain = chain + [child.text]
                count += 1
            else:
                child_chain = []
            if len(child_chain) > len(best):
                best = list(child_chain)
            walk(child, child_chain)

    walk(root, [])
    return count, len(best), best


def no_sibling_pairs(root: QuestionNode) -> list[str]:
    """List pairs X → Y where X has no siblings and X has only child Y."""
    pairs: list[str] = []

    def walk(node: QuestionNode) -> None:
        for child in node.children:
            if len(node.children) == 1 and len(child.children) == 1:
                pairs.append(f"{child.text} → {child.children[0].text}")
            walk(child)

    walk(root)
    return pairs


def clone_tree(node: QuestionNode, parent: QuestionNode | None = None) -> QuestionNode:
    cloned = QuestionNode(node.text, node.depth, parent)
    cloned.leaves = list(node.leaves)
    cloned.children = [clone_tree(child, cloned) for child in node.children]
    return cloned


def follow_path(root: QuestionNode, path: list[int]) -> QuestionNode:
    node = root
    for index in path:
        node = node.children[index]
    return node


def caps_ok(counts: Counter[int]) -> bool:
    return all(count <= 2**depth for depth, count in counts.items())


def check_rules(body: str, max_depth: int = 12) -> Report:
    report = Report()
    roots, errors = parse_outline(body)
    report.parse_errors = errors
    report.roots = len(roots)
    if not roots:
        return report

    root = roots[0]
    counts = level_counts(root)
    report.level_counts = dict(sorted(counts.items()))
    report.depth = max(counts, default=0)
    report.node_count = sum(counts.values())
    report.question_count = sum(1 for _ in walk_nodes(root))
    report.leaf_count = report.node_count - report.question_count

    if report.depth > max_depth:
        report.depth_warning = f"层级深度 {report.depth} 超过 {max_depth} 层"

    for depth in range(report.depth + 1):
        count = counts.get(depth, 0)
        report.level_caps.append(
            {"depth": depth, "count": count, "cap": 2**depth, "ok": count <= 2**depth}
        )
        if count == 0 and depth < report.depth:
            report.parse_errors.append(f"第 {depth} 层为空，存在层级断档")

    question_texts: Counter[str] = Counter()
    fanout: Counter[int] = Counter()
    for node in walk_nodes(root):
        question_texts[node.text] += 1
        if not node.text.endswith("？"):
            report.questions_not_ending.append(node.text)
        if QUESTION_CONJUNCTION.search(node.text):
            report.conjunction_questions.append(node.text)
        if len(node.text) > report.max_question_length:
            report.max_question_length = len(node.text)
        if len(node.text) > LONG_QUESTION_CHARS:
            report.long_questions.append(node.text)
        fanout[len(node.children)] += 1
        report.max_fanout = max(report.max_fanout, len(node.children))

        if node.leaves:
            report.leaf_parent_count += 1
            if node.children:
                report.mixed_nodes.append(node.text)
            if len(node.leaves) != 3:
                report.leaf_parent_issues.append(
                    f"叶子数 {len(node.leaves)}：{node.text}"
                )
            for index, label in enumerate(LEAF_LABELS):
                if index < len(node.leaves) and not node.leaves[index].startswith(label):
                    report.leaf_parent_issues.append(
                        f"第 {index + 1} 个叶子应以“{label}”开头：{node.text}"
                    )
            lowered = node.text.lower()
            if any(term in lowered for term in JARGON_TERMS):
                report.jargon_leaf_parents.append(node.text)
            for leaf in node.leaves:
                if not leaf.startswith("◆"):
                    report.leaves_bad_prefix.append(leaf)

    report.duplicate_questions = {
        text: count for text, count in question_texts.items() if count > 1
    }
    report.fanout_histogram = dict(sorted(fanout.items()))

    candidates = single_child_paths(root)
    report.single_child_count = len(candidates)
    report.single_child_nodes = [node.text for node, _ in candidates]
    for node, path in candidates:
        trial = clone_tree(root)
        target = follow_path(trial, path)
        parent = target.parent
        if parent is None:
            continue
        child = target.children[0]
        index = parent.children.index(target)
        parent.children[index] = child
        child.parent = parent
        if caps_ok(level_counts(trial)):
            report.contractible_single_child.append(node.text)

    chain = longest_single_chain(root)
    report.max_single_chain = chain
    report.max_single_run = len(chain)

    no_sibling_count, no_sibling_run, no_sibling_chain = no_sibling_stats(root)
    report.no_sibling_count = no_sibling_count
    report.max_no_sibling_run = no_sibling_run
    report.max_no_sibling_chain = no_sibling_chain
    report.no_sibling_pairs = no_sibling_pairs(root)
    return report
