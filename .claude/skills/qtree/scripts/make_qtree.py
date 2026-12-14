#!/usr/bin/env python3
"""Create a markmap HTML qtree from a nested-list Markdown outline.

The outline uses one nested list, 2 spaces per level:

- root question?
  - child question?
    - leaf-parent question?
      - ◆ 是什么：...
      - ◆ 什么时候遇到：...
      - ◆ 怎么处理：...

Rule checks live in qtree_rules.py and are shared with
check_qtree.py, so the generator and the stand-alone checker
cannot drift apart.

Usage:
    python make_qtree.py outline.md -t "Title" -o qtrees/qtree-slug.html
    python make_qtree.py outline.md --expand 4
"""
from __future__ import annotations

import argparse
import html as html_lib
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from qtree_rules import check_rules

SKILL_DIR = SCRIPT_DIR.parent
SIMPLE_TEMPLATE = SKILL_DIR / "assets" / "qtree-simple-template.html"
QTREE_TEMPLATE = SKILL_DIR / "assets" / "qtree-template.html"
VENDOR_DIR = SKILL_DIR / "assets" / "vendor"
VENDOR_FILES = (
    ("d3.min.js", "d3"),
    ("markmap-lib.iife.js", "markmap-lib"),
    ("markmap-view.min.js", "markmap-view"),
)
CDN_FALLBACK = {
    "d3.min.js": '<script src="https://cdn.jsdelivr.net/npm/d3@7.9.2/dist/d3.min.js"></script>',
    "markmap-lib.iife.js": '<script src="https://cdn.jsdelivr.net/npm/markmap-lib@0.18.13/dist/browser/index.iife.js"></script>',
    "markmap-view.min.js": '<script src="https://cdn.jsdelivr.net/npm/markmap-view@0.18.13/dist/browser/index.min.js"></script>',
}


def vendor_scripts() -> str:
    """Inline vendored libraries so the generated HTML is fully standalone."""
    parts: list[str] = []
    for filename, label in VENDOR_FILES:
        path = VENDOR_DIR / filename
        if path.is_file():
            code = path.read_text(encoding="utf-8")
            code = re.sub(r"//# sourceMappingURL=.*", "", code)
            code = code.replace("</script", "<\\/script")
            parts.append(f'<script data-vendor="{label}">\n{code}\n</script>')
        else:
            parts.append(CDN_FALLBACK[filename])
    return "\n".join(parts)


def force_utf8_pipes() -> None:
    """Keep redirected (non-TTY) output UTF-8 instead of the Windows locale code page."""
    for stream in (sys.stdout, sys.stderr):
        if stream is None or stream.isatty():
            continue
        encoding = (getattr(stream, "encoding", "") or "").lower()
        if encoding not in ("utf-8", "utf8"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, ValueError):
                pass


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "qtree"


def first_question(body: str) -> str | None:
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("- "):
            text = stripped[2:].strip()
            if text and not text.startswith("◆"):
                return text
    return None


def main() -> int:
    force_utf8_pipes()
    parser = argparse.ArgumentParser(
        description="Generate a markmap HTML qtree from a nested-list Markdown outline."
    )
    parser.add_argument("outline", type=Path, help="Nested-list Markdown outline; one root at depth 0")
    parser.add_argument("-t", "--title", help="Page title (defaults to the root question)")
    parser.add_argument(
        "-o", "--output", type=Path,
        help="Output HTML path (default: qtrees/qtree-<slug>.html)",
    )
    parser.add_argument("--expand", type=int, default=-1, help="initialExpandLevel; -1 = expand all (default)")
    parser.add_argument("--max-depth", type=int, default=12, help="Maximum allowed depth (default 12)")
    parser.add_argument(
        "--template", choices=("qtree", "simple"), default="qtree",
        help="qtree = interactive viewer with info/tools (default); simple = minimal markmap page",
    )
    parser.add_argument("--force", action="store_true", help="Overwrite the output file if it exists")
    args = parser.parse_args()

    template = QTREE_TEMPLATE if args.template == "qtree" else SIMPLE_TEMPLATE
    if not args.outline.is_file():
        print(f"error: outline not found: {args.outline}", file=sys.stderr)
        return 1
    if not template.is_file():
        print(f"error: template not found: {template}", file=sys.stderr)
        return 1

    body = args.outline.read_text(encoding="utf-8")
    title = args.title or first_question(body) or args.outline.stem
    output = args.output or Path("qtrees") / f"qtree-{slugify(title)}.html"

    if output.exists() and not args.force:
        print(f"error: {output} already exists; pass --force to overwrite", file=sys.stderr)
        return 2

    report = check_rules(body, args.max_depth)
    for warning in report.warnings:
        print(f"warning: {warning}", file=sys.stderr)
    if report.violations:
        print(
            f"error: {len(report.violations)} hard-rule violations; "
            "run check_qtree.py and fix them before delivery",
            file=sys.stderr,
        )

    # A literal </script> inside the template block would close it early.
    safe_body = body.replace("</script>", "<\\/script>")
    page = template.read_text(encoding="utf-8")
    page = page.replace("{{TITLE}}", html_lib.escape(title))
    page = page.replace("{{EXPAND_LEVEL}}", str(args.expand))
    page = page.replace("{{VENDOR_SCRIPTS}}", vendor_scripts())
    page = page.replace("{{OUTLINE}}", safe_body)

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(page, encoding="utf-8")
    print(output.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
