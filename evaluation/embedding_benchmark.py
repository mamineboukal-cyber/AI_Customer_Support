"""Compare embedding models on the knowledge base, with no database and no Gemini.

Each question of evaluation/dataset.json whose answer is in a knowledge base document
(not the catalog) is embedded and compared with every chunk of data/knowledge_base, as
search() would; a hit is a top-k chunk from the expected document. The same questions
exist in five languages, so the table shows how well each model crosses from Arabic,
French or Darija to the English documents.

    python -m evaluation.embedding_benchmark
    python -m evaluation.embedding_benchmark --models intfloat/multilingual-e5-small \
        sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2

Downloads the models on first use (Hugging Face). No API key needed.
"""
import argparse
from pathlib import Path

import numpy as np

from app.embeddings.embedding import _prefixes
from app.ingestion.chunk_documents import split_text
from app.ingestion.loaders import load_text
from evaluation.run_ragas import LANGS, load_dataset

KNOWLEDGE_BASE = Path(__file__).resolve().parents[1] / "data" / "knowledge_base"
DEFAULT_MODELS = (
    "BAAI/bge-small-en-v1.5",
    "intfloat/multilingual-e5-small",
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
)


def chunks():
    """(document file name, chunk text) for every chunk of the knowledge base."""
    return [(path.name, chunk)
            for path in sorted(KNOWLEDGE_BASE.iterdir()) if path.suffix in (".md", ".pdf")
            for chunk in split_text(load_text(path))]


def questions(items=None):
    """(language, question, expected document) for the questions answered by a document."""
    items = load_dataset() if items is None else items
    return [(i["lang"], i["question"], i["source"]) for i in items
            if i["source"] and not i["source"].endswith(".csv")]


def hits(similarity, expected, sources, k):
    """For each question (a row of similarity), is a chunk of its document in the top k?"""
    top = np.argsort(-similarity, axis=1)[:, :k]
    return [any(sources[j] == want for j in row) for row, want in zip(top, expected, strict=True)]


def evaluate(model_name, encode=None):
    """{language or "all": (hit@1, hit@3)} for one model."""
    if encode is None:
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer(model_name)

        def encode(texts):
            return model.encode(texts, normalize_embeddings=True)

    query_prefix, passage_prefix = _prefixes(model_name)
    kb = chunks()
    sources = [name for name, _ in kb]
    asked = questions()
    passages = np.asarray(encode([passage_prefix + text for _, text in kb]))
    queries = np.asarray(encode([query_prefix + q for _, q, _ in asked]))
    similarity = queries @ passages.T
    expected = [want for _, _, want in asked]
    at1, at3 = hits(similarity, expected, sources, 1), hits(similarity, expected, sources, 3)
    result = {}
    for lang in LANGS + ("all",):
        idx = [n for n, (lng, _, _) in enumerate(asked) if lang in ("all", lng)]
        if idx:
            result[lang] = (sum(at1[n] for n in idx) / len(idx),
                            sum(at3[n] for n in idx) / len(idx))
    return result


def table(results):
    langs = [lang for lang in LANGS + ("all",) if any(lang in r for r in results.values())]
    lines = ["| model | " + " | ".join(langs) + " |", "|---|" + "---|" * len(langs)]
    for name, result in results.items():
        cells = [f"{result[lang][0]:.2f} / {result[lang][1]:.2f}" for lang in langs]
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n\nEach cell: hit@1 / hit@3."


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--models", nargs="+", default=list(DEFAULT_MODELS))
    args = parser.parse_args(argv)
    print(table({name: evaluate(name) for name in args.models}))


if __name__ == "__main__":
    main()
