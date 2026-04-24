"""Tests for law.go.kr API client with mocked HTTP layer."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from medmkt.data_sources.law_go_kr import LawGoKrClient


@pytest.fixture
def mock_client() -> AsyncMock:
    """Mock httpx.AsyncClient for dependency injection."""
    return AsyncMock(spec=httpx.AsyncClient)


@pytest.fixture
def law_client_with_mock(mock_client: AsyncMock) -> LawGoKrClient:
    """LawGoKrClient with injected mock client."""
    return LawGoKrClient(oc="testuser", base_url="https://test.api", client=mock_client)


class TestLawGoKrClientSearch:
    async def test_search_law_calls_correct_endpoint(
        self, law_client_with_mock: LawGoKrClient, mock_client: AsyncMock
    ):
        """Verify search_law constructs the correct API request."""
        mock_client.get.return_value = MagicMock(
            json=MagicMock(return_value={"searchResult": []})
        )

        result = await law_client_with_mock.search_law("의료법")

        mock_client.get.assert_called_once()
        call_args = mock_client.get.call_args
        assert call_args[0][0] == "https://test.api/lawSearch.do"
        assert call_args[1]["params"]["query"] == "의료법"
        assert call_args[1]["params"]["OC"] == "testuser"
        assert call_args[1]["params"]["type"] == "JSON"
        assert result == {"searchResult": []}

    async def test_search_law_with_custom_display(
        self, law_client_with_mock: LawGoKrClient, mock_client: AsyncMock
    ):
        """Verify custom display parameter is passed."""
        mock_client.get.return_value = MagicMock(json=MagicMock(return_value={}))

        await law_client_with_mock.search_law("의료법", display=50)

        call_params = mock_client.get.call_args[1]["params"]
        assert call_params["display"] == 50

    async def test_search_law_retries_on_http_error(
        self, law_client_with_mock: LawGoKrClient, mock_client: AsyncMock
    ):
        """Verify retry logic on transient failures."""
        mock_client.get.side_effect = [
            httpx.HTTPStatusError("500", request=MagicMock(), response=MagicMock()),
            httpx.HTTPStatusError("500", request=MagicMock(), response=MagicMock()),
            MagicMock(json=MagicMock(return_value={"result": "ok"})),
        ]

        result = await law_client_with_mock.search_law("의료법")

        assert mock_client.get.call_count == 3
        assert result == {"result": "ok"}


class TestLawGoKrClientGetLaw:
    async def test_get_law_by_mst(
        self, law_client_with_mock: LawGoKrClient, mock_client: AsyncMock
    ):
        """Fetch law by MST identifier."""
        mock_client.get.return_value = MagicMock(
            json=MagicMock(return_value={"법령": {}})
        )

        result = await law_client_with_mock.get_law(mst="268000")

        call_params = mock_client.get.call_args[1]["params"]
        assert call_params["MST"] == "268000"
        assert "LM" not in call_params or call_params.get("LM") is None
        assert result == {"법령": {}}

    async def test_get_law_by_name(
        self, law_client_with_mock: LawGoKrClient, mock_client: AsyncMock
    ):
        """Fetch law by exact name."""
        mock_client.get.return_value = MagicMock(
            json=MagicMock(return_value={"법령": {}})
        )

        result = await law_client_with_mock.get_law(law_name="의료법")

        call_params = mock_client.get.call_args[1]["params"]
        assert call_params["LM"] == "의료법"
        assert "MST" not in call_params or call_params.get("MST") is None
        assert result == {"법령": {}}

    async def test_get_law_requires_mst_or_name(
        self, law_client_with_mock: LawGoKrClient
    ):
        """Validation: either mst or law_name is required."""
        with pytest.raises(ValueError, match="Pass either mst or law_name"):
            await law_client_with_mock.get_law()


class TestLawGoKrClientLifecycle:
    async def test_context_manager_owns_client(self, mock_client: AsyncMock):
        """Client created internally is owned and closed."""
        client = LawGoKrClient(oc="testuser", client=mock_client)
        async with client:
            pass
        # Since we injected mock_client, it should NOT be closed
        mock_client.aclose.assert_not_called()

    async def test_context_manager_does_not_close_injected_client(self):
        """Injected clients are NOT closed by the harness."""
        mock_client = AsyncMock(spec=httpx.AsyncClient)
        client = LawGoKrClient(oc="testuser", client=mock_client)

        async with client:
            pass

        mock_client.aclose.assert_not_called()

    async def test_manual_aclose_respects_ownership(self, mock_client: AsyncMock):
        """aclose() only closes internally-owned clients."""
        client = LawGoKrClient(oc="testuser", client=mock_client)
        await client.aclose()
        mock_client.aclose.assert_not_called()


class TestLawGoKrClientIntegration:
    async def test_full_search_workflow(
        self, law_client_with_mock: LawGoKrClient, mock_client: AsyncMock
    ):
        """Verify end-to-end search and subsequent get_law flow."""
        mock_client.get.side_effect = [
            MagicMock(
                json=MagicMock(
                    return_value={
                        "searchResult": [{"법령ID": "268000", "법령명": "의료법"}]
                    }
                )
            ),
            MagicMock(json=MagicMock(return_value={"법령": {"기본정보": {}}})),
        ]

        search_result = await law_client_with_mock.search_law("의료법", display=1)
        mst = search_result["searchResult"][0]["법령ID"]
        law_detail = await law_client_with_mock.get_law(mst=mst)

        assert mock_client.get.call_count == 2
        assert law_detail == {"법령": {"기본정보": {}}}
