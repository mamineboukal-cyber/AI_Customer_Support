"""evaluation/embedding_benchmark.py with a fake encoder: no model is downloaded."""
import numpy as np

from evaluation import embedding_benchmark as bench


def test_every_benchmark_question_has_a_document_in_the_knowledge_base():
    names = {name for name, _ in bench.chunks()}
    asked = bench.questions()
    assert asked and all(source in names for _, _, source in asked)


def test_hits_counts_a_chunk_of_the_expected_document_in_the_top_k():
    similarity = np.array([[0.9, 0.1, 0.5], [0.2, 0.3, 0.1]])
    sources = ["a.md", "b.md", "c.md"]
    assert bench.hits(similarity, ["c.md", "a.md"], sources, 1) == [False, False]
    assert bench.hits(similarity, ["c.md", "a.md"], sources, 2) == [True, True]


def test_evaluate_and_table_with_a_fake_encoder():
    def encode(texts):
        rng = np.random.default_rng(0)
        vectors = rng.normal(size=(len(texts), 8))
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)

    result = bench.evaluate("fake/model", encode=encode)
    assert set(result) >= {"en", "all"}
    assert all(0 <= a <= b <= 1 for a, b in result.values())
    assert bench.table({"fake/model": result}).splitlines()[2].startswith("| fake/model |")
