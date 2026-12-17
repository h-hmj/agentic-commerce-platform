"""Qdrant-backed vector store for the existing local VectorStore contract."""

from __future__ import annotations

import uuid
from typing import Any

from agentic_commerce_platform.domain.data_models import VectorHit, VectorRecord

__all__ = ["QdrantVectorStore"]


class QdrantVectorStore:
    """Store product vectors in a Qdrant collection.

    Qdrant point IDs are deterministic UUIDs derived from the collection and
    product_id; the public product_id is kept in the point payload. This keeps
    existing string product IDs such as ``p-001`` valid for Qdrant.
    """

    def __init__(
        self,
        *,
        url: str,
        collection: str,
        api_key: str | None = None,
        timeout_seconds: float = 10.0,
        client: Any | None = None,
    ) -> None:
        if not collection.strip():
            raise ValueError("collection must not be blank")
        if not url.strip():
            raise ValueError("Qdrant URL must not be blank")
        self._collection = collection
        if client is None:
            try:
                from qdrant_client import QdrantClient
            except ImportError as exc:
                raise RuntimeError(
                    "Qdrant mode requires the qdrant-client package; "
                    "install the project's qdrant extra."
                ) from exc
            client = QdrantClient(
                url=url,
                api_key=api_key or None,
                timeout=max(1, int(timeout_seconds)),
                # Local Qdrant must not be sent through a desktop HTTP proxy.
                trust_env=False,
            )
        self._client = client

    @property
    def collection(self) -> str:
        return self._collection

    def _point_id(self, product_id: str) -> str:
        return str(
            uuid.uuid5(
                uuid.NAMESPACE_URL,
                f"agentic-commerce:{self._collection}:{product_id}",
            )
        )

    def _ensure_collection(self, vector_size: int) -> None:
        from qdrant_client.models import Distance, VectorParams

        if not self._client.collection_exists(self._collection):
            self._client.create_collection(
                collection_name=self._collection,
                vectors_config=VectorParams(
                    size=vector_size,
                    distance=Distance.COSINE,
                ),
            )

    def upsert(self, record: VectorRecord) -> None:
        """Insert or replace one product vector in Qdrant."""
        from qdrant_client.models import PointStruct

        self._ensure_collection(len(record.vector))
        payload = {
            **record.payload,
            "product_id": record.product_id,
            "text": record.text,
            "embedding_model": record.embedding_model,
            "collection": self._collection,
        }
        self._client.upsert(
            collection_name=self._collection,
            points=[
                PointStruct(
                    id=self._point_id(record.product_id),
                    vector=list(record.vector),
                    payload=payload,
                )
            ],
            wait=True,
        )

    def search(
        self,
        vector: list[float],
        *,
        top_k: int,
        score_threshold: float,
    ) -> list[VectorHit]:
        """Search Qdrant and translate hits back to the local VectorHit model."""
        if not self._client.collection_exists(self._collection):
            return []
        if hasattr(self._client, "query_points"):
            response = self._client.query_points(
                collection_name=self._collection,
                query=list(vector),
                limit=top_k,
                score_threshold=score_threshold,
                with_payload=True,
            )
            points = response.points
        else:  # pragma: no cover - compatibility with older qdrant-client
            points = self._client.search(
                collection_name=self._collection,
                query_vector=list(vector),
                limit=top_k,
                score_threshold=score_threshold,
                with_payload=True,
            )
        hits: list[VectorHit] = []
        for point in points:
            payload = point.payload or {}
            product_id = payload.get("product_id")
            if not product_id:
                continue
            hits.append(
                VectorHit(
                    product_id=str(product_id),
                    score=max(0.0, min(1.0, float(point.score))),
                    embedding_model=(
                        str(payload["embedding_model"])
                        if payload.get("embedding_model") is not None
                        else None
                    ),
                )
            )
        return hits[:top_k]

    def delete(self, product_id: str) -> None:
        """Delete all points whose public product_id matches."""
        from qdrant_client.models import FieldCondition, Filter, MatchValue

        if not self._client.collection_exists(self._collection):
            return
        self._client.delete(
            collection_name=self._collection,
            points_selector=Filter(
                must=[
                    FieldCondition(
                        key="product_id",
                        match=MatchValue(value=product_id),
                    )
                ]
            ),
            wait=True,
        )

    def count(self) -> int:
        """Return the exact number of points in this collection."""
        if not self._client.collection_exists(self._collection):
            return 0
        result = self._client.count(
            collection_name=self._collection,
            exact=True,
        )
        return int(result.count)
