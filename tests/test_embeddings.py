import numpy as np
import pytest

from app.services.embeddings import EmbeddingService


class FakeTextEmbedding:
    embedding_size = 384

    def __init__(self, model_name):
        pass

    def embed(self, texts, batch_size):
        for _ in texts:
            yield np.zeros(384)

    def query_embed(self, query):
        yield np.zeros(384)


def test_embed_texts_returns_one_vector_per_input(monkeypatch):
    monkeypatch.setattr(
        "app.services.embeddings.TextEmbedding",
        FakeTextEmbedding,
    )
    service = EmbeddingService("fake-model", expected_dimension=384)

    vectors = service.embed_texts(["first text", "second text"])

    assert len(vectors) == 2
    assert all(len(vector) == 384 for vector in vectors)

def test_embed_query_returns_one_vector(monkeypatch):
    monkeypatch.setattr(
        "app.services.embeddings.TextEmbedding",
        FakeTextEmbedding,
    )
    service = EmbeddingService("fake-model", expected_dimension=384)

    vector = service.embed_query("How do I roll back?")

    assert len(vector) == 384

def test_wrong_expected_dimension_fails_fast(monkeypatch):
    monkeypatch.setattr(
        "app.services.embeddings.TextEmbedding",
        FakeTextEmbedding,
    )

    with pytest.raises(ValueError, match="EMBEDDING_DIMENSION is 128"):
        EmbeddingService("fake-model", expected_dimension=128)