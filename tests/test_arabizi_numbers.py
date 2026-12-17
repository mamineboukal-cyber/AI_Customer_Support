"""The number guards and Darija in Latin letters (app/agent/guards.py): "n9der" or
"3lach" use a digit as a letter, so a reply in Darija is not an invented number.
No database, no model call."""
from types import SimpleNamespace

import pytest

import app.agent.respond as rag
from app.agent import guards, llm, prompts, results


@pytest.mark.parametrize("text, kept", [
    ("Ana Zelli, kifach n9der n3awnek?", ""),
    ("3lach? m3a 7ta", ""),
    ("It is 499 MAD", "499"),
    ("delivery in 24h", "24"),
    ("a 5G phone", "5"),
    ("f 3 ayam", "3"),
    ("b 3000dh", "3000"),
    ("Galaxy A55, iPhone 15, H2, 4K", "55152" + "4"),
])
def test_only_the_digits_used_as_letters_are_left_out(text, kept):
    assert "".join(ch for ch in guards.without_arabizi(text) if ch.isdigit()) == kept


def test_invented_numbers_still_catch_a_price_written_in_darija():
    reply = "Taman dyal X1 howa 999 dh, n9der n3awnek f chi haja okhra?"
    assert guards.invented_numbers(reply, ["Price: 499 MAD"], ["chhal taman X1?"]) == {"999"}


def test_a_darija_reply_without_a_search_is_sent(monkeypatch):
    """No tool, so no search: before, every digit counted as an invented number and the
    customer got the error message."""
    monkeypatch.setattr(rag, "store_facts", lambda: {"store_name": "MoroccoTech"})
    monkeypatch.setattr(rag, "ui_text", lambda key: "Zelli")
    monkeypatch.setattr(results, "ui_text", lambda key: "Zelli")
    reply = "Ana Zelli, l-assistant AI dyal MoroccoTech. Kifach n9der n3awnek lyoum?"
    monkeypatch.setattr(llm, "_generate", lambda contents, config: SimpleNamespace(
        function_calls=None, text=reply))
    monkeypatch.setattr(prompts, "system_instructions", lambda facts, name: "rules")

    result = rag.respond("chkon nta?")

    assert (result.kind, result.reply) == ("normal", reply)


def test_a_real_number_without_a_search_is_still_refused(monkeypatch):
    monkeypatch.setattr(rag, "store_facts", lambda: {"store_name": "MoroccoTech"})
    monkeypatch.setattr(rag, "ui_text", lambda key: "Zelli")
    monkeypatch.setattr(results, "ui_text", lambda key: "Zelli")
    monkeypatch.setattr(prompts, "system_instructions", lambda facts, name: "rules")
    monkeypatch.setattr(llm, "_generate", lambda contents, config: SimpleNamespace(
        function_calls=None, text="L-X1 b 999 dh, n9der n3awnek?"))

    assert rag.respond("chhal X1?").kind == "error"
