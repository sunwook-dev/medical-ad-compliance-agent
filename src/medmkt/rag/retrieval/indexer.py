"""Index TextNodes into Qdrant vector store."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from medmkt.utils import get_logger

if TYPE_CHECKING:
    from llama_index.core.schema import TextNode
    from llama_index.vector_stores.qdrant import QdrantVectorStore
    from qdrant_client import QdrantClient

    from medmkt.rag.retrieval.embedder import EmbedModel

logger = get_logger(__name__)

BGE_M3_DIM = 1024


def get_or_create_collection(
    client: QdrantClient,
    collection_name: str,
    dim: int = BGE_M3_DIM,
) -> None:
    """Create Qdrant collection if it doesn't exist. Idempotent.

    Args:
        client: Qdrant client instance.
        collection_name: Name of collection to create.
        dim: Vector dimensionality (default: 1024 for bge-m3).
    """
    from qdrant_client.models import Distance, VectorParams

    existing = {c.name for c in client.get_collections().collections}
    if collection_name not in existing:
        client.create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(size=dim, distance=Distance.COSINE),
        )
        logger.info("collection_created", name=collection_name, dim=dim)
    else:
        logger.info("collection_exists", name=collection_name)


class LawIndexer:
    """Index TextNode list into Qdrant via VectorStoreIndex."""

    def __init__(
        self,
        embed_model: EmbedModel,
        vector_store: QdrantVectorStore,
    ) -> None:
        """Initialize with injected dependencies.

        Args:
            embed_model: Embedding model (EmbedModel protocol).
            vector_store: Qdrant vector store instance.
        """
        self._embed_model = embed_model
        self._vector_store = vector_store

    def build_index(self, nodes: list[TextNode]) -> Any:
        """Vectorize nodes and store in Qdrant.

        Args:
            nodes: List of TextNode objects from chunking.

        Returns:
            VectorStoreIndex instance.
        """
        from llama_index.core import VectorStoreIndex
        from llama_index.core.storage.storage_context import StorageContext

        storage_ctx = StorageContext.from_defaults(
            vector_store=self._vector_store
        )
        index = VectorStoreIndex(
            nodes=nodes,
            storage_context=storage_ctx,
            embed_model=self._embed_model,  # type: ignore[arg-type]
            show_progress=True,
        )
        logger.info("index_built", node_count=len(nodes))
        return index


def build_index(
    nodes: list[TextNode],
    embed_model: EmbedModel,
    vector_store: QdrantVectorStore,
) -> Any:
    """Module-level convenience function for indexing.

    Args:
        nodes: List of TextNode objects.
        embed_model: Embedding model.
        vector_store: Qdrant vector store.

    Returns:
        VectorStoreIndex instance.
    """
    return LawIndexer(embed_model=embed_model, vector_store=vector_store).build_index(
        nodes
    )
