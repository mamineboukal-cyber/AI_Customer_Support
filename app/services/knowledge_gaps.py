"""Knowledge gaps: the customer questions the bot could not answer well, grouped by
topic and sorted by how often they come up, so the team knows what to add to the
knowledge base (GET /admin/knowledge-gaps, the dashboard's Knowledge gaps page).

A customer message is a gap when, within the last `days` days:
- it raised an inquiry (the bot promised to come back) whose question has no saved
  answer in the knowledge base yet and that the team did not mark "ignored";
- the customer gave the bot's reply to it a thumbs down.
One message with several of these is one gap with several reasons. A handoff (the bot
gave the conversation to the team) is listed as one more reason of such a message, but
a message whose only reason is a handoff is not a gap: a complaint or a request for a
person ("my order arrived damaged, I want a real person") is not a missing document.
Handoffs stay visible where they always were: the Conversations pages (mode
waiting_human) and the handoff counts of the dashboard and the weekly report.

What the numbers count (GET /admin/knowledge-gaps, summary()):
- "count": customer MESSAGES in the group. The same customer asking twice in one
  conversation is 2.
- "conversations": distinct conversations those messages come from.
The Inquiries pages count differently: one inquiry per conversation and question
(unanswered_questions.frequency = conversations that asked it, "waiting" = conversations
still waiting), and only for messages that raised an inquiry. So a topic can show 5
messages here and 1 conversation in Inquiries when one customer asked 5 times, or when
the group also holds thumbs-down messages that never raised an inquiry.

Grouping. Gaps are grouped by meaning, not by exact words: each gap's text (the
inquiry's English topic when there is one, else the customer's message) is embedded
with the same multilingual model as the search (app/retrieval/embeddings.py), and a gap
joins the first group whose centre is at least SIMILARITY close (cosine), else starts a
new one. Gaps of the same inquiry question are always in the same group. This is
plain code, with no model call: the page can be opened as often as needed. If the
embedding model cannot be used, gaps with the same normalized text are grouped instead
("grouping": "exact" in the answer).

A group is named after its most frequent inquiry topic, else its most frequent
question.
"""
import logging
from collections import Counter

import numpy as np

from app.core.db import connect
from app.services.inquiries import normalize_question

log = logging.getLogger(__name__)

DEFAULT_DAYS = 30
MAX_GAPS = 500  # the newest gaps of the period; more would make the page slow
SIMILARITY = 0.65  # paraphrases score above this with the multilingual MiniLM model
QUESTIONS_PER_GROUP = 10
TOPIC_MAX_CHARS = 80
REASONS = ("inquiry", "handoff", "thumbs_down")

# The customer message a bot reply answered: the last customer message before it.
_ASKED = """
    JOIN LATERAL (
        SELECT u.id, u.content FROM messages u
        WHERE u.conversation_id = m.conversation_id AND u.role = 'user' AND u.id < m.id
        ORDER BY u.id DESC LIMIT 1
    ) asked ON true
"""

# `saved`: the inquiry's question has a saved answer in the knowledge base by now.
# A handoff row is kept only when the same customer message has another reason (an
# inquiry or a thumbs down) in the period: handoff-only messages are not gaps, and
# leaving them out here keeps them from taking the LIMIT's places.
_GAPS = f"""
    WITH since AS (
        SELECT coalesce(%(start)s::timestamptz, now() - make_interval(days => %(days)s)) AS t,
               coalesce(%(stop)s::timestamptz, 'infinity') AS u
    ), candidates (reason, conversation_id, message_id, question, topic, ledger_id, at, saved)
    AS (
    SELECT 'inquiry', i.conversation_id, um.id, coalesce(um.content, q.question),
           q.question, q.id, i.created_at,
           EXISTS (SELECT 1 FROM document_chunks c WHERE c.unanswered_question_id = q.id)
    FROM admin_inquiries i
    JOIN unanswered_questions q ON q.id = i.unanswered_question_id
    LEFT JOIN messages um ON um.id = i.message_id, since
    WHERE i.created_at >= since.t AND i.created_at < since.u AND q.status <> 'ignored'
    UNION ALL
    SELECT 'handoff', m.conversation_id, asked.id, asked.content, NULL, NULL, m.created_at,
           false
    FROM messages m {_ASKED}, since
    WHERE m.role = 'assistant' AND m.reply_kind = 'handoff' AND NOT m.by_admin
      AND m.created_at >= since.t AND m.created_at < since.u
    UNION ALL
    SELECT 'thumbs_down', m.conversation_id, asked.id, asked.content, NULL, NULL, m.rated_at,
           false
    FROM messages m {_ASKED}, since
    WHERE m.rating = -1 AND m.rated_at >= since.t AND m.rated_at < since.u
    ), found AS (
        SELECT * FROM candidates r
        WHERE r.reason <> 'handoff' OR EXISTS (
            SELECT 1 FROM candidates o
            WHERE o.reason <> 'handoff' AND o.conversation_id = r.conversation_id
              AND o.message_id = r.message_id)
    )
    SELECT * FROM found
    ORDER BY 7 DESC
    LIMIT %(limit)s
"""


def gap_rows(days=DEFAULT_DAYS, start=None, stop=None, include_saved=False):
    """The gaps of the last `days` days (or from `start` to `stop`, two aware
    datetimes), newest first: one dict per customer message {conversation_id,
    message_id, question, topic, ledger_id, reasons, asked_at, saved}. An inquiry
    whose question has a saved answer by now is no longer a gap; include_saved keeps
    it, with saved true (the weekly report looks back at last week's gaps)."""
    params = {"days": days, "start": start, "stop": stop, "limit": MAX_GAPS * 3}
    with connect() as conn:
        rows = conn.execute(_GAPS, params).fetchall()
    gaps = {}
    for reason, conversation_id, message_id, question, topic, ledger_id, at, saved in rows:
        if saved and not include_saved:
            continue
        # an inquiry without its message (from before 0012) is its own gap
        key = ((conversation_id, message_id) if message_id is not None
               else ("ledger", conversation_id, ledger_id))
        gap = gaps.get(key)
        if gap is None:
            if len(gaps) >= MAX_GAPS:
                continue
            gap = gaps[key] = {
                "conversation_id": conversation_id, "message_id": message_id,
                "question": question or "", "topic": None, "ledger_id": None,
                "reasons": [], "asked_at": at, "saved": False,
            }
        if reason not in gap["reasons"]:
            gap["reasons"].append(reason)
        gap["saved"] = gap["saved"] or saved
        if topic and gap["topic"] is None:
            gap["topic"], gap["ledger_id"] = topic, ledger_id
        gap["asked_at"] = max(gap["asked_at"], at)
    for gap in gaps.values():
        gap["reasons"].sort(key=REASONS.index)
    # a handoff whose other reason was a saved inquiry (skipped above) is handoff-only now
    return [gap for gap in gaps.values() if gap["reasons"] != ["handoff"]]


def _default_embed(texts):
    from app.retrieval.embeddings import embed_passages

    return embed_passages(texts)


def _text(gap):
    return gap["topic"] or gap["question"]


def _units(gaps):
    """Gaps of the same inquiry question go together: [[gap, ...], ...], in order."""
    units, by_ledger = [], {}
    for gap in gaps:
        if gap["ledger_id"] is None:
            units.append([gap])
        elif gap["ledger_id"] in by_ledger:
            by_ledger[gap["ledger_id"]].append(gap)
        else:
            by_ledger[gap["ledger_id"]] = unit = [gap]
            units.append(unit)
    return units


def group_by_meaning(gaps, embed):
    """[[gap, ...], ...]: greedy grouping of the units by cosine similarity to each
    group's centre (the normalized mean of its members' vectors)."""
    units = _units(gaps)
    if not units:
        return []
    vectors = np.asarray(embed([_text(unit[0]) for unit in units]), dtype=float)
    vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)
    groups, sums = [], []
    for unit, vector in zip(units, vectors, strict=True):
        best, best_score = None, SIMILARITY
        for index, total in enumerate(sums):
            centre = total / max(np.linalg.norm(total), 1e-12)
            score = float(centre @ vector)
            if score >= best_score:
                best, best_score = index, score
        if best is None:
            groups.append(list(unit))
            sums.append(vector * len(unit))
        else:
            groups[best].extend(unit)
            sums[best] = sums[best] + vector * len(unit)
    return groups


def group_by_text(gaps):
    """The fallback: gaps whose normalized text is the same, together."""
    groups = {}
    for unit in _units(gaps):
        groups.setdefault(normalize_question(_text(unit[0])), []).extend(unit)
    return list(groups.values())


def _topic(group):
    topics = Counter(g["topic"] for g in group if g["topic"])
    if topics:
        name = topics.most_common(1)[0][0]
    else:
        counts = Counter(g["question"].strip() for g in group if g["question"].strip())
        # the most frequent question; among equals, the shortest reads best as a name
        name = min(counts, key=lambda q: (-counts[q], len(q), q)) if counts else ""
    name = " ".join(name.split())
    return name if len(name) <= TOPIC_MAX_CHARS else name[:TOPIC_MAX_CHARS - 1] + "…"


def summary(group):
    """One group as the Knowledge gaps page shows it. "count" is the number of
    customer messages, "conversations" the number of distinct conversations they come
    from (see the module docstring for how this differs from the Inquiries pages)."""
    ordered = sorted(group, key=lambda g: g["asked_at"], reverse=True)
    reasons = Counter(r for g in group for r in g["reasons"])
    return {
        "topic": _topic(group),
        "count": len(group),
        "reasons": {r: reasons.get(r, 0) for r in REASONS},
        "conversations": len({g["conversation_id"] for g in group}),
        "last_asked_at": ordered[0]["asked_at"],
        "ledger_ids": sorted({g["ledger_id"] for g in group if g["ledger_id"] is not None}),
        "questions": [
            {"text": g["question"], "reasons": g["reasons"],
             "conversation_id": g["conversation_id"], "message_id": g["message_id"],
             "asked_at": g["asked_at"]}
            for g in ordered[:QUESTIONS_PER_GROUP]
        ],
    }


def group(gaps, embed=None):
    """(groups, "meaning"), or (groups, "exact") when the embedding model fails."""
    try:
        return group_by_meaning(gaps, embed or _default_embed), "meaning"
    except Exception as e:
        log.warning("knowledge gaps: grouping by meaning failed (%s), grouping by text", e)
        return group_by_text(gaps), "exact"


def knowledge_gaps(days=DEFAULT_DAYS, embed=None):
    """The answer of GET /admin/knowledge-gaps: the groups, most frequent first (then
    the most recently asked)."""
    gaps = gap_rows(days)
    groups, grouping = group(gaps, embed)
    summaries = [summary(g) for g in groups]
    summaries.sort(key=lambda s: (-s["count"], -s["last_asked_at"].timestamp(), s["topic"]))
    return {
        "days": days,
        "grouping": grouping,
        "total": len(gaps),
        "truncated": len(gaps) >= MAX_GAPS,
        "groups": summaries,
    }
