"""Tests for CLI commands with injected dependencies."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from typer.testing import CliRunner

from medmkt.cli import app


@pytest.fixture
def cli_runner() -> CliRunner:
    """Typer CLI test runner."""
    return CliRunner()


class TestShowArticleCommand:
    def test_show_article_requires_arguments(self, cli_runner: CliRunner):
        """show-article command requires law_name and article_no."""
        result = cli_runner.invoke(app, ["show-article"])
        assert result.exit_code != 0

    def test_show_article_notfound(self, cli_runner: CliRunner):
        """Graceful error when article doesn't exist."""
        result = cli_runner.invoke(app, ["show-article", "nonexistent", "제1조"])
        assert result.exit_code != 0
        assert "not found" in result.stdout.lower() or "not found" in result.stderr.lower()

    @patch("medmkt.cli.parse_all")
    def test_show_article_displays_content(
        self, mock_parse_all: MagicMock, cli_runner: CliRunner
    ):
        """show-article displays article text and metadata."""
        from medmkt.schemas.regulation import LawArticle
        from datetime import date

        mock_article = LawArticle(
            law_name="의료법",
            law_id="268000",
            article_no="제56조",
            clause_no=None,
            granularity="article",
            text="의료광고를 금지한다.",
            title="의료광고의 금지",
            part="제3편",
            chapter="제2장",
            section=None,
            sub_section=None,
            effective_date=date(2023, 7, 1),
            proclamation_date=date(2023, 1, 1),
        )
        mock_parse_all.return_value = {
            "의료법": [mock_article]
        }

        result = cli_runner.invoke(app, ["show-article", "의료법", "제56조"])

        assert result.exit_code == 0
        assert "의료법 제56조" in result.stdout
        assert "의료광고의 금지" in result.stdout or "의료광고를 금지한다" in result.stdout


class TestParseLawsCommand:
    @patch("medmkt.cli.parse_all")
    def test_parse_laws_summary(
        self, mock_parse_all: MagicMock, cli_runner: CliRunner
    ):
        """parse-laws displays summary of parsed articles."""
        from medmkt.schemas.regulation import LawArticle
        from datetime import date

        mock_articles = [
            LawArticle(
                law_name="의료법",
                law_id="268000",
                article_no="제1조",
                clause_no=None,
                granularity="article",
                text="(목적)",
                title="목적",
                part=None,
                chapter=None,
                section=None,
                sub_section=None,
                effective_date=date(2023, 7, 1),
                proclamation_date=date(2023, 1, 1),
            ),
            LawArticle(
                law_name="의료법",
                law_id="268000",
                article_no="제56조",
                clause_no=None,
                granularity="article",
                text="의료광고",
                title="광고 규제",
                part="제3편",
                chapter="제2장",
                section=None,
                sub_section=None,
                effective_date=date(2023, 7, 1),
                proclamation_date=date(2023, 1, 1),
            ),
        ]
        mock_parse_all.return_value = {"의료법": mock_articles}

        result = cli_runner.invoke(app, ["parse-laws"])

        assert result.exit_code == 0
        assert "의료법" in result.stdout
        assert "2 articles" in result.stdout

    @patch("medmkt.cli.get_settings")
    @patch("medmkt.cli.parse_all")
    def test_parse_laws_no_files(
        self, mock_parse_all: MagicMock, mock_get_settings: MagicMock, cli_runner: CliRunner
    ):
        """parse-laws handles missing law files gracefully."""
        mock_settings = MagicMock()
        mock_settings.laws_dir = Path("/nonexistent")
        mock_get_settings.return_value = mock_settings
        mock_parse_all.return_value = {}

        result = cli_runner.invoke(app, ["parse-laws"])

        assert result.exit_code == 0
        assert "No law files" in result.stdout
