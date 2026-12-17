"""The RAGAS evaluation set (evaluation/dataset.json) and the parts of its runner that need
no model. The evaluation itself calls Gemini and never runs here: see docs/reference.md,
section "RAGAS evaluation". Needs no database and no ragas install."""
import math
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest
from google.genai import types

import app.agent.respond as rag
from app.agent import graph as graph_module
from app.agent import llm, tools
from app.ingestion.loaders import load_text
from app.services.settings import SETTINGS, STORE_KEYS
from evaluation import run_ragas

DATA = Path(__file__).resolve().parents[1] / "data"
KNOWLEDGE_BASE = DATA / "knowledge_base"
ITEMS = run_ragas.load_dataset()


# --- the dataset ---------------------------------------------------------------------

def test_fifty_questions_ten_per_language():
    assert len(ITEMS) == 50
    assert Counter(item["lang"] for item in ITEMS) == {lang: 10 for lang in run_ragas.LANGS}


def test_every_language_asks_the_same_ten_questions():
    """Same intents in every language, so the per-language scores can be compared."""
    english = [item["intent"] for item in ITEMS if item["lang"] == "en"]
    assert len(set(english)) == 10
    for lang in run_ragas.LANGS:
        assert [item["intent"] for item in ITEMS if item["lang"] == lang] == english


def test_the_ten_questions_cover_every_route_of_the_bot():
    english = [item["case"] for item in ITEMS if item["lang"] == "en"]
    assert Counter(english) == {"answer": 6, "not_offered": 2, "admin_inquiry": 1,
                                "handoff": 1}
    for item in ITEMS:
        same = next(i for i in ITEMS if i["lang"] == "en" and i["intent"] == item["intent"])
        assert item["case"] == same["case"]


def test_ids_unique_and_fields_filled():
    assert len({item["id"] for item in ITEMS}) == len(ITEMS)
    for item in ITEMS:
        assert item["id"].startswith(item["lang"] + "-")
        assert item["question"].strip() and item["reference"].strip()


@pytest.mark.parametrize("item", ITEMS, ids=[item["id"] for item in ITEMS])
def test_reference_facts_come_from_the_documents(item):
    """Each key number of a reference answer is written in its source document,
    so the references stay grounded when the documents change."""
    if item["source"] is None:  # a complaint: no document is about it
        assert item["case"] == "handoff" and not item["facts"]
        return
    # product facts are in the catalog file, everything else in a knowledge base document
    if item["source"].endswith(".csv"):
        document = (DATA / "catalog" / item["source"]).read_text(encoding="utf-8")
    else:
        document = load_text(KNOWLEDGE_BASE / item["source"])  # .md or .pdf
    for fact in item["facts"]:
        assert fact in document, f"{fact} not in {item['source']}"
        assert fact in item["reference"], f"{fact} not in the reference"


# --- respond() exposes what it retrieved ------------------------------------------------

def test_respond_returns_the_search_results_as_contexts(monkeypatch):
    found = ["Product: Wireless Headphones X1\nPrice: 499 MAD"]
    turns = [[SimpleNamespace(name="search_documents", args={"query": "X1 price"})],
             "The X1 costs 499 MAD."]

    def generate(contents, config=None):
        turn = turns.pop(0)
        if isinstance(turn, str):
            return SimpleNamespace(function_calls=None, text=turn)
        content = types.Content(role="model", parts=[types.Part(text="(tool calls)")])
        return SimpleNamespace(function_calls=turn, text=None,
                               candidates=[SimpleNamespace(content=content)])

    monkeypatch.setattr(llm, "_generate", generate)
    monkeypatch.setattr(graph_module, "_run_search", lambda query: (tools.search_block(found), found))
    monkeypatch.setattr(rag, "store_facts", lambda: {k: SETTINGS[k].default for k in STORE_KEYS})

    result = rag.respond("How much is the X1?")

    assert result.reply == "The X1 costs 499 MAD."
    assert result.contexts == tuple(found)
    # contexts are left out of ==, so replies compare as before
    assert result == rag.AnswerResult("The X1 costs 499 MAD.", None)


# --- the runner without a model ------------------------------------------------------

def test_answers_are_saved_and_errors_asked_again(tmp_path):
    out = tmp_path / "answers.jsonl"
    items = run_ragas.select(ITEMS, "fr", 2)
    replies = iter([
        rag.AnswerResult("499 MAD.", contexts=("Price: 499 MAD",)),
        rag.AnswerResult("Sorry, something went wrong.", None, "error"),
        rag.AnswerResult("Oui, 8 en stock.", contexts=("Stock: 8",)),
    ])
    def respond(question):
        return next(replies)

    run_ragas.run_answers(items, respond, delay=0, out=out)
    run_ragas.run_answers(items, respond, delay=0, out=out)  # only the error again

    saved = run_ragas.read_jsonl(out)
    assert saved["fr-01"]["contexts"] == ["Price: 499 MAD"]
    assert saved["fr-01"]["route_ok"] is True
    assert saved["fr-02"]["kind"] == "normal"
    assert saved["fr-02"]["response"] == "Oui, 8 en stock."


@pytest.mark.parametrize("case, kind, topic, ok", [
    ("answer", "normal", None, True),
    ("not_offered", "normal", None, True),
    ("answer", "handoff", None, False),
    ("answer", "normal", "x1 price", False),
    ("admin_inquiry", "normal", "x1 noise cancelling", True),
    ("admin_inquiry", "normal", None, False),
    ("handoff", "handoff", None, True),
    ("handoff", "normal", None, False),
    ("answer", "error", None, False),
])
def test_route_is_checked_without_a_model(case, kind, topic, ok):
    assert run_ragas.route_ok(case, run_ragas.route_taken(kind, topic)) is ok


class Judge:
    name = "judge"

    def __init__(self):
        self.calls = 0

    def score(self, **inputs):
        self.calls += 1
        return SimpleNamespace(value=1.0)


def test_inquiry_and_handoff_replies_are_not_sent_to_the_judge():
    metrics = {metric: Judge() for metric in run_ragas.METRICS}
    row = {"case": "handoff", "question": "q", "response": "r", "reference": "ref",
           "contexts": ["c"]}

    scores = run_ragas.score_row(row, metrics)

    assert all(math.isnan(value) for value in scores.values())
    assert sum(judge.calls for judge in metrics.values()) == 0


def test_a_reply_without_search_scores_zero_retrieval():
    metrics = {metric: Judge() for metric in run_ragas.METRICS}
    row = {"case": "answer", "question": "q", "response": "r", "reference": "ref",
           "contexts": []}

    scores = run_ragas.score_row(row, metrics)

    assert math.isnan(scores["faithfulness"])
    assert scores["context_precision"] == scores["context_recall"] == 0.0
    assert scores["answer_relevancy"] == scores["factual_correctness"] == 1.0


def test_summary_averages_per_language_and_skips_failed_scores():
    def row(i, lang, ok, value):
        return {"id": i, "lang": lang, "route_ok": ok,
                **{metric: value for metric in run_ragas.METRICS}}

    table = run_ragas.summarize({
        "en-01": row("en-01", "en", True, 1.0),
        "en-02": row("en-02", "en", False, 0.5),
        "ar-01": row("ar-01", "ar", True, math.nan),
    })

    lines = table.splitlines()
    assert lines[2] == "| en | 2 | 1/2 | 0.75 | 0.75 | 0.75 | 0.75 | 0.75 |"
    assert lines[3] == "| ar | 1 | 1/1 | - | - | - | - | - |"
    assert lines[4] == "| all | 3 | 2/3 | 0.75 | 0.75 | 0.75 | 0.75 | 0.75 |"


# --- the judge settings ----------------------------------------------------------------


def test_the_judge_defaults_to_gemini_with_the_bot_key():
    settings = run_ragas.judge_settings({"GEMINI_API_KEY": "g"})

    assert settings == {
        "base_url": run_ragas.GEMINI_OPENAI_URL, "api_key": "g",
        "model": run_ragas.JUDGE_MODEL, "embeddings": "gemini",
        "embedding_model": "gemini-embedding-001",
    }


def test_another_provider_uses_its_own_key_and_local_embeddings():
    settings = run_ragas.judge_settings({
        "GEMINI_API_KEY": "g", "RAGAS_JUDGE_BASE_URL": "https://api.groq.com/openai/v1",
        "RAGAS_JUDGE_API_KEY": "k", "RAGAS_JUDGE_MODEL": "some-model",
    })

    assert settings == {
        "base_url": "https://api.groq.com/openai/v1", "api_key": "k",
        "model": "some-model", "embeddings": "local",
        "embedding_model": run_ragas.LOCAL_EMBEDDING_MODEL,
    }


def test_a_gemini_judge_can_have_its_own_key():
    settings = run_ragas.judge_settings({"GEMINI_API_KEY": "bot", "RAGAS_JUDGE_API_KEY": "judge"})

    assert settings["api_key"] == "judge"
    assert settings["base_url"] == run_ragas.GEMINI_OPENAI_URL


@pytest.mark.parametrize("env, missing", [
    ({}, "GEMINI_API_KEY"),
    ({"GEMINI_API_KEY": "g", "RAGAS_JUDGE_BASE_URL": "https://x/v1",
      "RAGAS_JUDGE_MODEL": "m"}, "RAGAS_JUDGE_API_KEY"),
    ({"RAGAS_JUDGE_BASE_URL": "https://x/v1", "RAGAS_JUDGE_API_KEY": "k"},
     "RAGAS_JUDGE_MODEL"),
    ({"RAGAS_JUDGE_BASE_URL": "https://x/v1", "RAGAS_JUDGE_API_KEY": "k",
      "RAGAS_JUDGE_MODEL": "m", "RAGAS_EMBEDDINGS": "gemini"}, "GEMINI_API_KEY"),
    ({"GEMINI_API_KEY": "g", "RAGAS_EMBEDDINGS": "openai"}, "gemini or local"),
])
def test_a_missing_judge_setting_stops_with_its_name(env, missing):
    with pytest.raises(SystemExit, match=missing):
        run_ragas.judge_settings(env)



def test_failed_grades_are_graded_again_and_the_new_line_wins(tmp_path):
    answers, scores = tmp_path / "answers.jsonl", tmp_path / "scores.jsonl"
    def answer(i, case, contexts):
        return {"id": i, "lang": "en", "case": case, "route_ok": True, "kind": "normal",
                "question": "q", "response": "r", "reference": "ref", "contexts": contexts}
    for row in (answer("en-01", "answer", ["c"]), answer("en-02", "answer", ["c"]),
                answer("en-03", "answer", []), answer("en-09", "admin_inquiry", ["c"])):
        run_ragas.append_jsonl(answers, row)
    nan = math.nan
    for i, faith in (("en-01", 1.0), ("en-02", nan), ("en-03", nan), ("en-09", nan)):
        graded = i != "en-09"
        run_ragas.append_jsonl(scores, {"id": i, "lang": "en", "case": "x", "route_ok": True,
                                        **{m: (1.0 if graded else nan) for m in run_ragas.METRICS},
                                        "faithfulness": faith})
    metrics = {metric: Judge() for metric in run_ragas.METRICS}

    run_ragas.run_scores(0, answers=answers, out=scores, metrics=metrics)

    # only en-02 failed: en-03 searched nothing, en-09 is not graded
    assert metrics["faithfulness"].calls == 1
    assert run_ragas.read_jsonl(scores)["en-02"]["faithfulness"] == 1.0
    run_ragas.run_scores(0, answers=answers, out=scores, metrics=metrics)
    assert metrics["faithfulness"].calls == 1  # nothing left to grade
