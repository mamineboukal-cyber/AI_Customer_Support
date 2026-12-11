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

Two steps, so a rate limit never loses work (both resume where they stopped):

    python -m evaluation.run_ragas answer   # ask the real bot (respond()), save replies
    python -m evaluation.run_ragas score    # grade the saved replies with RAGAS
    python -m evaluation.run_ragas          # both
    python -m evaluation.run_ragas compare --before OLD/scores.jsonl   # before/after table

evaluation/before_after.sh runs the whole comparison against the version before the
eight review changes (commit bbc9a58), in its own folder and database.

Needs GEMINI_API_KEY, the database with the documents ingested, and
pip install -r requirements-eval.txt. Never runs in CI: it calls Gemini.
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
    """One dataset item through the bot. `respond` is app.rag.answer.respond (a fake in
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


def build_metrics():
    """The RAGAS metrics with a Gemini judge (free tier). RAGAS_JUDGE_MODEL and
    RAGAS_EMBEDDING_MODEL choose the models; the judge defaults to the bot's own model."""
    os.environ.setdefault("RAGAS_DO_NOT_TRACK", "true")  # no usage analytics
    from google import genai
    from openai import OpenAI
    from ragas.embeddings import GoogleEmbeddings
    from ragas.llms import llm_factory
    from ragas.metrics.collections import (
        AnswerRelevancy,
        ContextPrecisionWithReference,
        ContextRecall,
        FactualCorrectness,
        Faithfulness,
    )

    from app.rag.answer import model_name

    key = os.getenv("GEMINI_API_KEY")
    if not key:
        sys.exit("GEMINI_API_KEY is not set (put it in .env)")
    judge = llm_factory(
        os.getenv("RAGAS_JUDGE_MODEL", model_name()),
        provider="openai",
        client=OpenAI(api_key=key, base_url=GEMINI_OPENAI_URL),
        temperature=0,
        max_tokens=4096,
    )
    embeddings = GoogleEmbeddings(
        client=genai.Client(api_key=key),
        model=os.getenv("RAGAS_EMBEDDING_MODEL", "gemini-embedding-001"),
    )
    return {
        "faithfulness": Faithfulness(llm=judge),
        "answer_relevancy": AnswerRelevancy(llm=judge, embeddings=embeddings),
        "context_precision": ContextPrecisionWithReference(llm=judge),
        "context_recall": ContextRecall(llm=judge),
        "factual_correctness": FactualCorrectness(llm=judge),
    }


def run_scores(delay, ids=None, answers=ANSWERS, out=SCORES, metrics=None):
    saved = read_jsonl(answers)
    done = read_jsonl(out)
    todo = [row for i, row in saved.items()
            if (ids is None or i in ids) and row["kind"] != "error" and i not in done]
    print(f"score: {len(todo)} to grade, {len(done)} already graded")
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


def _overall(scores):
    """{metric: mean over every graded reply} plus the share of right routes."""
    rows = list(scores.values())
    result = {"route": sum(r["route_ok"] for r in rows) / len(rows) if rows else math.nan}
    for metric in METRICS:
        result[metric] = _mean([r[metric] for r in rows])
    return result


def compare(before, after):
    """A markdown table: each metric over all languages, before, after and the change."""
    old, new = _overall(before), _overall(after)
    lines = ["| metric | before | after | change |", "|---|---|---|---|"]
    for metric in ("route",) + METRICS:
        a, b = old[metric], new[metric]
        cells = ["-" if math.isnan(v) else f"{v:.2f}" for v in (a, b)]
        change = "-" if math.isnan(a) or math.isnan(b) else f"{b - a:+.2f}"
        lines.append(f"| {metric} | {cells[0]} | {cells[1]} | {change} |")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("step", nargs="?", choices=("answer", "score", "all", "compare"),
                        default="all")
    parser.add_argument("--before", type=Path,
                        help="compare: the scores.jsonl of the earlier version")
    parser.add_argument("--lang", choices=LANGS, help="only this language")
    parser.add_argument("--limit", type=int, help="only the first N questions")
    parser.add_argument("--delay", type=float, default=4.0,
                        help="seconds between two questions (free tier: keep a few)")
    args = parser.parse_args(argv)

    if args.step == "compare":
        if not args.before:
            parser.error("compare needs --before path/to/scores.jsonl")
        table = compare(read_jsonl(args.before), read_jsonl(SCORES))
        out = RESULTS / "before_after.md"
        out.write_text(table + "\n", encoding="utf-8")
        print(table + f"\n\nsaved: {out.relative_to(HERE.parent)}")
        return

    from dotenv import load_dotenv
    load_dotenv()
    items = select(load_dataset(), args.lang, args.limit)
    if args.step in ("answer", "all"):
        from app.rag.answer import respond
        run_answers(items, respond, args.delay)
    if args.step in ("score", "all"):
        run_scores(args.delay, ids={item["id"] for item in items})
    table = summarize(read_jsonl(SCORES))
    SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY.write_text(table + "\n", encoding="utf-8")
    print("\n" + table + f"\n\nsaved: {SUMMARY.relative_to(HERE.parent)}")


if __name__ == "__main__":
    main()
