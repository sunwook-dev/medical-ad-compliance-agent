#!/usr/bin/env python3
"""Convert Marp markdown to a self-contained HTML presentation.

Usage:
    python scripts/marp_to_html.py docs/portfolio.md docs/portfolio.html
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import markdown as md_lib


CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }

body {
    font-family: -apple-system, 'Segoe UI', 'Noto Sans KR', sans-serif;
    background: #0f172a;
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 2rem 1rem;
    gap: 1.5rem;
}

.slide {
    width: 900px;
    min-height: 506px;
    background: #f8fafc;
    border-radius: 12px;
    box-shadow: 0 4px 24px rgba(0,0,0,0.4);
    padding: 3rem 3.5rem;
    position: relative;
    overflow: hidden;
    page-break-after: always;
}

.slide.cover {
    background: linear-gradient(135deg, #1e40af 0%, #0891b2 100%);
    color: white;
    display: flex;
    flex-direction: column;
    justify-content: center;
}
.slide.cover h1, .slide.cover h2, .slide.cover p,
.slide.cover blockquote { color: white; border-color: rgba(255,255,255,0.3); }

.slide-num {
    position: absolute;
    bottom: 1rem;
    right: 1.5rem;
    font-size: 0.75rem;
    color: #94a3b8;
}

h1 { font-size: 2rem; color: #1e40af; margin-bottom: 1rem; line-height: 1.2; }
h2 { font-size: 1.4rem; color: #0f172a; margin-bottom: 1.2rem;
     border-bottom: 2px solid #e2e8f0; padding-bottom: 0.4rem; }
h3 { font-size: 1.05rem; color: #1e40af; margin: 1rem 0 0.5rem; }

p  { font-size: 0.95rem; color: #334155; line-height: 1.7; margin-bottom: 0.8rem; }

ul, ol { padding-left: 1.4rem; margin-bottom: 0.8rem; }
li { font-size: 0.92rem; color: #334155; line-height: 1.6; margin-bottom: 0.25rem; }

code {
    background: #f1f5f9;
    border: 1px solid #e2e8f0;
    border-radius: 4px;
    padding: 1px 5px;
    font-family: 'Cascadia Code', Consolas, monospace;
    font-size: 0.85em;
    color: #0f172a;
}

pre {
    background: #0f172a;
    border-radius: 8px;
    padding: 1.2rem 1.4rem;
    overflow-x: auto;
    margin: 0.8rem 0;
}
pre code {
    background: none;
    border: none;
    color: #e2e8f0;
    font-size: 0.82rem;
    line-height: 1.6;
}

table { width: 100%; border-collapse: collapse; margin: 0.8rem 0; font-size: 0.88rem; }
th { background: #1e40af; color: white; padding: 0.5rem 0.8rem; text-align: left; }
td { padding: 0.45rem 0.8rem; border-bottom: 1px solid #e2e8f0; color: #334155; }
tr:nth-child(even) td { background: #f8fafc; }

blockquote {
    border-left: 4px solid #3b82f6;
    padding: 0.6rem 1rem;
    background: #eff6ff;
    border-radius: 0 6px 6px 0;
    margin: 0.8rem 0;
}
blockquote p { color: #1e40af; margin: 0; }

strong { color: #0f172a; }

@media print {
    body { background: white; padding: 0; gap: 0; }
    .slide {
        box-shadow: none;
        border-radius: 0;
        page-break-after: always;
        width: 100%;
        min-height: 100vh;
    }
}
"""


def strip_frontmatter(text: str) -> tuple[dict, str]:
    """Remove YAML frontmatter and return (meta, body)."""
    if not text.startswith("---"):
        return {}, text
    end = text.find("---", 3)
    if end == -1:
        return {}, text
    front = text[3:end].strip()
    body = text[end + 3:].lstrip("\n")
    meta: dict = {}
    for line in front.splitlines():
        if ":" in line:
            k, _, v = line.partition(":")
            meta[k.strip()] = v.strip()
    return meta, body


def slide_class(html: str, idx: int) -> str:
    """Detect if this is a cover slide."""
    if idx == 0 or "<!-- _class: cover -->" in html:
        return "slide cover"
    return "slide"


def convert(src: Path, dst: Path) -> None:
    text = src.read_text(encoding="utf-8")
    _, body = strip_frontmatter(text)

    # Split on horizontal rules that Marp uses as slide separators
    # (lines that are exactly "---" between slides)
    raw_slides = re.split(r"\n---\n", body)

    slide_html_parts: list[str] = []
    for i, raw in enumerate(raw_slides):
        raw = raw.strip()
        # Remove per-slide class directives
        raw = re.sub(r"<!--.*?-->", "", raw).strip()
        html_body = md_lib.markdown(
            raw,
            extensions=["tables", "fenced_code", "nl2br"],
        )
        cls = "slide cover" if (i == 0 or i == len(raw_slides) - 1) else "slide"
        slide_html_parts.append(
            f'<section class="{cls}">'
            f"{html_body}"
            f'<span class="slide-num">{i + 1} / {len(raw_slides)}</span>'
            f"</section>"
        )

    html = f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>의료 마케팅 AI 어시스턴트 — 포트폴리오</title>
<style>{CSS}</style>
</head>
<body>
{"".join(slide_html_parts)}
</body>
</html>"""

    dst.write_text(html, encoding="utf-8")
    print(f"OK  {len(raw_slides)} slides -> {dst}")


if __name__ == "__main__":
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("docs/portfolio.md")
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else src.with_suffix(".html")
    convert(src, dst)
