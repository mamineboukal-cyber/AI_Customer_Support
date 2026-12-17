"""RAGAS evaluation of the support bot on evaluation/dataset.json.

50 questions: the same 10 questions in English, Arabic, French, Darija in Arabic script
and Darija in Latin script, each with a reference answer taken from the documents in
data/knowledge_base or the catalog in data/catalog. Comparing the languages shows where the bot is weaker.

The 10 questions cover the bot's four routes ("case" in the dataset):
- answer (6): the documents hold the answer.
- not_offered (2): something we do not sell or accept; the bot says so and what we offer.
- admin_inquiry (1): a detail the documents do not record; the bot asks the team.
- handoff (1): a complaint; the bot hands the conversation to a person.
Every question gets a route score (did the bot take the expected route, no model
needed). The RAGAS metrics grade the answer and not_offered questions only: an inquiry
promise or the fixed handoff notice has no facts to grade.

Two steps, so a rate limit never loses work (both resume where they stopped, and ask or
grade again what failed):

    python -m evaluation.run_ragas answer   # ask the real bot (respond()), save replies
    python -m evaluation.run_ragas score    # grade the saved replies with RAGAS
    python -m evaluation.run_ragas          # both

The answer step asks the bot, so it needs the bot's own LLM key; the score step needs a
judge: Gemini with GEMINI_API_KEY by default, or any OpenAI-compatible provider with
RAGAS_JUDGE_BASE_URL, RAGAS_JUDGE_API_KEY and RAGAS_JUDGE_MODEL (see judge_settings),
so grading does not spend the bot's own quota. It also needs the database with the catalog loaded and the
documents ingested, and pip install -r requirements-eval.txt. Never runs in CI.
Results go to evaluation/results/ (not tracked by git).
"""
import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATASET = HERE / "dataset.json"
RESULTS = HERE / "results"
ANSWERS = RESULTS / "answers.jsonl"
SCORES = RESULTS / "scores.jsonl"
SUMMARY = RESULTS / "summary.md"

LANGS = ("en", "ar", "fr", "darija_ar", "darija_latin")
# the cases whose reply RAGAS grades (see the module docstring)
GRADED_CASES = ("answer", "not_offered")
METRICS = ("faithfulness", "answer_relevancy", "context_precision", "context_recall",
           "factual_correctness")
# Google's OpenAI-compatible endpoint: RAGAS's judge works best through it (the native
# Gemini path of its structured-output library sends safety settings Gemini rejects)
GEMINI_OPENAI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
# The default judge, whatever LLM the bot itself uses: Gemini's free tier allows about
# 1,000 requests a day, and grading 40 replies takes about 200 calls. The bot spends the
# same key's quota, so judge_settings() can point the judge at another provider.
JUDGE_MODEL = "gemini-3.5-flash-lite"
# Local embeddings for answer_relevancy when the judge is not Gemini: the bot's own
# multilingual model, so no second API is needed and no quota is spent on embeddings.
LOCAL_EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
RATE_LIMIT_WAIT = 30  # seconds to wait after a 429 before trying again
RATE_LIMIT_TRIES = 3


def load_dataset(path=DATASET):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read_jsonl(path):
    if not Path(path).exists():
        return {}
    rows = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                row = json.loads(line)
                rows[row["id"]] = row  # a later line for the same id wins
    return rows


def append_jsonl(path, row):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def select(items, lang=None, limit=None):
    if lang:
        items = [item for item in items if item["lang"] == lang]
    return items[:limit] if limit else items


def route_taken(kind, inquiry_topic):
    """The route of a reply, in the dataset's "case" words ("answer" covers not_offered
    too: both are a plain reply)."""
    if kind == "handoff":
        return "handoff"
    if inquiry_topic:
        return "admin_inquiry"
    return "answer" if kind == "normal" else kind  # "error"


def route_ok(case, route):
    expected = "answer" if case in GRADED_CASES else case
    return route == expected


def answer_item(item, respond):
    """One dataset item through the bot. `respond` is app.agent.respond.respond (a fake in
    tests). Each question starts a new conversation: no history."""
    result = respond(item["question"])
    route = route_taken(result.kind, result.inquiry_topic)
    return {
        "id": item["id"], "lang": item["lang"], "intent": item["intent"],
        "case": item["case"], "question": item["question"],
        "reference": item["reference"], "response": result.reply, "kind": result.kind,
        "route": route, "route_ok": route_ok(item["case"], route),
        "contexts": list(result.contexts),
    }


def run_answers(items, respond, delay, out=ANSWERS):
    """Asks the bot every item not answered yet. A reply of kind "error" (for example a
    rate limit that outlived the bot's own retries) is asked again on the next run."""
    done = read_jsonl(out)
    todo = [item for item in items
            if item["id"] not in done or done[item["id"]]["kind"] == "error"]
    print(f"answer: {len(todo)} to ask, {len(items) - len(todo)} already saved")
    for n, item in enumerate(todo, 1):
        row = answer_item(item, respond)
        append_jsonl(out, row)
        mark = "ok" if row["route_ok"] else f"WRONG ROUTE, expected {row['case']}"
        print(f"  [{n}/{len(todo)}] {row['id']} {row['route']} ({mark}): "
              f"{row['response'][:60]!r}")
        if n < len(todo):
            time.sleep(delay)


def is_rate_limit(error):
    text = str(error)
    return "429" in text or "RESOURCE_EXHAUSTED" in text or "rate limit" in text.lower()


def _score_one(metric, **inputs):
    for attempt in range(RATE_LIMIT_TRIES):
        try:
            return float(metric.score(**inputs).value)
        except Exception as e:
            if is_rate_limit(e) and attempt < RATE_LIMIT_TRIES - 1:
                print(f"    rate limited, waiting {RATE_LIMIT_WAIT}s")
                time.sleep(RATE_LIMIT_WAIT)
                continue
            print(f"    {metric.name} failed: {str(e)[:120]}")
            return math.nan


def score_row(row, metrics):
    """The five scores of one saved reply (0 to 1, higher is better; NaN when the judge
    failed or the case is not graded). With no search results there is nothing to be
    faithful to (NaN), and the retrieval found nothing useful (context precision and
    recall 0)."""
    if row["case"] not in GRADED_CASES:
        return {metric: math.nan for metric in METRICS}  # no judge call
    q, reply, ref, ctx = row["question"], row["response"], row["reference"], row["contexts"]
    scores = {
        "answer_relevancy": _score_one(metrics["answer_relevancy"],
                                       user_input=q, response=reply),
        "factual_correctness": _score_one(metrics["factual_correctness"],
                                          response=reply, reference=ref),
    }
    if ctx:
        scores["faithfulness"] = _score_one(metrics["faithfulness"], user_input=q,
                                            response=reply, retrieved_contexts=ctx)
        scores["context_precision"] = _score_one(metrics["context_precision"], user_input=q,
                                                 reference=ref, retrieved_contexts=ctx)
        scores["context_recall"] = _score_one(metrics["context_recall"], user_input=q,
                                              retrieved_contexts=ctx, reference=ref)
    else:
        scores.update(faithfulness=math.nan, context_precision=0.0, context_recall=0.0)
    return scores


def judge_settings(env=os.environ):
    """Where the judge runs, from the environment:

    - RAGAS_JUDGE_BASE_URL: any OpenAI-compatible endpoint (Groq, Mistral, Cerebras,
      OpenRouter...). Unset: Gemini's, with GEMINI_API_KEY.
    - RAGAS_JUDGE_API_KEY: the key for that endpoint (falls back to GEMINI_API_KEY only
      for Gemini).
    - RAGAS_JUDGE_MODEL: the model name; required for another provider.
    - RAGAS_EMBEDDINGS: "gemini" or "local" (the answer_relevancy embeddings). Default:
      gemini with a Gemini judge, local otherwise. RAGAS_EMBEDDING_MODEL picks the model.

    Returns a dict, or exits with a message saying which setting is missing."""
    base_url = (env.get("RAGAS_JUDGE_BASE_URL") or "").strip() or GEMINI_OPENAI_URL
    gemini = base_url == GEMINI_OPENAI_URL
    key = env.get("RAGAS_JUDGE_API_KEY") or (env.get("GEMINI_API_KEY") if gemini else None)
    if not key:
        sys.exit("RAGAS_JUDGE_API_KEY is not set (put it in .env)" if not gemini else
                 "GEMINI_API_KEY or RAGAS_JUDGE_API_KEY is not set (put it in .env)")
    model = env.get("RAGAS_JUDGE_MODEL") or (JUDGE_MODEL if gemini else None)
    if not model:
        sys.exit("RAGAS_JUDGE_MODEL is not set: name the judge model of "
                 f"{base_url} (put it in .env)")
    embeddings = (env.get("RAGAS_EMBEDDINGS") or ("gemini" if gemini else "local")).lower()
    if embeddings not in ("gemini", "local"):
        sys.exit(f"RAGAS_EMBEDDINGS must be gemini or local, not {embeddings!r}")
    if embeddings == "gemini" and not env.get("GEMINI_API_KEY"):
        sys.exit("RAGAS_EMBEDDINGS=gemini needs GEMINI_API_KEY (or set RAGAS_EMBEDDINGS=local)")
    default_embedding = "gemini-embedding-001" if embeddings == "gemini" else LOCAL_EMBEDDING_MODEL
    return {
        "base_url": base_url, "api_key": key, "model": model, "embeddings": embeddings,
        "embedding_model": env.get("RAGAS_EMBEDDING_MODEL") or default_embedding,
    }


def build_metrics():
    """The RAGAS metrics with the judge judge_settings() describes (Gemini's free tier
    by default)."""
    os.environ.setdefault("RAGAS_DO_NOT_TRACK", "true")  # no usage analytics
    from openai import OpenAI
    from ragas.llms import llm_factory
    from ragas.metrics.collections import (
        AnswerRelevancy,
        ContextPrecisionWithReference,
        ContextRecall,
        FactualCorrectness,
        Faithfulness,
    )

    settings = judge_settings()
    print(f"judge: {settings['model']} at {settings['base_url']}, "
          f"{settings['embeddings']} embeddings ({settings['embedding_model']})")
    judge = llm_factory(
        settings["model"],
        provider="openai",
        client=OpenAI(api_key=settings["api_key"], base_url=settings["base_url"]),
        temperature=0,
        max_tokens=4096,
    )
    if settings["embeddings"] == "gemini":
        from google import genai
        from ragas.embeddings import GoogleEmbeddings
        embeddings = GoogleEmbeddings(client=genai.Client(api_key=os.environ["GEMINI_API_KEY"]),
                                      model=settings["embedding_model"])
    else:
        from ragas.embeddings import HuggingFaceEmbeddings
        embeddings = HuggingFaceEmbeddings(model=settings["embedding_model"])
    return {
        "faithfulness": Faithfulness(llm=judge),
        "answer_relevancy": AnswerRelevancy(llm=judge, embeddings=embeddings),
        "context_precision": ContextPrecisionWithReference(llm=judge),
        "context_recall": ContextRecall(llm=judge),
        "factual_correctness": FactualCorrectness(llm=judge),
    }


def failed_metrics(answer, scores):
    """The metrics of a graded reply whose judge call failed (NaN where a score was
    expected). Faithfulness is NaN on purpose when the bot searched nothing, and the
    replies RAGAS does not grade have no expected score."""
    if answer["case"] not in GRADED_CASES:
        return []
    expected = METRICS if answer["contexts"] else tuple(m for m in METRICS if m != "faithfulness")
    return [m for m in expected
            if not isinstance(scores.get(m), (int, float)) or math.isnan(scores[m])]


def run_scores(delay, ids=None, answers=ANSWERS, out=SCORES, metrics=None):
    """Grades every saved reply not graded yet, and again every reply with a failed
    judge call (for example a daily quota that ran out): the new line wins."""
    saved = read_jsonl(answers)
    done = read_jsonl(out)
    todo = [row for i, row in saved.items()
            if (ids is None or i in ids) and row["kind"] != "error"
            and (i not in done or failed_metrics(row, done[i]))]
    retried = sum(1 for row in todo if row["id"] in done)
    print(f"score: {len(todo)} to grade ({retried} failed before), "
          f"{len(saved) - len(todo)} already graded")
    if not todo:
        return
    metrics = metrics or build_metrics()
    for n, row in enumerate(todo, 1):
        scores = score_row(row, metrics)
        append_jsonl(out, {"id": row["id"], "lang": row["lang"], "case": row["case"],
                           "route_ok": row["route_ok"], **scores})
        shown = " ".join(f"{k}={v:.2f}" for k, v in scores.items() if not math.isnan(v))
        print(f"  [{n}/{len(todo)}] {row['id']} {shown or '(route only)'}")
        if n < len(todo) and row["case"] in GRADED_CASES:
            time.sleep(delay)


def _mean(values):
    values = [v for v in values if not math.isnan(v)]
    return sum(values) / len(values) if values else math.nan


def summarize(scores):
    """A markdown table per language and overall: how many replies took the expected
    route, then the mean of each RAGAS metric (NaN left out)."""
    rows = list(scores.values())
    header = "| language | n | route | " + " | ".join(METRICS) + " |"
    lines = [header, "|" + "---|" * (len(METRICS) + 3)]
    for lang in LANGS + ("all",):
        group = rows if lang == "all" else [r for r in rows if r["lang"] == lang]
        if not group:
            continue
        routes = f"{sum(r['route_ok'] for r in group)}/{len(group)}"
        cells = []
        for metric in METRICS:
            value = _mean([r[metric] for r in group])
            cells.append("-" if math.isnan(value) else f"{value:.2f}")
        lines.append(f"| {lang} | {len(group)} | {routes} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("step", nargs="?", choices=("answer", "score", "all"), default="all")
    parser.add_argument("--lang", choices=LANGS, help="only this language")
    parser.add_argument("--limit", type=int, help="only the first N questions")
    parser.add_argument("--delay", type=float, default=4.0,
                        help="seconds between two questions (free tier: keep a few)")
    args = parser.parse_args(argv)

    from dotenv import load_dotenv
    load_dotenv()
    items = select(load_dataset(), args.lang, args.limit)
    if args.step in ("answer", "all"):
        from app.agent.respond import respond
        run_answers(items, respond, args.delay)
    if args.step in ("score", "all"):
        run_scores(args.delay, ids={item["id"] for item in items})
    table = summarize(read_jsonl(SCORES))
    SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY.write_text(table + "\n", encoding="utf-8")
    print("\n" + table + f"\n\nsaved: {SUMMARY.relative_to(HERE.parent)}")


if __name__ == "__main__":
    main()
