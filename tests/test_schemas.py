from medmkt.schemas import LawArticle, ViolationReport
from medmkt.schemas.regulation import ViolationFinding


def test_law_article_citation():
    art = LawArticle(
        law_name="의료법",
        article_no="제56조",
        clause_no="제2항 제1호",
        text="의료광고 금지 항목...",
    )
    assert art.citation == "의료법 제56조 제2항 제1호"


def test_violation_report_roundtrip():
    report = ViolationReport(
        copy="100% 완치 보장",
        product_category="medical",
        findings=[
            ViolationFinding(
                span="100% 완치",
                article_citation="의료법 제56조",
                severity="high",
                rationale="치료효과 보장 문구는 의료광고 금지 사항.",
                suggested_fix="임상 근거에 기반한 표현으로 변경하세요.",
            )
        ],
        overall_verdict="fail",
        evaluated_with="unit-test",
    )
    dumped = report.model_dump()
    restored = ViolationReport.model_validate(dumped)
    assert restored.findings[0].severity == "high"
