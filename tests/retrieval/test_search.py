"""Hybrid search (app/retrieval/search.py): vectors and keywords merged by rank. The vectors
come from a fake embedder (one dimension per word), so no model is loaded."""
import hashlib
import re

import numpy as np
import pytest

from app.retrieval import search as search_module
from app.retrieval.embeddings import MODEL_NAME
from app.retrieval.search import MIN_CHUNKS_FOR_COMMON, RRF_K, fuse, keyword_query, search


def fake_embed(text):
    vector = np.zeros(384)
    for word in re.findall(r"\w+", text.lower()):
        vector[int(hashlib.sha256(word.encode()).hexdigest(), 16) % 384] += 1.0
    norm = np.linalg.norm(vector)
    return vector / norm if norm else vector


@pytest.fixture
def chunks(memory_db, monkeypatch):
    """chunks(text, ...): the only chunks of the knowledge base, embedded by fake_embed."""
    monkeypatch.setattr(search_module, "embed_query", fake_embed)
    memory_db.execute("TRUNCATE document_chunks, documents RESTART IDENTITY CASCADE")

    def install(*texts, model=MODEL_NAME):
        document_id = memory_db.execute(
            "INSERT INTO documents (title, category, content, source_name, content_hash) "
            "VALUES ('t', 'c', 'x', 'doc', %s) "
            "ON CONFLICT (source_name) DO UPDATE SET title = 't' RETURNING id",
            ("d" * 64,),
        ).fetchone()[0]
        for i, text in enumerate(texts):
            memory_db.execute(
                "INSERT INTO document_chunks "
                "(document_id, content, chunk_index, embedding, embedding_model) "
                "VALUES (%s, %s, %s, %s, %s)",
                (document_id, text, i, fake_embed(text), model),
            )

    yield install
    memory_db.execute("TRUNCATE document_chunks, documents RESTART IDENTITY CASCADE")


def test_keyword_query_matches_any_word_and_cannot_inject_operators():
    assert keyword_query("X1 price?") == "'x1' | 'price'"
    assert keyword_query("a ! & | :*") is None
    assert keyword_query("price PRICE price") == "'price'"
    assert keyword_query("شحال ثمن") == "'شحال' | 'ثمن'"


def test_keyword_query_skips_the_given_words_unless_none_would_be_left():
    assert keyword_query("How long is the warranty", skip={"the", "is"}) == "'how' | 'long' | 'warranty'"
    assert keyword_query("the the", skip={"the"}) == "'the'"


def test_fuse_adds_the_scores_of_both_lists():
    fused = fuse([[(1, "a"), (2, "b")], [(2, "b"), (3, "c")]])
    assert [text for text, _ in fused] == ["b", "a", "c"]
    assert fused[0][1] == pytest.approx(1 / (RRF_K + 2) + 1 / (RRF_K + 1))


def test_fuse_ties_keep_the_order_of_the_first_list():
    assert [t for t, _ in fuse([[(1, "a")], [(2, "b")]])] == ["a", "b"]


def test_a_chunk_found_by_both_searches_comes_first(chunks):
    chunks("Delivery to Tangier takes 2 to 3 business days.",
           "We deliver to every city in Morocco.",
           "Cash on delivery is accepted.")
    results = search("Tangier delivery")
    assert results[0][0].startswith("Delivery to Tangier")


def test_an_exact_word_is_found_by_keyword(chunks, monkeypatch):
    # vectors that know nothing: only the keyword search can find PayPal
    monkeypatch.setattr(search_module, "embed_query", lambda text: np.ones(384) / np.sqrt(384))
    chunks("Returns within 14 days.", "We do not accept PayPal.", "Free shipping above 500 MAD.")
    assert search("paypal", limit=1)[0][0] == "We do not accept PayPal."


def test_chunks_of_another_embedding_model_are_ignored(chunks):
    chunks("Tangier: 2 to 3 business days.", model="some/old-model")
    assert search("Tangier") == []


def test_limit_and_scores_best_first(chunks):
    chunks(*(f"chunk number {i} about delivery" for i in range(6)))
    results = search("delivery", limit=3)
    assert len(results) == 3
    assert [s for _, s in results] == sorted((s for _, s in results), reverse=True)


def keyword_ranking_of(question, monkeypatch):
    """The keyword list search() fuses, as texts, best first."""
    ranking = []
    real_fuse = search_module.fuse

    def spy(rankings, with_ids=False):
        ranking.extend(text for _, text in rankings[1])
        return real_fuse(rankings, with_ids)

    monkeypatch.setattr(search_module, "fuse", spy)
    search(question)
    return ranking


# Other chunks of the knowledge base: every one has "the", none has "warranty".
FILLER = [f"The order {i} is on its way and the courier calls the customer."
          for i in range(MIN_CHUNKS_FOR_COMMON)]


def test_words_in_most_chunks_do_not_rank_keyword_hits(chunks, monkeypatch):
    # 'simple' keeps "the": counted, the long chunk that repeats it came first (CI:
    # "How long is the warranty on a laptop?" missed the warranty periods).
    long_chunk = "The warranty starts on the day of the delivery, the day the customer gets the parcel."
    answer = "How long is the warranty on a laptop? Laptops: 24 months."
    chunks(long_chunk, answer, *FILLER)
    ranking = keyword_ranking_of("How long is the warranty on a laptop?", monkeypatch)
    assert ranking[:2] == [answer, long_chunk]


def test_a_small_knowledge_base_keeps_every_word(chunks, monkeypatch):
    chunks("the price", "a phone")
    assert keyword_ranking_of("the", monkeypatch) == ["the price"]
