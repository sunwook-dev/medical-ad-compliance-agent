"""Tests for the law.go.kr JSON parser."""

from __future__ import annotations

from datetime import date

import pytest

from medmkt.rag.ingestion.parse import (
    _to_list,
    parse_law_file,
    parse_law_payload,
)
from medmkt.schemas.regulation import LawArticle


class TestHelpers:
    def test_to_list_handles_none(self):
        assert _to_list(None) == []

    def test_to_list_wraps_scalar(self):
        assert _to_list({"a": 1}) == [{"a": 1}]

    def test_to_list_passthrough(self):
        assert _to_list([1, 2, 3]) == [1, 2, 3]


class TestParseLawPayload:
    def test_basic_metadata(self, law_sample_payload):
        arts = parse_law_payload(law_sample_payload)
        assert arts, "parser should produce at least one article"
        first = arts[0]
        assert first.law_name == "의료법"
        assert first.law_id in {"000123", "268000"}
        assert first.effective_date == date(2023, 7, 1)
        assert first.proclamation_date == date(2023, 1, 1)

    def test_emits_three_granularities(self, law_sample_payload):
        arts = parse_law_payload(law_sample_payload)
        gran = {a.granularity for a in arts}
        assert {"article", "paragraph", "item"}.issubset(gran)

    def test_article_count(self, law_sample_payload):
        """Fixture has three articles: 제1조, 제56조, 제56조의2."""
        arts = parse_law_payload(law_sample_payload)
        article_level = [a for a in arts if a.granularity == "article"]
        nums = sorted({a.article_no for a in article_level})
        assert nums == ["제1조", "제56조", "제56조의2"]

    def test_branch_article_numbering(self, law_sample_payload):
        """제56조의2 must preserve the '의2' branch suffix."""
        arts = parse_law_payload(law_sample_payload)
        citations = {a.citation for a in arts if a.granularity == "article"}
        assert "의료법 제56조의2" in citations

    def test_item_text_preserved(self, law_sample_payload):
        arts = parse_law_payload(law_sample_payload)
        items = [a for a in arts if a.granularity == "item"]
        assert any("평가를 받지 아니한 신의료기술" in a.text for a in items)

    def test_paragraph_citation_format(self, law_sample_payload):
        arts = parse_law_payload(law_sample_payload)
        paras = [a for a in arts if a.granularity == "paragraph" and a.article_no == "제56조"]
        assert any(a.clause_no == "제2항" for a in paras)

    def test_item_citation_format(self, law_sample_payload):
        arts = parse_law_payload(law_sample_payload)
        items = [a for a in arts if a.granularity == "item" and a.article_no == "제56조"]
        assert {a.clause_no for a in items} == {
            "제2항 제1호",
            "제2항 제2호",
            "제2항 제3호",
            "제2항 제4호",
        }

    def test_article_text_combines_paragraphs_and_items(self, law_sample_payload):
        arts = parse_law_payload(law_sample_payload)
        art56 = next(
            a for a in arts if a.granularity == "article" and a.article_no == "제56조"
        )
        # All four banned ad types should appear in the composed body
        for fragment in (
            "신의료기술",
            "치료경험담",
            "거짓된 내용",
            "비교하는 내용",
        ):
            assert fragment in art56.text, f"expected fragment: {fragment}"

    def test_hierarchy_from_참고자료(self, law_sample_payload):
        arts = parse_law_payload(law_sample_payload)
        art56 = next(
            a for a in arts if a.granularity == "article" and a.article_no == "제56조"
        )
        assert art56.part == "제3편"
        assert art56.chapter == "제2장"
        assert art56.hierarchy_path == "제3편 > 제2장"

    def test_title_preserved(self, law_sample_payload):
        arts = parse_law_payload(law_sample_payload)
        art56 = next(
            a for a in arts if a.granularity == "article" and a.article_no == "제56조"
        )
        assert art56.title == "의료광고의 금지 등"

    def test_missing_root_raises(self):
        with pytest.raises(ValueError, match="법령"):
            parse_law_payload({"foo": "bar"})

    def test_article_without_paragraphs(self, law_sample_payload):
        arts = parse_law_payload(law_sample_payload)
        art1 = next(a for a in arts if a.article_no == "제1조" and a.granularity == "article")
        assert "국민의료" in art1.text

    def test_output_is_lawarticle(self, law_sample_payload):
        arts = parse_law_payload(law_sample_payload)
        assert all(isinstance(a, LawArticle) for a in arts)


class TestParseLawFile:
    def test_roundtrip_from_disk(self, law_sample_path):
        arts = parse_law_file(law_sample_path)
        assert arts
        assert arts[0].law_name == "의료법"
