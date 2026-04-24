"""Text embedding models with dependency injection for testing."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from llama_index.core.embeddings import BaseEmbedding


@runtime_checkable
class EmbedModel(Protocol):
    """Minimal embedding interface — testable via duck typing."""

    def get_text_embedding_batch(
        self, texts: list[str], show_progress: bool = False
    ) -> list[list[float]]:
        """Embed a batch of texts."""
        ...

    def get_query_embedding(self, query: str) -> list[float]:
        """Embed a single query."""
        ...


class HFEmbedder:
    """BAAI/bge-m3 wrapper. Actual model loaded lazily on first embed call."""

    def __init__(
        self,
        model_name: str = "BAAI/bge-m3",
        hf_home: str | None = None,
        _model: BaseEmbedding | None = None,
    ) -> None:
        """Initialize embedder with lazy loading.

        Args:
            model_name: HuggingFace model ID.
            hf_home: Cache directory for models.
            _model: For testing — inject a pre-built model mock.
        """
        self._model_name = model_name
        self._hf_home = hf_home
        self.__model = _model

    def _ensure_loaded(self) -> BaseEmbedding:
        """Load model on first call (lazy loading)."""
        if self.__model is None:
            from llama_index.embeddings.huggingface import HuggingFaceEmbedding

            if self._hf_home:
                os.environ.setdefault("TRANSFORMERS_CACHE", self._hf_home)
                os.environ.setdefault("HF_HOME", self._hf_home)

            self.__model = HuggingFaceEmbedding(
                model_name=self._model_name,
                trust_remote_code=True,
            )
        return self.__model

    def get_text_embedding_batch(
        self, texts: list[str], show_progress: bool = False
    ) -> list[list[float]]:
        """Embed a batch of texts."""
        return self._ensure_loaded().get_text_embedding_batch(
            texts, show_progress=show_progress
        )

    def get_query_embedding(self, query: str) -> list[float]:
        """Embed a single query."""
        return self._ensure_loaded().get_query_embedding(query)


def get_embed_model(settings: object | None = None) -> HFEmbedder:
    """Factory for embedder. Uses settings if provided, otherwise defaults.

    Args:
        settings: Settings object with embedding_model and hf_home attributes.

    Returns:
        HFEmbedder instance.
    """
    if settings is None:
        from medmkt.config import get_settings

        settings = get_settings()

    return HFEmbedder(
        model_name=getattr(settings, "embedding_model", "BAAI/bge-m3"),
        hf_home=getattr(settings, "hf_home", None),
    )
