"""Qdrant adapter tests using qdrant-client's in-memory local mode."""

from __future__ import annotations

import pytest

pytest.importorskip("qdrant_client")

from qdrant_client import QdrantClient  # noqa: E402

from agentic_commerce_platform.domain.data_models import VectorRecord  # noqa: E402
from agentic_commerce_platform.infrastructure.vector_store import QdrantVectorStore  # noqa: E402


def _store() -> QdrantVectorStore:
    return QdrantVectorStore(
        url="http://unused.invalid",
        collection="test-products",
        client=QdrantClient(":memory:"),
    )


def test_qdrant_store_upsert_search_delete_and_count() -> None:
    store = _store()
    store.upsert(
        VectorRecord(
            product_id="p-1",
            text="Python book",
            vector=[1.0, 0.0],
            embedding_model="test",
        )
    )
    store.upsert(
        VectorRecord(
            product_id="p-2",
            text="Coffee",
            vector=[0.0, 1.0],
            embedding_model="test",
        )
    )

    assert store.count() == 2
    hits = store.search([1.0, 0.0], top_k=2, score_threshold=0.5)
    assert [hit.product_id for hit in hits] == ["p-1"]
    assert hits[0].score == pytest.approx(1.0)
    assert hits[0].embedding_model == "test"

    store.delete("p-1")
    assert store.count() == 1
    assert store.search([1.0, 0.0], top_k=2, score_threshold=0.5) == []


def test_qdrant_store_replaces_existing_product_point() -> None:
    store = _store()
    store.upsert(
        VectorRecord(
            product_id="p-1",
            text="Old",
            vector=[1.0, 0.0],
            embedding_model="test",
        )
    )
    store.upsert(
        VectorRecord(
            product_id="p-1",
            text="Updated",
            vector=[0.0, 1.0],
            embedding_model="test",
        )
    )

    assert store.count() == 1
    assert store.search([0.0, 1.0], top_k=1, score_threshold=0.5)[0].product_id == "p-1"
