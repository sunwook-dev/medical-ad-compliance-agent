"""Parse raw law.go.kr JSON into structured LawArticle objects.

Input shape (law.go.kr DRF `lawService.do?type=JSON`):

    {"법령": {
        "기본정보": {"법령명_한글": "...", "법령ID": "...", ...},
        "조문": {"조문단위": [
            {"조문번호": "56", "조문가지번호": "0",
             "조문제목": "...", "조문내용": "...",
             "항": [{"항번호": "2", "항내용": "...",
                     "호": [{"호번호": "1", "호내용": "..."}]}]}
        ]}
    }}

The response is inconsistent: single items may arrive as dicts instead of lists,
and clause collections (`항`, `호`) may be absent entirely on articles with only
prose body. The helpers below normalise both.

Output: a flat list of `LawArticle` objects, one per article and one per
constituent paragraph/item, each carrying the parent article context for
unambiguous citation.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime
from pathlib import Path
from typing import Any

from medmkt.schemas.regulation import LawArticle
from medmkt.utils import get_logger

logger = get_logger(__name__)


def _to_list(value: Any) -> list[Any]:
    """Normalise law.go.kr's inconsistent list-or-scalar containers."""
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _parse_date(raw: str | None) -> date | None:
    if not raw:
        return None
    raw = str(raw).strip()
    if not raw or raw == "0":
        return None
    for fmt in ("%Y%m%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    logger.warning("date_parse_failed", raw=raw)
    return None


def _article_no(article: dict[str, Any]) -> str:
    """Format 조문번호 (+ 가지번호 if present) as a Korean citation token."""
    main = str(article.get("조문번호", "")).strip()
    branch = str(article.get("조문가지번호", "0")).strip()
    if not main:
        return ""
    base = f"제{main}조"
    if branch and branch != "0":
        base += f"의{branch}"
    return base


def _paragraph_no(paragraph: dict[str, Any]) -> str:
    n = str(paragraph.get("항번호", "")).strip()
    return f"제{n}항" if n else ""


def _item_no(item: dict[str, Any]) -> str:
    n = str(item.get("호번호", "")).strip()
    return f"제{n}호" if n else ""


def _compose_article_text(article: dict[str, Any]) -> str:
    """Build the full textual body of an article including its 항/호."""
    parts: list[str] = []
    body = (article.get("조문내용") or "").strip()
    if body:
        parts.append(body)

    for para in _to_list(article.get("항")):
        pno = _paragraph_no(para)
        ptext = (para.get("항내용") or "").strip()
        if pno and ptext and not ptext.startswith(pno):
            parts.append(f"{pno} {ptext}")
        elif ptext:
            parts.append(ptext)

        for item in _to_list(para.get("호")):
            ino = _item_no(item)
            itext = (item.get("호내용") or "").strip()
            if ino and itext:
                parts.append(f"  {ino} {itext}")
            elif itext:
                parts.append(f"  {itext}")

    return "\n".join(parts).strip()


def _infer_hierarchy(article: dict[str, Any]) -> dict[str, str | None]:
    """law.go.kr exposes 편/장/절 inconsistently; take what we can find.

    A few possible hints:
      - '조문참고자료' sometimes carries the chapter breadcrumb.
      - Some responses include '편장절' fields on each article. Accept either.
    """
    out: dict[str, str | None] = {
        "part": article.get("편") or None,
        "chapter": article.get("장") or None,
        "section": article.get("절") or None,
        "sub_section": article.get("관") or None,
    }
    raw_ref = article.get("조문참고자료") or ""
    if isinstance(raw_ref, list):
        raw_ref = " ".join(str(x) for x in raw_ref if x)
    ref = str(raw_ref).strip()
    if ref:
        for token in ref.split():
            if token.endswith("편") and not out["part"]:
                out["part"] = token
            elif token.endswith("장") and not out["chapter"]:
                out["chapter"] = token
            elif token.endswith("절") and not out["section"]:
                out["section"] = token
            elif token.endswith("관") and not out["sub_section"]:
                out["sub_section"] = token
    return out


def parse_law_payload(payload: dict[str, Any]) -> list[LawArticle]:
    """Convert a raw law.go.kr payload into a flat LawArticle list.

    Emits three levels per article (article, paragraph, item) so downstream
    indexers can choose chunk granularity without re-parsing.
    """
    if "법령" not in payload:
        raise ValueError("Missing '법령' root - is this a DRF law payload?")
    root = payload["법령"]
    basic = root.get("기본정보") or {}

    law_name = (basic.get("법령명_한글") or basic.get("법령명") or "").strip()
    if not law_name:
        raise ValueError("Missing 법령명_한글 in 기본정보.")
    law_id = str(basic.get("법령ID") or basic.get("법령일련번호") or "") or None
    effective = _parse_date(basic.get("시행일자"))
    proclaimed = _parse_date(basic.get("공포일자"))

    articles_section = root.get("조문") or {}
    articles_raw = _to_list(articles_section.get("조문단위"))

    out: list[LawArticle] = []
    for art in articles_raw:
        if (art.get("조문여부") or "조문") != "조문":
            continue  # skip 편장절 headers when flagged as such
        art_no = _article_no(art)
        if not art_no:
            continue

        hierarchy = _infer_hierarchy(art)
        title = (art.get("조문제목") or "").strip() or None
        common = dict(
            law_name=law_name,
            law_id=law_id,
            article_no=art_no,
            title=title,
            effective_date=effective,
            proclamation_date=proclaimed,
            **hierarchy,
        )

        # Article-level node (full text, including nested 항/호)
        out.append(
            LawArticle(
                **common,
                clause_no=None,
                granularity="article",
                text=_compose_article_text(art) or (art.get("조문내용") or "").strip(),
            )
        )

        # Paragraph-level (항) + Item-level (호) nodes for precise citation
        for para in _to_list(art.get("항")):
            pno = _paragraph_no(para)
            ptext = (para.get("항내용") or "").strip()
            if pno and ptext:
                out.append(
                    LawArticle(
                        **common,
                        clause_no=pno,
                        granularity="paragraph",
                        text=ptext,
                    )
                )
            for item in _to_list(para.get("호")):
                ino = _item_no(item)
                itext = (item.get("호내용") or "").strip()
                if pno and ino and itext:
                    out.append(
                        LawArticle(
                            **common,
                            clause_no=f"{pno} {ino}",
                            granularity="item",
                            text=itext,
                        )
                    )

    logger.info(
        "parsed_law",
        law=law_name,
        articles=sum(1 for a in out if a.granularity == "article"),
        paragraphs=sum(1 for a in out if a.granularity == "paragraph"),
        items=sum(1 for a in out if a.granularity == "item"),
    )
    return out


def parse_law_file(path: Path) -> list[LawArticle]:
    import json

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return parse_law_payload(payload)


def parse_all(laws_dir: Path) -> dict[str, list[LawArticle]]:
    """Parse every *.json in `laws_dir`, keyed by file stem."""
    out: dict[str, list[LawArticle]] = {}
    for p in sorted(Path(laws_dir).glob("*.json")):
        try:
            out[p.stem] = parse_law_file(p)
        except Exception as e:  # noqa: BLE001
            logger.error("parse_failed", file=str(p), error=str(e))
    return out


def iter_nodes_by_granularity(
    articles: Iterable[LawArticle], granularity: str = "article"
) -> list[LawArticle]:
    return [a for a in articles if a.granularity == granularity]
